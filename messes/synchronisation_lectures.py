"""Association automatique des références aux lecteurs programmés."""

from django.utils import timezone

from .models import Affectation


def synchroniser_affectations_celebration(celebration):
    """Complète toutes les affectations compatibles liées à une célébration."""
    mises_a_jour = 0
    affectations = Affectation.objects.select_related(
        "messe__celebration_liturgique",
        "lecture_liturgique",
    ).filter(messe__celebration_liturgique=celebration)

    for affectation in affectations:
        lecture_attendue = affectation.messe.lecture_pour_role(
            affectation.role_liturgique,
        )
        if lecture_attendue is None:
            continue
        lecture_actuelle = affectation.lecture_liturgique
        if (
            lecture_actuelle is not None
            and lecture_actuelle.celebration_id == celebration.pk
        ):
            continue
        Affectation.objects.filter(pk=affectation.pk).update(
            lecture_liturgique=lecture_attendue,
            updated_at=timezone.now(),
        )
        mises_a_jour += 1
    return mises_a_jour
