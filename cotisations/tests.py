from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from candidats.models import Candidat
from comptes.models import Role, Utilisateur
from lecteurs.models import Lecteur

from .forms import CotisationForm, DepenseForm, RecetteForm
from .models import Cotisation, Depense, HistoriqueFinancier, Recette


class CotisationFinanciereTests(TestCase):
    def setUp(self):
        candidat = Candidat.objects.create(
            nom="Cotisant",
            post_nom="Test",
            prenom="Finance",
            sexe="M",
            date_naissance="1990-01-01",
            lieu_naissance="Kinshasa",
            profession="Lecteur",
            adresse="Kinshasa",
            telephone="0800000020",
            numero_bapteme="BAP-COT-01",
            statut="ADMIS",
        )
        self.lecteur = Lecteur.objects.create(
            candidat=candidat,
            numero_lecteur="LECT-COT-01",
            date_admission="2020-01-01",
            date_integration="2020-01-01",
            niveau="CONFIRME",
            statut="ACTIF",
        )
        role, _ = Role.objects.get_or_create(nom_role=Role.Nom.TRESORIER)
        self.tresorier = Utilisateur.objects.create_user(
            username="tresorier-cotisations",
            password="MotDePasseTest!2026",
            role=role,
        )

    def test_formulaire_calcul_le_reste_et_le_statut(self):
        form = CotisationForm(
            data={
                "lecteur": self.lecteur.pk,
                "mois": 7,
                "annee": 2026,
                "devise": "USD",
                "montant_prevu": "20.00",
                "montant": "10.00",
                "date_paiement": "2026-07-20",
                "mode_paiement": "MOBILE_MONEY",
                "recu": "REC-COT-001",
                "observation": "Premier versement",
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        cotisation = form.save(utilisateur=self.tresorier)

        self.assertEqual(cotisation.periode, "Juillet 2026")
        self.assertEqual(cotisation.statut, "PARTIEL")
        self.assertEqual(cotisation.reste_a_payer, Decimal("10.00"))
        self.assertEqual(cotisation.enregistre_par, self.tresorier)

    def test_ancienne_cotisation_garde_sa_periode_sans_valeur_inventee(self):
        cotisation = Cotisation.objects.create(
            lecteur=self.lecteur,
            montant=Decimal("15.00"),
            date_paiement="2026-01-10",
            periode="Janvier 2026",
            mode_paiement="ESPECES",
            recu="REC-COT-ANCIEN",
        )

        self.assertIsNone(cotisation.montant_prevu)
        self.assertIsNone(cotisation.devise)
        self.assertIsNone(cotisation.reste_a_payer)
        self.assertEqual(cotisation.periode, "Janvier 2026")

    def test_liste_filtre_par_mois_devise_et_statut(self):
        self.lecteur.utilisateur = self.tresorier
        self.lecteur.save(update_fields=["utilisateur"])
        cotisation_usd = Cotisation.objects.create(
            lecteur=self.lecteur,
            mois=7,
            annee=2026,
            devise="USD",
            montant_prevu=Decimal("20.00"),
            montant=Decimal("10.00"),
            date_paiement="2026-07-20",
            mode_paiement="ESPECES",
            recu="REC-COT-USD",
        )
        Cotisation.objects.create(
            lecteur=self.lecteur,
            mois=8,
            annee=2026,
            devise="CDF",
            montant_prevu=Decimal("50000.00"),
            montant=Decimal("50000.00"),
            date_paiement="2026-08-20",
            mode_paiement="ESPECES",
            recu="REC-COT-CDF",
        )
        self.client.force_login(self.tresorier)

        response = self.client.get(
            reverse("liste_cotisations"),
            {"mois": "7", "annee": "2026", "devise": "USD", "statut": "PARTIEL"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["cotisations"]), [cotisation_usd])
        self.assertContains(response, "Montant prévu")
        self.assertContains(response, "Reste")

    def test_lecteur_consulte_uniquement_ses_cotisations(self):
        role_lecteur, _ = Role.objects.get_or_create(nom_role=Role.Nom.LECTEUR)
        utilisateur = Utilisateur.objects.create_user(
            username="lecteur-mes-cotisations",
            password="MotDePasseTest!2026",
            role=role_lecteur,
        )
        self.lecteur.utilisateur = utilisateur
        self.lecteur.save(update_fields=["utilisateur"])
        Cotisation.objects.create(
            lecteur=self.lecteur,
            montant=Decimal("5000"),
            montant_prevu=Decimal("5000"),
            devise="CDF",
            date_paiement="2026-07-20",
            mois=7,
            annee=2026,
            mode_paiement="ESPECES",
            recu="REC-PERSONNEL",
        )
        autre_candidat = Candidat.objects.create(
            nom="Autre",
            post_nom="Cotisant",
            prenom="Test",
            sexe="F",
            date_naissance="1990-01-01",
            lieu_naissance="Kinshasa",
            profession="Lectrice",
            adresse="Kinshasa",
            telephone="0800000021",
            numero_bapteme="BAP-COT-02",
            statut="ADMIS",
        )
        autre_lecteur = Lecteur.objects.create(
            candidat=autre_candidat,
            numero_lecteur="LECT-COT-02",
            date_admission="2020-01-01",
            date_integration="2020-01-01",
            niveau="CONFIRME",
            statut="ACTIF",
        )
        Cotisation.objects.create(
            lecteur=autre_lecteur,
            montant=Decimal("8000"),
            montant_prevu=Decimal("8000"),
            devise="CDF",
            date_paiement="2026-07-20",
            mois=7,
            annee=2026,
            mode_paiement="ESPECES",
            recu="REC-AUTRE",
        )
        self.client.force_login(utilisateur)

        response = self.client.get(reverse("mes_cotisations"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "5000.00")
        self.assertNotContains(response, "8000.00")
        self.assertNotContains(response, reverse("ajouter_cotisation"))

    def test_recette_et_depense_enregistrent_le_tresorier(self):
        recette_form = RecetteForm(data={
            "date": "2026-07-20", "categorie": "DON", "description": "Don",
            "montant": "50.00", "devise": "USD", "mode_paiement": "ESPECES",
            "observation": "",
        })
        depense_form = DepenseForm(data={
            "date": "2026-07-21", "categorie": "IMPRESSION",
            "description": "Impression des feuilles", "montant": "10000.00",
            "devise": "CDF", "observation": "",
        })

        self.assertTrue(recette_form.is_valid(), recette_form.errors)
        self.assertTrue(depense_form.is_valid(), depense_form.errors)
        recette = recette_form.save(utilisateur=self.tresorier)
        depense = depense_form.save(utilisateur=self.tresorier)

        self.assertEqual(recette.enregistre_par, self.tresorier)
        self.assertEqual(depense.enregistre_par, self.tresorier)
        self.assertEqual(Recette.objects.count(), 1)
        self.assertEqual(Depense.objects.count(), 1)
        self.assertTrue(
            HistoriqueFinancier.objects.filter(
                type_operation="RECETTE",
                operation_id=recette.pk,
                action="CREATION",
                utilisateur=self.tresorier,
            ).exists()
        )

        recette.description = "Don paroissial"
        recette._utilisateur_modification = self.tresorier
        recette.save()
        historique = HistoriqueFinancier.objects.get(
            type_operation="RECETTE",
            operation_id=recette.pk,
            action="MODIFICATION",
        )
        self.assertEqual(historique.ancienne_valeur["description"], "Don")
        self.assertEqual(historique.nouvelle_valeur["description"], "Don paroissial")

    def test_statistiques_financieres_separent_les_devises(self):
        Cotisation.objects.create(
            lecteur=self.lecteur, mois=7, annee=2026, devise="CDF",
            montant_prevu=Decimal("10000.00"), montant=Decimal("8000.00"),
            date_paiement="2026-07-20", mode_paiement="ESPECES",
            recu="REC-STATS-001",
        )
        Recette.objects.create(
            date="2026-07-20", categorie="DON", description="Don USD",
            montant=Decimal("20.00"), devise="USD", mode_paiement="ESPECES",
        )
        Depense.objects.create(
            date="2026-07-21", categorie="IMPRESSION", description="Impression",
            montant=Decimal("3000.00"), devise="CDF",
        )
        self.client.force_login(self.tresorier)

        response = self.client.get(reverse("statistiques_financieres"), {"annee": 2026})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["totaux"]["CDF"]["solde"], 5000.0)
        self.assertEqual(response.context["totaux"]["USD"]["solde"], 20.0)
        self.assertContains(response, "Statistiques financières")

    def test_centre_de_rapports_est_accessible_au_tresorier(self):
        self.client.force_login(self.tresorier)

        response = self.client.get(reverse("centre_rapports_financiers"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Rapports financiers")
        self.assertContains(response, "Rapport mensuel")

    def test_historique_financier_est_filtrable(self):
        recette = Recette.objects.create(
            date="2026-07-20", categorie="DON", description="Don suivi",
            montant=Decimal("30.00"), devise="USD", mode_paiement="ESPECES",
        )
        HistoriqueFinancier.objects.filter(operation_id=recette.pk).update(
            utilisateur=self.tresorier,
        )
        self.client.force_login(self.tresorier)

        response = self.client.get(
            reverse("historique_financier"), {"type": "RECETTE"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["historiques"].count(), 1)
        self.assertContains(response, "Don suivi")

    def test_liste_cotisations_propose_les_registres_financiers(self):
        self.client.force_login(self.tresorier)

        response = self.client.get(reverse("liste_cotisations"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("liste_recettes"))
        self.assertContains(response, reverse("liste_depenses"))

    def test_modification_recette_cree_une_trace(self):
        recette = Recette.objects.create(
            date="2026-07-20", categorie="DON", description="Don initial",
            montant=Decimal("30.00"), devise="USD", mode_paiement="ESPECES",
        )
        self.client.force_login(self.tresorier)

        response = self.client.post(reverse("modifier_recette", args=[recette.pk]), {
            "date": "2026-07-20", "categorie": "DON", "description": "Don corrigé",
            "montant": "35.00", "devise": "USD", "mode_paiement": "ESPECES",
            "observation": "Correction contrôlée",
        })

        recette.refresh_from_db()
        self.assertRedirects(response, reverse("liste_recettes"))
        self.assertEqual(recette.description, "Don corrigé")
        self.assertTrue(HistoriqueFinancier.objects.filter(
            type_operation="RECETTE", operation_id=recette.pk,
            action="MODIFICATION", utilisateur=self.tresorier,
        ).exists())

    def test_liste_depenses_affiche_le_justificatif_lorsqu_il_existe(self):
        depense = Depense.objects.create(
            date="2026-07-21", categorie="IMPRESSION", description="Impression",
            montant=Decimal("10000.00"), devise="CDF",
            piece_justificative="justificatifs_depenses/facture.pdf",
        )
        self.client.force_login(self.tresorier)

        response = self.client.get(reverse("liste_depenses"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Télécharger")
        self.assertContains(response, depense.piece_justificative.url)

    def test_liste_recettes_filtre_par_categorie_et_devise(self):
        recette_usd = Recette.objects.create(
            date="2026-07-20", categorie="DON", description="Don USD",
            montant=Decimal("25.00"), devise="USD", mode_paiement="ESPECES",
        )
        Recette.objects.create(
            date="2026-07-20", categorie="OFFRANDE", description="Offrande CDF",
            montant=Decimal("20000.00"), devise="CDF", mode_paiement="ESPECES",
        )
        self.client.force_login(self.tresorier)

        response = self.client.get(
            reverse("liste_recettes"), {"categorie": "DON", "devise": "USD"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["operations"]), [recette_usd])
        self.assertEqual(response.context["totaux"]["USD"], Decimal("25.00"))

    def test_rapport_tresorerie_pdf_regroupe_les_operations(self):
        Recette.objects.create(
            date="2026-07-20", categorie="DON", description="Don USD",
            montant=Decimal("25.00"), devise="USD", mode_paiement="ESPECES",
        )
        Depense.objects.create(
            date="2026-07-21", categorie="IMPRESSION", description="Impression",
            montant=Decimal("10000.00"), devise="CDF",
        )
        self.client.force_login(self.tresorier)

        response = self.client.get(reverse("rapport_tresorerie_pdf"), {"annee": 2026})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("etat-tresorerie.pdf", response["Content-Disposition"])

    def test_secretaire_consulte_les_cotisations_sans_les_modifier(self):
        role, _ = Role.objects.get_or_create(nom_role=Role.Nom.SECRETAIRE)
        secretaire = Utilisateur.objects.create_user(
            username="secretaire-cotisations",
            password="MotDePasseTest!2026",
            role=role,
        )
        self.client.force_login(secretaire)

        liste = self.client.get(reverse("liste_cotisations"))
        ajout = self.client.get(reverse("ajouter_cotisation"))

        self.assertEqual(liste.status_code, 200)
        self.assertContains(liste, "Accès en consultation uniquement")
        self.assertNotContains(liste, reverse("ajouter_cotisation"))
        self.assertRedirects(ajout, reverse("dashboard"))
