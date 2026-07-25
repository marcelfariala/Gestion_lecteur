from django import forms
from django.utils import timezone

from lecteurs.models import Lecteur

from .models import Cotisation, Depense, Recette


class CotisationForm(forms.ModelForm):
    class Meta:
        model = Cotisation
        fields = [
            "lecteur",
            "mois",
            "annee",
            "devise",
            "montant_prevu",
            "montant",
            "date_paiement",
            "mode_paiement",
            "recu",
            "observation",
        ]
        labels = {
            "montant_prevu": "Montant prévu",
            "montant": "Montant versé",
            "recu": "Numéro de reçu",
        }
        widgets = {
            "lecteur": forms.Select(attrs={"class": "form-select"}),
            "mois": forms.Select(attrs={"class": "form-select"}),
            "annee": forms.NumberInput(
                attrs={"class": "form-control", "min": 2000}
            ),
            "devise": forms.Select(attrs={"class": "form-select"}),
            "montant_prevu": forms.NumberInput(
                attrs={"class": "form-control", "min": "0.01", "step": "0.01"}
            ),
            "montant": forms.NumberInput(
                attrs={"class": "form-control", "min": "0", "step": "0.01"}
            ),
            "date_paiement": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "mode_paiement": forms.Select(attrs={"class": "form-select"}),
            "recu": forms.TextInput(attrs={"class": "form-control"}),
            "observation": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["lecteur"].queryset = Lecteur.objects.select_related(
            "candidat"
        ).order_by(
            "candidat__nom",
            "candidat__post_nom",
            "candidat__prenom",
        )
        self.fields["annee"].initial = timezone.localdate().year
        self.fields["mois"].initial = timezone.localdate().month
        for nom in ("mois", "annee", "devise", "montant_prevu"):
            self.fields[nom].required = True

    def clean(self):
        cleaned_data = super().clean()
        montant_prevu = cleaned_data.get("montant_prevu")
        montant = cleaned_data.get("montant")
        if (
            montant_prevu is not None
            and montant is not None
            and montant > montant_prevu
        ):
            self.add_error(
                "montant",
                "Le montant versé ne peut pas dépasser le montant prévu.",
            )
        return cleaned_data

    def save(self, utilisateur=None, commit=True):
        cotisation = super().save(commit=False)
        if utilisateur is not None:
            cotisation.enregistre_par = utilisateur
            cotisation._utilisateur_modification = utilisateur
        if commit:
            cotisation.save()
            self.save_m2m()
        return cotisation


class _OperationFinanciereForm(forms.ModelForm):
    def save(self, utilisateur=None, commit=True):
        operation = super().save(commit=False)
        if utilisateur is not None:
            operation.enregistre_par = utilisateur
            operation._utilisateur_modification = utilisateur
        if commit:
            operation.save()
            self.save_m2m()
        return operation


class RecetteForm(_OperationFinanciereForm):
    class Meta:
        model = Recette
        fields = (
            "date", "categorie", "description", "montant", "devise",
            "mode_paiement", "observation",
        )
        widgets = {
            "date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "categorie": forms.Select(attrs={"class": "form-select"}),
            "description": forms.TextInput(attrs={"class": "form-control"}),
            "montant": forms.NumberInput(attrs={"class": "form-control", "min": "0.01", "step": "0.01"}),
            "devise": forms.Select(attrs={"class": "form-select"}),
            "mode_paiement": forms.Select(attrs={"class": "form-select"}),
            "observation": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }


class DepenseForm(_OperationFinanciereForm):
    class Meta:
        model = Depense
        fields = (
            "date", "categorie", "description", "montant", "devise",
            "piece_justificative", "observation",
        )
        widgets = {
            "date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "categorie": forms.Select(attrs={"class": "form-select"}),
            "description": forms.TextInput(attrs={"class": "form-control"}),
            "montant": forms.NumberInput(attrs={"class": "form-control", "min": "0.01", "step": "0.01"}),
            "devise": forms.Select(attrs={"class": "form-select"}),
            "piece_justificative": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "observation": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }
