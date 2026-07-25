from django.urls import path

from . import views


urlpatterns = [
    path("ajouter/", views.ajouter_evaluation, name="ajouter_evaluation"),
    path("", views.liste_evaluations, name="liste_evaluations"),
]
