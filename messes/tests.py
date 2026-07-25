from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from candidats.models import Candidat
from comptes.models import Role, Utilisateur
from lecteurs.models import Lecteur

from .models import (
    Affectation,
    DisponibiliteLecteur,
    HistoriqueMesse,
    Messe,
    RemplacementMesse,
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
        self.assertContains(response, "Tableau de bord des messes")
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
        Affectation.objects.create(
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

    def test_routes_de_gestion_des_messes_sont_accessibles_au_responsable(self):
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
