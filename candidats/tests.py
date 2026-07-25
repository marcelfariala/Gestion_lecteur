from datetime import date

from django.contrib.auth import authenticate
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from comptes.models import Role, Utilisateur
from comptes.permissions import possede_acces
from lecteurs.models import Lecteur
from notifications.models import Notification
from .forms import InscriptionCandidatForm
from .models import Candidat


class InscriptionCandidatFormTests(TestCase):
    def test_lettre_requise_pour_un_ancien_lecteur(self):
        form = InscriptionCandidatForm(
            data={
                "nom": "Mbuyi",
                "post_nom": "K.",
                "prenom": "Paul",
                "sexe": "M",
                "date_naissance": "1990-01-01",
                "lieu_naissance": "Kinshasa",
                "profession": "Enseignant",
                "adresse": "Kinshasa",
                "telephone": "0800000000",
                "email": "paul@example.com",
                "numero_bapteme": "BAP-1",
                "deja_lecteur": True,
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("lettre_confirmation", form.fields)
        self.assertIn("lettre_confirmation", form.errors)

    def test_depot_cree_un_compte_actif_lie_au_candidat(self):
        response = self.client.post(
            reverse("inscription_candidat"),
            {
                "nom": "Kalala",
                "post_nom": "Kabongo",
                "prenom": "Jean Bosco",
                "sexe": "M",
                "date_naissance": "1995-05-10",
                "lieu_naissance": "Kinshasa",
                "profession": "Enseignant",
                "adresse": "Kinshasa",
                "telephone": "0812345678",
                "email": "jean.bosco@example.com",
                "numero_bapteme": "BAP-2026-001",
                "username": "jean-bosco",
                "password1": "MotDePasseSolide!2026",
                "password2": "MotDePasseSolide!2026",
            },
        )

        self.assertRedirects(response, reverse("login"))
        candidat = Candidat.objects.get(utilisateur__username="jean-bosco")
        utilisateur = candidat.utilisateur
        self.assertIsNotNone(utilisateur)
        self.assertTrue(utilisateur.is_active)
        self.assertTrue(utilisateur.actif)
        self.assertTrue(utilisateur.check_password("MotDePasseSolide!2026"))
        self.assertEqual(utilisateur.role.nom_role, Role.Nom.LECTEUR)
        self.assertFalse(possede_acces(utilisateur, "messes"))
        self.assertIsNotNone(
            authenticate(username="jean-bosco", password="MotDePasseSolide!2026")
        )
        self.client.force_login(utilisateur)
        self.assertRedirects(
            self.client.get(reverse("dashboard")),
            reverse("espace_candidat"),
        )
        espace = self.client.get(reverse("espace_candidat"))
        self.assertContains(espace, "Mes étapes de candidature")

        for url_name in (
            "mes_programmations",
            "mes_presences",
            "mes_cotisations",
        ):
            self.assertRedirects(
                self.client.get(reverse(url_name)),
                reverse("espace_candidat"),
            )

        document = SimpleUploadedFile(
            "bapteme.pdf",
            b"Document de bapteme",
            content_type="application/pdf",
        )
        dossier = self.client.post(
            reverse("dossier_candidat"),
            {"carte_bapteme": document},
        )
        self.assertRedirects(dossier, reverse("dossier_candidat"))
        candidat.refresh_from_db()
        self.assertTrue(candidat.carte_bapteme.name.startswith("documents/bapteme/"))

        profil = self.client.post(
            reverse("profil_candidat"),
            {
                "nom": "Kalala",
                "post_nom": "Kabongo",
                "prenom": "Jean Bosco",
                "sexe": "M",
                "date_naissance": "1995-05-10",
                "lieu_naissance": "Kinshasa",
                "profession": "Enseignant",
                "adresse": "Limete, Kinshasa",
                "telephone": "0899999999",
                "email": "jean.bosco.modifie@example.com",
            },
        )
        self.assertRedirects(profil, reverse("profil_candidat"))
        candidat.refresh_from_db()
        utilisateur.refresh_from_db()
        self.assertEqual(candidat.adresse, "Limete, Kinshasa")
        self.assertEqual(utilisateur.adresse, candidat.adresse)
        self.assertEqual(utilisateur.email, candidat.email)

        Notification.objects.create(
            utilisateur=utilisateur,
            titre="Étude du dossier",
            message="Votre candidature est en cours d’étude.",
        )
        notifications = self.client.get(reverse("liste_notifications"))
        self.assertContains(notifications, "Mes notifications")
        self.assertContains(notifications, "Étude du dossier")
        self.assertTrue(
            Notification.objects.get(utilisateur=utilisateur).lu,
        )


class AdmissionCandidatTests(TestCase):
    def test_parcours_complet_candidat_conserve_et_active_le_meme_compte(self):
        role_president, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.PRESIDENT,
        )
        role_formateur, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.FORMATEUR,
        )
        president = Utilisateur.objects.create_user(
            username="president-parcours-complet",
            password="MotDePasseTest!2026",
            role=role_president,
        )
        formateur = Utilisateur.objects.create_user(
            username="formateur-parcours-complet",
            password="MotDePasseTest!2026",
            role=role_formateur,
        )

        depot = self.client.post(
            reverse("inscription_candidat"),
            {
                "nom": "Ilunga",
                "post_nom": "Kabasele",
                "prenom": "David",
                "sexe": "M",
                "date_naissance": "1999-04-02",
                "lieu_naissance": "Kinshasa",
                "profession": "Étudiant",
                "adresse": "Kinshasa",
                "telephone": "0800000015",
                "email": "david.ilunga@example.com",
                "numero_bapteme": "BAP-PARCOURS-001",
                "username": "david-ilunga",
                "password1": "MotDePasseSolide!2026",
                "password2": "MotDePasseSolide!2026",
            },
        )
        self.assertRedirects(depot, reverse("login"))

        candidat = Candidat.objects.get(utilisateur__username="david-ilunga")
        compte = candidat.utilisateur
        self.assertEqual(candidat.statut, "ATTENTE")
        self.assertTrue(compte.is_active)

        self.client.force_login(president)
        formation = self.client.post(
            reverse("valider_pour_formation", args=[candidat.pk]),
        )
        self.assertRedirects(formation, reverse("detail_candidat", args=[candidat.pk]))

        self.client.force_login(formateur)
        liberation = self.client.post(
            reverse("liberer_apres_formation", args=[candidat.pk]),
        )
        self.assertRedirects(liberation, reverse("candidats_en_formation"))
        candidat.refresh_from_db()
        self.assertEqual(candidat.statut, "ADMIS")

        self.client.force_login(president)
        transformation = self.client.post(
            reverse("transformer_en_lecteur", args=[candidat.pk]),
            {
                "date_admission": "2026-07-23",
                "date_integration": "2026-07-23",
                "niveau": "DEBUTANT",
                "statut": "ACTIF",
                "remarque": "",
            },
        )
        self.assertRedirects(transformation, reverse("liste_lecteurs"))

        lecteur = Lecteur.objects.get(candidat=candidat)
        compte.refresh_from_db()
        self.assertEqual(lecteur.utilisateur, compte)
        self.assertTrue(compte.is_active)
        self.assertTrue(compte.actif)
        self.assertIsNotNone(
            authenticate(
                username="david-ilunga",
                password="MotDePasseSolide!2026",
            )
        )

    def test_transformation_active_le_compte_choisi_au_depot(self):
        role_president, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.PRESIDENT,
        )
        president = Utilisateur.objects.create_user(
            username="president-compte-candidat",
            password="mot-de-passe-test",
            role=role_president,
        )
        role_lecteur, _ = Role.objects.get_or_create(nom_role=Role.Nom.LECTEUR)
        compte_candidat = Utilisateur.objects.create_user(
            username="candidat-avec-compte",
            password="MotDePasseSolide!2026",
            role=role_lecteur,
            is_active=False,
            actif=False,
        )
        candidat = Candidat.objects.create(
            nom="Mbuyi",
            post_nom="K.",
            prenom="Paul",
            sexe="M",
            date_naissance=date(1990, 1, 1),
            lieu_naissance="Kinshasa",
            profession="Enseignant",
            adresse="Kinshasa",
            telephone="0800000000",
            numero_bapteme="BAP-1",
            statut="ADMIS",
            utilisateur=compte_candidat,
        )
        self.client.force_login(president)

        response = self.client.post(
            reverse("transformer_en_lecteur", args=[candidat.pk]),
            {
                "date_admission": "2026-07-22",
                "date_integration": "2026-07-22",
                "niveau": "DEBUTANT",
                "statut": "ACTIF",
                "remarque": "",
            },
        )

        self.assertRedirects(response, reverse("liste_lecteurs"))
        lecteur = Lecteur.objects.get(candidat=candidat)
        compte_candidat.refresh_from_db()
        self.assertEqual(lecteur.utilisateur, compte_candidat)
        self.assertTrue(compte_candidat.is_active)
        self.assertTrue(compte_candidat.actif)
        self.assertIsNotNone(
            authenticate(
                username="candidat-avec-compte",
                password="MotDePasseSolide!2026",
            )
        )

    def test_responsable_formation_ne_valide_pas_un_candidat_pour_la_formation(self):
        role, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.FORMATEUR
        )
        responsable = Utilisateur.objects.create_user(
            username="formation-validation",
            password="mot-de-passe-test",
            role=role,
        )
        candidat = Candidat.objects.create(
            nom="Mbuyi",
            post_nom="K.",
            prenom="Paul",
            sexe="M",
            date_naissance=date(1990, 1, 1),
            lieu_naissance="Kinshasa",
            profession="Enseignant",
            adresse="Kinshasa",
            telephone="0800000000",
            numero_bapteme="BAP-1",
            statut="ATTENTE",
        )
        self.client.force_login(responsable)

        response = self.client.post(
            reverse("valider_pour_formation", args=[candidat.pk])
        )

        self.assertRedirects(response, reverse("dashboard"))
        candidat.refresh_from_db()
        self.assertEqual(candidat.statut, "ATTENTE")

    def test_president_valide_un_candidat_pour_la_formation(self):
        role, _ = Role.objects.get_or_create(nom_role=Role.Nom.PRESIDENT)
        president = Utilisateur.objects.create_user(
            username="president-validation",
            password="mot-de-passe-test",
            role=role,
        )
        candidat = Candidat.objects.create(
            nom="Mbuyi",
            post_nom="K.",
            prenom="Paul",
            sexe="M",
            date_naissance=date(1990, 1, 1),
            lieu_naissance="Kinshasa",
            profession="Enseignant",
            adresse="Kinshasa",
            telephone="0800000000",
            numero_bapteme="BAP-1",
            statut="ATTENTE",
        )
        self.client.force_login(president)

        response = self.client.post(
            reverse("valider_pour_formation", args=[candidat.pk])
        )

        self.assertRedirects(
            response,
            reverse("detail_candidat", args=[candidat.pk]),
        )
        candidat.refresh_from_db()
        self.assertEqual(candidat.statut, "FORMATION")

    def test_secretaire_valide_un_candidat_pour_la_formation(self):
        role, _ = Role.objects.get_or_create(nom_role=Role.Nom.SECRETAIRE)
        secretaire = Utilisateur.objects.create_user(
            username="secretaire-validation",
            password="mot-de-passe-test",
            role=role,
        )
        candidat = Candidat.objects.create(
            nom="Kasongo",
            post_nom="M.",
            prenom="Claire",
            sexe="F",
            date_naissance=date(1992, 2, 2),
            lieu_naissance="Kinshasa",
            profession="Infirmière",
            adresse="Kinshasa",
            telephone="0800000011",
            numero_bapteme="BAP-2",
            statut="ATTENTE",
        )
        self.client.force_login(secretaire)

        response = self.client.post(
            reverse("valider_pour_formation", args=[candidat.pk])
        )

        self.assertRedirects(
            response,
            reverse("detail_candidat", args=[candidat.pk]),
        )
        candidat.refresh_from_db()
        self.assertEqual(candidat.statut, "FORMATION")

    def test_secretaire_accepte_puis_refuse_avec_un_motif(self):
        role, _ = Role.objects.get_or_create(nom_role=Role.Nom.SECRETAIRE)
        secretaire = Utilisateur.objects.create_user(
            username="secretaire-traitement",
            password="mot-de-passe-test",
            role=role,
        )
        candidat = Candidat.objects.create(
            nom="Ngoma", post_nom="B.", prenom="David", sexe="M",
            date_naissance=date(1991, 3, 3), lieu_naissance="Kinshasa",
            profession="Commerçant", adresse="Kinshasa", telephone="0800000012",
            numero_bapteme="BAP-3", statut="ATTENTE",
        )
        self.client.force_login(secretaire)

        accepte = self.client.post(reverse("accepter_candidature", args=[candidat.pk]))
        self.assertRedirects(accepte, reverse("detail_candidat", args=[candidat.pk]))
        candidat.refresh_from_db()
        self.assertEqual(candidat.statut, "ACCEPTEE")

        refuse = self.client.post(reverse("refuser_candidature", args=[candidat.pk]), {
            "motif_refus": "Dossier incomplet.",
        })
        self.assertRedirects(refuse, reverse("detail_candidat", args=[candidat.pk]))
        candidat.refresh_from_db()
        self.assertEqual(candidat.statut, "REFUSE")
        self.assertEqual(candidat.motif_refus, "Dossier incomplet.")

    def test_responsable_formation_libere_un_candidat_apres_formation(self):
        role, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.FORMATEUR
        )
        responsable = Utilisateur.objects.create_user(
            username="formation",
            password="mot-de-passe-test",
            role=role,
        )
        candidat = Candidat.objects.create(
            nom="Mbuyi",
            post_nom="K.",
            prenom="Paul",
            sexe="M",
            date_naissance=date(1990, 1, 1),
            lieu_naissance="Kinshasa",
            profession="Enseignant",
            adresse="Kinshasa",
            telephone="0800000000",
            numero_bapteme="BAP-1",
            statut="FORMATION",
        )
        self.client.force_login(responsable)

        page = self.client.get(reverse("candidats_en_formation"))
        self.assertContains(page, "Mbuyi K. Paul")
        self.assertContains(page, "Libérer")
        page = self.client.get(reverse("liste_candidats"))
        self.assertContains(page, "Terminer la formation")

        response = self.client.post(
            reverse("liberer_apres_formation", args=[candidat.pk]),
        )

        self.assertRedirects(response, reverse("candidats_en_formation"))
        self.assertFalse(Lecteur.objects.filter(candidat=candidat).exists())
        candidat.refresh_from_db()
        self.assertEqual(candidat.statut, "ADMIS")
        self.assertFalse(candidat.deja_lecteur)
        response = self.client.post(
            reverse("transformer_en_lecteur", args=[candidat.pk]),
            {
                "date_admission": "2026-07-20",
                "date_integration": "2026-07-20",
                "niveau": "DEBUTANT",
                "statut": "ACTIF",
                "remarque": "",
            },
        )
        self.assertRedirects(response, reverse("dashboard"))

    def test_formateur_ne_peut_pas_ajouter_ou_modifier_un_candidat(self):
        role, _ = Role.objects.get_or_create(nom_role=Role.Nom.FORMATEUR)
        formateur = Utilisateur.objects.create_user(
            username="formateur-acces-candidats",
            password="mot-de-passe-test",
            role=role,
        )
        candidat_en_formation = Candidat.objects.create(
            nom="Suivi", post_nom="Formation", prenom="Marie", sexe="F",
            date_naissance=date(1990, 1, 1), lieu_naissance="Kinshasa",
            profession="Enseignante", adresse="Kinshasa", telephone="0800000011",
            numero_bapteme="BAP-SUIVI", statut="FORMATION",
        )
        candidat_en_attente = Candidat.objects.create(
            nom="Hors", post_nom="Perimetre", prenom="Paul", sexe="M",
            date_naissance=date(1990, 1, 1), lieu_naissance="Kinshasa",
            profession="Étudiant", adresse="Kinshasa", telephone="0800000012",
            numero_bapteme="BAP-HORS", statut="ATTENTE",
        )
        self.client.force_login(formateur)

        liste = self.client.get(reverse("liste_candidats"))
        self.assertContains(liste, str(candidat_en_formation))
        self.assertNotContains(liste, str(candidat_en_attente))
        self.assertNotContains(liste, "Ajouter un candidat")
        self.assertRedirects(self.client.get(reverse("ajouter_candidat")), reverse("dashboard"))
        self.assertRedirects(
            self.client.get(reverse("modifier_candidat", args=[candidat_en_formation.pk])),
            reverse("dashboard"),
        )
        dossier = self.client.get(reverse("detail_candidat", args=[candidat_en_formation.pk]))
        self.assertEqual(dossier.status_code, 200)
        self.assertNotContains(dossier, "Modifier")
        self.assertRedirects(
            self.client.get(reverse("detail_candidat", args=[candidat_en_attente.pk])),
            reverse("candidats_en_formation"),
        )
