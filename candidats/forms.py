from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import transaction

from comptes.models import Utilisateur

from .identite import trouver_dossier_existant
from .models import Candidat


class CandidatForm(forms.ModelForm):
    class Meta:
        model = Candidat
        exclude = ["date_inscription", "enregistre_par", "utilisateur"]

        widgets = {
            "date_naissance": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            css_class = "form-select" if isinstance(widget, forms.Select) else "form-control"
            widget.attrs["class"] = css_class

    def clean(self):
        cleaned_data = super().clean()
        dossier = trouver_dossier_existant(
            nom=cleaned_data.get("nom", ""),
            post_nom=cleaned_data.get("post_nom", ""),
            prenom=cleaned_data.get("prenom", ""),
            date_naissance=cleaned_data.get("date_naissance"),
            email=cleaned_data.get("email", ""),
            telephone=cleaned_data.get("telephone", ""),
            exclure_pk=self.instance.pk,
        )
        if dossier is not None:
            raise forms.ValidationError(
                "Un dossier existe déjà pour cette personne. Ouvrez le dossier "
                "existant au lieu d’en créer un second."
            )
        return cleaned_data


class InscriptionCandidatForm(forms.ModelForm):
    """Formulaire public créant un compte candidat actif et limité."""

    username = forms.CharField(label="Nom d’utilisateur", max_length=150)
    password1 = forms.CharField(
        label="Mot de passe",
        widget=forms.PasswordInput,
    )
    password2 = forms.CharField(
        label="Confirmer le mot de passe",
        widget=forms.PasswordInput,
    )

    class Meta:
        model = Candidat
        fields = [
            "nom",
            "post_nom",
            "prenom",
            "sexe",
            "date_naissance",
            "lieu_naissance",
            "profession",
            "adresse",
            "commune",
            "telephone",
            "email",
            "numero_bapteme",
            "deja_lecteur",
            "photo",
            "carte_bapteme",
            "lettre_confirmation",
        ]
        widgets = {
            "sexe": forms.Select(attrs={"class": "form-select"}),
            "date_naissance": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            css_class = "form-select" if isinstance(widget, forms.Select) else "form-control"
            widget.attrs["class"] = css_class

        self.fields["deja_lecteur"].label = "Avez-vous déjà été lecteur ?"
        self.fields["deja_lecteur"].widget.attrs["class"] = "form-check-input"
        self.fields["carte_bapteme"].required = True
        self.fields["carte_bapteme"].error_messages["required"] = (
            "La carte de baptême est obligatoire pour déposer votre candidature."
        )
        self.fields["carte_bapteme"].validators.append(
            FileExtensionValidator(
                allowed_extensions=("pdf", "jpg", "jpeg", "png"),
                message="Déposez la carte au format PDF, JPG, JPEG ou PNG.",
            )
        )
        self.fields["carte_bapteme"].widget.attrs.update({
            "required": True,
            "accept": ".pdf,.jpg,.jpeg,.png",
        })
        self.fields["lettre_confirmation"].label = (
            "Lettre de confirmation ou de transfert"
        )

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get("password1")
        password2 = cleaned_data.get("password2")
        if password1 and password2 and password1 != password2:
            self.add_error("password2", "Les deux mots de passe ne correspondent pas.")
        elif password1:
            try:
                validate_password(password1)
            except ValidationError as error:
                self.add_error("password1", error)
        if (
            cleaned_data.get("deja_lecteur")
            and not cleaned_data.get("lettre_confirmation")
        ):
            self.add_error(
                "lettre_confirmation",
                "Veuillez joindre votre lettre de confirmation ou de transfert.",
            )
        dossier = trouver_dossier_existant(
            nom=cleaned_data.get("nom", ""),
            post_nom=cleaned_data.get("post_nom", ""),
            prenom=cleaned_data.get("prenom", ""),
            date_naissance=cleaned_data.get("date_naissance"),
            email=cleaned_data.get("email", ""),
            telephone=cleaned_data.get("telephone", ""),
        )
        if dossier is not None:
            raise forms.ValidationError(
                "Votre dossier existe déjà dans le système. Connectez-vous avec "
                "votre compte existant ou contactez le secrétariat."
            )
        return cleaned_data

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if Utilisateur.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("Ce nom d’utilisateur est déjà utilisé.")
        return username

    def clean_email(self):
        email = self.cleaned_data.get("email")
        if email and (
            Utilisateur.objects.filter(email__iexact=email).exists()
            or Candidat.objects.filter(email__iexact=email).exists()
        ):
            raise forms.ValidationError("Cette adresse e-mail est déjà utilisée.")
        return email

    def save(self):
        """Crée le dossier et un compte candidat actif, limité à son espace."""
        with transaction.atomic():
            candidat = super().save(commit=False)
            utilisateur = Utilisateur.objects.create_user(
                username=self.cleaned_data["username"],
                password=self.cleaned_data["password1"],
                email=self.cleaned_data.get("email") or None,
                first_name=candidat.prenom.strip(),
                last_name=candidat.nom.strip(),
                post_nom=candidat.post_nom.strip(),
                sexe=candidat.sexe,
                telephone=candidat.telephone.strip(),
                adresse=candidat.adresse.strip(),
                is_active=True,
                actif=True,
            )
            candidat.utilisateur = utilisateur
            candidat.statut = "ATTENTE"
            candidat.deja_lecteur = False
            candidat.save()

            if candidat.photo:
                utilisateur.photo = candidat.photo.name
                utilisateur.save(update_fields=["photo"])

        return candidat


class DossierCandidatForm(forms.ModelForm):
    """Autorise le candidat à compléter uniquement les documents de son dossier."""

    class Meta:
        model = Candidat
        fields = ("photo", "carte_bapteme", "lettre_confirmation")
        labels = {
            "photo": "Photo de profil",
            "carte_bapteme": "Carte de baptême",
            "lettre_confirmation": "Lettre de confirmation ou de transfert",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned_data = super().clean()
        if (
            self.instance.deja_lecteur
            and not cleaned_data.get("lettre_confirmation")
        ):
            self.add_error(
                "lettre_confirmation",
                "Veuillez joindre votre lettre de confirmation ou de transfert.",
            )
        return cleaned_data


class ProfilCandidatForm(forms.ModelForm):
    """Met à jour les coordonnées d'un candidat et de son compte associé."""

    class Meta:
        model = Candidat
        fields = (
            "nom",
            "post_nom",
            "prenom",
            "sexe",
            "date_naissance",
            "lieu_naissance",
            "profession",
            "adresse",
            "commune",
            "telephone",
            "email",
            "photo",
        )
        widgets = {
            "sexe": forms.Select(attrs={"class": "form-select"}),
            "date_naissance": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            css_class = (
                "form-select" if isinstance(widget, forms.Select) else "form-control"
            )
            widget.attrs["class"] = css_class

    def clean_email(self):
        email = self.cleaned_data.get("email")
        utilisateur_id = self.instance.utilisateur_id
        if email and Utilisateur.objects.filter(email__iexact=email).exclude(
            pk=utilisateur_id,
        ).exists():
            raise forms.ValidationError("Cette adresse e-mail est déjà utilisée.")
        return email

    def save(self, commit=True):
        candidat = super().save(commit=False)
        if not commit:
            return candidat

        candidat.save()
        utilisateur = candidat.utilisateur
        if utilisateur is not None:
            utilisateur.first_name = candidat.prenom.strip()
            utilisateur.last_name = candidat.nom.strip()
            utilisateur.post_nom = candidat.post_nom.strip()
            utilisateur.sexe = candidat.sexe
            utilisateur.telephone = candidat.telephone.strip()
            utilisateur.adresse = candidat.adresse.strip()
            utilisateur.email = candidat.email or None
            if candidat.photo:
                utilisateur.photo = candidat.photo.name
            utilisateur.save()

        return candidat


class RefuserCandidatureForm(forms.Form):
    motif_refus = forms.CharField(
        label="Motif du refus",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}),
    )
