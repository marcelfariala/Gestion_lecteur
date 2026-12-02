"""Indicateurs de messagerie disponibles dans la navigation."""

from django.db.models import Q

from .models import Message
from .services import peut_utiliser_messagerie


def indicateurs_messagerie(request):
    utilisateur = request.user
    if not peut_utiliser_messagerie(utilisateur):
        return {
            "peut_utiliser_messagerie": False,
            "messages_non_lus": 0,
        }

    messages_non_lus = Message.objects.filter(
        Q(conversation__lecteur=utilisateur)
        | Q(conversation__membre_commission=utilisateur),
        lu=False,
    ).exclude(expediteur=utilisateur).count()
    return {
        "peut_utiliser_messagerie": True,
        "messages_non_lus": messages_non_lus,
    }
