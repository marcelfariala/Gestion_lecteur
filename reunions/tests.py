from datetime import date, time, timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from candidats.models import Candidat
from comptes.models import Role, Utilisateur
from lecteurs.models import Lecteur

from .models import Presence, Reunion


class FeuillePresenceTests(TestCase):
    def setUp(self):
        self.secretaire = Utilisateur.objects.create_user(
            username="secretaire-presences",
            password="MotDePasseTest!2026",
            role=Role.objects.get(nom_role=Role.Nom.SECRETAIRE),
        )
        candidat = Candidat.objects.create(
            nom="Mwamba",
            post_nom="A.",
            prenom="Alice",
            sexe="F",
            date_naissance=date(1995, 1, 1),
            lieu_naissance="Kinshasa",
            profession="Enseignante",
            adresse="Kinshasa",
            telephone="0800000090",
            numero_bapteme="BAP-PRES-01",
            statut="ADMIS",
        )
        self.lecteur = Lecteur.objects.create(
            candidat=candidat,
            numero_lecteur="LECT-PRES-01",
            date_admission=date(2020, 1, 1),
            date_integration=date(2020, 1, 1),
            niveau="CONFIRME",
            statut="ACTIF",
        )
        self.reunion = Reunion.objects.create(
            titre="Réunion générale",
            type_reunion="ORDINAIRE",
            date_reunion=timezone.localdate(),
            heure_debut=time(18, 0),
            heure_fin=time(20, 0),
            lieu="Salle paroissiale",
            ordre_du_jour="Organisation",
            statut="PREVUE",
        )

    def test_secretaire_enregistre_et_modifie_une_presence(self):
        self.client.force_login(self.secretaire)
        url = reverse("saisir_presences_reunion", args=[self.reunion.pk])

        response = self.client.post(url, {f"statut_{self.lecteur.pk}": "PRESENT"})
        self.assertRedirects(response, url)
        self.assertEqual(Presence.objects.get().statut_presence, "PRESENT")

        response = self.client.post(url, {f"statut_{self.lecteur.pk}": "EXCUSE"})
        self.assertRedirects(response, url)
        self.assertEqual(Presence.objects.count(), 1)
        self.assertEqual(Presence.objects.get().statut_presence, "EXCUSE")

    def test_programmation_ouvre_la_feuille_de_presence_de_la_reunion(self):
        self.client.force_login(self.secretaire)

        response = self.client.post(reverse("ajouter_reunion"), {
            "titre": "Reunion avec feuille",
            "type_reunion": "ORDINAIRE",
            "date_reunion": "2026-08-01",
            "heure_debut": "18:00",
            "heure_fin": "20:00",
            "lieu": "Salle paroissiale",
            "responsable": self.secretaire.pk,
            "statut": "PREVUE",
            "ordre_du_jour": "Organisation",
            "observation": "",
        })
        reunion = Reunion.objects.get(titre="Reunion avec feuille")

        self.assertRedirects(
            response,
            reverse("saisir_presences_reunion", args=[reunion.pk]),
        )
        feuille = self.client.get(
            reverse("saisir_presences_reunion", args=[reunion.pk]),
        )
        self.assertContains(feuille, "Lecteurs attendus")
        self.assertContains(feuille, str(self.lecteur.candidat))

    def test_reunion_terminee_verrouille_la_feuille(self):
        Presence.objects.create(
            reunion=self.reunion,
            lecteur=self.lecteur,
            statut_presence="PRESENT",
        )
        self.reunion.statut = "TERMINEE"
        self.reunion.save(update_fields=["statut"])
        self.client.force_login(self.secretaire)
        url = reverse("saisir_presences_reunion", args=[self.reunion.pk])

        response = self.client.post(url, {f"statut_{self.lecteur.pk}": "ABSENT"})

        self.assertRedirects(response, url)
        self.assertEqual(Presence.objects.get().statut_presence, "PRESENT")

    def test_reunion_passee_est_cloturee_et_sa_feuille_verrouillee(self):
        reunion_passee = Reunion.objects.create(
            titre="Reunion passee",
            type_reunion="ORDINAIRE",
            date_reunion=timezone.localdate() - timedelta(days=1),
            heure_debut=time(18, 0),
            heure_fin=time(20, 0),
            lieu="Salle paroissiale",
            ordre_du_jour="Organisation",
            statut="PREVUE",
        )
        self.client.force_login(self.secretaire)
        url = reverse("saisir_presences_reunion", args=[reunion_passee.pk])

        response = self.client.post(url, {
            f"statut_{self.lecteur.pk}": "PRESENT",
        })

        reunion_passee.refresh_from_db()
        self.assertRedirects(response, url)
        self.assertEqual(reunion_passee.statut, "TERMINEE")
        self.assertFalse(Presence.objects.filter(reunion=reunion_passee).exists())

    def test_filtre_statut_n_affiche_que_les_reunions_demandees(self):
        reunion_terminee = Reunion.objects.create(
            titre="Reunion terminee",
            type_reunion="ORDINAIRE",
            date_reunion=timezone.localdate(),
            heure_debut=time(18, 0),
            heure_fin=time(20, 0),
            lieu="Salle paroissiale",
            ordre_du_jour="Organisation",
            statut="TERMINEE",
        )
        self.client.force_login(self.secretaire)

        response = self.client.get(reverse("liste_reunions"), {
            "statut": "TERMINEE",
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["reunions"]), [reunion_terminee])
        self.assertContains(response, "Reunion terminee")
        self.assertNotContains(response, self.reunion.titre)

    def test_formulaire_individuel_refuse_une_reunion_terminee(self):
        self.reunion.statut = "TERMINEE"
        self.reunion.save(update_fields=["statut"])
        self.client.force_login(self.secretaire)

        response = self.client.post(reverse("ajouter_presence"), {
            "reunion": self.reunion.pk,
            "lecteur": self.lecteur.pk,
            "statut_presence": "PRESENT",
            "heure_arrivee": "",
            "observation": "",
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ne peuvent plus être modifiées")
        self.assertFalse(Presence.objects.exists())

    def test_lecteur_consulte_uniquement_ses_presences(self):
        role_lecteur = Role.objects.get(nom_role=Role.Nom.LECTEUR)
        utilisateur = Utilisateur.objects.create_user(
            username="lecteur-mes-presences",
            password="MotDePasseTest!2026",
            role=role_lecteur,
        )
        self.lecteur.utilisateur = utilisateur
        self.lecteur.save(update_fields=["utilisateur"])
        Presence.objects.create(
            reunion=self.reunion,
            lecteur=self.lecteur,
            statut_presence="PRESENT",
        )
        autre_candidat = Candidat.objects.create(
            nom="Autre",
            post_nom="Présence",
            prenom="Test",
            sexe="M",
            date_naissance=date(1990, 1, 1),
            lieu_naissance="Kinshasa",
            profession="Lecteur",
            adresse="Kinshasa",
            telephone="0800000091",
            numero_bapteme="BAP-PRES-02",
            statut="ADMIS",
        )
        autre_lecteur = Lecteur.objects.create(
            candidat=autre_candidat,
            numero_lecteur="LECT-PRES-02",
            date_admission=date(2020, 1, 1),
            date_integration=date(2020, 1, 1),
            niveau="CONFIRME",
            statut="ACTIF",
        )
        autre_reunion = Reunion.objects.create(
            titre="Réunion d’un autre lecteur",
            type_reunion="ORDINAIRE",
            date_reunion=date(2026, 7, 23),
            heure_debut=time(18, 0),
            heure_fin=time(20, 0),
            lieu="Salle paroissiale",
            ordre_du_jour="Organisation",
            statut="PREVUE",
        )
        Presence.objects.create(
            reunion=autre_reunion,
            lecteur=autre_lecteur,
            statut_presence="ABSENT",
        )
        self.client.force_login(utilisateur)

        response = self.client.get(reverse("mes_presences"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Réunion générale")
        self.assertNotContains(response, "Réunion d’un autre lecteur")
        self.assertNotContains(response, reverse("ajouter_presence"))
