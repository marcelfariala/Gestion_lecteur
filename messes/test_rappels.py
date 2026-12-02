from datetime import datetime

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from candidats.models import Candidat
from comptes.models import Utilisateur
from lecteurs.models import Lecteur
from notifications.models import Notification

from .models import (
    Affectation,
    CalendrierLiturgique,
    CelebrationLiturgique,
    CouleurLiturgique,
    LectureLiturgique,
    Messe,
    RappelAffectation,
    TempsLiturgique,
)
from .rappels import traiter_rappels_messes


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="Lectorat <lectorat@example.com>",
    TIME_ZONE="Africa/Kinshasa",
)
class RappelsMesseTests(TestCase):
    def setUp(self):
        self.utilisateur = Utilisateur.objects.create_user(
            username="lecteur-rappels",
            password="MotDePasseTest!2026",
            email="lecteur@example.com",
        )
        candidat = Candidat.objects.create(
            nom="Kalala",
            post_nom="Mbuyi",
            prenom="Jean",
            sexe="M",
            date_naissance="1990-01-01",
            lieu_naissance="Kinshasa",
            profession="Lecteur",
            adresse="Kinshasa",
            telephone="0812345678",
            email="dossier@example.com",
            numero_bapteme="BAP-RAPPEL-001",
            statut="ADMIS",
            utilisateur=self.utilisateur,
        )
        self.lecteur = Lecteur.objects.create(
            candidat=candidat,
            utilisateur=self.utilisateur,
            numero_lecteur="LECT-RAPPEL-001",
            date_admission="2025-01-01",
            date_integration="2025-01-01",
            niveau="CONFIRME",
            statut="ACTIF",
        )
        calendrier = CalendrierLiturgique.objects.create(
            annee_civile=2026,
            date_debut="2026-01-01",
            date_fin="2026-12-31",
        )
        temps = TempsLiturgique.objects.create(
            calendrier=calendrier,
            nom=TempsLiturgique.Nom.TEMPS_ORDINAIRE,
            couleur_liturgique=CouleurLiturgique.VERT,
            date_debut="2026-01-01",
            date_fin="2026-12-31",
        )
        celebration = CelebrationLiturgique.objects.create(
            calendrier=calendrier,
            temps_liturgique=temps,
            nom="Mardi de la 20e semaine du Temps ordinaire",
            date="2026-08-18",
            type_celebration=CelebrationLiturgique.Type.FERIAL,
            rang_liturgique=CelebrationLiturgique.Rang.FERIE,
            couleur_liturgique=CouleurLiturgique.VERT,
            cycle=CelebrationLiturgique.Cycle.II,
            source_url="https://www.aelf.org/2026-08-18/romain/messe",
        )
        self.lecture = LectureLiturgique.objects.create(
            celebration=celebration,
            type_lecture=LectureLiturgique.Type.PREMIERE_LECTURE,
            variante=LectureLiturgique.Variante.BREVE,
            titre="Lecture brève du livre du prophète Ézékiel",
            livre_biblique="Livre du prophète Ézékiel",
            reference_biblique="Ez 28, 1-5",
            ordre=1,
        )
        self.messe = Messe.objects.create(
            nom="Messe de rappel",
            type_messe=Messe.Type.SEMAINE,
            date_messe="2026-08-18",
            heure_debut="06:00",
            heure_fin="06:40",
            lieu="Cathédrale",
            statut=Messe.Statut.PUBLIEE,
        )
        self.affectation = Affectation.objects.create(
            messe=self.messe,
            lecteur=self.lecteur,
            role_liturgique="LECTEUR_UNIQUE",
            confirme=True,
            confirme_le=timezone.now(),
        )
        # L'affectation publiée crée sa propre notification initiale. Les tests
        # ci-dessous isolent uniquement les notifications de rappel.
        Notification.objects.all().delete()

    def moment(self, jour, heure):
        return timezone.make_aware(
            datetime(2026, 8, jour, heure),
            timezone.get_current_timezone(),
        )

    def test_rappel_j_1_cree_notification_et_email_sans_doublon(self):
        premier = traiter_rappels_messes(self.moment(17, 6))
        second = traiter_rappels_messes(self.moment(17, 6))

        self.assertEqual(premier["J_1"], 1)
        self.assertEqual(second["total"], 0)
        self.assertEqual(RappelAffectation.objects.count(), 1)
        self.assertEqual(Notification.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("demain", mail.outbox[0].subject)
        self.assertIn("Ez 28, 1-5", mail.outbox[0].body)
        self.assertIn("forme brève", mail.outbox[0].body)

    def test_rappel_h_3_est_distinct_du_rappel_j_1(self):
        traiter_rappels_messes(self.moment(17, 6))
        bilan = traiter_rappels_messes(self.moment(18, 3))

        self.assertEqual(bilan["H_3"], 1)
        self.assertEqual(RappelAffectation.objects.count(), 2)
        self.assertEqual(Notification.objects.count(), 2)
        self.assertEqual(len(mail.outbox), 2)

    def test_affectation_non_confirmee_ne_recoit_aucun_rappel(self):
        self.affectation.confirme = False
        self.affectation.confirme_le = None
        self.affectation.save(update_fields=["confirme", "confirme_le"])

        bilan = traiter_rappels_messes(self.moment(17, 6))

        self.assertEqual(bilan["total"], 0)
        self.assertEqual(Notification.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_changement_horaire_efface_les_anciens_rappels(self):
        traiter_rappels_messes(self.moment(17, 6))

        self.messe.heure_debut = "07:00"
        self.messe.save(update_fields=["heure_debut", "updated_at"])
        self.affectation.refresh_from_db()

        self.assertFalse(self.affectation.confirme)
        self.assertFalse(RappelAffectation.objects.exists())
