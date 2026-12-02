from django import forms

from lecteurs.models import Lecteur

from .models import ReglementInterieur, Sanction


class LecteurNomChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, lecteur):
        candidat = lecteur.candidat
        return " ".join(
            partie
            for partie in (candidat.nom, candidat.post_nom, candidat.prenom)
            if partie
        )


class ReglementInterieurForm(forms.ModelForm):
    class Meta:
        model = ReglementInterieur
        fields = ("titre", "version", "contenu", "fichier")
        widgets = {
            "titre": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Ex. Règlement d’ordre intérieur"}
            ),
            "version": forms.NumberInput(
                attrs={"class": "form-control", "min": 1}
            ),
            "contenu": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 14,
                    "placeholder": "Rédigez les articles du règlement…",
                }
            ),
            "fichier": forms.ClearableFileInput(
                attrs={"class": "form-control", "accept": "application/pdf,.pdf"}
            ),
        }
        labels = {
            "contenu": "Contenu du règlement",
            "fichier": "Document PDF",
        }


class SanctionForm(forms.ModelForm):
    lecteur = LecteurNomChoiceField(
        queryset=Lecteur.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
        label="Lecteur concerné",
    )

    class Meta:
        model = Sanction
        fields = (
            "lecteur",
            "reglement",
            "article_reference",
            "type_sanction",
            "motif",
            "faits",
            "piece_jointe",
            "date_decision",
            "date_debut",
            "date_fin",
        )
        widgets = {
            "reglement": forms.Select(attrs={"class": "form-select"}),
            "article_reference": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Ex. Article 5, alinéa 2"}
            ),
            "type_sanction": forms.Select(attrs={"class": "form-select"}),
            "motif": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Cause principale de la sanction"}
            ),
            "faits": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 6,
                    "placeholder": "Décrivez les faits constatés de manière précise…",
                }
            ),
            "piece_jointe": forms.ClearableFileInput(
                attrs={"class": "form-control"}
            ),
            "date_decision": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "date_debut": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "date_fin": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
        }
        labels = {
            "reglement": "Règlement enfreint",
            "article_reference": "Article ou disposition enfreinte",
            "type_sanction": "Nature de la sanction",
            "faits": "Faits constatés",
            "piece_jointe": "Pièce justificative",
            "date_decision": "Date de décision",
            "date_debut": "Date de prise d’effet",
            "date_fin": "Date de fin de suspension",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["lecteur"].queryset = Lecteur.objects.exclude(
            statut="RETIRE"
        ).select_related("candidat").order_by(
            "candidat__nom",
            "candidat__post_nom",
            "candidat__prenom",
        )
        self.fields["reglement"].queryset = ReglementInterieur.objects.filter(
            statut=ReglementInterieur.Statut.PUBLIE,
        ).order_by("titre", "-version")
        self.fields["date_fin"].required = False
        self.fields["piece_jointe"].required = False
        self.fields["article_reference"].required = False
