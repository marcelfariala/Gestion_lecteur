from django import forms

from .models import Presence, Reunion


class ReunionForm(forms.ModelForm):
    class Meta:
        model = Reunion
        fields = [
            "titre",
            "type_reunion",
            "date_reunion",
            "heure_debut",
            "heure_fin",
            "lieu",
            "responsable",
            "statut",
            "ordre_du_jour",
            "observation",
        ]
        widgets = {
            "titre": forms.TextInput(attrs={"class": "form-control"}),
            "type_reunion": forms.Select(attrs={"class": "form-select"}),
            "date_reunion": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "heure_debut": forms.TimeInput(
                attrs={"class": "form-control", "type": "time"}
            ),
            "heure_fin": forms.TimeInput(
                attrs={"class": "form-control", "type": "time"}
            ),
            "lieu": forms.TextInput(attrs={"class": "form-control"}),
            "responsable": forms.Select(attrs={"class": "form-select"}),
            "statut": forms.Select(attrs={"class": "form-select"}),
            "ordre_du_jour": forms.Textarea(
                attrs={"class": "form-control", "rows": 4}
            ),
            "observation": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
        }


class PresenceForm(forms.ModelForm):
    class Meta:
        model = Presence
        fields = [
            "reunion",
            "lecteur",
            "statut_presence",
            "heure_arrivee",
            "observation",
        ]
        widgets = {
            "reunion": forms.Select(attrs={"class": "form-select"}),
            "lecteur": forms.Select(attrs={"class": "form-select"}),
            "statut_presence": forms.Select(attrs={"class": "form-select"}),
            "heure_arrivee": forms.TimeInput(
                attrs={"class": "form-control", "type": "time"}
            ),
            "observation": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
        }
