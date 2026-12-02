from datetime import time
from decimal import Decimal
import shutil
import tempfile
from types import SimpleNamespace

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from candidats.models import Candidat
from cotisations.models import Cotisation, Depense, Recette
from formations.models import Formation
from formations.forms import FormationForm
from evaluation.forms import EvaluationForm
from lecteurs.models import InscriptionLecteur, Lecteur
from messes.models import Affectation, Messe
from reunions.models import Presence, Reunion

from .models import Role, Utilisateur
from .permissions import (
    est_administrateur_technique,
    est_president_metier,
    peut_gerer_utilisateurs,
    possede_acces,
)
from .forms import CompleterUtilisateurForm
from .rapports_pdf import bloc_signatures_institutionnel


class ParcoursEssentielsTests(TestCase):
    """Vérifie les accès fondamentaux sans utiliser la base SQLite locale."""

    def setUp(self):
        self.administrateur = Utilisateur.objects.create_user(
            username="administrateur-test",
            password="MotDePasseTest!2026",
            first_name="Admin",
            last_name="Test",
            post_nom="Test",
            sexe="M",
            telephone="0000000000",
            adresse="Adresse de test",
            is_staff=True,
        )
        role_lecteur = Role.objects.get(nom_role="Lecteur")
        self.lecteur = Utilisateur.objects.create_user(
            username="lecteur-test",
            password="MotDePasseTest!2026",
            first_name="Lecteur",
            last_name="Test",
            post_nom="Test",
            sexe="M",
            telephone="0000000001",
            adresse="Adresse de test",
            role=role_lecteur,
        )

    def test_connexion_redirige_vers_le_tableau_de_bord(self):
        response = self.client.post(
            reverse("login"),
            {
                "username": "administrateur-test",
                "password": "MotDePasseTest!2026",
            },
        )

        self.assertRedirects(response, reverse("dashboard"))

    def test_president_voit_le_tableau_de_bord_de_pilotage(self):
        president = Utilisateur.objects.create_user(
            username="president-tableau-de-bord",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.PRESIDENT),
        )
        self.client.force_login(president)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "accès complet aux fonctionnalités")
        self.assertContains(response, "Actions rapides")
        self.assertContains(response, "Activités récentes")
        self.assertContains(response, "Accès complet")
        self.assertContains(response, reverse("ajouter_lecteur"))
        self.assertContains(response, "Consulter les candidats")
        self.assertContains(response, reverse("liste_candidats"))
        self.assertContains(response, 'data-dashboard-auto-refresh="30000"')

        liste = self.client.get(reverse("liste_candidats"))
        self.assertEqual(liste.status_code, 200)
        self.assertContains(liste, "Gestion des candidats")

    def test_president_voit_le_solde_reel_de_la_caisse_par_devise(self):
        president = Utilisateur.objects.create_user(
            username="president-solde-caisse",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.PRESIDENT),
        )
        candidat = Candidat.objects.create(
            nom="Cotisant", post_nom="Caisse", prenom="Paul", sexe="M",
            date_naissance="1990-01-01", lieu_naissance="Kinshasa",
            profession="Lecteur", adresse="Kinshasa", telephone="0000000013",
            numero_bapteme="BAP-PRES-SOLDE", statut="ADMIS",
        )
        lecteur = Lecteur.objects.create(
            candidat=candidat,
            numero_lecteur="LECT-PRES-SOLDE",
            date_admission="2020-01-01", date_integration="2020-01-01",
            niveau="CONFIRME", statut="ACTIF",
        )
        Cotisation.objects.create(
            lecteur=lecteur, mois=8, annee=2026, devise="CDF",
            montant_prevu=Decimal("100.00"), montant=Decimal("100.00"),
            date_paiement="2026-08-18", mode_paiement="ESPECES",
            recu="REC-PRES-SOLDE",
        )
        Recette.objects.create(
            date="2026-08-18", categorie="DON", description="Don",
            montant=Decimal("20.00"), devise="CDF", mode_paiement="ESPECES",
        )
        Depense.objects.create(
            date="2026-08-19", categorie="IMPRESSION", description="Impression",
            montant=Decimal("30.00"), devise="CDF",
        )
        Recette.objects.create(
            date="2026-08-18", categorie="DON", description="Don USD",
            montant=Decimal("10.00"), devise="USD", mode_paiement="ESPECES",
        )
        self.client.force_login(president)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["president"]["solde_caisse"], {
            "CDF": Decimal("90.00"),
            "USD": Decimal("10.00"),
        })
        self.assertRegex(response.content.decode(), r"90\.00\s*<small>CDF</small>")
        self.assertContains(response, "10.00 USD")

    def test_administrateur_et_president_restent_deux_identites_distinctes(self):
        president = Utilisateur.objects.create_user(
            username="president-distinct",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.PRESIDENT),
        )

        self.assertTrue(est_administrateur_technique(self.administrateur))
        self.assertFalse(est_president_metier(self.administrateur))
        self.assertFalse(est_administrateur_technique(president))
        self.assertTrue(est_president_metier(president))
        self.assertTrue(possede_acces(self.administrateur, "lecteurs"))
        self.assertTrue(possede_acces(president, "lecteurs"))
        self.assertTrue(peut_gerer_utilisateurs(self.administrateur))
        self.assertTrue(peut_gerer_utilisateurs(president))

    def test_administrateur_ne_recoit_plus_interface_presidentielle(self):
        self.client.force_login(self.administrateur)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["est_administrateur"])
        self.assertFalse(response.context["est_president"])
        self.assertContains(response, "Administration")
        self.assertNotContains(response, "Vue d’ensemble présidentielle")

    def test_formateur_a_un_tableau_de_bord_et_des_acces_en_consultation(self):
        formateur = Utilisateur.objects.create_user(
            username="formateur-tableau-de-bord",
            password="MotDePasseTest!2026",
            first_name="Marie",
            last_name="Formatrice",
            role=Role.objects.get(nom_role=Role.Nom.FORMATEUR),
        )
        candidat = Candidat.objects.create(
            nom="Candidat", post_nom="Formation", prenom="Jeanne", sexe="F",
            date_naissance="2000-01-01", lieu_naissance="Kinshasa",
            profession="Étudiante", adresse="Kinshasa", telephone="0800000099",
            numero_bapteme="BAP-FORMATEUR", statut="FORMATION",
        )
        Formation.objects.create(
            candidat=candidat, formateur=formateur, theme="Lecture liturgique",
            date_debut=timezone.localdate(), date_fin=timezone.localdate(),
            heure_debut=time(9, 0), heure_fin=time(11, 0), salle="Salle A",
            etat="EN_COURS",
        )
        candidat_libere = Candidat.objects.create(
            nom="Candidat", post_nom="Libéré", prenom="Marc", sexe="M",
            date_naissance="1998-01-01", lieu_naissance="Kinshasa",
            profession="Étudiant", adresse="Kinshasa", telephone="0800000088",
            numero_bapteme="BAP-LIBERE", statut="LIBERE",
        )

        self.assertTrue(possede_acces(formateur, "messes"))
        self.assertTrue(possede_acces(formateur, "consultation_cotisations"))
        self.assertFalse(possede_acces(formateur, "cotisations"))
        self.client.force_login(formateur)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Candidats à accompagner")
        self.assertContains(response, str(candidat))
        self.assertContains(response, reverse("candidats_en_formation"))
        self.assertContains(response, reverse("liste_messes"))
        self.assertContains(response, reverse("liste_cotisations"))
        self.assertContains(response, reverse("candidats_liberes"))
        self.assertEqual(self.client.get(reverse("liste_messes")).status_code, 200)
        self.assertEqual(self.client.get(reverse("liste_cotisations")).status_code, 200)
        page_formations = self.client.get(reverse("liste_formations"))
        self.assertContains(page_formations, "Candidats en formation")
        self.assertContains(page_formations, reverse("candidats_liberes"))
        self.assertNotContains(page_formations, reverse("liste_candidats"))
        page_liberes = self.client.get(reverse("candidats_liberes"))
        self.assertEqual(page_liberes.status_code, 200)
        self.assertContains(page_liberes, str(candidat_libere))
        self.assertContains(page_liberes, "En attente du Président")

    def test_formateur_ne_planifie_et_n_evalue_que_ses_candidats(self):
        formateur = Utilisateur.objects.create_user(
            username="formateur-sessions",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.FORMATEUR),
        )
        autre_formateur = Utilisateur.objects.create_user(
            username="autre-formateur-sessions",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.FORMATEUR),
        )
        candidat_en_formation = Candidat.objects.create(
            nom="En", post_nom="Formation", prenom="Claire", sexe="F",
            date_naissance="2000-01-01", lieu_naissance="Kinshasa",
            profession="Étudiante", adresse="Kinshasa", telephone="0800000077",
            numero_bapteme="BAP-FORMATION", statut="FORMATION",
        )
        candidat_en_attente = Candidat.objects.create(
            nom="En", post_nom="Attente", prenom="Paul", sexe="M",
            date_naissance="2000-01-01", lieu_naissance="Kinshasa",
            profession="Étudiant", adresse="Kinshasa", telephone="0800000066",
            numero_bapteme="BAP-ATTENTE", statut="ATTENTE",
        )
        formation_du_formateur = Formation.objects.create(
            candidat=candidat_en_formation, formateur=formateur,
            theme="Diction", date_debut=timezone.localdate(),
            date_fin=timezone.localdate(), heure_debut=time(9, 0),
            heure_fin=time(11, 0), salle="Salle A", etat="EN_COURS",
        )
        Formation.objects.create(
            candidat=candidat_en_formation, formateur=autre_formateur,
            theme="Liturgie", date_debut=timezone.localdate(),
            date_fin=timezone.localdate(), heure_debut=time(14, 0),
            heure_fin=time(16, 0), salle="Salle B", etat="PLANIFIEE",
        )

        formation_form = FormationForm(utilisateur=formateur)
        self.assertEqual(
            list(formation_form.fields["candidat"].queryset),
            [candidat_en_formation],
        )
        self.assertTrue(formation_form.fields["formateur"].disabled)
        self.assertEqual(
            list(formation_form.fields["formateur"].queryset), [formateur],
        )
        evaluation_form = EvaluationForm(utilisateur=formateur)
        self.assertEqual(
            list(evaluation_form.fields["formation"].queryset),
            [formation_du_formateur],
        )
        self.assertNotIn(
            candidat_en_attente,
            evaluation_form.fields["candidat"].queryset,
        )

    def test_liens_du_formateur_et_consultation_seule_des_messes_et_caisse(self):
        formateur = Utilisateur.objects.create_user(
            username="formateur-navigation",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.FORMATEUR),
        )
        self.client.force_login(formateur)

        for url_name in (
            "dashboard",
            "candidats_en_formation",
            "candidats_liberes",
            "liste_formations",
            "ajouter_formation",
            "liste_evaluations",
            "ajouter_evaluation",
            "liste_messes",
            "liste_cotisations",
            "liste_notifications",
            "mon_profil",
        ):
            with self.subTest(url_name=url_name):
                self.assertEqual(self.client.get(reverse(url_name)).status_code, 200)

        self.assertRedirects(
            self.client.get(reverse("ajouter_messe")),
            reverse("dashboard"),
        )
        self.assertRedirects(
            self.client.get(reverse("ajouter_cotisation")),
            reverse("dashboard"),
        )

    def test_tableau_de_bord_contient_la_navigation_mobile(self):
        self.client.force_login(self.administrateur)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="navigation-principale"')
        self.assertContains(response, "data-dashboard-menu-toggle")
        self.assertContains(response, "data-dashboard-menu-close")
        self.assertNotContains(response, "data-dashboard-auto-refresh")
        self.assertContains(response, "dashboard-navigation.js")

    def test_tableau_de_bord_exclut_les_candidats_devenus_lecteurs(self):
        candidat_en_cours = Candidat.objects.create(
            nom="Candidat", post_nom="En cours", prenom="Jean", sexe="M",
            date_naissance="1999-01-01", lieu_naissance="Kinshasa",
            profession="Étudiant", adresse="Kinshasa", telephone="0800000010",
            numero_bapteme="BAP-EN-COURS", statut="FORMATION",
        )
        ancien_candidat = Candidat.objects.create(
            nom="Ancien", post_nom="Devenu", prenom="Lecteur", sexe="F",
            date_naissance="1990-01-01", lieu_naissance="Kinshasa",
            profession="Enseignante", adresse="Kinshasa", telephone="0800000011",
            numero_bapteme="BAP-LECTEUR", statut="ADMIS", deja_lecteur=True,
        )
        Lecteur.objects.create(
            candidat=ancien_candidat,
            numero_lecteur="LECT-EXCLU-DASH",
            date_admission="2020-01-01",
            date_integration="2020-01-01",
            niveau="CONFIRME",
            statut="ACTIF",
        )
        self.client.force_login(self.administrateur)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, str(candidat_en_cours))
        self.assertNotContains(response, str(ancien_candidat))

    def test_inscription_lecteur_associe_un_lecteur_existant(self):
        candidat = Candidat.objects.create(
            nom="Lecteur",
            post_nom="Existant",
            prenom="Marie",
            sexe="F",
            date_naissance="1990-01-01",
            lieu_naissance="Kinshasa",
            profession="Enseignante",
            adresse="Kinshasa",
            telephone="0000000006",
            email="marie.lecteur@example.com",
            numero_bapteme="BAPTEME-LECTEUR",
            statut="LIBERE",
            deja_lecteur=True,
            enregistre_par=self.administrateur,
        )
        lecteur = Lecteur.objects.create(
            candidat=candidat,
            numero_lecteur="LECT-0002",
            date_admission="2020-01-01",
            date_integration="2020-01-01",
            niveau="CONFIRME",
            statut="ACTIF",
        )
        photo = SimpleUploadedFile(
            "marie.gif",
            (
                b"GIF87a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00"
                b"\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00"
                b"\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
            ),
            content_type="image/gif",
        )

        page_connexion = self.client.get(reverse("login"))
        self.assertContains(page_connexion, reverse("inscription_lecteur"))
        page_inscription = self.client.get(reverse("inscription_lecteur"))
        self.assertNotContains(
            page_inscription,
            "Lettre de confirmation ou de transfert",
        )

        response = self.client.post(
            reverse("inscription_lecteur"),
            {
                "last_name": "Lecteur",
                "post_nom": "Existant",
                "first_name": "Marie",
                "email": "marie.lecteur@example.com",
                "username": "marie-lecteur",
                "photo": photo,
                "password1": "MotDePasseTest!2026",
                "password2": "MotDePasseTest!2026",
            },
        )

        self.assertRedirects(response, reverse("login"))
        utilisateur = Utilisateur.objects.get(username="marie-lecteur")
        lecteur.refresh_from_db()
        self.assertIsNone(utilisateur.role)
        self.assertFalse(utilisateur.is_active)
        self.assertFalse(utilisateur.actif)
        self.assertIsNone(lecteur.utilisateur)
        inscription = InscriptionLecteur.objects.get(utilisateur=utilisateur)
        self.assertEqual(inscription.statut, InscriptionLecteur.Statut.ATTENTE)
        self.assertEqual(inscription.lecteur, lecteur)
        self.assertTrue(utilisateur.photo.name.startswith("photos/"))

        connexion = self.client.post(
            reverse("login"),
            {
                "username": "marie-lecteur",
                "password": "MotDePasseTest!2026",
            },
        )
        self.assertEqual(connexion.status_code, 200)
        self.assertContains(connexion, "mot de passe incorrect")

        self.client.force_login(self.administrateur)
        page_validation = self.client.get(
            reverse("valider_inscription_lecteur", args=[inscription.pk]),
        )
        self.assertEqual(
            page_validation.context["form"].initial["date_admission"],
            lecteur.date_admission,
        )
        self.assertEqual(
            page_validation.context["form"].initial["date_integration"],
            lecteur.date_integration,
        )
        validation = self.client.post(
            reverse("valider_inscription_lecteur", args=[inscription.pk]),
            {
                "date_admission": "2021-02-03",
                "date_integration": "2021-03-04",
                "niveau": "CONFIRME",
                "statut": "ACTIF",
                "remarque": "",
            },
        )
        self.assertRedirects(validation, reverse("liste_inscriptions_lecteurs"))
        utilisateur.refresh_from_db()
        lecteur.refresh_from_db()
        candidat.refresh_from_db()
        inscription.refresh_from_db()
        self.assertTrue(utilisateur.is_active)
        self.assertTrue(utilisateur.actif)
        self.assertEqual(utilisateur.role.nom_role, Role.Nom.LECTEUR)
        self.assertEqual(lecteur.utilisateur, utilisateur)
        self.assertEqual(candidat.utilisateur, utilisateur)
        self.assertEqual(str(lecteur.date_admission), "2021-02-03")
        self.assertEqual(str(lecteur.date_integration), "2021-03-04")
        self.assertEqual(inscription.statut, InscriptionLecteur.Statut.VALIDEE)

        self.client.logout()
        connexion = self.client.post(
            reverse("login"),
            {
                "username": "marie-lecteur",
                "password": "MotDePasseTest!2026",
            },
        )
        self.assertRedirects(connexion, reverse("dashboard"))

        response = self.client.post(
            reverse("inscription_lecteur"),
            {
                "last_name": "Lecteur",
                "post_nom": "Existant",
                "first_name": "Marie",
                "email": "marie.lecteur@example.com",
                "username": "marie-lecteur-2",
                "photo": SimpleUploadedFile(
                    "marie-2.gif",
                    b"GIF87a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00"
                    b"\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00"
                    b"\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;",
                    content_type="image/gif",
                ),
                "password1": "MotDePasseTest!2026",
                "password2": "MotDePasseTest!2026",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "déjà utilisée")

    def test_inscription_lecteur_non_repertoriee_est_traitee_par_admin(self):
        response = self.client.post(
            reverse("inscription_lecteur"),
            {
                "last_name": "Nzola",
                "post_nom": "M.",
                "first_name": "Jeanne",
                "email": "jeanne.nzola@example.com",
                "sexe": "F",
                "date_naissance": "1994-02-03",
                "lieu_naissance": "Kinshasa",
                "profession": "Enseignante",
                "adresse": "Kinshasa",
                "commune": "Lemba",
                "telephone": "0810000000",
                "numero_bapteme": "BAP-JEANNE",
                "username": "jeanne-nzola",
                "photo": SimpleUploadedFile(
                    "jeanne.gif",
                    b"GIF87a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00"
                    b"\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00"
                    b"\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;",
                    content_type="image/gif",
                ),
                "password1": "MotDePasseTest!2026",
                "password2": "MotDePasseTest!2026",
            },
        )

        self.assertRedirects(response, reverse("login"))
        utilisateur = Utilisateur.objects.get(username="jeanne-nzola")
        inscription = InscriptionLecteur.objects.get(utilisateur=utilisateur)
        self.assertEqual(inscription.statut, InscriptionLecteur.Statut.ATTENTE)
        self.assertEqual(inscription.commune, "Lemba")
        self.assertFalse(utilisateur.is_active)
        self.assertFalse(utilisateur.actif)
        self.assertIsNone(utilisateur.role)

        self.client.force_login(self.administrateur)
        liste_lecteurs_avant = self.client.get(reverse("liste_lecteurs"))
        self.assertNotContains(liste_lecteurs_avant, "Nzola M. Jeanne")
        response = self.client.get(reverse("liste_inscriptions_lecteurs"))
        self.assertContains(response, "Jeanne")
        page_validation = self.client.get(
            reverse("valider_inscription_lecteur", args=[inscription.pk])
        )
        self.assertNotContains(page_validation, "Numéro de baptême")
        response = self.client.post(
            reverse("valider_inscription_lecteur", args=[inscription.pk]),
            {
                "date_admission": "2020-01-01",
                "date_integration": "2020-01-01",
                "niveau": "CONFIRME",
                "statut": "ACTIF",
                "remarque": "",
            },
        )

        self.assertRedirects(response, reverse("liste_inscriptions_lecteurs"))
        inscription.refresh_from_db()
        self.assertEqual(inscription.statut, InscriptionLecteur.Statut.VALIDEE)
        self.assertIsNotNone(inscription.lecteur)
        self.assertEqual(inscription.lecteur.utilisateur, utilisateur)
        self.assertEqual(inscription.lecteur.candidat.numero_bapteme, "BAP-JEANNE")
        self.assertEqual(inscription.lecteur.candidat.commune, "Lemba")
        utilisateur.refresh_from_db()
        self.assertTrue(utilisateur.is_active)
        self.assertTrue(utilisateur.actif)
        self.assertEqual(utilisateur.role.nom_role, Role.Nom.LECTEUR)
        self.assertContains(
            self.client.get(reverse("liste_lecteurs")),
            "Nzola M. Jeanne",
        )

    def test_candidat_en_formation_ne_contourne_pas_par_inscription_lecteur(self):
        Candidat.objects.create(
            nom="Kasongo",
            post_nom="Mbuyi",
            prenom="Paul",
            sexe="M",
            date_naissance="1998-04-05",
            lieu_naissance="Kinshasa",
            profession="Étudiant",
            adresse="Kinshasa",
            telephone="0812345678",
            email="paul.kasongo@example.com",
            numero_bapteme="BAP-CANDIDAT-FORMATION",
            statut="FORMATION",
        )

        response = self.client.post(
            reverse("inscription_lecteur"),
            {
                "last_name": "Kasongo",
                "post_nom": "Mbuyi",
                "first_name": "Paul",
                "email": "paul.kasongo@example.com",
                "sexe": "M",
                "date_naissance": "1998-04-05",
                "lieu_naissance": "Kinshasa",
                "profession": "Étudiant",
                "adresse": "Kinshasa",
                "telephone": "0812345678",
                "numero_bapteme": "BAP-AUTRE-NUMERO",
                "username": "paul-kasongo-lecteur",
                "photo": SimpleUploadedFile(
                    "paul.gif",
                    b"GIF87a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00"
                    b"\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00"
                    b"\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;",
                    content_type="image/gif",
                ),
                "password1": "MotDePasseTest!2026",
                "password2": "MotDePasseTest!2026",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "doit terminer la formation")
        self.assertFalse(
            Utilisateur.objects.filter(username="paul-kasongo-lecteur").exists()
        )
        self.assertFalse(
            InscriptionLecteur.objects.filter(
                utilisateur__username="paul-kasongo-lecteur"
            ).exists()
        )

    def test_president_peut_rejeter_ou_supprimer_une_inscription_lecteur(self):
        utilisateur = Utilisateur.objects.create_user(
            username="demande-a-rejeter",
            password="MotDePasseTest!2026",
            is_active=False,
            actif=False,
        )
        inscription = InscriptionLecteur.objects.create(utilisateur=utilisateur)
        self.client.force_login(self.administrateur)

        rejet = self.client.post(
            reverse("rejeter_inscription_lecteur", args=[inscription.pk]),
        )

        self.assertRedirects(rejet, reverse("liste_inscriptions_lecteurs"))
        inscription.refresh_from_db()
        utilisateur.refresh_from_db()
        self.assertEqual(inscription.statut, InscriptionLecteur.Statut.REFUSEE)
        self.assertFalse(utilisateur.is_active)
        liste = self.client.get(reverse("liste_inscriptions_lecteurs"))
        self.assertContains(liste, "Refusée")

        suppression = self.client.post(
            reverse("supprimer_inscription_lecteur", args=[inscription.pk]),
        )

        self.assertRedirects(suppression, reverse("liste_inscriptions_lecteurs"))
        self.assertFalse(InscriptionLecteur.objects.filter(pk=inscription.pk).exists())
        self.assertFalse(Utilisateur.objects.filter(pk=utilisateur.pk).exists())

    def test_page_protegee_redirige_un_utilisateur_anonyme(self):
        response = self.client.get(reverse("liste_candidats"))

        self.assertRedirects(response, f"{reverse('login')}?next=/candidats/")

    def test_administrateur_accede_aux_pages_principales(self):
        self.client.force_login(self.administrateur)
        urls = (
            reverse("dashboard"),
            reverse("liste_candidats"),
            reverse("liste_formations"),
            reverse("liste_evaluations"),
            reverse("liste_lecteurs"),
            reverse("liste_reunions"),
            reverse("liste_messes"),
            reverse("liste_cotisations"),
            reverse("liste_notifications"),
            reverse("statistiques"),
            reverse("rapports"),
            reverse("gestion_utilisateurs"),
        )

        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_role_lecteur_consulte_reunions_sans_les_creer(self):
        self.client.force_login(self.lecteur)

        self.assertEqual(
            self.client.get(reverse("liste_reunions")).status_code,
            200,
        )
        self.assertRedirects(
            self.client.get(reverse("ajouter_reunion")),
            reverse("dashboard"),
        )

    def test_tableau_de_bord_lecteur_est_personnalise(self):
        self.client.force_login(self.lecteur)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Accueil · Lecteur")
        self.assertContains(response, "Vue personnelle des réunions et messes")
        self.assertNotContains(response, "Derniers candidats inscrits")

    def test_tableau_de_bord_lecteur_affiche_ses_donnees_personnelles(self):
        aujourd_hui = timezone.localdate()
        candidat = Candidat.objects.create(
            nom="Lecteur",
            post_nom="Personnel",
            prenom="Marie",
            sexe="F",
            date_naissance="1990-01-01",
            lieu_naissance="Kinshasa",
            profession="Enseignante",
            adresse="Kinshasa",
            telephone="0810000001",
            email="marie.personnel@example.com",
            numero_bapteme="BAP-PERSONNEL",
            statut="ADMIS",
        )
        fiche_lecteur = Lecteur.objects.create(
            candidat=candidat,
            utilisateur=self.lecteur,
            numero_lecteur="LECT-PERSONNEL",
            date_admission="2020-01-01",
            date_integration="2020-01-01",
            niveau="CONFIRME",
            statut="ACTIF",
        )
        messe = Messe.objects.create(
            nom="Messe personnelle",
            type_messe=Messe.Type.SEMAINE,
            date_messe=aujourd_hui,
            heure_debut=time(6, 0),
            heure_fin=time(6, 40),
        )
        Affectation.objects.create(
            messe=messe,
            lecteur=fiche_lecteur,
            role_liturgique="LECTEUR_UNIQUE",
        )
        Cotisation.objects.create(
            lecteur=fiche_lecteur,
            montant=Decimal("5000"),
            montant_prevu=Decimal("5000"),
            devise="CDF",
            date_paiement=aujourd_hui,
            mois=aujourd_hui.month,
            annee=aujourd_hui.year,
            mode_paiement="ESPECES",
            recu="REC-LECTEUR-PERSONNEL",
        )
        reunion = Reunion.objects.create(
            titre="Réunion personnelle",
            type_reunion="ORDINAIRE",
            date_reunion=aujourd_hui,
            heure_debut=time(18, 0),
            heure_fin=time(19, 0),
            lieu="Cathédrale",
            ordre_du_jour="Ordre du jour",
            responsable=self.administrateur,
        )
        Presence.objects.create(
            reunion=reunion,
            lecteur=fiche_lecteur,
            statut_presence="PRESENT",
        )
        self.client.force_login(self.lecteur)

        response = self.client.get(reverse("dashboard"))

        self.assertContains(response, "LECT-PERSONNEL")
        self.assertContains(response, "Messe de semaine")
        self.assertContains(response, "Réunion personnelle")
        self.assertContains(response, "Payé")

    def test_responsable_lecteur_conserve_son_role_et_accede_a_son_espace(self):
        role_president, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.PRESIDENT,
        )
        role_lecteur = Role.objects.get(nom_role=Role.Nom.LECTEUR)
        president = Utilisateur.objects.create_user(
            username="president-aussi-lecteur",
            password="MotDePasseTest!2026",
            role=role_lecteur,
            fonction=role_president,
        )
        candidat = Candidat.objects.create(
            nom="Président",
            post_nom="Lecteur",
            prenom="Paul",
            sexe="M",
            date_naissance="1990-01-01",
            lieu_naissance="Kinshasa",
            profession="Enseignant",
            adresse="Kinshasa",
            telephone="0810000002",
            numero_bapteme="BAP-PRESIDENT-LECTEUR",
            statut="ADMIS",
        )
        fiche_lecteur = Lecteur.objects.create(
            candidat=candidat,
            utilisateur=president,
            numero_lecteur="LECT-PRESIDENT",
            date_admission="2020-01-01",
            date_integration="2020-01-01",
            niveau="CONFIRME",
            statut="ACTIF",
        )
        self.client.force_login(president)

        tableau_administratif = self.client.get(reverse("dashboard"))
        espace_lecteur = self.client.get(reverse("espace_lecteur"))

        president.refresh_from_db()
        self.assertEqual(president.role, role_lecteur)
        self.assertEqual(president.fonction, role_president)
        self.assertTrue(est_president_metier(president))
        self.assertTrue(possede_acces(president, "publication_messes"))
        self.assertContains(tableau_administratif, "Mon espace Lecteur")
        self.assertContains(tableau_administratif, "Président")
        self.assertEqual(espace_lecteur.status_code, 200)
        self.assertContains(espace_lecteur, fiche_lecteur.numero_lecteur)
        self.assertContains(espace_lecteur, "Statut dans le groupe")
        self.assertContains(espace_lecteur, "Actif")
        self.assertContains(espace_lecteur, "Accueil · Espace Lecteur")

    def test_tableaux_de_bord_vice_president_et_disciplinaire_sont_personnalises(self):
        profils = (
            (
                Role.Nom.VICE_PRESIDENT,
                "vice-president-tableau-de-bord",
                "Direction et supervision",
                "Centre de supervision",
            ),
            (
                Role.Nom.DISCIPLINAIRE,
                "disciplinaire-tableau-de-bord",
                "Suivi et discipline",
                "Actions de suivi",
            ),
        )

        for role_nom, username, titre, section in profils:
            with self.subTest(role=role_nom):
                utilisateur = Utilisateur.objects.create_user(
                    username=username,
                    password="MotDePasseTest!2026",
                    role=Role.objects.get(nom_role=role_nom),
                )
                self.client.force_login(utilisateur)

                response = self.client.get(reverse("dashboard"))

                self.assertEqual(response.status_code, 200)
                self.assertContains(response, titre)
                self.assertContains(response, section)
                self.assertContains(response, "Assiduité du mois")
                self.assertContains(response, "Prochaines activités")

    def test_tableau_de_bord_tresorier_affiche_les_totaux_par_devise(self):
        role_tresorier = Role.objects.get(nom_role=Role.Nom.TRESORIER)
        tresorier = Utilisateur.objects.create_user(
            username="tresorier-tableau-bord",
            password="MotDePasseTest!2026",
            role=role_tresorier,
        )
        candidat = Candidat.objects.create(
            nom="Cotisant",
            post_nom="Dashboard",
            prenom="Test",
            sexe="M",
            date_naissance="1990-01-01",
            lieu_naissance="Kinshasa",
            profession="Lecteur",
            adresse="Kinshasa",
            telephone="0000000012",
            numero_bapteme="BAP-DASH-COT",
            statut="ADMIS",
        )
        lecteur = Lecteur.objects.create(
            candidat=candidat,
            utilisateur=tresorier,
            numero_lecteur="LECT-DASH-COT",
            date_admission="2020-01-01",
            date_integration="2020-01-01",
            niveau="CONFIRME",
            statut="ACTIF",
        )
        aujourd_hui = timezone.localdate()
        Cotisation.objects.create(
            lecteur=lecteur,
            mois=aujourd_hui.month,
            annee=aujourd_hui.year,
            devise="CDF",
            montant_prevu=Decimal("20.00"),
            montant=Decimal("20.00"),
            date_paiement=aujourd_hui,
            mode_paiement="ESPECES",
            recu="REC-DASH-COT",
        )
        self.client.force_login(tresorier)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Espace")
        self.assertContains(response, "Trésorier")
        self.assertContains(response, "Cotisations du mois")
        self.assertContains(response, "20.00 CDF")
        self.assertContains(response, reverse("statistiques_financieres"))
        self.assertContains(response, reverse("centre_rapports_financiers"))
        self.assertContains(response, "Statistiques financières")
        self.assertContains(response, "Rapports financiers")
        self.assertNotContains(response, "Derniers candidats inscrits")

    def test_tableau_de_bord_secretaire_affiche_ses_actions(self):
        secretaire = Utilisateur.objects.create_user(
            username="secretaire-tableau-bord",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.SECRETAIRE),
        )
        self.client.force_login(secretaire)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bienvenue,")
        self.assertContains(response, "Secrétaire")
        self.assertContains(response, "Présence en réunion")
        self.assertContains(response, "Programme des messes")
        self.assertContains(response, "Accès en consultation uniquement")
        self.assertContains(response, reverse("liste_cotisations"))

    def test_secretaire_peut_rediger_les_rapports_administratifs(self):
        secretaire = Utilisateur.objects.create_user(
            username="secretaire-rapports",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.SECRETAIRE),
        )
        self.client.force_login(secretaire)

        response = self.client.get(reverse("rapports"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Centre de rapports")

    def test_signatures_suivent_le_role_du_redacteur(self):
        president = Utilisateur.objects.create_user(
            username="president-signature",
            first_name="Paul",
            last_name="Président",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.PRESIDENT),
        )
        secretaire = Utilisateur.objects.create_user(
            username="secretaire-signature",
            first_name="Anne",
            last_name="Secrétaire",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.SECRETAIRE),
        )

        signatures_secretaire = bloc_signatures_institutionnel(
            18,
            SimpleNamespace(user=secretaire),
        )[-1]
        signatures_president = bloc_signatures_institutionnel(
            18,
            SimpleNamespace(user=president),
        )[-1]

        self.assertEqual(len(signatures_secretaire._cellvalues[0]), 2)
        self.assertEqual(len(signatures_president._cellvalues[0]), 1)
        self.assertIn("Anne Secrétaire", signatures_secretaire._cellvalues[1][0].text)
        self.assertIn("Paul Président", signatures_secretaire._cellvalues[1][1].text)

    def test_secretaire_a_un_menu_dedie_et_peut_modifier_son_profil(self):
        secretaire = Utilisateur.objects.create_user(
            username="secretaire-menu",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.SECRETAIRE),
        )
        self.client.force_login(secretaire)

        dashboard = self.client.get(reverse("dashboard"))
        response = self.client.post(reverse("mon_profil"), {
            "first_name": "Anne",
            "last_name": "Kabila",
            "post_nom": "M.",
            "sexe": "F",
            "telephone": "0800000088",
            "adresse": "Kinshasa",
            "email": "anne.kabila@example.com",
        })

        secretaire.refresh_from_db()
        self.assertContains(dashboard, "Présence en réunion")
        self.assertContains(dashboard, "Mon profil")
        self.assertNotContains(dashboard, "Utilisateurs et rôles")
        self.assertRedirects(response, reverse("mon_profil"))
        self.assertEqual(secretaire.first_name, "Anne")
        self.assertEqual(secretaire.role.nom_role, Role.Nom.SECRETAIRE)

    def test_secretaire_consulte_les_documents_existants(self):
        secretaire = Utilisateur.objects.create_user(
            username="secretaire-documents",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.SECRETAIRE),
        )
        Candidat.objects.create(
            nom="Document", post_nom="Test", prenom="Marie", sexe="F",
            date_naissance="1990-01-01", lieu_naissance="Kinshasa",
            profession="Enseignante", adresse="Kinshasa", telephone="0800000077",
            numero_bapteme="BAP-DOC-01", statut="ATTENTE",
            carte_bapteme="documents/bapteme/test.pdf",
        )
        self.client.force_login(secretaire)

        response = self.client.get(reverse("liste_documents"), {"categorie": "candidats"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Carte de baptême")
        self.assertContains(response, "/media/documents/bapteme/test.pdf")

    def test_roles_predefinis_et_permissions_associees(self):
        noms_attendus = {
            "Président",
            "Vice-président",
            "Secrétaire",
            "Trésorier",
            "Formateur",
            "Disciplinaire",
            "Lecteur",
        }

        self.assertEqual(set(Role.Nom.values), noms_attendus)

        role_cotisation = Role.objects.get(nom_role=Role.Nom.TRESORIER)
        responsable = Utilisateur.objects.create_user(
            username="cotisation-test",
            password="MotDePasseTest!2026",
            first_name="Responsable",
            last_name="Cotisation",
            post_nom="Test",
            sexe="F",
            telephone="0000000004",
            adresse="Adresse de test",
            role=role_cotisation,
        )

        self.assertTrue(possede_acces(responsable, "cotisations"))
        self.assertTrue(possede_acces(responsable, "messes"))
        self.assertTrue(possede_acces(responsable, "consultation_lecteurs"))
        self.assertFalse(possede_acces(responsable, "gestion_messes"))
        self.assertFalse(possede_acces(responsable, "lecteurs"))

    def test_permissions_des_roles_rationalises_et_annonceur_liturgique(self):
        formateur = Utilisateur.objects.create_user(
            username="formateur-test",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.FORMATEUR),
        )
        disciplinaire = Utilisateur.objects.create_user(
            username="disciplinaire-test",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.DISCIPLINAIRE),
        )
        secretaire = Utilisateur.objects.create_user(
            username="secretaire-test",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.SECRETAIRE),
        )

        self.assertTrue(possede_acces(formateur, "formations"))
        self.assertTrue(possede_acces(formateur, "evaluations"))
        self.assertTrue(possede_acces(disciplinaire, "lecteurs"))
        self.assertTrue(possede_acces(disciplinaire, "reunions"))
        self.assertTrue(possede_acces(secretaire, "gestion_reunions"))
        self.assertTrue(possede_acces(secretaire, "consultation_lecteurs"))
        self.assertFalse(possede_acces(secretaire, "lecteurs"))
        self.assertTrue(possede_acces(secretaire, "consultation_cotisations"))
        self.assertFalse(possede_acces(secretaire, "cotisations"))
        self.assertTrue(possede_acces(secretaire, "validation_formation"))
        self.assertNotIn("Annonciateur", Role.Nom.values)
        self.assertIn(("ANNONCIATEUR", "Annonciateur"), Affectation.ROLE)

    def test_president_gere_les_comptes_et_modifie_un_role(self):
        role_president = Role.objects.get(nom_role=Role.Nom.PRESIDENT)
        role_lecteur = Role.objects.get(nom_role=Role.Nom.LECTEUR)
        role_secretaire = Role.objects.get(nom_role=Role.Nom.SECRETAIRE)
        president = Utilisateur.objects.create_user(
            username="president-test",
            password="MotDePasseTest!2026",
            first_name="Président",
            last_name="Test",
            role=role_lecteur,
            fonction=role_president,
        )

        self.assertTrue(peut_gerer_utilisateurs(president))
        self.client.force_login(president)
        self.assertEqual(
            self.client.get(reverse("gestion_utilisateurs")).status_code,
            200,
        )

        response = self.client.post(
            reverse("modifier_role_utilisateur", args=[self.lecteur.pk]),
            {"role": role_secretaire.pk},
        )

        self.assertRedirects(response, reverse("gestion_utilisateurs"))
        self.lecteur.refresh_from_db()
        self.assertEqual(self.lecteur.role, role_secretaire)

        response = self.client.post(
            reverse("modifier_role_utilisateur", args=[self.lecteur.pk]),
            {
                "role": role_lecteur.pk,
                "fonction": role_president.pk,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.lecteur.refresh_from_db()
        president.refresh_from_db()
        self.assertEqual(self.lecteur.role, role_secretaire)
        self.assertIsNone(self.lecteur.fonction)
        self.assertEqual(president.fonction, role_president)

    def test_admin_transfere_la_presidence_sans_modifier_les_roles_principaux(self):
        role_lecteur = Role.objects.get(nom_role=Role.Nom.LECTEUR)
        role_president = Role.objects.get(nom_role=Role.Nom.PRESIDENT)
        ancien_president = Utilisateur.objects.create_user(
            username="ancien-president",
            password="MotDePasseTest!2026",
            role=role_lecteur,
            fonction=role_president,
        )
        nouveau_president = Utilisateur.objects.create_user(
            username="nouveau-president",
            password="MotDePasseTest!2026",
            role=role_lecteur,
        )
        self.client.force_login(self.administrateur)

        response = self.client.post(
            reverse(
                "modifier_role_utilisateur",
                args=[nouveau_president.pk],
            ),
            {
                # Même si une autre valeur est envoyée, le transfert protège
                # le rôle principal existant du futur titulaire.
                "role": Role.objects.get(
                    nom_role=Role.Nom.SECRETAIRE,
                ).pk,
                "fonction": role_president.pk,
            },
        )

        self.assertRedirects(response, reverse("gestion_utilisateurs"))
        ancien_president.refresh_from_db()
        nouveau_president.refresh_from_db()
        self.assertEqual(ancien_president.role, role_lecteur)
        self.assertIsNone(ancien_president.fonction)
        self.assertEqual(nouveau_president.role, role_lecteur)
        self.assertEqual(nouveau_president.fonction, role_president)
        self.assertTrue(est_president_metier(nouveau_president))
        self.assertFalse(est_president_metier(ancien_president))
        self.assertEqual(
            Utilisateur.objects.filter(fonction=role_president).count(),
            1,
        )

    def test_president_ne_peut_pas_transferer_lui_meme_la_presidence(self):
        role_lecteur = Role.objects.get(nom_role=Role.Nom.LECTEUR)
        role_president = Role.objects.get(nom_role=Role.Nom.PRESIDENT)
        president = Utilisateur.objects.create_user(
            username="president-sans-transfert",
            password="MotDePasseTest!2026",
            role=role_lecteur,
            fonction=role_president,
        )
        cible = Utilisateur.objects.create_user(
            username="cible-presidence",
            password="MotDePasseTest!2026",
            role=role_lecteur,
        )
        self.client.force_login(president)

        response = self.client.post(
            reverse("modifier_role_utilisateur", args=[cible.pk]),
            {
                "role": role_lecteur.pk,
                "fonction": role_president.pk,
            },
        )

        self.assertEqual(response.status_code, 200)
        president.refresh_from_db()
        cible.refresh_from_db()
        self.assertEqual(president.fonction, role_president)
        self.assertIsNone(cible.fonction)

    def test_une_fonction_ne_peut_pas_etre_attribuee_a_deux_personnes(self):
        role_lecteur = Role.objects.get(nom_role=Role.Nom.LECTEUR)
        role_president = Role.objects.get(nom_role=Role.Nom.PRESIDENT)
        Utilisateur.objects.create_user(
            username="premier-president",
            password="MotDePasseTest!2026",
            role=role_lecteur,
            fonction=role_president,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Utilisateur.objects.create_user(
                    username="second-president",
                    password="MotDePasseTest!2026",
                    role=role_lecteur,
                    fonction=role_president,
                )

        self.assertEqual(
            Utilisateur.objects.filter(fonction=role_president).count(),
            1,
        )

    def test_retirer_une_fonction_ne_modifie_pas_le_role_lecteur(self):
        role_lecteur = Role.objects.get(nom_role=Role.Nom.LECTEUR)
        role_president = Role.objects.get(nom_role=Role.Nom.PRESIDENT)
        responsable = Utilisateur.objects.create_user(
            username="responsable-temporaire",
            password="MotDePasseTest!2026",
            role=role_lecteur,
            fonction=role_president,
        )
        responsable.fonction = None
        responsable.save(update_fields=["fonction"])
        responsable.refresh_from_db()

        self.assertEqual(responsable.role, role_lecteur)
        self.assertIsNone(responsable.fonction)
        self.assertFalse(est_president_metier(responsable))

    def test_creation_compte_et_complement_informations(self):
        role = Role.objects.get(nom_role=Role.Nom.SECRETAIRE)
        self.client.force_login(self.administrateur)

        page_creation = self.client.get(reverse("ajouter_utilisateur"))
        self.assertEqual(page_creation.status_code, 200)
        self.assertContains(page_creation, 'name="role"')
        self.assertContains(page_creation, "Secrétaire")

        response = self.client.post(
            reverse("ajouter_utilisateur"),
            {
                "username": "responsable-reunion",
                "nom_complet": "Marie Nzambe",
                "role": role.pk,
                "email": "marie@example.com",
                "password1": "MotDePasseTest!2026",
                "password2": "MotDePasseTest!2026",
            },
        )

        self.assertRedirects(response, reverse("gestion_utilisateurs"))
        utilisateur = Utilisateur.objects.get(username="responsable-reunion")
        self.assertEqual(utilisateur.first_name, "Marie Nzambe")
        self.assertEqual(utilisateur.role, role)
        self.assertEqual(utilisateur.post_nom, "")
        self.assertEqual(utilisateur.telephone, "")
        self.assertTrue(utilisateur.check_password("MotDePasseTest!2026"))

        self.client.post(reverse("logout"))
        connexion = self.client.post(
            reverse("login"),
            {
                "username": "responsable-reunion",
                "password": "MotDePasseTest!2026",
            },
        )
        self.assertRedirects(connexion, reverse("dashboard"))

        self.client.force_login(self.administrateur)
        response = self.client.post(
            reverse("completer_utilisateur", args=[utilisateur.pk]),
            {
                "first_name": "Marie",
                "last_name": "Nzambe",
                "post_nom": "Mbuyi",
                "sexe": "F",
                "telephone": "0000000005",
                "adresse": "Kinshasa",
                "email": "marie@example.com",
            },
        )

        self.assertRedirects(response, reverse("gestion_utilisateurs"))
        utilisateur.refresh_from_db()
        self.assertEqual(utilisateur.first_name, "Marie")
        self.assertEqual(utilisateur.last_name, "Nzambe")
        self.assertEqual(utilisateur.post_nom, "Mbuyi")
        self.assertEqual(utilisateur.telephone, "0000000005")

    def test_rapport_candidats_est_un_pdf(self):
        self.client.force_login(self.administrateur)

        response = self.client.get(reverse("rapport_candidats_pdf"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_centre_de_rapports_et_nouveaux_pdf_generaux(self):
        self.client.force_login(self.administrateur)

        centre = self.client.get(reverse("rapports"))

        self.assertEqual(centre.status_code, 200)
        self.assertContains(centre, "Centre de rapports")
        self.assertContains(centre, reverse("rapport_candidats_pdf"))
        self.assertContains(centre, reverse("rapport_lecteurs_pdf"))
        self.assertContains(centre, reverse("rapport_assiduite_pdf"))
        self.assertContains(centre, reverse("rapport_etat_groupe_pdf"))
        self.assertContains(centre, reverse("rapport_lecteurs_actifs_pdf"))
        self.assertContains(centre, reverse("centre_rapports_financiers"))

        for url_name, filename in (
            ("rapport_lecteurs_pdf", "registre-lecteurs.pdf"),
            ("rapport_assiduite_pdf", "rapport-assiduite.pdf"),
            ("rapport_etat_groupe_pdf", "rapport-etat-groupe.pdf"),
            ("rapport_lecteurs_actifs_pdf", "rapport-lecteurs-actifs.pdf"),
        ):
            with self.subTest(rapport=url_name):
                response = self.client.get(reverse(url_name))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response["Content-Type"], "application/pdf")
                self.assertIn(filename, response["Content-Disposition"])
                self.assertTrue(response.content.startswith(b"%PDF"))

    def test_statistiques_generales_separent_les_devises(self):
        self.client.force_login(self.administrateur)

        response = self.client.get(reverse("statistiques"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Une lecture claire de l’activité")
        self.assertContains(response, "CDF")
        self.assertContains(response, "USD")
        self.assertContains(response, "Totaux séparés par devise")

    def test_archive_lecteur_inexistante_redirige_vers_la_liste(self):
        self.client.force_login(self.administrateur)

        self.assertRedirects(
            self.client.get(reverse("archives_lecteur", args=[9999])),
            reverse("liste_lecteurs"),
        )

    def test_candidat_libere_devient_lecteur_apres_validation_presidentielle(self):
        candidat = Candidat.objects.create(
            nom="Candidat",
            post_nom="Test",
            prenom="Admis",
            sexe="M",
            date_naissance="2000-01-01",
            lieu_naissance="Kinshasa",
            profession="Étudiant",
            adresse="Adresse de test",
            telephone="0000000002",
            numero_bapteme="BAPTEME-TEST",
            statut="LIBERE",
            enregistre_par=self.administrateur,
        )
        self.client.force_login(self.administrateur)

        response = self.client.post(
            reverse("transformer_en_lecteur", args=[candidat.pk]),
            {
                "date_admission": "2020-01-01",
                "date_integration": "2020-01-01",
                "niveau": "DEBUTANT",
                "statut": "ACTIF",
                "remarque": "",
            },
        )

        self.assertRedirects(response, reverse("liste_lecteurs"))
        lecteur = Lecteur.objects.get(candidat=candidat)
        self.assertEqual(lecteur.numero_lecteur, "LECT-0001")
        self.assertEqual(
            self.client.get(reverse("archives_lecteur", args=[lecteur.pk])).status_code,
            200,
        )
        candidat.refresh_from_db()
        self.assertTrue(candidat.deja_lecteur)
        self.assertNotContains(
            self.client.get(reverse("liste_candidats")),
            "Candidat Test Admis",
        )

    def test_inscription_publique_cree_une_demande_en_attente(self):
        nombre_utilisateurs = Utilisateur.objects.count()
        media_root = tempfile.mkdtemp(prefix="gestion-lecteur-tests-")
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)

        with self.settings(MEDIA_ROOT=media_root):
            response = self.client.post(
                reverse("inscription_candidat"),
                {
                    "nom": "Nouveau",
                    "post_nom": "Candidat",
                    "prenom": "Public",
                    "sexe": "M",
                    "date_naissance": "2000-01-01",
                    "lieu_naissance": "Kinshasa",
                    "profession": "Étudiant",
                    "adresse": "Adresse de test",
                    "telephone": "0000000003",
                    "email": "candidat@example.com",
                    "numero_bapteme": "BAPTEME-PUBLIC",
                    "carte_bapteme": SimpleUploadedFile(
                        "carte-bapteme-public.pdf",
                        b"%PDF-1.4 carte de bapteme de test",
                        content_type="application/pdf",
                    ),
                    "username": "nouveau-candidat-public",
                    "password1": "MotDePasseSolide!2026",
                    "password2": "MotDePasseSolide!2026",
                },
            )

        self.assertRedirects(response, reverse("login"))
        candidat = Candidat.objects.get(email="candidat@example.com")
        self.assertEqual(candidat.statut, "ATTENTE")
        self.assertFalse(candidat.deja_lecteur)
        self.assertEqual(Utilisateur.objects.count(), nombre_utilisateurs + 1)
        self.assertTrue(candidat.utilisateur.is_active)
        self.assertIsNone(candidat.utilisateur.role)

    def test_admin_ne_peut_pas_attribuer_lecteur_a_un_candidat_non_admis(self):
        role_lecteur = Role.objects.get(nom_role=Role.Nom.LECTEUR)
        compte_candidat = Utilisateur.objects.create_user(
            username="candidat-role-protege",
            password="MotDePasseTest!2026",
        )
        Candidat.objects.create(
            nom="Protege",
            post_nom="Role",
            prenom="Candidat",
            sexe="M",
            date_naissance="2000-01-01",
            lieu_naissance="Kinshasa",
            profession="Étudiant",
            adresse="Kinshasa",
            telephone="0800000099",
            numero_bapteme="BAP-ROLE-PROTEGE",
            statut="FORMATION",
            utilisateur=compte_candidat,
        )
        self.client.force_login(self.administrateur)

        response = self.client.post(
            reverse(
                "modifier_role_utilisateur",
                args=[compte_candidat.pk],
            ),
            {"role": role_lecteur.pk, "fonction": ""},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Le rôle Lecteur sera attribué automatiquement après l’admission finale.",
        )
        compte_candidat.refresh_from_db()
        self.assertIsNone(compte_candidat.role)

    def test_deconnexion_detruit_session_et_empeche_retour_dashboard(self):
        self.client.force_login(self.administrateur)

        dashboard = self.client.get(reverse("dashboard"))
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn("no-store", dashboard["Cache-Control"])

        response = self.client.post(reverse("logout"))
        url_connexion_vide = f"{reverse('login')}?deconnecte=1"
        self.assertRedirects(response, url_connexion_vide)
        self.assertNotIn("_auth_user_id", self.client.session)

        page_connexion = self.client.get(url_connexion_vide)
        self.assertEqual(page_connexion.status_code, 200)
        self.assertIn("no-store", page_connexion["Cache-Control"])
        self.assertNotContains(page_connexion, self.administrateur.username)
        self.assertContains(page_connexion, 'data-clear-credentials="true"')
        self.assertContains(page_connexion, 'autocomplete="new-password"')

        self.assertRedirects(
            self.client.get(reverse("dashboard")),
            f"{reverse('login')}?next={reverse('dashboard')}",
        )

    def test_acces_a_la_page_connexion_deconnecte_un_utilisateur_actif(self):
        self.client.force_login(self.administrateur)

        response = self.client.get(reverse("login"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?deconnecte=1",
        )
        self.assertNotIn("_auth_user_id", self.client.session)
        page_connexion = self.client.get(reverse("login"))
        self.assertEqual(page_connexion.status_code, 200)
        self.assertNotContains(page_connexion, self.administrateur.username)


class SynchronisationProfilLecteurTests(TestCase):
    def test_modification_du_compte_actualise_la_fiche_du_president(self):
        role, _ = Role.objects.get_or_create(nom_role=Role.Nom.LECTEUR)
        utilisateur = Utilisateur.objects.create_user(
            username="lecteur-synchronise",
            password="MotDePasseTest!2026",
            first_name="Marcel",
            last_name="Etikolaito",
            post_nom="Bowa",
            sexe="F",
            telephone="0800000000",
            adresse="Ancienne adresse",
            email="ancien@example.com",
            role=role,
        )
        candidat = Candidat.objects.create(
            nom="Etikolaito",
            post_nom="Bowa",
            prenom="Marcel",
            sexe="F",
            date_naissance="1995-01-01",
            lieu_naissance="Kinshasa",
            profession="Informaticien",
            adresse="Ancienne adresse",
            telephone="0800000000",
            email="ancien@example.com",
            numero_bapteme="BAP-SYNC-001",
            utilisateur=utilisateur,
        )
        lecteur = Lecteur.objects.create(
            candidat=candidat,
            utilisateur=utilisateur,
            numero_lecteur="LECT-SYNC-001",
            date_admission="2024-01-01",
            date_integration="2024-02-01",
        )
        inscription = InscriptionLecteur.objects.create(
            utilisateur=utilisateur,
            lecteur=lecteur,
            sexe="F",
            adresse="Ancienne adresse",
            telephone="0800000000",
            statut=InscriptionLecteur.Statut.VALIDEE,
        )

        form = CompleterUtilisateurForm(
            data={
                "first_name": "Marcel",
                "last_name": "Etikolaito",
                "post_nom": "Bowa",
                "sexe": "M",
                "telephone": "0811111111",
                "adresse": "Nouvelle adresse",
                "email": "marcel@example.com",
            },
            instance=utilisateur,
        )

        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        candidat.refresh_from_db()
        inscription.refresh_from_db()
        self.assertEqual(candidat.sexe, "M")
        self.assertEqual(candidat.telephone, "0811111111")
        self.assertEqual(candidat.adresse, "Nouvelle adresse")
        self.assertEqual(candidat.email, "marcel@example.com")
        self.assertEqual(inscription.sexe, "M")
        self.assertEqual(inscription.telephone, "0811111111")
