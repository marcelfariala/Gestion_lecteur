"""Sélection et envoi idempotent des rappels de messes confirmées."""

from datetime import datetime, timedelta

from django.utils import timezone

from notifications.services import envoyer_rappel_messe

from .models import Affectation, Messe, RappelAffectation


def _heure_messe(messe, fuseau):
    moment = datetime.combine(messe.date_messe, messe.heure_debut)
    return timezone.make_aware(moment, fuseau)


def traiter_rappels_messes(maintenant=None):
    """Envoie les rappels arrivés à échéance et retourne un bilan chiffré."""
    fuseau = timezone.get_current_timezone()
    maintenant = maintenant or timezone.now()
    if timezone.is_naive(maintenant):
        maintenant = timezone.make_aware(maintenant, fuseau)
    maintenant_local = timezone.localtime(maintenant, fuseau)
    aujourd_hui = maintenant_local.date()

    affectations = Affectation.objects.select_related(
        "messe",
        "lecteur__utilisateur",
        "lecteur__candidat",
        "lecture_liturgique__celebration",
    ).filter(
        confirme=True,
        messe__statut=Messe.Statut.PUBLIEE,
        messe__date_messe__range=(aujourd_hui, aujourd_hui + timedelta(days=1)),
        lecteur__utilisateur__isnull=False,
    )

    bilan = {"J_1": 0, "H_3": 0, "total": 0}
    for affectation in affectations:
        restant = _heure_messe(affectation.messe, fuseau) - maintenant_local
        if timedelta(hours=3) < restant <= timedelta(days=1):
            type_rappel = RappelAffectation.Type.UN_JOUR
        elif timedelta(0) < restant <= timedelta(hours=3):
            type_rappel = RappelAffectation.Type.TROIS_HEURES
        else:
            continue

        _, cree = envoyer_rappel_messe(affectation, type_rappel)
        if cree:
            bilan[type_rappel] += 1
            bilan["total"] += 1
    return bilan
