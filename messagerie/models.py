from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Conversation(models.Model):
    """Échange privé entre un lecteur et un membre de la Commission."""

    lecteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversations_lecteur",
    )
    membre_commission = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversations_commission",
    )
    sujet = models.CharField(max_length=150)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-modifie_le",)
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(lecteur=models.F("membre_commission")),
                name="conversation_participants_distincts",
            ),
        ]

    def clean(self):
        if self.lecteur_id and self.lecteur_id == self.membre_commission_id:
            raise ValidationError(
                "Le lecteur et le membre de la Commission doivent être distincts."
            )

    def __str__(self):
        return f"{self.sujet} — {self.lecteur} / {self.membre_commission}"


class Message(models.Model):
    """Message envoyé dans une conversation privée."""

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    expediteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="messages_envoyes",
    )
    contenu = models.TextField()
    envoye_le = models.DateTimeField(auto_now_add=True)
    lu = models.BooleanField(default=False)
    lu_le = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ("envoye_le",)

    def clean(self):
        if self.conversation_id and self.expediteur_id not in (
            self.conversation.lecteur_id,
            self.conversation.membre_commission_id,
        ):
            raise ValidationError(
                "L’expéditeur doit participer à cette conversation."
            )

    def destinataire(self):
        """Retourne l'autre participant de la conversation."""
        if self.expediteur_id == self.conversation.lecteur_id:
            return self.conversation.membre_commission
        return self.conversation.lecteur

    def __str__(self):
        return f"Message de {self.expediteur} — {self.conversation.sujet}"
