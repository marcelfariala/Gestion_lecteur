from django.urls import path

from . import views


urlpatterns = [
    path("reglements/nouveau/", views.creer_reglement, name="creer_reglement"),
    path(
        "reglements/<int:reglement_id>/modifier/",
        views.modifier_reglement,
        name="modifier_reglement",
    ),
    path(
        "reglements/<int:reglement_id>/publier/",
        views.publier_reglement,
        name="publier_reglement",
    ),
    path(
        "reglements/<int:reglement_id>/archiver/",
        views.archiver_reglement,
        name="archiver_reglement",
    ),
    path(
        "reglements/<int:reglement_id>/",
        views.detail_reglement,
        name="detail_reglement",
    ),
    path("reglements/", views.liste_reglements, name="liste_reglements"),
    path("sanctions/nouvelle/", views.creer_sanction, name="creer_sanction"),
    path(
        "sanctions/<int:sanction_id>/valider/",
        views.valider_sanction,
        name="valider_sanction",
    ),
    path(
        "sanctions/<int:sanction_id>/rejeter/",
        views.rejeter_sanction,
        name="rejeter_sanction",
    ),
    path(
        "sanctions/<int:sanction_id>/lever/",
        views.lever_sanction,
        name="lever_sanction",
    ),
    path(
        "sanctions/<int:sanction_id>/",
        views.detail_sanction,
        name="detail_sanction",
    ),
    path("sanctions/", views.liste_sanctions, name="liste_sanctions"),
]
