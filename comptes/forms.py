from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from candidats.models import Candidat
from candidats.identite import normaliser_texte, trouver_dossier_existant
from candidats.verification_bapteme import (
    carte_bapteme_deja_utilisee,
    calculer_empreinte_fichier,
    numero_bapteme_deja_utilise,
)
from lecteurs.models import InscriptionLecteur, Lecteur
from lecteurs.services import generer_numero_lecteur
from .models import Role, Utilisateur
from .services import synchroniser_profil_lecteur


class UtilisateurCreationForm(forms.ModelForm):
    nom_complet = forms.CharField(label="Nom complet", max_length=150)
    password1 = forms.CharField(
        label="Mot de passe",
        widget=forms.PasswordInput,
    )
    password2 = forms.CharField(
        label="Confirmation du mot de passe",
        widget=forms.PasswordInput,
    )

    class Meta:
        model = Utilisateur
        fields = (
            "username",
            "nom_complet",
            "role",
            "fonction",
            "email",
            "photo",
        )
        labels = {
            "username": "Nom d'utilisateur",
            "role": "Rôle principal du compte",
            "fonction": "Fonction supplémentaire (facultative)",
            "email": "E-mail (facultatif)",
            "photo": "Photo (facultative)",
        }

    def __init__(self, *args, acteur=None, **kwargs):
        self.acteur = acteur
        self.peut_attribuer_presidence = bool(
            acteur
            and acteur.is_authenticated
            and (acteur.is_staff or acteur.is_superuser)
        )
        super().__init__(*args, **kwargs)
        self.fields["role"].queryset = Role.objects.filter(
            nom_role__in=Role.Nom.values,
        ).order_by("nom_role")
        self.fields["role"].required = True
        fonctions = Role.objects.exclude(
            nom_role=Role.Nom.LECTEUR,
        ).filter(
            nom_role__in=Role.Nom.values,
        ).order_by("nom_role")
        if not self.peut_attribuer_presidence:
            fonctions = fonctions.exclude(nom_role=Role.Nom.PRESIDENT)
        self.fields["fonction"].queryset = fonctions
        self.fields["fonction"].required = False
        self.fields["fonction"].empty_label = "Aucune fonction supplémentaire"

        for field in self.fields.values():
            field.widget.attrs["class"] = (
                "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            )

    def clean_password2(self):
        password1 = self.cleaned_data.get("password1")
        password2 = self.cleaned_data.get("password2")

        if password1 and password2 and password1 != password2:
            raise forms.ValidationError("Les mots de passe ne correspondent pas.")

        validate_password(password2)
        return password2

    def clean_role(self):
        role = self.cleaned_data["role"]
        if role.nom_role == Role.Nom.PRESIDENT:
            raise forms.ValidationError(
                "Attribuez Président dans « Fonction supplémentaire » afin "
                "de préserver le rôle principal du compte."
            )
        return role

    def clean_fonction(self):
        fonction = self.cleaned_data.get("fonction")
        if fonction is None:
            return fonction
        if (
            fonction.nom_role == Role.Nom.PRESIDENT
            and not self.peut_attribuer_presidence
        ):
            raise forms.ValidationError(
                "Seul l’administrateur technique peut choisir le Président."
            )
        if Utilisateur.objects.filter(fonction=fonction).exists():
            raise forms.ValidationError(
                f"La fonction {fonction.nom_role} est déjà attribuée à une personne."
            )
        if Utilisateur.objects.filter(role=fonction).exists():
            raise forms.ValidationError(
                f"Un ancien compte possède encore {fonction.nom_role} comme rôle "
                "principal. Transférez d’abord cette responsabilité."
            )
        return fonction

    def save(self, commit=True):
        utilisateur = super().save(commit=False)
        utilisateur.first_name = self.cleaned_data["nom_complet"].strip()
        utilisateur.set_password(self.cleaned_data["password1"])

        if commit:
            utilisateur.save()

        return utilisateur


class CompleterUtilisateurForm(forms.ModelForm):
    class Meta:
        model = Utilisateur
        fields = (
            "first_name",
            "last_name",
            "post_nom",
            "sexe",
            "telephone",
            "adresse",
            "email",
            "photo",
        )
        labels = {
            "first_name": "Prénom",
            "last_name": "Nom",
            "post_nom": "Post-nom",
            "sexe": "Sexe",
            "telephone": "Téléphone",
            "adresse": "Adresse",
            "email": "E-mail",
            "photo": "Photo",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = (
                "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            )

    def save(self, commit=True):
        with transaction.atomic():
            utilisateur = super().save(commit=commit)
            if commit:
                synchroniser_profil_lecteur(utilisateur)
        return utilisateur


class ModifierRoleUtilisateurForm(forms.ModelForm):
    class Meta:
        model = Utilisateur
        fields = ("role", "fonction")
        labels = {
            "role": "Rôle principal du compte",
            "fonction": "Fonction supplémentaire",
        }
        widgets = {
            "role": forms.Select(attrs={"class": "form-select"}),
            "fonction": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, acteur=None, **kwargs):
        self.acteur = acteur
        self.peut_transferer_presidence = bool(
            acteur
            and acteur.is_authenticated
            and (acteur.is_staff or acteur.is_superuser)
        )
        self.titulaire_precedent = None
        super().__init__(*args, **kwargs)
        self.fields["role"].queryset = Role.objects.filter(
            nom_role__in=Role.Nom.values,
        ).order_by("nom_role")
        self.fields["role"].required = True
        fonctions = Role.objects.exclude(
            nom_role=Role.Nom.LECTEUR,
        ).filter(
            nom_role__in=Role.Nom.values,
        ).order_by("nom_role")
        if not self.peut_transferer_presidence:
            if (
                self.instance.pk
                and self.instance.fonction_id
                and self.instance.fonction.nom_role == Role.Nom.PRESIDENT
            ):
                self.fields["fonction"].disabled = True
            else:
                fonctions = fonctions.exclude(nom_role=Role.Nom.PRESIDENT)
        self.fields["fonction"].queryset = fonctions
        self.fields["fonction"].required = False
        self.fields["fonction"].empty_label = "Aucune fonction supplémentaire"

    def clean_role(self):
        role = self.cleaned_data["role"]
        if role.nom_role == Role.Nom.PRESIDENT:
            raise forms.ValidationError(
                "Attribuez Président dans « Fonction supplémentaire » afin "
                "de préserver le rôle principal du compte."
            )
        if role.nom_role == Role.Nom.LECTEUR:
            est_lecteur_admis = Lecteur.objects.filter(
                utilisateur=self.instance,
            ).exists()
            candidature_en_cours = Candidat.objects.filter(
                utilisateur=self.instance,
                lecteur__isnull=True,
            ).exists()
            inscription_non_validee = InscriptionLecteur.objects.filter(
                utilisateur=self.instance,
            ).exclude(
                statut=InscriptionLecteur.Statut.VALIDEE,
            ).exists()
            if (
                not est_lecteur_admis
                and (candidature_en_cours or inscription_non_validee)
            ):
                raise forms.ValidationError(
                    "Ce compte appartient à un candidat ou à une inscription "
                    "non validée. Le rôle Lecteur sera attribué automatiquement "
                    "après l’admission finale."
                )
        return role

    def clean_fonction(self):
        fonction = self.cleaned_data.get("fonction")
        if fonction is None:
            return fonction
        if (
            fonction.nom_role == Role.Nom.PRESIDENT
            and not self.peut_transferer_presidence
        ):
            raise forms.ValidationError(
                "Seul l’administrateur technique peut choisir le Président."
            )
        if (
            Utilisateur.objects.filter(fonction=fonction)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            if (
                fonction.nom_role == Role.Nom.PRESIDENT
                and self.peut_transferer_presidence
            ):
                return fonction
            raise forms.ValidationError(
                f"La fonction {fonction.nom_role} est déjà attribuée à une personne."
            )
        if (
            Utilisateur.objects.filter(role=fonction)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise forms.ValidationError(
                f"Un ancien compte possède encore {fonction.nom_role} comme rôle "
                "principal. Transférez d’abord cette responsabilité."
            )
        return fonction

    def clean(self):
        cleaned_data = super().clean()
        fonction = cleaned_data.get("fonction")
        if (
            fonction is not None
            and fonction.nom_role == Role.Nom.PRESIDENT
            and self.peut_transferer_presidence
            and self.instance.pk
        ):
            # Le transfert d'une responsabilité ne modifie jamais l'identité
            # principale du compte sélectionné.
            cleaned_data["role"] = Utilisateur.objects.only("role_id").get(
                pk=self.instance.pk
            ).role
        return cleaned_data

    def _transfert_presidence_demande(self):
        fonction = self.cleaned_data.get("fonction")
        return bool(
            self.peut_transferer_presidence
            and fonction is not None
            and fonction.nom_role == Role.Nom.PRESIDENT
        )

    def validate_unique(self):
        """Autorise le formulaire admin à préparer un transfert atomique."""
        exclude = self._get_validation_exclusions()
        if self._transfert_presidence_demande():
            exclude.add("fonction")
        try:
            self.instance.validate_unique(exclude=exclude)
        except ValidationError as erreur:
            self._update_errors(erreur)

    def save(self, commit=True):
        if not commit or not self._transfert_presidence_demande():
            return super().save(commit=commit)

        fonction = self.cleaned_data["fonction"]
        with transaction.atomic():
            titulaires = list(
                Utilisateur.objects.select_for_update()
                .filter(fonction=fonction)
                .exclude(pk=self.instance.pk)
            )
            self.titulaire_precedent = titulaires[0] if titulaires else None
            if titulaires:
                Utilisateur.objects.filter(
                    pk__in=[titulaire.pk for titulaire in titulaires]
                ).update(fonction=None)
            return super().save(commit=True)


class InscriptionLecteurForm(forms.Form):
    last_name = forms.CharField(label="Nom", max_length=150)
    post_nom = forms.CharField(label="Post-nom", max_length=50)
    first_name = forms.CharField(label="Prénom", max_length=150)
    email = forms.EmailField(label="E-mail")
    sexe = forms.ChoiceField(label="Sexe", choices=Candidat.SEXE, required=False)
    date_naissance = forms.DateField(
        label="Date de naissance",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    lieu_naissance = forms.CharField(
        label="Lieu de naissance",
        max_length=100,
        required=False,
    )
    profession = forms.CharField(label="Profession", max_length=100, required=False)
    adresse = forms.CharField(label="Adresse", max_length=150, required=False)
    commune = forms.CharField(label="Commune", max_length=100, required=False)
    telephone = forms.CharField(label="Téléphone", max_length=20, required=False)
    numero_bapteme = forms.CharField(
        label="Numéro de baptême",
        max_length=50,
        required=False,
    )
    carte_bapteme = forms.FileField(label="Carte de baptême", required=False)
    username = forms.CharField(label="Nom d'utilisateur", max_length=150)
    photo = forms.ImageField(label="Photo")
    password1 = forms.CharField(
        label="Mot de passe",
        widget=forms.PasswordInput,
    )
    password2 = forms.CharField(
        label="Confirmation du mot de passe",
        widget=forms.PasswordInput,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = (
                "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            )

        self.lecteur_existant = None

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if Utilisateur.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Cette adresse e-mail est déjà utilisée.")
        return email

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if Utilisateur.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("Ce nom d'utilisateur est déjà utilisé.")
        return username

    def clean_password2(self):
        password1 = self.cleaned_data.get("password1")
        password2 = self.cleaned_data.get("password2")

        if password1 and password2 and password1 != password2:
            raise forms.ValidationError("Les mots de passe ne correspondent pas.")

        validate_password(password2)
        return password2

    def clean(self):
        cleaned_data = super().clean()
        champs_requis = ("last_name", "post_nom", "first_name", "email")
        if not all(cleaned_data.get(champ) for champ in champs_requis):
            return cleaned_data

        dossier_existant = trouver_dossier_existant(
            nom=cleaned_data["last_name"],
            post_nom=cleaned_data["post_nom"],
            prenom=cleaned_data["first_name"],
            date_naissance=cleaned_data.get("date_naissance"),
            email=cleaned_data["email"],
            telephone=cleaned_data.get("telephone", ""),
        )
        if dossier_existant is not None:
            identite_saisie = tuple(normaliser_texte(valeur) for valeur in (
                cleaned_data["last_name"],
                cleaned_data["post_nom"],
                cleaned_data["first_name"],
            ))
            identite_dossier = tuple(normaliser_texte(valeur) for valeur in (
                dossier_existant.nom,
                dossier_existant.post_nom,
                dossier_existant.prenom,
            ))
            if identite_saisie != identite_dossier:
                raise forms.ValidationError(
                    "Cette adresse e-mail appartient déjà à un autre dossier."
                )

            self.lecteur_existant = Lecteur.objects.filter(
                candidat=dossier_existant,
                statut="ACTIF",
                utilisateur__isnull=True,
            ).first()
            if self.lecteur_existant is None:
                if hasattr(dossier_existant, "lecteur"):
                    raise forms.ValidationError(
                        "Cette fiche lecteur possède déjà un compte ou n’est pas "
                        "active. Contactez le secrétariat."
                    )
                raise forms.ValidationError(
                    "Une candidature existe déjà pour cette personne. Elle doit "
                    "terminer la formation puis être validée par le Président."
                )

        if self.lecteur_existant is None:
            champs_personnels = (
                "sexe",
                "date_naissance",
                "lieu_naissance",
                "profession",
                "adresse",
                "commune",
                "telephone",
                "numero_bapteme",
            )
            for champ in champs_personnels:
                if not cleaned_data.get(champ):
                    self.add_error(
                        champ,
                        "Cette information est nécessaire pour créer votre fiche lecteur.",
                    )

            numero_bapteme = cleaned_data.get("numero_bapteme")
            if (
                numero_bapteme
                and numero_bapteme_deja_utilise(numero_bapteme)
            ):
                self.add_error(
                    "numero_bapteme",
                    "Ce numéro de baptême est déjà associé à une autre personne.",
                )

            carte_bapteme = cleaned_data.get("carte_bapteme")
            if carte_bapteme:
                empreinte = calculer_empreinte_fichier(carte_bapteme)
                if carte_bapteme_deja_utilisee(empreinte):
                    self.add_error(
                        "carte_bapteme",
                        "Cette carte de baptême est déjà utilisée dans un autre dossier.",
                    )

        return cleaned_data

    def save(self):
        with transaction.atomic():
            candidat_existant = (
                self.lecteur_existant.candidat
                if self.lecteur_existant is not None
                else None
            )
            utilisateur = Utilisateur(
                username=self.cleaned_data["username"],
                first_name=self.cleaned_data["first_name"].strip(),
                last_name=self.cleaned_data["last_name"].strip(),
                post_nom=self.cleaned_data["post_nom"].strip(),
                email=self.cleaned_data["email"],
                photo=self.cleaned_data["photo"],
                sexe=self.cleaned_data.get("sexe") or (
                    candidat_existant.sexe if candidat_existant else ""
                ),
                telephone=self.cleaned_data.get("telephone", "").strip() or (
                    candidat_existant.telephone if candidat_existant else ""
                ),
                adresse=self.cleaned_data.get("adresse", "").strip() or (
                    candidat_existant.adresse if candidat_existant else ""
                ),
                is_active=False,
                actif=False,
            )
            utilisateur.set_password(self.cleaned_data["password1"])
            utilisateur.save()

            if self.lecteur_existant is not None:
                lecteur = Lecteur.objects.select_for_update().get(
                    pk=self.lecteur_existant.pk
                )
                if lecteur.utilisateur_id is not None:
                    raise forms.ValidationError("Ce lecteur possède déjà un compte.")
                InscriptionLecteur.objects.create(
                    utilisateur=utilisateur,
                    lecteur=lecteur,
                )
            else:
                InscriptionLecteur.objects.create(
                    utilisateur=utilisateur,
                    sexe=self.cleaned_data["sexe"],
                    date_naissance=self.cleaned_data["date_naissance"],
                    lieu_naissance=self.cleaned_data["lieu_naissance"].strip(),
                    profession=self.cleaned_data["profession"].strip(),
                    adresse=self.cleaned_data["adresse"].strip(),
                    commune=self.cleaned_data["commune"].strip(),
                    telephone=self.cleaned_data["telephone"].strip(),
                    numero_bapteme=self.cleaned_data["numero_bapteme"].strip(),
                    carte_bapteme=self.cleaned_data.get("carte_bapteme"),
                )

        return utilisateur


class ValiderInscriptionLecteurForm(forms.Form):
    """Décisions administratives complétées par le président."""
    date_admission = forms.DateField(
        label="Date d'admission",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    date_integration = forms.DateField(
        label="Date d'intégration",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    niveau = forms.ChoiceField(label="Niveau", choices=Lecteur.NIVEAU)
    statut = forms.ChoiceField(label="Statut", choices=Lecteur.STATUT)
    remarque = forms.CharField(
        label="Remarque",
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def __init__(self, *args, inscription, **kwargs):
        super().__init__(*args, **kwargs)
        self.inscription = inscription
        if inscription.lecteur_id:
            lecteur = Lecteur.objects.select_related("candidat").get(
                pk=inscription.lecteur_id,
            )
            self.initial.update({
                "date_admission": lecteur.date_admission,
                "date_integration": lecteur.date_integration,
                "niveau": lecteur.niveau,
                "statut": lecteur.statut,
                "remarque": lecteur.remarque,
            })
        for field in self.fields.values():
            field.widget.attrs["class"] = (
                "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            )

    def save(self, responsable):
        with transaction.atomic():
            inscription = InscriptionLecteur.objects.select_for_update().select_related(
                "utilisateur"
            ).get(pk=self.inscription.pk)
            if inscription.statut != InscriptionLecteur.Statut.ATTENTE:
                raise forms.ValidationError("Cette demande a déjà été traitée.")

            utilisateur = inscription.utilisateur
            if inscription.lecteur_id:
                lecteur = Lecteur.objects.select_for_update().select_related(
                    "candidat"
                ).get(pk=inscription.lecteur_id)
                if lecteur.utilisateur_id not in (None, utilisateur.pk):
                    raise forms.ValidationError(
                        "Cette fiche Lecteur est déjà associée à un autre compte."
                    )
                lecteur.utilisateur = utilisateur
                lecteur.date_admission = self.cleaned_data["date_admission"]
                lecteur.date_integration = self.cleaned_data["date_integration"]
                lecteur.niveau = self.cleaned_data["niveau"]
                lecteur.statut = self.cleaned_data["statut"]
                lecteur.remarque = self.cleaned_data["remarque"]
                lecteur.save()

                candidat = lecteur.candidat
                candidat.utilisateur = utilisateur
                candidat.save(update_fields=["utilisateur"])
            else:
                candidat = Candidat.objects.create(
                    nom=utilisateur.last_name,
                    post_nom=utilisateur.post_nom,
                    prenom=utilisateur.first_name,
                    sexe=inscription.sexe,
                    date_naissance=inscription.date_naissance,
                    lieu_naissance=inscription.lieu_naissance,
                    profession=inscription.profession,
                    adresse=inscription.adresse,
                    commune=inscription.commune,
                    telephone=inscription.telephone,
                    email=utilisateur.email,
                    numero_bapteme=inscription.numero_bapteme,
                    deja_lecteur=True,
                    statut="ADMIS",
                    photo=utilisateur.photo,
                    carte_bapteme=inscription.carte_bapteme,
                    lettre_confirmation=inscription.lettre_confirmation,
                    enregistre_par=responsable,
                    utilisateur=utilisateur,
                )
                lecteur = Lecteur.objects.create(
                    candidat=candidat,
                    utilisateur=utilisateur,
                    numero_lecteur=generer_numero_lecteur(),
                    date_admission=self.cleaned_data["date_admission"],
                    date_integration=self.cleaned_data["date_integration"],
                    niveau=self.cleaned_data["niveau"],
                    statut=self.cleaned_data["statut"],
                    remarque=self.cleaned_data["remarque"],
                )

            utilisateur.is_active = True
            utilisateur.actif = True
            role_lecteur, _ = Role.objects.get_or_create(
                nom_role=Role.Nom.LECTEUR,
            )
            utilisateur.role = role_lecteur
            utilisateur.save(update_fields=["role", "is_active", "actif"])
            inscription.lecteur = lecteur
            inscription.statut = InscriptionLecteur.Statut.VALIDEE
            inscription.date_traitement = timezone.now()
            inscription.save(
                update_fields=["lecteur", "statut", "date_traitement"]
            )

        return lecteur
