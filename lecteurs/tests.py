from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from candidats.models import Candidat
from comptes.models import Role, Utilisateur

from .models import Lecteur


class ConsultationTresorierTests(TestCase):
    def setUp(self):
        candidat = Candidat.objects.create(
            nom="Lecteur",
            post_nom="Test",
            prenom="Trésorier",
            sexe="M",
            date_naissance="1990-01-01",
            lieu_naissance="Kinshasa",
            profession="Lecteur",
            adresse="Kinshasa",
            telephone="0800000010",
            numero_bapteme="BAP-TRES-01",
            statut="ADMIS",
        )
        self.lecteur = Lecteur.objects.create(
            candidat=candidat,
            numero_lecteur="LECT-TRES-01",
            date_admission="2020-01-01",
            date_integration="2020-01-01",
            niveau="CONFIRME",
            statut="ACTIF",
        )
        role, _ = Role.objects.get_or_create(nom_role=Role.Nom.TRESORIER)
        self.tresorier = Utilisateur.objects.create_user(
            username="tresorier-lecture",
            password="MotDePasseTest!2026",
            role=role,
        )

    def test_lecteur_est_affiche_par_son_nom_dans_les_listes_de_selection(self):
        from cotisations.forms import CotisationForm

        libelle = str(self.lecteur)
        choix_cotisation = [
            libelle_choix
            for valeur, libelle_choix in CotisationForm().fields["lecteur"].choices
            if valeur
        ]

        self.assertEqual(libelle, str(self.lecteur.candidat))
        self.assertNotIn(self.lecteur.numero_lecteur, libelle)
        self.assertIn(str(self.lecteur.candidat), choix_cotisation)
        self.assertNotIn(self.lecteur.numero_lecteur, choix_cotisation)

    def test_president_consulte_le_dossier_complet_du_lecteur(self):
        candidat = self.lecteur.candidat
        candidat.email = "lecteur.complet@example.com"
        candidat.carte_bapteme = "documents/bapteme/carte-test.pdf"
        candidat.lettre_confirmation = "documents/lettres/lettre-test.pdf"
        candidat.save(update_fields=[
            "email",
            "carte_bapteme",
            "lettre_confirmation",
        ])
        president = Utilisateur.objects.create_user(
            username="president-dossier-lecteur",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.PRESIDENT),
        )
        self.client.force_login(president)

        response = self.client.get(
            reverse("archives_lecteur", args=[self.lecteur.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Profil institutionnel")
        self.assertContains(response, candidat.telephone)
        self.assertContains(response, candidat.email)
        self.assertContains(response, candidat.numero_bapteme)
        self.assertContains(response, candidat.carte_bapteme.url)
        self.assertContains(response, candidat.lettre_confirmation.url)
        self.assertContains(response, "Historique chronologique complet")
        self.assertContains(response, "Formations suivies")
        self.assertContains(response, "Évaluations et résultats")
        self.assertContains(response, "Messes prestées")
        self.assertContains(response, "Présences aux réunions")
        self.assertContains(response, "Historique des cotisations")
        self.assertContains(response, "Modifier la fiche")

    def test_tresorier_consulte_les_lecteurs_sans_actions_de_gestion(self):
        self.client.force_login(self.tresorier)

        response = self.client.get(reverse("liste_lecteurs"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Consulter")
        self.assertNotContains(response, "Ajouter un lecteur")
        self.assertNotContains(response, "Modifier")
        self.assertNotContains(response, "Supprimer")
        self.assertEqual(
            self.client.get(
                reverse("archives_lecteur", args=[self.lecteur.pk])
            ).status_code,
            200,
        )
        response = self.client.get(reverse("ajouter_lecteur"))
        self.assertRedirects(response, reverse("dashboard"))

    def test_filtre_lecteurs_par_sexe_et_anciennete(self):
        candidat = Candidat.objects.create(
            nom="Ancienne",
            post_nom="Lectrice",
            prenom="Marie",
            sexe="F",
            date_naissance="1970-01-01",
            lieu_naissance="Kinshasa",
            profession="Lectrice",
            adresse="Kinshasa",
            telephone="0800000011",
            numero_bapteme="BAP-TRES-02",
            statut="ADMIS",
        )
        ancienne = Lecteur.objects.create(
            candidat=candidat,
            numero_lecteur="LECT-TRES-02",
            date_admission=timezone.localdate().replace(year=timezone.localdate().year - 20),
            date_integration="2006-01-01",
            niveau="CONFIRME",
            statut="ACTIF",
        )
        self.client.force_login(self.tresorier)

        response = self.client.get(reverse("liste_lecteurs"), {
            "sexe": "F",
            "anciennete": "20+",
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["lecteurs"]), [ancienne])
        self.assertContains(response, "20 ans ou plus")

    def test_disciplinaire_filtre_les_lecteurs_par_statut(self):
        role, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.DISCIPLINAIRE,
        )
        disciplinaire = Utilisateur.objects.create_user(
            username="disciplinaire-statut",
            password="MotDePasseTest!2026",
            role=role,
        )
        candidat_suspendu = Candidat.objects.create(
            nom="Lecteur",
            post_nom="Suspendu",
            prenom="Paul",
            sexe="M",
            date_naissance="1990-01-01",
            lieu_naissance="Kinshasa",
            profession="Lecteur",
            adresse="Kinshasa",
            telephone="0800000020",
            numero_bapteme="BAP-SUSPENDU",
            statut="ADMIS",
        )
        lecteur_suspendu = Lecteur.objects.create(
            candidat=candidat_suspendu,
            numero_lecteur="LECT-SUSPENDU",
            date_admission="2020-01-01",
            date_integration="2020-01-01",
            niveau="CONFIRME",
            statut="SUSPENDU",
        )
        candidat_retire = Candidat.objects.create(
            nom="Lecteur",
            post_nom="Retire",
            prenom="Marie",
            sexe="F",
            date_naissance="1990-01-01",
            lieu_naissance="Kinshasa",
            profession="Lectrice",
            adresse="Kinshasa",
            telephone="0800000021",
            numero_bapteme="BAP-RETIRE",
            statut="ADMIS",
        )
        lecteur_retire = Lecteur.objects.create(
            candidat=candidat_retire,
            numero_lecteur="LECT-RETIRE",
            date_admission="2020-01-01",
            date_integration="2020-01-01",
            niveau="CONFIRME",
            statut="RETIRE",
        )
        self.client.force_login(disciplinaire)

        resultats_attendus = {
            "ACTIF": self.lecteur,
            "SUSPENDU": lecteur_suspendu,
            "RETIRE": lecteur_retire,
        }
        for statut, lecteur_attendu in resultats_attendus.items():
            with self.subTest(statut=statut):
                response = self.client.get(
                    reverse("liste_lecteurs"),
                    {"statut": statut},
                )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    list(response.context["lecteurs"]),
                    [lecteur_attendu],
                )
                self.assertContains(response, lecteur_attendu.get_statut_display())

        response = self.client.get(reverse("liste_lecteurs"))
        self.assertContains(
            response,
            f"{reverse('liste_lecteurs')}?statut=SUSPENDU",
        )
        self.assertContains(
            response,
            f"{reverse('liste_lecteurs')}?statut=RETIRE",
        )
        self.assertNotContains(response, reverse("ajouter_lecteur"))
        self.assertRedirects(
            self.client.get(reverse("ajouter_lecteur")),
            reverse("dashboard"),
        )

    def test_president_associe_un_compte_sans_modifier_son_role(self):
        role_president, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.PRESIDENT,
        )
        president = Utilisateur.objects.create_user(
            username="president-association",
            password="MotDePasseTest!2026",
            role=role_president,
        )
        compte_a_associer = Utilisateur.objects.create_user(
            username="compte-a-associer",
            password="MotDePasseTest!2026",
            role=role_president,
        )
        self.client.force_login(president)
        url = reverse("associer_compte_lecteur", args=[self.lecteur.pk])

        response = self.client.post(url, {"utilisateur": compte_a_associer.pk})

        self.assertRedirects(response, reverse("liste_lecteurs"))
        self.lecteur.refresh_from_db()
        compte_a_associer.refresh_from_db()
        self.assertEqual(self.lecteur.utilisateur, compte_a_associer)
        self.assertEqual(compte_a_associer.role, role_president)
        liste = self.client.get(reverse("liste_lecteurs"))
        self.assertContains(
            liste,
            f"{reverse('modifier_role_utilisateur', args=[compte_a_associer.pk])}?retour=lecteurs",
        )

    def test_president_dissocie_un_compte_sans_supprimer_les_donnees(self):
        role_president, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.PRESIDENT,
        )
        president = Utilisateur.objects.create_user(
            username="president-dissociation",
            password="MotDePasseTest!2026",
            role=role_president,
        )
        compte_lecteur = Utilisateur.objects.create_user(
            username="compte-a-dissocier",
            password="MotDePasseTest!2026",
            role=role_president,
        )
        self.lecteur.utilisateur = compte_lecteur
        self.lecteur.save(update_fields=["utilisateur"])
        self.client.force_login(president)

        response = self.client.post(
            reverse("dissocier_compte_lecteur", args=[self.lecteur.pk])
        )

        self.assertRedirects(response, reverse("liste_lecteurs"))
        self.lecteur.refresh_from_db()
        compte_lecteur.refresh_from_db()
        self.assertIsNone(self.lecteur.utilisateur)
        self.assertEqual(compte_lecteur.role, role_president)
        self.assertTrue(Lecteur.objects.filter(pk=self.lecteur.pk).exists())

    def test_president_cree_un_lecteur_depuis_un_compte_existant(self):
        role_president, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.PRESIDENT,
        )
        role_lecteur, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.LECTEUR,
        )
        president = Utilisateur.objects.create_user(
            username="president-creation-compte",
            password="MotDePasseTest!2026",
            role=role_president,
        )
        compte = Utilisateur.objects.create_user(
            username="lecteur-sans-fiche",
            password="MotDePasseTest!2026",
            first_name="Firmin",
            last_name="Ruben",
            email="firmin.ruben@example.com",
            role=role_lecteur,
        )
        self.client.force_login(president)

        response = self.client.post(
            reverse("creer_lecteur_depuis_compte", args=[compte.pk]),
            {
                "nom": "Ruben",
                "post_nom": "Kalala",
                "prenom": "Firmin",
                "email": "firmin.ruben@example.com",
                "sexe": "M",
                "date_naissance": "1990-01-01",
                "lieu_naissance": "Kinshasa",
                "profession": "Enseignant",
                "adresse": "Kinshasa",
                "telephone": "0810000003",
                "numero_bapteme": "BAP-COMPTE-01",
                "date_admission": "2020-01-01",
                "date_integration": "2020-01-01",
                "niveau": "CONFIRME",
                "statut": "ACTIF",
                "remarque": "",
            },
        )

        self.assertRedirects(response, reverse("liste_inscriptions_lecteurs"))
        compte.refresh_from_db()
        self.assertFalse(Lecteur.objects.filter(utilisateur=compte).exists())
        self.assertFalse(Candidat.objects.filter(utilisateur=compte).exists())
        self.assertEqual(compte.role, role_lecteur)
