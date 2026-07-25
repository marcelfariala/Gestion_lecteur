"""Règles d'accès centralisées selon le rôle des utilisateurs."""

from functools import wraps

from django.contrib import messages
from django.core.exceptions import ObjectDoesNotExist
from django.shortcuts import redirect


from .models import Role


ROLES_GENERAUX = (
    Role.Nom.PRESIDENT,
    Role.Nom.VICE_PRESIDENT,
)

ROLES_PAR_MODULE = {
    "candidats": ROLES_GENERAUX + (
        Role.Nom.SECRETAIRE,
        Role.Nom.FORMATEUR,
    ),
    "creation_candidats": ROLES_GENERAUX + (
        Role.Nom.SECRETAIRE,
    ),
    "modification_candidats": ROLES_GENERAUX + (
        Role.Nom.SECRETAIRE,
    ),
    "traitement_candidatures": ROLES_GENERAUX + (
        Role.Nom.SECRETAIRE,
    ),
    "suppression_candidats": ROLES_GENERAUX,
    "documents": ROLES_GENERAUX + (Role.Nom.SECRETAIRE,),
    "formations": ROLES_GENERAUX + (Role.Nom.FORMATEUR,),
    "evaluations": ROLES_GENERAUX + (Role.Nom.FORMATEUR,),
    "lecteurs": ROLES_GENERAUX + (Role.Nom.DISCIPLINAIRE,),
    "consultation_lecteurs": ROLES_GENERAUX + (
        Role.Nom.SECRETAIRE,
        Role.Nom.DISCIPLINAIRE,
        Role.Nom.TRESORIER,
    ),
    "admission_lecteurs": ROLES_GENERAUX + (
        Role.Nom.SECRETAIRE,
        Role.Nom.FORMATEUR,
        Role.Nom.DISCIPLINAIRE,
    ),
    "validation_formation": (
        Role.Nom.PRESIDENT,
        Role.Nom.SECRETAIRE,
    ),
    "fin_formation": (
        Role.Nom.PRESIDENT,
        Role.Nom.FORMATEUR,
    ),
    "creation_lecteurs": (
        Role.Nom.PRESIDENT,
    ),
    "reunions": ROLES_GENERAUX + (
        Role.Nom.SECRETAIRE,
        Role.Nom.DISCIPLINAIRE,
        Role.Nom.LECTEUR,
    ),
    "gestion_reunions": ROLES_GENERAUX + (
        Role.Nom.SECRETAIRE,
        Role.Nom.DISCIPLINAIRE,
    ),
    "presences": ROLES_GENERAUX + (
        Role.Nom.SECRETAIRE,
        Role.Nom.DISCIPLINAIRE,
    ),
    "messes": ROLES_GENERAUX + (
        Role.Nom.SECRETAIRE,
        Role.Nom.FORMATEUR,
        Role.Nom.DISCIPLINAIRE,
        Role.Nom.TRESORIER,
        Role.Nom.LECTEUR,
    ),
    "gestion_messes": ROLES_GENERAUX + (
        Role.Nom.SECRETAIRE,
    ),
    "cotisations": ROLES_GENERAUX + (
        Role.Nom.TRESORIER,
    ),
    "consultation_cotisations": ROLES_GENERAUX + (
        Role.Nom.TRESORIER,
        Role.Nom.SECRETAIRE,
        Role.Nom.FORMATEUR,
    ),
    "statistiques": ROLES_GENERAUX + (
        Role.Nom.TRESORIER,
    ),
    "rapports": ROLES_GENERAUX + (
        Role.Nom.TRESORIER,
    ),
}


def est_compte_candidat(utilisateur):
    """Identifie un compte associé à un candidat qui n'est pas encore lecteur."""
    if not utilisateur.is_authenticated:
        return False

    try:
        candidat = utilisateur.candidature
    except ObjectDoesNotExist:
        return False

    try:
        candidat.lecteur
    except ObjectDoesNotExist:
        return True
    return False


def possede_acces(utilisateur, module):
    """Indique si un utilisateur peut accéder au module demandé."""
    if not utilisateur.is_authenticated:
        return False

    if utilisateur.is_superuser or utilisateur.is_staff:
        return True

    if est_compte_candidat(utilisateur):
        return False

    role = getattr(utilisateur, "role", None)
    return role is not None and role.nom_role in ROLES_PAR_MODULE[module]


def peut_gerer_utilisateurs(utilisateur):
    """Autorise le Président et les administrateurs techniques existants."""
    if not utilisateur.is_authenticated:
        return False

    if utilisateur.is_superuser or utilisateur.is_staff:
        return True

    role = getattr(utilisateur, "role", None)
    return role is not None and role.nom_role == Role.Nom.PRESIDENT


def acces_requis(module):
    """Refuse gracieusement l'accès à un module non autorisé."""
    def decorateur(view_func):
        @wraps(view_func)
        def vue_protegee(request, *args, **kwargs):
            if possede_acces(request.user, module):
                return view_func(request, *args, **kwargs)

            messages.error(
                request,
                "Votre rôle ne vous autorise pas à accéder à cette rubrique.",
            )
            return redirect("dashboard")

        return vue_protegee

    return decorateur


def espace_lecteur_requis(view_func):
    """Redirige un candidat vers son espace tant qu'il n'est pas lecteur."""
    @wraps(view_func)
    def vue_protegee(request, *args, **kwargs):
        if est_compte_candidat(request.user):
            messages.info(
                request,
                "Votre candidature est encore en cours. "
                "Les informations de lecteur seront disponibles après admission.",
            )
            return redirect("espace_candidat")

        return view_func(request, *args, **kwargs)

    return vue_protegee
