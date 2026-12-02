from smtplib import SMTPException
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings

from candidats.models import Candidat
from comptes.models import Role, Utilisateur

from .models import Notification
from .services import envoyer_acceptation_candidature, envoyer_admission


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="Lectorat <lectorat@example.com>",
)
class NotificationsEmailCandidatTests(TestCase):
    def setUp(self):
        role_lecteur = Role.objects.get(nom_role=Role.Nom.LECTEUR)
        self.utilisateur = Utilisateur.objects.create_user(
            username="candidat-email",
            password="MotDePasseTest!2026",
            email="compte@example.com",
            role=role_lecteur,
        )
        self.candidat = Candidat.objects.create(
            nom="Mbuyi",
            post_nom="Kalala",
            prenom="Marie",
            sexe="F",
            date_naissance="1995-05-10",
            lieu_naissance="Kinshasa",
            profession="Enseignante",
            adresse="Kinshasa",
            telephone="0810000000",
            email="dossier@example.com",
            numero_bapteme="BAP-EMAIL-001",
            statut="ATTENTE",
            utilisateur=self.utilisateur,
        )

    def test_acceptation_cree_notification_et_envoie_email_au_compte(self):
        notification, creee, email_envoye = envoyer_acceptation_candidature(
            self.candidat,
        )

        self.assertTrue(creee)
        self.assertTrue(email_envoye)
        self.assertEqual(notification.titre, "Candidature acceptée")
        self.assertEqual(Notification.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["compte@example.com"])
        self.assertEqual(mail.outbox[0].subject, "Candidature acceptée")
        self.assertIn("Bonjour Marie", mail.outbox[0].body)

    def test_notification_identique_ne_provoque_pas_un_second_email(self):
        envoyer_acceptation_candidature(self.candidat)
        envoyer_acceptation_candidature(self.candidat)

        self.assertEqual(Notification.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_admission_finale_envoie_un_email_distinct(self):
        notification, creee, email_envoye = envoyer_admission(self.candidat)

        self.assertTrue(creee)
        self.assertTrue(email_envoye)
        self.assertEqual(notification.titre, "Admission au lectorat")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, "Admission au lectorat")
        self.assertIn("évaluation est favorable", mail.outbox[0].body)

    def test_adresse_du_dossier_est_utilisee_sans_compte_lie(self):
        self.candidat.utilisateur = None
        self.candidat.save(update_fields=["utilisateur"])

        notification, creee, email_envoye = envoyer_acceptation_candidature(
            self.candidat,
        )

        self.assertIsNone(notification)
        self.assertFalse(creee)
        self.assertTrue(email_envoye)
        self.assertEqual(mail.outbox[0].to, ["dossier@example.com"])

    @patch(
        "notifications.services.send_mail",
        side_effect=SMTPException("Serveur indisponible"),
    )
    def test_panne_smtp_ne_bloque_pas_la_notification(self, envoyer_mock):
        notification, creee, email_envoye = envoyer_acceptation_candidature(
            self.candidat,
        )

        self.assertTrue(creee)
        self.assertFalse(email_envoye)
        self.assertIsNotNone(notification)
        self.assertEqual(Notification.objects.count(), 1)
        envoyer_mock.assert_called_once()
