from django.urls import path
from . import views

urlpatterns = [
    path("", views.login_view, name="login"),
    path(
        "inscription-lecteur/",
        views.inscription_lecteur,
        name="inscription_lecteur",
    ),
    path("deconnexion/", views.logout_view, name="logout"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("mon-espace-lecteur/", views.espace_lecteur, name="espace_lecteur"),
    path("mon-profil/", views.mon_profil, name="mon_profil"),
    path("documents/", views.liste_documents, name="liste_documents"),
    path("utilisateurs/", views.gestion_utilisateurs, name="gestion_utilisateurs"),
    path(
        "inscriptions-lecteurs/",
        views.liste_inscriptions_lecteurs,
        name="liste_inscriptions_lecteurs",
    ),
    path(
        "inscriptions-lecteurs/<int:inscription_id>/valider/",
        views.valider_inscription_lecteur,
        name="valider_inscription_lecteur",
    ),
    path(
        "inscriptions-lecteurs/<int:inscription_id>/rejeter/",
        views.rejeter_inscription_lecteur,
        name="rejeter_inscription_lecteur",
    ),
    path(
        "inscriptions-lecteurs/<int:inscription_id>/supprimer/",
        views.supprimer_inscription_lecteur,
        name="supprimer_inscription_lecteur",
    ),
    path(
        "utilisateurs/ajouter/",
        views.ajouter_utilisateur,
        name="ajouter_utilisateur",
    ),
    path(
        "utilisateurs/<int:utilisateur_id>/completer/",
        views.completer_utilisateur,
        name="completer_utilisateur",
    ),
    path(
        "utilisateurs/<int:utilisateur_id>/role/",
        views.modifier_role_utilisateur,
        name="modifier_role_utilisateur",
    ),
    path("statistiques/", views.statistiques, name="statistiques"),
    path("rapports/", views.rapports, name="rapports"),
    path("rapports/candidats.pdf", views.rapport_candidats_pdf, name="rapport_candidats_pdf"),
    path("rapports/lecteurs.pdf", views.rapport_lecteurs_pdf, name="rapport_lecteurs_pdf"),
    path("rapports/assiduite.pdf", views.rapport_assiduite_pdf, name="rapport_assiduite_pdf"),
    path("rapports/etat-groupe.pdf", views.rapport_etat_groupe_pdf, name="rapport_etat_groupe_pdf"),
    path("rapports/lecteurs-actifs.pdf", views.rapport_lecteurs_actifs_pdf, name="rapport_lecteurs_actifs_pdf"),
]
