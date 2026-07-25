from django.urls import path

from . import views


urlpatterns = [
    path("depuis-compte/", views.choisir_compte_nouveau_lecteur, name="choisir_compte_nouveau_lecteur"),
    path("depuis-compte/<int:utilisateur_id>/", views.creer_lecteur_depuis_compte, name="creer_lecteur_depuis_compte"),
    path("<int:lecteur_id>/associer-compte/", views.associer_compte_lecteur, name="associer_compte_lecteur"),
    path("<int:lecteur_id>/dissocier-compte/", views.dissocier_compte_lecteur, name="dissocier_compte_lecteur"),
    path("<int:lecteur_id>/archives/", views.archives_lecteur, name="archives_lecteur"),
    path("<int:lecteur_id>/modifier/", views.modifier_lecteur, name="modifier_lecteur"),
    path("<int:lecteur_id>/supprimer/", views.supprimer_lecteur, name="supprimer_lecteur"),
    path("ajouter/", views.ajouter_lecteur, name="ajouter_lecteur"),
    path("", views.liste_lecteurs, name="liste_lecteurs"),
]
