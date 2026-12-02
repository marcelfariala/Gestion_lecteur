from django.urls import path
from . import views

urlpatterns = [
    path("mes-cotisations/", views.mes_cotisations, name="mes_cotisations"),
    path(
        "recu/<int:cotisation_id>/",
        views.telecharger_recu_cotisation,
        name="telecharger_recu_cotisation",
    ),
    path("statistiques/", views.statistiques_financieres, name="statistiques_financieres"),
    path("rapports/", views.centre_rapports_financiers, name="centre_rapports_financiers"),
    path("historique/", views.historique_financier, name="historique_financier"),
    path("rapports/tresorerie.pdf", views.rapport_tresorerie_pdf, name="rapport_tresorerie_pdf"),
    path("rapports/tresorerie.xlsx", views.rapport_tresorerie_excel, name="rapport_tresorerie_excel"),
    path("rapports/financier.pdf", views.rapport_financier_pdf, name="rapport_financier_pdf"),
    path("rapports/financier.xlsx", views.rapport_financier_excel, name="rapport_financier_excel"),
    path("recettes/", views.liste_recettes, name="liste_recettes"),
    path("recettes/ajouter/", views.ajouter_recette, name="ajouter_recette"),
    path("depenses/", views.liste_depenses, name="liste_depenses"),
    path("depenses/ajouter/", views.ajouter_depense, name="ajouter_depense"),
    path("depenses/<int:depense_id>/modifier/", views.modifier_depense, name="modifier_depense"),
    path("ajouter/", views.ajouter_cotisation, name="ajouter_cotisation"),
    path("<int:cotisation_id>/historique/", views.historique_cotisation, name="historique_cotisation"),
    path("<int:cotisation_id>/solder/", views.solder_cotisation, name="solder_cotisation"),
    path("<int:cotisation_id>/modifier/", views.modifier_cotisation, name="modifier_cotisation"),
    path("recettes/<int:recette_id>/modifier/", views.modifier_recette, name="modifier_recette"),
    path("", views.liste_cotisations, name="liste_cotisations"),
]
