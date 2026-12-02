from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from candidats.models import Candidat
from comptes.models import Role, Utilisateur
from comptes.permissions import possede_acces
from lecteurs.models import Lecteur
from notifications.models import Notification

from .models import ReglementInterieur, Sanction


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class DisciplineModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        role_disciplinaire, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.DISCIPLINAIRE,
        )
        role_president, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.PRESIDENT,
        )
        role_lecteur, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.LECTEUR,
        )
        cls.disciplinaire = Utilisateur.objects.create_user(
            username="disciplinaire-modeles",
            password="MotDePasseTest!2026",
            role=role_disciplinaire,
        )
        cls.president = Utilisateur.objects.create_user(
            username="president-modeles",
            password="MotDePasseTest!2026",
            role=role_president,
        )
        cls.compte_lecteur = Utilisateur.objects.create_user(
            username="lecteur-modeles",
            password="MotDePasseTest!2026",
            role=role_lecteur,
        )
        candidat = Candidat.objects.create(
            nom="Kalala",
            post_nom="Test",
            prenom="Jean",
            sexe="M",
            date_naissance=date(2000, 1, 1),
            lieu_naissance="Kinshasa",
            profession="Étudiant",
            adresse="Gombe",
            telephone="+243810000001",
            email="jean.discipline@example.com",
            numero_bapteme="BAP-DISC-001",
            statut="ADMIS",
            deja_lecteur=True,
            enregistre_par=cls.disciplinaire,
            utilisateur=cls.compte_lecteur,
        )
        cls.lecteur = Lecteur.objects.create(
            candidat=candidat,
            utilisateur=cls.compte_lecteur,
            numero_lecteur="LECT-DISC-001",
            date_admission=date(2026, 1, 1),
            date_integration=date(2026, 1, 1),
        )
        cls.reglement = ReglementInterieur.objects.create(
            titre="Règlement général",
            version=1,
            contenu="Article 1. Respect des horaires.",
            statut=ReglementInterieur.Statut.PUBLIE,
            cree_par=cls.disciplinaire,
            publie_par=cls.disciplinaire,
            date_publication=timezone.now(),
        )

    def test_reglement_requiert_un_texte_ou_un_pdf(self):
        reglement = ReglementInterieur(
            titre="Règlement vide",
            cree_par=self.disciplinaire,
        )

        with self.assertRaises(ValidationError):
            reglement.full_clean()

    def test_titre_et_version_identifient_une_version_unique(self):
        doublon = ReglementInterieur(
            titre=self.reglement.titre,
            version=self.reglement.version,
            contenu="Autre contenu",
            cree_par=self.disciplinaire,
        )

        with self.assertRaises(ValidationError):
            doublon.full_clean()

    def test_avertissement_peut_etre_actif_sans_validation_presidentielle(self):
        sanction = Sanction(
            lecteur=self.lecteur,
            reglement=self.reglement,
            type_sanction=Sanction.Type.AVERTISSEMENT,
            motif="Retard répété",
            faits="Trois retards ont été constatés.",
            statut=Sanction.Statut.ACTIVE,
            decidee_par=self.disciplinaire,
        )

        sanction.full_clean()

    def test_suspension_exige_une_date_de_fin(self):
        sanction = Sanction(
            lecteur=self.lecteur,
            reglement=self.reglement,
            type_sanction=Sanction.Type.SUSPENSION,
            motif="Absences injustifiées",
            faits="Plusieurs absences ont été constatées.",
            statut=Sanction.Statut.EN_ATTENTE,
            decidee_par=self.disciplinaire,
        )

        with self.assertRaises(ValidationError) as contexte:
            sanction.full_clean()

        self.assertIn("date_fin", contexte.exception.message_dict)

    def test_suspension_active_exige_la_validation_du_president(self):
        sanction = Sanction(
            lecteur=self.lecteur,
            reglement=self.reglement,
            type_sanction=Sanction.Type.SUSPENSION,
            motif="Absences injustifiées",
            faits="Plusieurs absences ont été constatées.",
            date_fin=timezone.localdate() + timedelta(days=14),
            statut=Sanction.Statut.ACTIVE,
            decidee_par=self.disciplinaire,
        )

        with self.assertRaises(ValidationError) as contexte:
            sanction.full_clean()

        self.assertIn("statut", contexte.exception.message_dict)

        sanction.validee_par = self.president
        sanction.date_validation = timezone.now()
        sanction.full_clean()

    def test_permissions_disciplinaires_sont_separees(self):
        self.assertTrue(possede_acces(self.disciplinaire, "gestion_reglements"))
        self.assertTrue(possede_acces(self.disciplinaire, "gestion_sanctions"))
        self.assertFalse(possede_acces(self.disciplinaire, "validation_sanctions"))
        self.assertTrue(possede_acces(self.president, "validation_sanctions"))
        self.assertTrue(possede_acces(self.compte_lecteur, "consultation_reglements"))
        self.assertFalse(possede_acces(self.compte_lecteur, "sanctions"))

    def test_disciplinaire_cree_et_publie_un_reglement(self):
        self.client.force_login(self.disciplinaire)

        response = self.client.post(reverse("creer_reglement"), {
            "titre": "Règlement de ponctualité",
            "version": 1,
            "contenu": "Article 1. Tout lecteur respecte les horaires.",
            "action": "publier",
        })

        reglement = ReglementInterieur.objects.get(
            titre="Règlement de ponctualité",
        )
        self.assertRedirects(
            response,
            reverse("detail_reglement", args=(reglement.pk,)),
        )
        self.assertEqual(reglement.statut, ReglementInterieur.Statut.PUBLIE)
        self.assertEqual(reglement.publie_par, self.disciplinaire)

    def test_lecteur_consulte_un_reglement_sans_pouvoir_le_creer(self):
        self.client.force_login(self.compte_lecteur)

        liste = self.client.get(reverse("liste_reglements"))
        creation = self.client.get(reverse("creer_reglement"))

        self.assertEqual(liste.status_code, 200)
        self.assertContains(liste, self.reglement.titre)
        self.assertRedirects(creation, reverse("dashboard"))

    def test_formulaire_affiche_le_nom_complet_du_lecteur(self):
        self.client.force_login(self.disciplinaire)

        response = self.client.get(reverse("creer_sanction"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Kalala Test Jean")

    def test_disciplinaire_applique_un_avertissement_immediat(self):
        self.client.force_login(self.disciplinaire)

        response = self.client.post(reverse("creer_sanction"), {
            "lecteur": self.lecteur.pk,
            "reglement": self.reglement.pk,
            "article_reference": "Article 1",
            "type_sanction": Sanction.Type.AVERTISSEMENT,
            "motif": "Retard répété",
            "faits": "Trois retards ont été constatés.",
            "date_decision": timezone.localdate().isoformat(),
            "date_debut": timezone.localdate().isoformat(),
            "date_fin": "",
        })

        sanction = Sanction.objects.get(motif="Retard répété")
        self.assertRedirects(
            response,
            reverse("detail_sanction", args=(sanction.pk,)),
        )
        self.assertEqual(sanction.statut, Sanction.Statut.ACTIVE)
        self.assertEqual(
            sanction.evenements.get().action,
            sanction.evenements.model.Action.CREEE,
        )

    def test_disciplinaire_transmet_une_suspension_au_president(self):
        self.client.force_login(self.disciplinaire)

        response = self.client.post(reverse("creer_sanction"), {
            "lecteur": self.lecteur.pk,
            "reglement": self.reglement.pk,
            "article_reference": "Article 1",
            "type_sanction": Sanction.Type.SUSPENSION,
            "motif": "Absences injustifiées",
            "faits": "Plusieurs absences ont été constatées.",
            "date_decision": timezone.localdate().isoformat(),
            "date_debut": timezone.localdate().isoformat(),
            "date_fin": (timezone.localdate() + timedelta(days=14)).isoformat(),
        })

        sanction = Sanction.objects.get(motif="Absences injustifiées")
        self.assertRedirects(
            response,
            reverse("detail_sanction", args=(sanction.pk,)),
        )
        self.assertEqual(sanction.statut, Sanction.Statut.EN_ATTENTE)
        self.assertIsNone(sanction.validee_par)

    def _creer_suspension_en_attente(self, motif="Manquement grave"):
        return Sanction.objects.create(
            lecteur=self.lecteur,
            reglement=self.reglement,
            article_reference="Article 1",
            type_sanction=Sanction.Type.SUSPENSION,
            motif=motif,
            faits="Les faits ont été constatés et consignés.",
            date_fin=timezone.localdate() + timedelta(days=14),
            statut=Sanction.Statut.EN_ATTENTE,
            decidee_par=self.disciplinaire,
        )

    def test_president_valide_suspension_change_statut_et_notifie_cause(self):
        sanction = self._creer_suspension_en_attente("Absences répétées")
        self.client.force_login(self.president)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("valider_sanction", args=(sanction.pk,)),
                {"commentaire": "Décision confirmée après examen."},
            )

        sanction.refresh_from_db()
        self.lecteur.refresh_from_db()
        self.assertRedirects(
            response,
            reverse("detail_sanction", args=(sanction.pk,)),
        )
        self.assertEqual(sanction.statut, Sanction.Statut.ACTIVE)
        self.assertEqual(sanction.validee_par, self.president)
        self.assertEqual(self.lecteur.statut, "SUSPENDU")
        notification = Notification.objects.get(
            utilisateur=self.compte_lecteur,
            titre="Décision disciplinaire vous concernant",
        )
        self.assertIn("Absences répétées", notification.message)
        self.assertIn("Article 1", notification.message)

    def test_disciplinaire_ne_peut_pas_valider_sanction_grave(self):
        sanction = self._creer_suspension_en_attente()
        self.client.force_login(self.disciplinaire)

        response = self.client.post(
            reverse("valider_sanction", args=(sanction.pk,)),
        )

        sanction.refresh_from_db()
        self.assertRedirects(response, reverse("dashboard"))
        self.assertEqual(sanction.statut, Sanction.Statut.EN_ATTENTE)

    def test_rejet_presidentiel_est_motive_et_notifie_auteur(self):
        sanction = self._creer_suspension_en_attente()
        self.client.force_login(self.president)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("rejeter_sanction", args=(sanction.pk,)),
                {"commentaire": "Les preuves sont insuffisantes."},
            )

        sanction.refresh_from_db()
        self.assertRedirects(
            response,
            reverse("detail_sanction", args=(sanction.pk,)),
        )
        self.assertEqual(sanction.statut, Sanction.Statut.REJETEE)
        self.assertTrue(
            Notification.objects.filter(
                utilisateur=self.disciplinaire,
                message__icontains="preuves sont insuffisantes",
            ).exists()
        )

    def test_president_leve_suspension_et_reactive_lecteur(self):
        sanction = self._creer_suspension_en_attente()
        sanction.statut = Sanction.Statut.ACTIVE
        sanction.validee_par = self.president
        sanction.date_validation = timezone.now()
        sanction.save()
        self.lecteur.statut = "SUSPENDU"
        self.lecteur.save()
        self.client.force_login(self.president)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("lever_sanction", args=(sanction.pk,)),
                {"motif_levee": "Période accomplie et conduite régularisée."},
            )

        sanction.refresh_from_db()
        self.lecteur.refresh_from_db()
        self.assertRedirects(
            response,
            reverse("detail_sanction", args=(sanction.pk,)),
        )
        self.assertEqual(sanction.statut, Sanction.Statut.LEVEE)
        self.assertEqual(self.lecteur.statut, "ACTIF")
        self.assertTrue(
            Notification.objects.filter(
                utilisateur=self.compte_lecteur,
                titre="Levée de votre sanction disciplinaire",
            ).exists()
        )
