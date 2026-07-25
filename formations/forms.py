from django import forms

from candidats.models import Candidat

from .models import Formation


class FormationForm(forms.ModelForm):
    def __init__(self, *args, utilisateur=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["candidat"].queryset = Candidat.objects.filter(
            statut="FORMATION",
            lecteur__isnull=True,
        ).order_by("nom", "post_nom", "prenom")
        if utilisateur is not None:
            self.fields["formateur"].queryset = self.fields[
                "formateur"
            ].queryset.filter(pk=utilisateur.pk)
            self.fields["formateur"].initial = utilisateur
            self.fields["formateur"].disabled = True

    class Meta:
        model = Formation
        fields = [
            "candidat",
            "formateur",
            "theme",
            "description",
            "date_debut",
            "date_fin",
            "heure_debut",
            "heure_fin",
            "salle",
            "etat",
            "remarque",
        ]
        widgets = {
            "candidat": forms.Select(attrs={"class": "form-select"}),
            "formateur": forms.Select(attrs={"class": "form-select"}),
            "theme": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
            "date_debut": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "date_fin": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "heure_debut": forms.TimeInput(
                attrs={"class": "form-control", "type": "time"}
            ),
            "heure_fin": forms.TimeInput(
                attrs={"class": "form-control", "type": "time"}
            ),
            "salle": forms.TextInput(attrs={"class": "form-control"}),
            "etat": forms.Select(attrs={"class": "form-select"}),
            "remarque": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
        }
