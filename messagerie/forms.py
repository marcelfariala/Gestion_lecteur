from django import forms

from .services import (
    est_membre_commission,
    est_lecteur_actif,
    lecteurs_actifs,
    membres_commission,
)


class DestinataireChoiceField(forms.ModelChoiceField):
    """Affiche le nom complet et la fonction au lieu d'un identifiant technique."""

    def label_from_instance(self, utilisateur):
        nom = " ".join(filter(None, (
            utilisateur.last_name.strip(),
            utilisateur.post_nom.strip(),
            utilisateur.first_name.strip(),
        ))) or utilisateur.username
        fonction = (
            utilisateur.fonction.nom_role
            if utilisateur.fonction_id
            else (
                utilisateur.role.nom_role
                if utilisateur.role_id else "Administration"
            )
        )
        return f"{nom} — {fonction}"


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
            self.fields["membre_commission"] = DestinataireChoiceField(
                label="Destinataire (Commission)",
                queryset=membres_commission(),
            )
            self.choix_destinataire = "commission"
            self.order_fields(("membre_commission", "sujet", "contenu"))
        elif est_membre_commission(utilisateur):
            self.fields["lecteur"] = DestinataireChoiceField(
                label="Lecteur destinataire",
                queryset=lecteurs_actifs().exclude(pk=utilisateur.pk),
            )
            self.choix_destinataire = "lecteur"
            self.order_fields(("lecteur", "sujet", "contenu"))
        else:
            self.choix_destinataire = None

        for field in self.fields.values():
            field.widget.attrs["class"] = (
                "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            )
        if self.choix_destinataire:
            self.fields[
                "membre_commission"
                if self.choix_destinataire == "commission"
                else "lecteur"
            ].widget.attrs["data-message-recipient-select"] = ""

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
        self.fields["contenu"].widget.attrs.update(
            {
                "class": "form-control",
                "placeholder": "Écrivez votre réponse…",
                "aria-describedby": "aide-reponse",
            }
        )
