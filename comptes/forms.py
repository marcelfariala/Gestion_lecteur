from django import forms
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone

from candidats.models import Candidat
from lecteurs.models import InscriptionLecteur, Lecteur
from lecteurs.services import generer_numero_lecteur
from .models import Role, Utilisateur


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
        fields = ("username", "nom_complet", "role", "email", "photo")
        labels = {
            "username": "Nom d'utilisateur",
            "role": "Rôle",
            "email": "E-mail (facultatif)",
            "photo": "Photo (facultative)",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["role"].queryset = Role.objects.filter(
            nom_role__in=Role.Nom.values,
        ).order_by("nom_role")
        self.fields["role"].required = True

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
        if (
            role.nom_role == Role.Nom.PRESIDENT
            and Utilisateur.objects.filter(role=role).exists()
        ):
            raise forms.ValidationError("Un compte possède déjà le rôle Président.")
        return role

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


class ModifierRoleUtilisateurForm(forms.ModelForm):
    class Meta:
        model = Utilisateur
        fields = ("role",)
        labels = {"role": "Rôle"}
        widgets = {"role": forms.Select(attrs={"class": "form-select"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["role"].queryset = Role.objects.filter(
            nom_role__in=Role.Nom.values,
        ).order_by("nom_role")
        self.fields["role"].required = True

    def clean_role(self):
        role = self.cleaned_data["role"]
        if (
            role.nom_role == Role.Nom.PRESIDENT
            and Utilisateur.objects.filter(role=role)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise forms.ValidationError("Un compte possède déjà le rôle Président.")
        return role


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

        self.lecteur_existant = Lecteur.objects.select_related("candidat").filter(
            candidat__nom__iexact=cleaned_data["last_name"].strip(),
            candidat__post_nom__iexact=cleaned_data["post_nom"].strip(),
            candidat__prenom__iexact=cleaned_data["first_name"].strip(),
            candidat__email__iexact=cleaned_data["email"],
            statut="ACTIF",
            utilisateur__isnull=True,
        ).first()

        if self.lecteur_existant is None:
            champs_personnels = (
                "sexe",
                "date_naissance",
                "lieu_naissance",
                "profession",
                "adresse",
                "telephone",
                "numero_bapteme",
            )
            for champ in champs_personnels:
                if not cleaned_data.get(champ):
                    self.add_error(
                        champ,
                        "Cette information est nécessaire pour créer votre fiche lecteur.",
                    )

        return cleaned_data

    def save(self):
        with transaction.atomic():
            role_lecteur = Role.objects.get(nom_role=Role.Nom.LECTEUR)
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
                role=role_lecteur,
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
            utilisateur.save(update_fields=["is_active", "actif"])
            inscription.lecteur = lecteur
            inscription.statut = InscriptionLecteur.Statut.VALIDEE
            inscription.date_traitement = timezone.now()
            inscription.save(
                update_fields=["lecteur", "statut", "date_traitement"]
            )

        return lecteur
