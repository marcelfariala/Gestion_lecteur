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
    "validation_messes": (
        Role.Nom.PRESIDENT,
    ),
    "publication_messes": (
        Role.Nom.PRESIDENT,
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
        Role.Nom.SECRETAIRE,
        Role.Nom.TRESORIER,
    ),
    "consultation_reglements": (
        Role.Nom.PRESIDENT,
        Role.Nom.VICE_PRESIDENT,
        Role.Nom.SECRETAIRE,
        Role.Nom.TRESORIER,
        Role.Nom.FORMATEUR,
        Role.Nom.DISCIPLINAIRE,
        Role.Nom.LECTEUR,
    ),
    "gestion_reglements": (
        Role.Nom.PRESIDENT,
        Role.Nom.DISCIPLINAIRE,
    ),
    "sanctions": (
        Role.Nom.PRESIDENT,
        Role.Nom.VICE_PRESIDENT,
        Role.Nom.DISCIPLINAIRE,
    ),
    "gestion_sanctions": (
        Role.Nom.PRESIDENT,
        Role.Nom.DISCIPLINAIRE,
    ),
    "validation_sanctions": (
        Role.Nom.PRESIDENT,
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

    return bool(
        roles_effectifs(utilisateur).intersection(ROLES_PAR_MODULE[module])
    )


def roles_effectifs(utilisateur):
    """Réunit le rôle principal et la fonction supplémentaire du compte."""
    noms = set()
    for attribut in ("role", "fonction"):
        role = getattr(utilisateur, attribut, None)
        if role is not None:
            noms.add(role.nom_role)
    return noms


def possede_role_ou_fonction(utilisateur, nom_role):
    """Teste une responsabilité précise sans perdre le rôle de lecteur."""
    return bool(
        getattr(utilisateur, "is_authenticated", False)
        and nom_role in roles_effectifs(utilisateur)
    )


def est_administrateur_technique(utilisateur):
    """Identifie le compte chargé de l'administration technique."""
    return bool(
        utilisateur.is_authenticated
        and (utilisateur.is_superuser or utilisateur.is_staff)
    )


def est_president_metier(utilisateur):
    """Identifie uniquement le titulaire réel du rôle Président."""
    if not utilisateur.is_authenticated:
        return False
    return possede_role_ou_fonction(utilisateur, Role.Nom.PRESIDENT)


def peut_gerer_utilisateurs(utilisateur):
    """Autorise le Président et les administrateurs techniques existants."""
    if not utilisateur.is_authenticated:
        return False

    if est_administrateur_technique(utilisateur):
        return True

    return est_president_metier(utilisateur)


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
