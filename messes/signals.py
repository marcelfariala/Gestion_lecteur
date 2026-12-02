from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver
from django.utils.dateparse import parse_date, parse_time
from django.utils import timezone

from notifications.services import envoyer_affectation_messe

from .models import (
    Affectation,
    CelebrationLiturgique,
    DisponibiliteLecteur,
    HistoriqueMesse,
    LectureLiturgique,
    Messe,
    RappelAffectation,
    RemplacementMesse,
)


@receiver(pre_save, sender=Messe)
def memoriser_modification_horaire_messe(sender, instance, **kwargs):
    instance._horaire_modifie = False
    if not instance.pk:
        return
    ancien = Messe.objects.filter(pk=instance.pk).values(
        "date_messe",
        "heure_debut",
        "heure_fin",
    ).first()
    if ancien:
        date_actuelle = (
            parse_date(instance.date_messe)
            if isinstance(instance.date_messe, str)
            else instance.date_messe
        )
        debut_actuel = (
            parse_time(instance.heure_debut)
            if isinstance(instance.heure_debut, str)
            else instance.heure_debut
        )
        fin_actuelle = (
            parse_time(instance.heure_fin)
            if isinstance(instance.heure_fin, str)
            else instance.heure_fin
        )
        instance._horaire_modifie = any(
            (
                ancien["date_messe"] != date_actuelle,
                ancien["heure_debut"] != debut_actuel,
                ancien["heure_fin"] != fin_actuelle,
            )
        )


@receiver(post_save, sender=Messe)
def reinitialiser_confirmations_apres_changement_horaire(
    sender,
    instance,
    **kwargs,
):
    if getattr(instance, "_horaire_modifie", False):
        Affectation.objects.filter(messe=instance).update(
            confirme=False,
            confirme_le=None,
            updated_at=timezone.now(),
        )
        RappelAffectation.objects.filter(
            affectation__messe=instance,
        ).delete()


@receiver(pre_save, sender=Affectation)
def memoriser_modification_affectation(sender, instance, **kwargs):
    instance._programmation_modifiee = False
    if not instance.pk:
        return
    ancienne = Affectation.objects.filter(pk=instance.pk).values(
        "messe_id",
        "lecteur_id",
        "role_liturgique",
        "lecture_liturgique_id",
    ).first()
    if ancienne:
        instance._programmation_modifiee = any(
            (
                ancienne["messe_id"] != instance.messe_id,
                ancienne["lecteur_id"] != instance.lecteur_id,
                ancienne["role_liturgique"] != instance.role_liturgique,
                ancienne["lecture_liturgique_id"]
                != instance.lecture_liturgique_id,
            )
        )


@receiver(post_save, sender=CelebrationLiturgique)
def associer_celebration_aux_messes(sender, instance, **kwargs):
    """Synchronise aussi les messes créées avant l’import du calendrier."""
    maintenant = timezone.now()
    Messe.objects.filter(
        celebration_liturgique=instance,
    ).exclude(
        date_messe=instance.date,
    ).update(
        celebration_liturgique=None,
        lectures_chargees_automatiquement=False,
        updated_at=maintenant,
    )
    Messe.objects.filter(date_messe=instance.date).update(
        celebration_liturgique=instance,
        lectures_chargees_automatiquement=True,
        updated_at=maintenant,
    )


@receiver(post_save, sender=LectureLiturgique)
def associer_lecture_aux_affectations_existantes(sender, instance, **kwargs):
    """Complète les programmes créés avant l'arrivée des données fiables."""
    from .synchronisation_lectures import synchroniser_affectations_celebration

    synchroniser_affectations_celebration(instance.celebration)


@receiver(post_delete, sender=CelebrationLiturgique)
def retirer_celebration_des_messes(sender, instance, **kwargs):
    """Maintient l’indicateur automatique après suppression d’une date."""
    Messe.objects.filter(
        date_messe=instance.date,
        celebration_liturgique__isnull=True,
    ).update(
        lectures_chargees_automatiquement=False,
        updated_at=timezone.now(),
    )


@receiver(post_save, sender=Affectation)
def notifier_affectation_messe(sender, instance, created, **kwargs):
    if getattr(instance, "_programmation_modifiee", False):
        instance.rappels.all().delete()
    if created:
        if instance.lecture_liturgique_id is None:
            lecture = instance.messe.lecture_pour_role(
                instance.role_liturgique,
            )
            if lecture is not None:
                Affectation.objects.filter(pk=instance.pk).update(
                    lecture_liturgique=lecture,
                    updated_at=timezone.now(),
                )
                instance.lecture_liturgique = lecture
        HistoriqueMesse.objects.create(
            messe=instance.messe,
            affectation=instance,
            lecteur_initial=instance.lecteur,
            lecteur_final=instance.lecteur,
            role_liturgique=instance.role_liturgique,
            action=HistoriqueMesse.Action.PROGRAMMATION,
        )
        if instance.messe.statut == Messe.Statut.PUBLIEE:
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
