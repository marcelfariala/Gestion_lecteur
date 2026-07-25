from django.urls import path

from . import views


urlpatterns = [
    path("mes-presences/", views.mes_presences, name="mes_presences"),
    path("presences/reunions/", views.feuilles_presences, name="feuilles_presences"),
    path("presences/reunion/<int:reunion_id>/", views.saisir_presences_reunion, name="saisir_presences_reunion"),
    path("presences/ajouter/", views.ajouter_presence, name="ajouter_presence"),
    path("presences/", views.liste_presences, name="liste_presences"),
    path("ajouter/", views.ajouter_reunion, name="ajouter_reunion"),
    path("", views.liste_reunions, name="liste_reunions"),
]
