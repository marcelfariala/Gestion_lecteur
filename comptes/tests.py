from datetime import time
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from candidats.models import Candidat
from cotisations.models import Cotisation
from formations.models import Formation
from formations.forms import FormationForm
from evaluation.forms import EvaluationForm
from lecteurs.models import InscriptionLecteur, Lecteur
from messes.models import Affectation, Messe
from reunions.models import Presence, Reunion

from .models import Role, Utilisateur
from .permissions import peut_gerer_utilisateurs, possede_acces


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
            numero_bapteme="BAP-LIBERE", statut="ADMIS",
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
            statut="ADMIS",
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
        self.assertEqual(utilisateur.role.nom_role, Role.Nom.LECTEUR)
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
        self.assertFalse(utilisateur.is_active)
        self.assertFalse(utilisateur.actif)
        self.assertEqual(utilisateur.role.nom_role, Role.Nom.LECTEUR)

        self.client.force_login(self.administrateur)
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
        utilisateur.refresh_from_db()
        self.assertTrue(utilisateur.is_active)
        self.assertTrue(utilisateur.actif)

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
        self.assertContains(response, "Tableau de bord · Lecteur")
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
        president = Utilisateur.objects.create_user(
            username="president-aussi-lecteur",
            password="MotDePasseTest!2026",
            role=role_president,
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
        self.assertEqual(president.role, role_president)
        self.assertContains(tableau_administratif, "Mon espace Lecteur")
        self.assertEqual(espace_lecteur.status_code, 200)
        self.assertContains(espace_lecteur, fiche_lecteur.numero_lecteur)
        self.assertContains(espace_lecteur, "Statut dans le groupe")
        self.assertContains(espace_lecteur, "Actif")
        self.assertContains(espace_lecteur, "Tableau de bord · Espace Lecteur")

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
        role_secretaire = Role.objects.get(nom_role=Role.Nom.SECRETAIRE)
        president = Utilisateur.objects.create_user(
            username="president-test",
            password="MotDePasseTest!2026",
            first_name="Président",
            last_name="Test",
            role=role_president,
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
            {"role": role_president.pk},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "déjà le rôle Président")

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

    def test_archive_lecteur_inexistante_redirige_vers_la_liste(self):
        self.client.force_login(self.administrateur)

        self.assertRedirects(
            self.client.get(reverse("archives_lecteur", args=[9999])),
            reverse("liste_lecteurs"),
        )

    def test_candidat_admis_devient_lecteur_et_quitte_la_liste(self):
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
            statut="ADMIS",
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

    def test_deconnexion_detruit_session_et_empeche_retour_dashboard(self):
        self.client.force_login(self.administrateur)

        dashboard = self.client.get(reverse("dashboard"))
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn("no-store", dashboard["Cache-Control"])

        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)

        page_connexion = self.client.get(reverse("login"))
        self.assertEqual(page_connexion.status_code, 200)
        self.assertIn("no-store", page_connexion["Cache-Control"])
        self.assertNotContains(page_connexion, self.administrateur.username)

        self.assertRedirects(
            self.client.get(reverse("dashboard")),
            f"{reverse('login')}?next={reverse('dashboard')}",
        )

    def test_acces_a_la_page_connexion_deconnecte_un_utilisateur_actif(self):
        self.client.force_login(self.administrateur)

        response = self.client.get(reverse("login"))

        self.assertRedirects(response, reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)
        page_connexion = self.client.get(reverse("login"))
        self.assertEqual(page_connexion.status_code, 200)
        self.assertNotContains(page_connexion, self.administrateur.username)
