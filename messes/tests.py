from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from candidats.models import Candidat
from comptes.models import Role, Utilisateur
from comptes.permissions import possede_acces
from lecteurs.models import Lecteur
from notifications.models import Notification

from .models import (
    Affectation,
    CalendrierLiturgique,
    CelebrationLiturgique,
    CouleurLiturgique,
    DisponibiliteLecteur,
    HistoriqueMesse,
    LectureLiturgique,
    Messe,
    RemplacementMesse,
    TempsLiturgique,
)


class ProgrammeHebdomadaireTests(TestCase):
    def setUp(self):
        self.administrateur = Utilisateur.objects.create_user(
            username="admin-messes-test",
            password="MotDePasseTest!2026",
            post_nom="Test",
            sexe="M",
            telephone="0000000004",
            adresse="Adresse de test",
            is_staff=True,
        )

    def creer_lecteur(self, indice):
        candidat = Candidat.objects.create(
            nom=f"Lecteur{indice}",
            post_nom="Test",
            prenom="Messe",
            sexe="M",
            date_naissance="1990-01-01",
            lieu_naissance="Kinshasa",
            profession="Lecteur",
            adresse="Kinshasa",
            telephone=f"0800000{indice:03d}",
            numero_bapteme=f"BAP-{indice}",
            statut="ADMIS",
        )
        return Lecteur.objects.create(
            candidat=candidat,
            numero_lecteur=f"LECT-{indice:04d}",
            date_admission="2020-01-01",
            date_integration="2020-01-01",
            niveau="CONFIRME",
            statut="ACTIF",
        )

    def test_generation_d_une_semaine_complete(self):
        self.client.force_login(self.administrateur)

        response = self.client.post(
            reverse("generer_programme_hebdomadaire"),
            {
                "date_lundi": "2026-01-05",
                "lieu": "Cathédrale Notre-Dame du Congo",
                "fin_samedi_soir": "19:30",
                "fin_dimanche_0630": "08:30",
                "fin_dimanche_0900": "10:30",
                "fin_dimanche_1100": "12:30",
                "fin_dimanche_1830": "20:00",
            },
        )

        self.assertRedirects(response, reverse("liste_messes"))
        self.assertEqual(Messe.objects.count(), 11)
        self.assertEqual(
            Messe.objects.filter(date_messe="2026-01-11").count(),
            4,
        )
        self.assertTrue(
            Messe.objects.filter(
                date_messe="2026-01-10",
                heure_debut="18:00",
            ).exists()
        )
        self.assertEqual(
            Messe.objects.filter(type_messe=Messe.Type.SEMAINE).count(),
            6,
        )
        self.assertEqual(
            Messe.objects.filter(type_messe=Messe.Type.SEMAINE).first().nombre_lecteurs_requis,
            1,
        )
        self.assertEqual(
            Messe.objects.filter(type_messe=Messe.Type.DOMINICALE).count(),
            4,
        )

    def test_type_de_messe_applique_le_nombre_de_lecteurs(self):
        self.client.force_login(self.administrateur)

        response = self.client.post(
            reverse("ajouter_messe"),
            {
                "type_messe": Messe.Type.DOMINICALE,
                "date_messe": "2026-01-11",
                "heure_debut": "09:00",
                "heure_fin": "10:30",
                "nombre_lecteurs_requis": 1,
                "lieu": "Cathédrale",
                "description": "",
            },
        )

        messe = Messe.objects.get(date_messe="2026-01-11")
        self.assertRedirects(
            response,
            reverse("programmer_messe", args=[messe.pk]),
        )
        self.assertEqual(messe.nombre_lecteurs_requis, 3)

        messe_exceptionnelle = Messe.objects.create(
            type_messe=Messe.Type.SOLENNELLE,
            date_messe="2026-01-12",
            heure_debut="09:00",
            heure_fin="11:00",
            nombre_lecteurs_requis=5,
        )
        self.assertEqual(messe_exceptionnelle.nombre_lecteurs_requis, 5)

    def test_programmation_complete_empeche_un_lecteur_en_double(self):
        lecteurs = [self.creer_lecteur(indice) for indice in range(1, 4)]
        messe = Messe.objects.create(
            type_messe=Messe.Type.DOMINICALE,
            date_messe="2026-01-11",
            heure_debut="09:00",
            heure_fin="10:30",
        )
        self.client.force_login(self.administrateur)
        donnees = {
            "lecteur_poste_1": lecteurs[0].pk,
            "lecteur_poste_2": lecteurs[1].pk,
            "lecteur_poste_3": lecteurs[2].pk,
        }

        response = self.client.post(
            reverse("programmer_messe", args=[messe.pk]),
            donnees,
        )

        self.assertRedirects(response, reverse("liste_messes"))
        self.assertEqual(Affectation.objects.filter(messe=messe).count(), 3)

        autre_messe = Messe.objects.create(
            type_messe=Messe.Type.SAMEDI,
            date_messe="2026-01-17",
            heure_debut="18:00",
            heure_fin="19:30",
        )
        donnees_double = {
            "lecteur_poste_1": lecteurs[0].pk,
            "lecteur_poste_2": lecteurs[0].pk,
            "lecteur_poste_3": lecteurs[2].pk,
        }
        response = self.client.post(
            reverse("programmer_messe", args=[autre_messe.pk]),
            donnees_double,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ne peut pas occuper plusieurs postes")
        self.assertEqual(Affectation.objects.filter(messe=autre_messe).count(), 0)

    def test_programmation_d_une_celebration_exceptionnelle(self):
        lecteurs = [self.creer_lecteur(indice) for indice in range(1, 6)]
        messe = Messe.objects.create(
            type_messe=Messe.Type.SOLENNELLE,
            date_messe="2026-12-25",
            heure_debut="09:00",
            heure_fin="11:30",
            nombre_lecteurs_requis=5,
        )
        self.client.force_login(self.administrateur)

        response = self.client.post(
            reverse("programmer_messe", args=[messe.pk]),
            {
                f"lecteur_poste_{index}": lecteur.pk
                for index, lecteur in enumerate(lecteurs, start=1)
            },
        )

        self.assertRedirects(response, reverse("liste_messes"))
        affectations = Affectation.objects.filter(messe=messe).order_by("ordre")
        self.assertEqual(affectations.count(), 5)
        self.assertEqual(
            list(affectations.values_list("role_liturgique", flat=True)),
            [
                "ANNONCIATEUR",
                "PREMIERE_LECTURE",
                "DEUXIEME_LECTURE",
                "LECTEUR_SUPPLEMENTAIRE",
                "LECTEUR_SUPPLEMENTAIRE",
            ],
        )
        self.assertEqual(
            list(affectations.values_list("ordre", flat=True)),
            [1, 2, 3, 4, 5],
        )

    def test_lecteur_indisponible_absent_des_programmations(self):
        lecteur = self.creer_lecteur(1)
        messe = Messe.objects.create(
            type_messe=Messe.Type.SEMAINE,
            date_messe="2026-01-12",
            heure_debut="06:00",
            heure_fin="06:40",
        )
        DisponibiliteLecteur.objects.create(
            lecteur=lecteur,
            statut=DisponibiliteLecteur.Statut.INDISPONIBLE,
            date_debut="2026-01-12",
            date_fin="2026-01-12",
        )
        self.client.force_login(self.administrateur)

        response = self.client.get(reverse("programmer_messe", args=[messe.pk]))

        self.assertNotContains(response, "Lecteur1 Test Messe")

    def test_indisponibilite_propose_et_trace_un_remplacement(self):
        lecteur_initial = self.creer_lecteur(1)
        lecteur_remplacant = self.creer_lecteur(2)
        messe = Messe.objects.create(
            type_messe=Messe.Type.SEMAINE,
            date_messe="2026-12-10",
            heure_debut="06:00",
            heure_fin="06:40",
        )
        affectation = Affectation.objects.create(
            messe=messe,
            lecteur=lecteur_initial,
            role_liturgique="LECTEUR_UNIQUE",
        )
        disponibilite = DisponibiliteLecteur.objects.create(
            lecteur=lecteur_initial,
            statut=DisponibiliteLecteur.Statut.INDISPONIBLE,
            date_debut="2026-12-10",
            date_fin="2026-12-10",
        )
        remplacement = RemplacementMesse.objects.get(
            affectation=affectation,
            disponibilite=disponibilite,
        )
        self.client.force_login(self.administrateur)

        response = self.client.post(
            reverse("choisir_remplacant", args=[remplacement.pk]),
            {"lecteur_remplacant": lecteur_remplacant.pk},
        )

        self.assertRedirects(response, reverse("liste_remplacements"))
        affectation.refresh_from_db()
        remplacement.refresh_from_db()
        self.assertEqual(affectation.lecteur, lecteur_remplacant)
        self.assertEqual(remplacement.statut, RemplacementMesse.Statut.ACCEPTE)
        self.assertTrue(
            HistoriqueMesse.objects.filter(
                messe=messe,
                action=HistoriqueMesse.Action.REMPLACEMENT,
                lecteur_initial=lecteur_initial,
                lecteur_final=lecteur_remplacant,
                modifie_par=self.administrateur,
            ).exists()
        )

    def test_tableau_de_bord_affiche_les_indicateurs_des_messes(self):
        lecteur = self.creer_lecteur(1)
        aujourd_hui = timezone.localdate()
        messe = Messe.objects.create(
            type_messe=Messe.Type.SEMAINE,
            date_messe=aujourd_hui,
            heure_debut="06:00",
            heure_fin="06:40",
        )
        Affectation.objects.create(
            messe=messe,
            lecteur=lecteur,
            role_liturgique="LECTEUR_UNIQUE",
        )
        self.client.force_login(self.administrateur)

        response = self.client.get(reverse("tableau_bord_messes"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Accueil des messes")
        self.assertContains(response, "Lecteurs assignés")

    def test_classement_affiche_le_nom_du_lecteur_sans_matricule(self):
        lecteur = self.creer_lecteur(1)
        messe = Messe.objects.create(
            type_messe=Messe.Type.SEMAINE,
            date_messe="2026-01-12",
            heure_debut="06:00",
            heure_fin="06:40",
        )
        Affectation.objects.create(
            messe=messe,
            lecteur=lecteur,
            role_liturgique="LECTEUR_UNIQUE",
        )
        self.client.force_login(self.administrateur)

        response = self.client.get(
            reverse("liste_affectations"),
            {"mois": "2026-01"},
        )

        self.assertContains(response, "Lecteur1 Test Messe")
        self.assertNotContains(response, lecteur.numero_lecteur)

    def test_calendrier_filtre_les_messes_par_type(self):
        aujourd_hui = timezone.localdate()
        messe_semaine = Messe.objects.create(
            type_messe=Messe.Type.SEMAINE,
            date_messe=aujourd_hui,
            heure_debut="06:00",
            heure_fin="06:40",
        )
        Messe.objects.create(
            type_messe=Messe.Type.SOLENNELLE,
            date_messe=aujourd_hui,
            heure_debut="10:00",
            heure_fin="11:00",
            nombre_lecteurs_requis=4,
        )
        self.client.force_login(self.administrateur)

        response = self.client.get(
            reverse("calendrier_messes"),
            {
                "vue": "mois",
                "date_reference": aujourd_hui.isoformat(),
                "type_messe": Messe.Type.SEMAINE,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, messe_semaine.get_type_messe_display())
        self.assertNotContains(response, "10:00")

    def test_detail_messe_affiche_les_affectations_et_l_historique(self):
        lecteur = self.creer_lecteur(1)
        messe = Messe.objects.create(
            type_messe=Messe.Type.SEMAINE,
            date_messe="2026-12-20",
            heure_debut="06:00",
            heure_fin="06:40",
            lieu="Cathédrale",
        )
        affectation = Affectation.objects.create(
            messe=messe,
            lecteur=lecteur,
            role_liturgique="LECTEUR_UNIQUE",
        )
        self.client.force_login(self.administrateur)

        response = self.client.get(reverse("detail_messe", args=[messe.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Lecteurs affectés")
        self.assertContains(response, lecteur.candidat)
        self.assertContains(response, "Historique de cette messe")
        self.assertContains(response, "Retirer du programme")
        self.assertContains(
            response,
            f'{reverse("supprimer_affectation", args=[affectation.pk])}?retour=detail',
        )

    def test_retrait_depuis_la_fiche_revient_sur_la_messe(self):
        lecteur = self.creer_lecteur(1)
        messe = Messe.objects.create(
            type_messe=Messe.Type.SEMAINE,
            date_messe="2026-12-20",
            heure_debut="06:00",
            heure_fin="06:40",
        )
        affectation = Affectation.objects.create(
            messe=messe,
            lecteur=lecteur,
            role_liturgique="LECTEUR_UNIQUE",
        )
        self.client.force_login(self.administrateur)

        confirmation = self.client.get(
            reverse("supprimer_affectation", args=[affectation.pk]),
            {"retour": "detail"},
        )
        self.assertContains(confirmation, "Confirmer le retrait")

        response = self.client.post(
            reverse("supprimer_affectation", args=[affectation.pk]),
            {"retour_detail": "1"},
        )

        self.assertRedirects(response, reverse("detail_messe", args=[messe.pk]))
        self.assertFalse(Affectation.objects.filter(pk=affectation.pk).exists())

    def test_routes_de_gestion_des_messes_sont_accessibles_au_responsable(self):
        lecteur = self.creer_lecteur(1)
        messe = Messe.objects.create(
            type_messe=Messe.Type.SEMAINE,
            date_messe="2026-12-20",
            heure_debut="06:00",
            heure_fin="06:40",
            statut=Messe.Statut.PUBLIEE,
        )
        affectation = Affectation.objects.create(
            messe=messe,
            lecteur=lecteur,
            role_liturgique="LECTEUR_UNIQUE",
        )
        self.client.force_login(self.administrateur)

        urls = (
            reverse("tableau_bord_messes"),
            reverse("calendrier_messes"),
            reverse("liste_messes"),
            reverse("detail_messe", args=[messe.pk]),
            reverse("ajouter_messe"),
            reverse("programmer_messe", args=[messe.pk]),
            reverse("generer_programme_hebdomadaire"),
            reverse("liste_affectations"),
            reverse("ajouter_affectation"),
            reverse("modifier_affectation", args=[affectation.pk]),
            reverse("supprimer_affectation", args=[affectation.pk]),
            reverse("liste_disponibilites"),
            reverse("ajouter_disponibilite"),
            reverse("liste_remplacements"),
            reverse("historique_messes"),
        )

        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Menu principal")

    def test_lecteur_peut_consulter_mais_pas_modifier_les_messes(self):
        role_lecteur, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.LECTEUR,
        )
        utilisateur = Utilisateur.objects.create_user(
            username="lecteur-consultation",
            password="MotDePasseTest!2026",
            role=role_lecteur,
        )
        messe = Messe.objects.create(
            type_messe=Messe.Type.SEMAINE,
            date_messe="2026-12-20",
            heure_debut="06:00",
            heure_fin="06:40",
            statut=Messe.Statut.PUBLIEE,
        )
        self.client.force_login(utilisateur)

        self.assertEqual(
            self.client.get(reverse("detail_messe", args=[messe.pk])).status_code,
            200,
        )
        response = self.client.get(reverse("ajouter_messe"))
        self.assertRedirects(response, reverse("dashboard"))

    def test_tresorier_consulte_les_messes_sans_gestion(self):
        role, _ = Role.objects.get_or_create(nom_role=Role.Nom.TRESORIER)
        tresorier = Utilisateur.objects.create_user(
            username="tresorier-messes",
            password="MotDePasseTest!2026",
            role=role,
        )
        messe = Messe.objects.create(
            type_messe=Messe.Type.SEMAINE,
            date_messe="2026-12-20",
            heure_debut="06:00",
            heure_fin="06:40",
            statut=Messe.Statut.PUBLIEE,
        )
        self.client.force_login(tresorier)

        self.assertEqual(self.client.get(reverse("liste_messes")).status_code, 200)
        self.assertEqual(
            self.client.get(reverse("detail_messe", args=[messe.pk])).status_code,
            200,
        )
        response = self.client.get(reverse("ajouter_messe"))
        self.assertRedirects(response, reverse("dashboard"))

    def test_mes_programmations_affiche_les_affectations_du_tresorier(self):
        role, _ = Role.objects.get_or_create(nom_role=Role.Nom.TRESORIER)
        tresorier = Utilisateur.objects.create_user(
            username="tresorier-programmations",
            password="MotDePasseTest!2026",
            role=role,
        )
        lecteur = self.creer_lecteur(1)
        lecteur.utilisateur = tresorier
        lecteur.save(update_fields=["utilisateur"])
        messe = Messe.objects.create(
            type_messe=Messe.Type.DOMINICALE,
            date_messe="2026-12-20",
            heure_debut="09:00",
            heure_fin="10:30",
            statut=Messe.Statut.PUBLIEE,
        )
        Affectation.objects.create(
            messe=messe,
            lecteur=lecteur,
            role_liturgique="ANNONCIATEUR",
            ordre=1,
        )
        self.client.force_login(tresorier)

        response = self.client.get(
            reverse("mes_programmations"),
            {"mois": "2026-12"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mes programmations")
        self.assertContains(response, "Annonciateur")
        self.assertNotContains(response, "Modifier")


class SynchronisationLiturgiqueMesseTests(TestCase):
    def setUp(self):
        self.administrateur = Utilisateur.objects.create_user(
            username="admin-liturgie-test",
            password="MotDePasseTest!2026",
            post_nom="Liturgie",
            sexe="M",
            telephone="0000000099",
            adresse="Adresse de test",
            is_staff=True,
        )
        self.calendrier = CalendrierLiturgique.objects.create(
            annee_civile=2026,
            date_debut="2025-11-30",
            date_fin="2026-11-28",
            cycle_dimanche=CalendrierLiturgique.CycleDimanche.A,
            cycle_semaine=CalendrierLiturgique.CycleSemaine.II,
            statut=CalendrierLiturgique.Statut.ACTIF,
            source_donnees=(
                "Association épiscopale liturgique pour les pays "
                "francophones (AELF)"
            ),
            reference_source=(
                "https://www.aelf.org/2026-07-30/romain/messe"
            ),
        )
        self.temps = TempsLiturgique.objects.create(
            calendrier=self.calendrier,
            nom=TempsLiturgique.Nom.TEMPS_ORDINAIRE,
            couleur_liturgique=CouleurLiturgique.VERT,
            date_debut="2026-05-25",
            date_fin="2026-11-28",
        )
        self.celebration = CelebrationLiturgique.objects.create(
            calendrier=self.calendrier,
            temps_liturgique=self.temps,
            nom="Jeudi de la 17e semaine du Temps ordinaire",
            date="2026-07-30",
            type_celebration=CelebrationLiturgique.Type.FERIAL,
            rang_liturgique=CelebrationLiturgique.Rang.FERIE,
            couleur_liturgique=CouleurLiturgique.VERT,
            cycle=CelebrationLiturgique.Cycle.II,
        )
        self.lecture = LectureLiturgique.objects.create(
            celebration=self.celebration,
            type_lecture=LectureLiturgique.Type.PREMIERE_LECTURE,
            livre_biblique="Livre du prophète Jérémie",
            chapitre="18",
            versets="1-6",
            reference_biblique="Jr 18, 1-6",
            ordre=1,
        )
        self.evangile = LectureLiturgique.objects.create(
            celebration=self.celebration,
            type_lecture=LectureLiturgique.Type.EVANGILE,
            livre_biblique="Évangile de Jésus Christ selon saint Matthieu",
            chapitre="13",
            versets="47-53",
            reference_biblique="Mt 13, 47-53",
            ordre=4,
        )

    def creer_messe(self, date_messe, heure_debut="06:00"):
        return Messe.objects.create(
            type_messe=Messe.Type.SEMAINE,
            date_messe=date_messe,
            heure_debut=heure_debut,
            heure_fin="06:45" if heure_debut == "06:00" else "19:00",
            lieu="Cathédrale Notre-Dame du Congo",
        )

    def creer_lecteur_avec_compte(self, indice):
        role_lecteur, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.LECTEUR,
        )
        utilisateur = Utilisateur.objects.create_user(
            username=f"lecteur-confirmation-{indice}",
            password="MotDePasseTest!2026",
            role=role_lecteur,
            post_nom="Confirmation",
            sexe="M",
            telephone=f"0999000{indice:03d}",
            adresse="Kinshasa",
        )
        candidat = Candidat.objects.create(
            nom=f"Confirmation{indice}",
            post_nom="Lecteur",
            prenom="Test",
            sexe="M",
            date_naissance="1990-01-01",
            lieu_naissance="Kinshasa",
            profession="Lecteur",
            adresse="Kinshasa",
            telephone=f"0888000{indice:03d}",
            numero_bapteme=f"BAP-CONF-{indice}",
            statut="ADMIS",
        )
        lecteur = Lecteur.objects.create(
            candidat=candidat,
            utilisateur=utilisateur,
            numero_lecteur=f"LECT-CONF-{indice:03d}",
            date_admission="2020-01-01",
            date_integration="2020-01-01",
            niveau="CONFIRME",
            statut="ACTIF",
        )
        return lecteur, utilisateur

    def test_plusieurs_messes_reutilisent_les_lectures_de_la_meme_date(self):
        messe_matin = self.creer_messe("2026-07-30")
        messe_soir = self.creer_messe("2026-07-30", "18:00")

        self.assertEqual(
            messe_matin.celebration_liturgique,
            self.celebration,
        )
        self.assertEqual(
            messe_soir.celebration_liturgique,
            self.celebration,
        )
        self.assertTrue(messe_matin.lectures_chargees_automatiquement)
        self.assertEqual(
            list(messe_matin.lectures_liturgiques),
            [self.lecture, self.evangile],
        )

    def test_import_ulterieur_associe_les_messes_deja_creees(self):
        messe = self.creer_messe("2026-07-31")
        self.assertIsNone(messe.celebration_liturgique)

        celebration = CelebrationLiturgique.objects.create(
            calendrier=self.calendrier,
            temps_liturgique=self.temps,
            nom="Saint Ignace de Loyola, prêtre",
            date="2026-07-31",
            type_celebration=(
                CelebrationLiturgique.Type.MEMOIRE_OBLIGATOIRE
            ),
            rang_liturgique=CelebrationLiturgique.Rang.MEMOIRE,
            couleur_liturgique=CouleurLiturgique.BLANC,
            cycle=CelebrationLiturgique.Cycle.II,
        )

        messe.refresh_from_db()
        self.assertEqual(messe.celebration_liturgique, celebration)
        self.assertTrue(messe.lectures_chargees_automatiquement)

    def test_changement_de_date_retire_une_ancienne_celebration(self):
        messe = self.creer_messe("2026-07-30")

        messe.date_messe = "2026-08-01"
        messe.save(update_fields=["date_messe"])

        messe.refresh_from_db()
        self.assertIsNone(messe.celebration_liturgique)
        self.assertFalse(messe.lectures_chargees_automatiquement)

    def test_suppression_celebration_actualise_les_messes(self):
        messe = self.creer_messe("2026-07-30")

        self.celebration.delete()

        messe.refresh_from_db()
        self.assertIsNone(messe.celebration_liturgique)
        self.assertFalse(messe.lectures_chargees_automatiquement)

    def test_api_retourne_la_celebration_et_les_lectures(self):
        self.client.force_login(self.administrateur)

        response = self.client.get(
            reverse("informations_liturgiques_date"),
            {"date": "2026-07-30"},
        )

        self.assertEqual(response.status_code, 200)
        donnees = response.json()
        self.assertTrue(donnees["trouve"])
        self.assertEqual(
            donnees["celebration"]["nom"],
            self.celebration.nom,
        )
        self.assertEqual(
            donnees["celebration"]["temps_liturgique"],
            "Temps ordinaire",
        )
        self.assertEqual(
            donnees["lectures"][0]["reference_biblique"],
            "Jr 18, 1-6",
        )

    def test_api_indique_clairement_une_date_sans_donnees(self):
        self.client.force_login(self.administrateur)

        response = self.client.get(
            reverse("informations_liturgiques_date"),
            {"date": "2026-08-01"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["trouve"])

    def test_api_refuse_une_date_invalide(self):
        self.client.force_login(self.administrateur)

        response = self.client.get(
            reverse("informations_liturgiques_date"),
            {"date": "date-incorrecte"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["trouve"])

    def test_formulaire_charge_le_panneau_et_le_script_liturgiques(self):
        self.client.force_login(self.administrateur)

        response = self.client.get(reverse("ajouter_messe"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="app-liturgical-preview"')
        self.assertContains(response, "calendrier-liturgique.js")
        self.assertContains(
            response,
            reverse("informations_liturgiques_date"),
        )

    def test_detail_messe_affiche_le_dossier_liturgique_complet(self):
        messe = self.creer_messe("2026-07-30")
        self.client.force_login(self.administrateur)

        response = self.client.get(reverse("detail_messe", args=[messe.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.celebration.nom)
        self.assertContains(response, "Temps ordinaire")
        self.assertContains(response, "Jr 18, 1-6")
        self.assertContains(response, "Mt 13, 47-53")
        self.assertContains(response, "Source")
        self.assertContains(response, "AELF")

    def test_calendrier_affiche_resume_et_lien_vers_detail(self):
        messe = self.creer_messe("2026-07-30")
        self.client.force_login(self.administrateur)

        response = self.client.get(
            reverse("calendrier_messes"),
            {
                "vue": "mois",
                "date_reference": "2026-07-01",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.celebration.nom)
        self.assertContains(response, "Jr 18, 1-6")
        self.assertContains(response, "Mt 13, 47-53")
        self.assertContains(response, reverse("detail_messe", args=[messe.pk]))

    def test_calendrier_affiche_liturgie_avant_creation_d_une_messe(self):
        self.lecture.variante = LectureLiturgique.Variante.LONGUE
        self.lecture.save(update_fields=["variante"])
        LectureLiturgique.objects.create(
            celebration=self.celebration,
            type_lecture=LectureLiturgique.Type.PREMIERE_LECTURE,
            variante=LectureLiturgique.Variante.BREVE,
            livre_biblique="Livre du prophète Jérémie",
            reference_biblique="Jr 18, 1-3",
            ordre=2,
        )
        self.client.force_login(self.administrateur)

        response = self.client.get(
            reverse("calendrier_messes"),
            {"vue": "mois", "date_reference": "2026-07-01"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Liturgie du jour")
        self.assertContains(response, self.celebration.nom)
        self.assertContains(response, "Forme longue")
        self.assertContains(response, "Forme brève")
        self.assertContains(response, "Jr 18, 1-3")

    def test_programmation_lie_automatiquement_la_premiere_lecture(self):
        lecteur, _ = self.creer_lecteur_avec_compte(1)
        messe = self.creer_messe("2026-07-30")
        self.client.force_login(self.administrateur)

        response = self.client.post(
            reverse("programmer_messe", args=[messe.pk]),
            {"lecteur_poste_1": lecteur.pk},
        )

        self.assertRedirects(response, reverse("liste_messes"))
        affectation = Affectation.objects.get(messe=messe)
        self.assertEqual(affectation.lecture_liturgique, self.lecture)
        self.assertEqual(
            affectation.role_liturgique,
            "LECTEUR_UNIQUE",
        )

    def test_secretaire_choisit_la_forme_breve_ou_longue(self):
        lecteur, _ = self.creer_lecteur_avec_compte(8)
        self.lecture.variante = LectureLiturgique.Variante.LONGUE
        self.lecture.titre = "Lecture du livre du prophète Jérémie"
        self.lecture.save(update_fields=["variante", "titre"])
        lecture_breve = LectureLiturgique.objects.create(
            celebration=self.celebration,
            type_lecture=LectureLiturgique.Type.PREMIERE_LECTURE,
            variante=LectureLiturgique.Variante.BREVE,
            titre="Lecture brève du livre du prophète Jérémie",
            livre_biblique="Livre du prophète Jérémie",
            reference_biblique="Jr 18, 1-3",
            ordre=2,
        )
        messe = self.creer_messe("2026-07-30")
        self.client.force_login(self.administrateur)

        page = self.client.get(reverse("programmer_messe", args=[messe.pk]))

        self.assertContains(page, "Forme longue")
        self.assertContains(page, "Forme brève")
        self.assertContains(page, "niveau Confirmé")
        self.assertContains(page, "forme brève pour un débutant")

        response = self.client.post(
            reverse("programmer_messe", args=[messe.pk]),
            {
                "lecteur_poste_1": lecteur.pk,
                "lecture_poste_1": lecture_breve.pk,
            },
        )

        self.assertRedirects(response, reverse("liste_messes"))
        affectation = Affectation.objects.get(messe=messe)
        self.assertEqual(affectation.lecture_liturgique, lecture_breve)

    def test_lecteur_consulte_la_lecture_exactement_attribuee(self):
        lecteur, utilisateur = self.creer_lecteur_avec_compte(9)
        self.celebration.source_url = (
            "https://www.aelf.org/2026-07-30/romain/messe"
        )
        self.celebration.save(update_fields=["source_url"])
        self.lecture.variante = LectureLiturgique.Variante.BREVE
        self.lecture.titre = "Lecture brève du livre du prophète Jérémie"
        self.lecture.save(update_fields=["variante", "titre"])
        messe = self.creer_messe("2026-07-30")
        messe.statut = Messe.Statut.PUBLIEE
        messe.save(update_fields=["statut"])
        Affectation.objects.create(
            messe=messe,
            lecteur=lecteur,
            role_liturgique="LECTEUR_UNIQUE",
            ordre=1,
            lecture_liturgique=self.lecture,
        )
        self.client.force_login(utilisateur)

        response = self.client.get(
            reverse("mes_programmations"),
            {"mois": "2026-07"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Forme brève")
        self.assertContains(response, "Jr 18, 1-6")
        self.assertContains(
            response,
            "Lecture brève du livre du prophète Jérémie",
        )
        self.assertContains(response, "Lire le texte officiel")
        self.assertContains(response, self.celebration.source_url)
        notification = Notification.objects.get(utilisateur=utilisateur)
        self.assertIn("forme brève", notification.message)
        self.assertIn("Jr 18, 1-6", notification.message)

    def test_lecteur_confirme_personnellement_sa_disponibilite(self):
        lecteur, utilisateur = self.creer_lecteur_avec_compte(2)
        messe = self.creer_messe("2026-12-20")
        messe.statut = Messe.Statut.PUBLIEE
        messe.save(update_fields=["statut"])
        affectation = Affectation.objects.create(
            messe=messe,
            lecteur=lecteur,
            role_liturgique="LECTEUR_UNIQUE",
            ordre=1,
        )
        self.client.force_login(utilisateur)

        response = self.client.post(
            reverse("confirmer_affectation", args=[affectation.pk])
        )

        self.assertRedirects(
            response,
            f"{reverse('mes_programmations')}?mois=2026-12",
        )
        affectation.refresh_from_db()
        self.assertTrue(affectation.confirme)
        self.assertIsNotNone(affectation.confirme_le)
        self.assertTrue(
            HistoriqueMesse.objects.filter(
                affectation=affectation,
                action=HistoriqueMesse.Action.CONFIRMATION,
                modifie_par=utilisateur,
            ).exists()
        )

    def test_lecteur_ne_peut_pas_confirmer_affectation_d_un_autre(self):
        lecteur, _ = self.creer_lecteur_avec_compte(3)
        autre_lecteur, autre_utilisateur = self.creer_lecteur_avec_compte(4)
        messe = self.creer_messe("2026-12-20")
        affectation = Affectation.objects.create(
            messe=messe,
            lecteur=lecteur,
            role_liturgique="LECTEUR_UNIQUE",
            ordre=1,
        )
        self.client.force_login(autre_utilisateur)

        response = self.client.post(
            reverse("confirmer_affectation", args=[affectation.pk])
        )

        self.assertEqual(response.status_code, 404)
        affectation.refresh_from_db()
        self.assertFalse(affectation.confirme)
        self.assertNotEqual(lecteur, autre_lecteur)

    def test_confirmation_exige_une_requete_post(self):
        lecteur, utilisateur = self.creer_lecteur_avec_compte(5)
        messe = self.creer_messe("2026-12-20")
        affectation = Affectation.objects.create(
            messe=messe,
            lecteur=lecteur,
            role_liturgique="LECTEUR_UNIQUE",
            ordre=1,
        )
        self.client.force_login(utilisateur)

        response = self.client.get(
            reverse("confirmer_affectation", args=[affectation.pk])
        )

        self.assertEqual(response.status_code, 405)

    def test_changement_horaire_reinitialise_la_confirmation(self):
        lecteur, utilisateur = self.creer_lecteur_avec_compte(6)
        messe = self.creer_messe("2026-12-20")
        affectation = Affectation.objects.create(
            messe=messe,
            lecteur=lecteur,
            role_liturgique="LECTEUR_UNIQUE",
            ordre=1,
            confirme=True,
            confirme_le=timezone.now(),
        )

        messe.heure_debut = "07:00"
        messe.heure_fin = "07:45"
        messe.save(update_fields=["heure_debut", "heure_fin"])

        affectation.refresh_from_db()
        self.assertFalse(affectation.confirme)
        self.assertIsNone(affectation.confirme_le)
        self.assertIsNotNone(utilisateur)

    def test_espace_lecteur_affiche_action_de_confirmation(self):
        lecteur, utilisateur = self.creer_lecteur_avec_compte(7)
        messe = self.creer_messe("2026-12-20")
        messe.statut = Messe.Statut.PUBLIEE
        messe.save(update_fields=["statut"])
        Affectation.objects.create(
            messe=messe,
            lecteur=lecteur,
            role_liturgique="LECTEUR_UNIQUE",
            ordre=1,
        )
        self.client.force_login(utilisateur)

        response = self.client.get(
            reverse("mes_programmations"),
            {"mois": "2026-12"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Confirmer ma disponibilité")


class PublicationMesseTests(TestCase):
    def setUp(self):
        role_president, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.PRESIDENT,
        )
        role_secretaire, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.SECRETAIRE,
        )
        role_lecteur, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.LECTEUR,
        )
        self.president = Utilisateur.objects.create_user(
            username="president-publication-test",
            password="MotDePasseTest!2026",
            role=role_president,
        )
        self.secretaire = Utilisateur.objects.create_user(
            username="secretaire-publication-test",
            password="MotDePasseTest!2026",
            role=role_secretaire,
        )
        self.utilisateur_lecteur = Utilisateur.objects.create_user(
            username="lecteur-publication-test",
            password="MotDePasseTest!2026",
            role=role_lecteur,
        )

    def creer_messe(self, nom, statut=Messe.Statut.BROUILLON):
        return Messe.objects.create(
            nom=nom,
            type_messe=Messe.Type.SEMAINE,
            date_messe="2026-12-20",
            heure_debut="06:00",
            heure_fin="06:40",
            lieu="Cathédrale",
            statut=statut,
        )

    def creer_lecteur(self):
        candidat = Candidat.objects.create(
            nom="Publication",
            post_nom="Lecteur",
            prenom="Test",
            sexe="M",
            date_naissance="1990-01-01",
            lieu_naissance="Kinshasa",
            profession="Lecteur",
            adresse="Kinshasa",
            telephone="0811111199",
            numero_bapteme="BAP-PUBLICATION",
            statut="ADMIS",
        )
        return Lecteur.objects.create(
            candidat=candidat,
            utilisateur=self.utilisateur_lecteur,
            numero_lecteur="LECT-PUBLICATION",
            date_admission="2020-01-01",
            date_integration="2020-01-01",
            niveau="CONFIRME",
            statut="ACTIF",
        )

    def test_droits_separent_preparation_et_publication(self):
        self.assertTrue(possede_acces(self.secretaire, "gestion_messes"))
        self.assertFalse(
            possede_acces(self.secretaire, "validation_messes")
        )
        self.assertFalse(
            possede_acces(self.secretaire, "publication_messes")
        )
        self.assertTrue(possede_acces(self.president, "gestion_messes"))
        self.assertTrue(
            possede_acces(self.president, "validation_messes")
        )
        self.assertTrue(
            possede_acces(self.president, "publication_messes")
        )

    def test_secretaire_ne_peut_ni_valider_ni_publier(self):
        messe = self.creer_messe("Brouillon secrétaire")
        self.client.force_login(self.secretaire)

        reponse_validation = self.client.post(
            reverse("valider_messe", args=[messe.pk])
        )
        reponse_publication = self.client.post(
            reverse("publier_messe", args=[messe.pk])
        )

        self.assertRedirects(reponse_validation, reverse("dashboard"))
        self.assertRedirects(reponse_publication, reverse("dashboard"))
        messe.refresh_from_db()
        self.assertEqual(messe.statut, Messe.Statut.BROUILLON)

    def test_president_valide_et_publie_automatiquement_le_programme(self):
        messe = self.creer_messe("Programme président")
        self.client.force_login(self.president)

        response = self.client.post(
            reverse("valider_messe", args=[messe.pk])
        )
        self.assertRedirects(
            response,
            reverse("detail_messe", args=[messe.pk]),
        )
        messe.refresh_from_db()
        self.assertEqual(messe.statut, Messe.Statut.PUBLIEE)

    def test_validation_et_publication_exigent_post(self):
        messe = self.creer_messe("Protection POST")
        self.client.force_login(self.president)

        self.assertEqual(
            self.client.get(
                reverse("valider_messe", args=[messe.pk])
            ).status_code,
            405,
        )
        self.assertEqual(
            self.client.get(
                reverse("publier_messe", args=[messe.pk])
            ).status_code,
            405,
        )

    def test_lecteur_ne_voit_que_les_programmes_publies(self):
        brouillon = self.creer_messe("Messe confidentielle")
        publiee = Messe.objects.create(
            nom="Messe visible",
            type_messe=Messe.Type.SEMAINE,
            date_messe="2026-12-21",
            heure_debut="06:00",
            heure_fin="06:40",
            statut=Messe.Statut.PUBLIEE,
        )
        self.client.force_login(self.utilisateur_lecteur)

        response = self.client.get(reverse("liste_messes"))

        self.assertNotContains(response, brouillon.nom)
        self.assertContains(response, publiee.nom)
        self.assertEqual(
            self.client.get(
                reverse("detail_messe", args=[brouillon.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse("detail_messe", args=[publiee.pk])
            ).status_code,
            200,
        )

    def test_validation_automatique_publie_et_notifie_les_lecteurs(self):
        messe = self.creer_messe("Messe avec notification")
        lecteur = self.creer_lecteur()
        Affectation.objects.create(
            messe=messe,
            lecteur=lecteur,
            role_liturgique="LECTEUR_UNIQUE",
            ordre=1,
        )
        self.assertEqual(Notification.objects.count(), 0)
        self.client.force_login(self.president)

        self.client.post(reverse("valider_messe", args=[messe.pk]))

        self.assertEqual(
            Notification.objects.filter(
                utilisateur=self.utilisateur_lecteur,
                lu=False,
            ).count(),
            1,
        )

    def test_modification_d_un_programme_valide_le_replace_en_brouillon(self):
        messe = self.creer_messe(
            "Programme à corriger",
            statut=Messe.Statut.VALIDEE,
        )
        self.client.force_login(self.secretaire)

        response = self.client.post(
            reverse("modifier_messe", args=[messe.pk]),
            {
                "type_messe": Messe.Type.SEMAINE,
                "date_messe": "2026-12-20",
                "heure_debut": "06:00",
                "heure_fin": "06:40",
                "nombre_lecteurs_requis": 1,
                "lieu": "Chapelle",
                "description": "",
            },
        )

        self.assertRedirects(
            response,
            reverse("detail_messe", args=[messe.pk]),
        )
        messe.refresh_from_db()
        self.assertEqual(messe.statut, Messe.Statut.BROUILLON)
        self.assertEqual(messe.lieu, "Chapelle")

    def test_secretaire_ne_modifie_pas_un_programme_deja_publie(self):
        messe = self.creer_messe(
            "Programme publié verrouillé",
            statut=Messe.Statut.PUBLIEE,
        )
        self.client.force_login(self.secretaire)

        response = self.client.get(
            reverse("modifier_messe", args=[messe.pk])
        )

        self.assertRedirects(
            response,
            reverse("detail_messe", args=[messe.pk]),
        )
        messe.refresh_from_db()
        self.assertEqual(messe.statut, Messe.Statut.PUBLIEE)
