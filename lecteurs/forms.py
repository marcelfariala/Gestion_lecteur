from django import forms
from django.db import transaction
from django.db.models import Q

from candidats.models import Candidat
from candidats.verification_bapteme import (
    carte_bapteme_deja_utilisee,
    calculer_empreinte_fichier,
    numero_bapteme_deja_utilise,
)
from comptes.models import Utilisateur

from .models import Lecteur
from .services import generer_numero_lecteur


class LecteurForm(forms.ModelForm):
    class Meta:
        model = Lecteur
        fields = [
            "candidat",
            "date_admission",
            "date_integration",
            "niveau",
            "statut",
            "remarque",
        ]
        widgets = {
            "candidat": forms.Select(attrs={"class": "form-select"}),
            "date_admission": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "date_integration": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "niveau": forms.Select(attrs={"class": "form-select"}),
            "statut": forms.Select(attrs={"class": "form-select"}),
            "remarque": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        candidats = Candidat.objects.filter(
            lecteur__isnull=True,
            statut="LIBERE",
        )
        if self.instance.pk:
            candidats = Candidat.objects.filter(
                Q(pk=self.instance.candidat_id) | Q(
                    lecteur__isnull=True,
                    statut="LIBERE",
                )
            )
        self.fields["candidat"].queryset = candidats.order_by(
            "nom", "post_nom", "prenom"
        )


class TransformationLecteurForm(forms.ModelForm):
    """Informations demandées uniquement au moment de l'admission."""

    class Meta:
        model = Lecteur
        fields = [
            "date_admission",
            "date_integration",
            "niveau",
            "statut",
            "remarque",
        ]
        widgets = {
            "date_admission": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "date_integration": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "niveau": forms.Select(attrs={"class": "form-select"}),
            "statut": forms.Select(attrs={"class": "form-select"}),
            "remarque": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
        }


class AssocierCompteLecteurForm(forms.Form):
    """Associe une fiche Lecteur à un compte qui n'est lié à aucun lecteur."""

    utilisateur = forms.ModelChoiceField(
        label="Compte utilisateur",
        queryset=Utilisateur.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, lecteur, **kwargs):
        super().__init__(*args, **kwargs)
        self.lecteur = lecteur
        self.fields["utilisateur"].queryset = Utilisateur.objects.filter(
            is_active=True,
            lecteur__isnull=True,
        ).select_related("role").order_by("username")

    def save(self):
        with transaction.atomic():
            lecteur = Lecteur.objects.select_for_update().get(pk=self.lecteur.pk)
            utilisateur = Utilisateur.objects.select_for_update().get(
                pk=self.cleaned_data["utilisateur"].pk,
            )
            if lecteur.utilisateur_id is not None:
                raise forms.ValidationError("Cette fiche Lecteur possède déjà un compte.")
            if hasattr(utilisateur, "lecteur"):
                raise forms.ValidationError("Ce compte est déjà associé à un lecteur.")
            lecteur.utilisateur = utilisateur
            lecteur.save(update_fields=["utilisateur"])

        return lecteur


class ChoisirCompteLecteurForm(forms.Form):
    """Sélectionne un compte actif avant de créer sa fiche Lecteur."""

    utilisateur = forms.ModelChoiceField(
        label="Compte utilisateur",
        queryset=Utilisateur.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["utilisateur"].queryset = Utilisateur.objects.filter(
            is_active=True,
            lecteur__isnull=True,
        ).select_related("role").order_by("username")


class CreerLecteurDepuisCompteForm(forms.Form):
    """Complète les données réelles pour créer un lecteur sans candidature."""

    nom = forms.CharField(label="Nom", max_length=50)
    post_nom = forms.CharField(label="Post-nom", max_length=50)
    prenom = forms.CharField(label="Prénom", max_length=50)
    email = forms.EmailField(label="E-mail", required=False)
    sexe = forms.ChoiceField(label="Sexe", choices=Candidat.SEXE)
    date_naissance = forms.DateField(
        label="Date de naissance",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    lieu_naissance = forms.CharField(label="Lieu de naissance", max_length=100)
    profession = forms.CharField(label="Profession", max_length=100)
    adresse = forms.CharField(label="Adresse", max_length=150)
    commune = forms.CharField(label="Commune", max_length=100)
    telephone = forms.CharField(label="Téléphone", max_length=20)
    numero_bapteme = forms.CharField(label="Numéro de baptême", max_length=50)
    carte_bapteme = forms.FileField(label="Carte de baptême", required=False)
    lettre_confirmation = forms.FileField(
        label="Lettre de confirmation ou de transfert",
        required=False,
    )
    date_admission = forms.DateField(
        label="Date d’admission",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    date_integration = forms.DateField(
        label="Date d’intégration",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    niveau = forms.ChoiceField(label="Niveau", choices=Lecteur.NIVEAU)
    statut = forms.ChoiceField(label="Statut", choices=Lecteur.STATUT)
    remarque = forms.CharField(
        label="Remarque",
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def __init__(self, *args, utilisateur, **kwargs):
        super().__init__(*args, **kwargs)
        self.utilisateur = utilisateur
        self.initial.update({
            "nom": utilisateur.last_name,
            "post_nom": utilisateur.post_nom,
            "prenom": utilisateur.first_name,
            "email": utilisateur.email or "",
            "sexe": utilisateur.sexe,
            "adresse": utilisateur.adresse,
            "telephone": utilisateur.telephone,
        })
        for field in self.fields.values():
            field.widget.attrs["class"] = (
                "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            )

    def clean(self):
        cleaned_data = super().clean()
        if not all(cleaned_data.get(champ) for champ in ("nom", "post_nom", "prenom")):
            return cleaned_data
        deja_lecteur = Lecteur.objects.filter(
            candidat__nom__iexact=cleaned_data["nom"].strip(),
            candidat__post_nom__iexact=cleaned_data["post_nom"].strip(),
            candidat__prenom__iexact=cleaned_data["prenom"].strip(),
        ).exists()
        if deja_lecteur:
            raise forms.ValidationError(
                "Une fiche Lecteur avec cette identité existe déjà. Utilisez l’association de compte."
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

    def save(self, responsable):
        with transaction.atomic():
            utilisateur = Utilisateur.objects.select_for_update().get(
                pk=self.utilisateur.pk,
            )
            if hasattr(utilisateur, "lecteur"):
                raise forms.ValidationError("Ce compte est déjà associé à un lecteur.")

            utilisateur.last_name = self.cleaned_data["nom"].strip()
            utilisateur.post_nom = self.cleaned_data["post_nom"].strip()
            utilisateur.first_name = self.cleaned_data["prenom"].strip()
            utilisateur.email = self.cleaned_data["email"] or None
            utilisateur.sexe = self.cleaned_data["sexe"]
            utilisateur.adresse = self.cleaned_data["adresse"].strip()
            utilisateur.telephone = self.cleaned_data["telephone"].strip()
            utilisateur.save()

            candidat = Candidat.objects.create(
                nom=utilisateur.last_name,
                post_nom=utilisateur.post_nom,
                prenom=utilisateur.first_name,
                sexe=self.cleaned_data["sexe"],
                date_naissance=self.cleaned_data["date_naissance"],
                lieu_naissance=self.cleaned_data["lieu_naissance"].strip(),
                profession=self.cleaned_data["profession"].strip(),
                adresse=utilisateur.adresse,
                commune=self.cleaned_data["commune"].strip(),
                telephone=utilisateur.telephone,
                email=utilisateur.email,
                numero_bapteme=self.cleaned_data["numero_bapteme"].strip(),
                deja_lecteur=True,
                statut="ADMIS",
                photo=utilisateur.photo,
                carte_bapteme=self.cleaned_data.get("carte_bapteme"),
                lettre_confirmation=self.cleaned_data.get("lettre_confirmation"),
                enregistre_par=responsable,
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

        return lecteur
