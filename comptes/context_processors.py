"""Droits mis à disposition des interfaces Django."""

from .permissions import peut_gerer_utilisateurs, possede_acces


def droits_utilisateur(request):
    modules = (
        "candidats",
        "creation_candidats",
        "modification_candidats",
        "traitement_candidatures",
        "suppression_candidats",
        "documents",
        "formations",
        "evaluations",
        "lecteurs",
        "consultation_lecteurs",
        "admission_lecteurs",
        "validation_formation",
        "fin_formation",
        "creation_lecteurs",
        "reunions",
        "gestion_reunions",
        "presences",
        "messes",
        "gestion_messes",
        "validation_messes",
        "publication_messes",
        "cotisations",
        "consultation_cotisations",
        "statistiques",
        "rapports",
        "consultation_reglements",
        "gestion_reglements",
        "sanctions",
        "gestion_sanctions",
        "validation_sanctions",
    )
    return {
        "droits": {
            module: possede_acces(request.user, module)
            for module in modules
        },
        "peut_gerer_utilisateurs": peut_gerer_utilisateurs(request.user),
    }
