"""Règles d'accès et destinataires de la messagerie interne."""

from comptes.models import Role, Utilisateur
from comptes.permissions import possede_role_ou_fonction
from django.db.models import Q
from lecteurs.models import Lecteur


ROLES_COMMISSION = (
    Role.Nom.PRESIDENT,
    Role.Nom.VICE_PRESIDENT,
    Role.Nom.SECRETAIRE,
    Role.Nom.TRESORIER,
    Role.Nom.FORMATEUR,
    Role.Nom.DISCIPLINAIRE,
)


def est_lecteur_actif(utilisateur):
    """Indique si le compte est relié à un lecteur actif."""
    if not getattr(utilisateur, "is_authenticated", False):
        return False
    return Lecteur.objects.filter(
        utilisateur=utilisateur,
        statut="ACTIF",
    ).exists()


def est_membre_commission(utilisateur):
    """Indique si le compte peut répondre au nom de la Commission."""
    if not getattr(utilisateur, "is_authenticated", False):
        return False
    if utilisateur.is_staff or utilisateur.is_superuser:
        return True
    return (
        utilisateur.is_active
        and utilisateur.actif
        and any(
            possede_role_ou_fonction(utilisateur, nom_role)
            for nom_role in ROLES_COMMISSION
        )
    )


def peut_utiliser_messagerie(utilisateur):
    """Autorise les lecteurs actifs et les membres de la Commission."""
    return est_lecteur_actif(utilisateur) or est_membre_commission(utilisateur)


def lecteurs_actifs():
    """Retourne les comptes des lecteurs actifs pouvant être contactés."""
    return Utilisateur.objects.filter(
        is_active=True,
        actif=True,
        lecteur__statut="ACTIF",
    ).select_related("lecteur__candidat", "role", "fonction").order_by(
        "last_name",
        "post_nom",
        "first_name",
        "username",
    )


def membres_commission():
    """Retourne les comptes administratifs actifs de la Commission."""
    return Utilisateur.objects.filter(
        Q(role__nom_role__in=ROLES_COMMISSION)
        | Q(fonction__nom_role__in=ROLES_COMMISSION)
        | Q(is_staff=True)
        | Q(is_superuser=True),
        is_active=True,
        actif=True,
    ).select_related("role", "fonction").distinct().order_by(
        "last_name",
        "post_nom",
        "first_name",
        "username",
    )
