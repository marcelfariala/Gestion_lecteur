from django.urls import path

from . import views


urlpatterns = [
    path(
        "candidats-en-formation/",
        views.candidats_en_formation,
        name="candidats_en_formation",
    ),
    path(
        "candidats-liberes/",
        views.candidats_liberes,
        name="candidats_liberes",
    ),
    path(
        "candidats-en-formation/<int:candidat_id>/liberer/",
        views.liberer_apres_formation,
        name="liberer_apres_formation",
    ),
    path("ajouter/", views.ajouter_formation, name="ajouter_formation"),
    path("", views.liste_formations, name="liste_formations"),
]
