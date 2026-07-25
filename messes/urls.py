from django.urls import path
from . import views

urlpatterns = [
    path(
        "tableau-de-bord/",
        views.tableau_bord_messes,
        name="tableau_bord_messes",
    ),
    path("calendrier/", views.calendrier_messes, name="calendrier_messes"),
    path(
        "mes-programmations/",
        views.mes_programmations,
        name="mes_programmations",
    ),
    path("remplacements/", views.liste_remplacements, name="liste_remplacements"),
    path(
        "remplacements/<int:remplacement_id>/choisir/",
        views.choisir_remplacant,
        name="choisir_remplacant",
    ),
    path("historique/", views.historique_messes, name="historique_messes"),
    path(
        "disponibilites/",
        views.liste_disponibilites,
        name="liste_disponibilites",
    ),
    path(
        "disponibilites/ajouter/",
        views.ajouter_disponibilite,
        name="ajouter_disponibilite",
    ),
    path("programme/hebdomadaire/", views.generer_programme_hebdomadaire, name="generer_programme_hebdomadaire"),
    path("affectations/", views.liste_affectations, name="liste_affectations"),
    path("affectations/<int:affectation_id>/modifier/", views.modifier_affectation, name="modifier_affectation"),
    path("affectations/<int:affectation_id>/supprimer/", views.supprimer_affectation, name="supprimer_affectation"),
    path(
        "affectations/ajouter/",
        views.ajouter_affectation,
        name="ajouter_affectation",
    ),
    path(
        "<int:messe_id>/programmer/",
        views.programmer_messe,
        name="programmer_messe",
    ),
    path("<int:messe_id>/", views.detail_messe, name="detail_messe"),
    path("ajouter/", views.ajouter_messe, name="ajouter_messe"),
    path("", views.liste_messes, name="liste_messes"),
]
