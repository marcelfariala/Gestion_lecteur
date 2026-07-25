from decimal import Decimal, ROUND_HALF_UP

from django import forms

from candidats.models import Candidat
from formations.models import Formation

from .models import Evaluation


class EvaluationForm(forms.ModelForm):
    notes_fields = (
        "lecture",
        "diction",
        "voix",
        "comprehension",
        "comportement",
        "ponctualite",
    )

    def __init__(self, *args, utilisateur=None, **kwargs):
        super().__init__(*args, **kwargs)
        candidats = Candidat.objects.filter(
            statut__in=("FORMATION", "EVALUATION"),
            lecteur__isnull=True,
        )
        formations = Formation.objects.all()
        if utilisateur is not None:
            formations = formations.filter(formateur=utilisateur)
            candidats = candidats.filter(formation__in=formations).distinct()
        self.fields["candidat"].queryset = candidats.order_by(
            "nom", "post_nom", "prenom",
        )
        self.fields["formation"].queryset = formations.order_by(
            "-date_debut",
            "-heure_debut",
        )

    class Meta:
        model = Evaluation
        fields = [
            "candidat",
            "formation",
            "date_evaluation",
            "lecture",
            "diction",
            "voix",
            "comprehension",
            "comportement",
            "ponctualite",
            "decision",
            "observation",
        ]
        widgets = {
            "candidat": forms.Select(attrs={"class": "form-select"}),
            "formation": forms.Select(attrs={"class": "form-select"}),
            "date_evaluation": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "lecture": forms.NumberInput(attrs={"class": "form-control"}),
            "diction": forms.NumberInput(attrs={"class": "form-control"}),
            "voix": forms.NumberInput(attrs={"class": "form-control"}),
            "comprehension": forms.NumberInput(attrs={"class": "form-control"}),
            "comportement": forms.NumberInput(attrs={"class": "form-control"}),
            "ponctualite": forms.NumberInput(attrs={"class": "form-control"}),
            "decision": forms.Select(attrs={"class": "form-select"}),
            "observation": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
        }

    def clean(self):
        cleaned_data = super().clean()
        candidat = cleaned_data.get("candidat")
        formation = cleaned_data.get("formation")

        if candidat and formation and formation.candidat_id != candidat.id:
            self.add_error(
                "formation",
                "La formation sélectionnée ne correspond pas à ce candidat.",
            )

        return cleaned_data

    def moyenne_calculee(self):
        total = sum(
            Decimal(self.cleaned_data[field]) for field in self.notes_fields
        )
        return (total / Decimal(len(self.notes_fields))).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
