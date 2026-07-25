from django import forms

from .services import (
    est_membre_commission,
    est_lecteur_actif,
    lecteurs_actifs,
    membres_commission,
)


class NouveauMessageForm(forms.Form):
    """Construit le premier message d'une conversation autorisée."""

    sujet = forms.CharField(label="Objet", max_length=150)
    contenu = forms.CharField(
        label="Message",
        widget=forms.Textarea(attrs={"rows": 6}),
        max_length=4000,
    )

    def __init__(self, utilisateur, *args, **kwargs):
        self.utilisateur = utilisateur
        super().__init__(*args, **kwargs)

        if est_lecteur_actif(utilisateur) and not est_membre_commission(utilisateur):
            self.fields["membre_commission"] = forms.ModelChoiceField(
                label="Destinataire (Commission)",
                queryset=membres_commission(),
            )
            self.choix_destinataire = "commission"
        elif est_membre_commission(utilisateur):
            self.fields["lecteur"] = forms.ModelChoiceField(
                label="Lecteur destinataire",
                queryset=lecteurs_actifs().exclude(pk=utilisateur.pk),
            )
            self.choix_destinataire = "lecteur"
        else:
            self.choix_destinataire = None

        for field in self.fields.values():
            field.widget.attrs["class"] = (
                "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            )

    def destinataire(self):
        if self.choix_destinataire == "commission":
            return self.cleaned_data["membre_commission"]
        if self.choix_destinataire == "lecteur":
            return self.cleaned_data["lecteur"]
        return None


class RepondreMessageForm(forms.Form):
    """Réponse envoyée par l'un des deux participants d'une conversation."""

    contenu = forms.CharField(
        label="Votre réponse",
        widget=forms.Textarea(attrs={"rows": 4}),
        max_length=4000,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["contenu"].widget.attrs["class"] = "form-control"
