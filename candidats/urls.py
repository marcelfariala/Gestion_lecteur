from django.urls import path
from . import views

urlpatterns = [
    path("inscription/", views.inscription_candidat, name="inscription_candidat"),
    path("espace/", views.espace_candidat, name="espace_candidat"),
    path("espace/dossier/", views.dossier_candidat, name="dossier_candidat"),
    path("espace/profil/", views.profil_candidat, name="profil_candidat"),
    path("ajouter/", views.ajouter_candidat, name="ajouter_candidat"),
    path(
        "<int:candidat_id>/valider-formation/",
        views.valider_pour_formation,
        name="valider_pour_formation",
    ),
    path("<int:candidat_id>/accepter/", views.accepter_candidature, name="accepter_candidature"),
    path("<int:candidat_id>/refuser/", views.refuser_candidature, name="refuser_candidature"),
    path("<int:candidat_id>/devenir-lecteur/", views.transformer_en_lecteur, name="transformer_en_lecteur"),
    path("<int:candidat_id>/", views.detail_candidat, name="detail_candidat"),
    path("<int:candidat_id>/modifier/", views.modifier_candidat, name="modifier_candidat"),
    path("<int:candidat_id>/supprimer/", views.supprimer_candidat, name="supprimer_candidat"),
    path("", views.liste_candidats, name="liste_candidats"),
]
