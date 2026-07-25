from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils.dateparse import parse_date
from django.utils import timezone

from notifications.services import envoyer_affectation_messe

from .models import (
    Affectation,
    DisponibiliteLecteur,
    HistoriqueMesse,
    RemplacementMesse,
)


@receiver(post_save, sender=Affectation)
def notifier_affectation_messe(sender, instance, created, **kwargs):
    if created:
        HistoriqueMesse.objects.create(
            messe=instance.messe,
            affectation=instance,
            lecteur_initial=instance.lecteur,
            lecteur_final=instance.lecteur,
            role_liturgique=instance.role_liturgique,
            action=HistoriqueMesse.Action.PROGRAMMATION,
        )
        envoyer_affectation_messe(instance)


@receiver(post_save, sender=DisponibiliteLecteur)
def proposer_remplacements(sender, instance, created, **kwargs):
    if instance.statut not in DisponibiliteLecteur.STATUTS_INDISPONIBLES:
        return

    # Une instance construite directement en Python peut encore contenir les
    # dates sous forme de chaînes. On les normalise avant toute comparaison.
    date_debut = parse_date(instance.date_debut) if isinstance(
        instance.date_debut, str
    ) else instance.date_debut
    date_fin = parse_date(instance.date_fin) if isinstance(
        instance.date_fin, str
    ) else instance.date_fin

    affectations = Affectation.objects.filter(
        lecteur=instance.lecteur,
        messe__date_messe__gte=max(date_debut, timezone.localdate()),
    )
    if date_fin:
        affectations = affectations.filter(messe__date_messe__lte=date_fin)

    for affectation in affectations:
        RemplacementMesse.objects.get_or_create(
            affectation=affectation,
            defaults={
                "disponibilite": instance,
                "lecteur_initial": affectation.lecteur,
            },
        )
