from django.db import transaction
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models import Cotisation, Depense, HistoriqueFinancier, Recette


CHAMPS_SUIVIS = {
    Cotisation: (
        "lecteur_id", "mois", "annee", "devise", "montant_prevu", "montant",
        "date_paiement", "mode_paiement", "recu", "statut", "observation",
        "cotisation_initiale_id", "type_cotisation", "precision_type",
    ),
    Recette: (
        "date", "categorie", "description", "montant", "devise",
        "mode_paiement", "observation",
    ),
    Depense: (
        "date", "categorie", "description", "montant", "devise", "observation",
    ),
}


def _valeurs(instance):
    return {champ: str(getattr(instance, champ)) for champ in CHAMPS_SUIVIS[type(instance)]}


def _type_operation(instance):
    return {
        Cotisation: HistoriqueFinancier.TypeOperation.COTISATION,
        Recette: HistoriqueFinancier.TypeOperation.RECETTE,
        Depense: HistoriqueFinancier.TypeOperation.DEPENSE,
    }[type(instance)]


@receiver(pre_save, sender=Cotisation)
@receiver(pre_save, sender=Recette)
@receiver(pre_save, sender=Depense)
def memoriser_ancienne_valeur(sender, instance, **kwargs):
    if not instance.pk:
        instance._ancienne_valeur_financiere = {}
        return
    ancienne = sender.objects.filter(pk=instance.pk).first()
    instance._ancienne_valeur_financiere = _valeurs(ancienne) if ancienne else {}


@receiver(post_save, sender=Cotisation)
@receiver(post_save, sender=Recette)
@receiver(post_save, sender=Depense)
def tracer_operation_financiere(sender, instance, created, **kwargs):
    nouvelle_valeur = _valeurs(instance)
    ancienne_valeur = getattr(instance, "_ancienne_valeur_financiere", {})
    if not created and ancienne_valeur == nouvelle_valeur:
        return
    HistoriqueFinancier.objects.create(
        type_operation=_type_operation(instance),
        operation_id=instance.pk,
        action=(
            HistoriqueFinancier.Action.CREATION
            if created else HistoriqueFinancier.Action.MODIFICATION
        ),
        ancienne_valeur=ancienne_valeur,
        nouvelle_valeur=nouvelle_valeur,
        utilisateur=getattr(instance, "_utilisateur_modification", None),
    )
    if sender is Cotisation and created:
        cotisation_id = instance.pk
        transaction.on_commit(
            lambda: _envoyer_recu_apres_validation(cotisation_id)
        )


def _envoyer_recu_apres_validation(cotisation_id):
    """Import différé pour garder les signaux financiers légers au démarrage."""
    from .services import envoyer_recu_cotisation

    envoyer_recu_cotisation(cotisation_id)
