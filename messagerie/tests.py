from django.core.exceptions import ValidationError
from django.test import TestCase

from comptes.models import Role, Utilisateur
from candidats.models import Candidat
from lecteurs.models import Lecteur

from .forms import NouveauMessageForm
from .models import Conversation, Message
from .services import est_lecteur_actif, peut_utiliser_messagerie


class MessagerieModelsTests(TestCase):
    def setUp(self):
        role_lecteur, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.LECTEUR,
        )
        role_president, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.PRESIDENT,
        )
        self.lecteur = Utilisateur.objects.create_user(
            username="lecteur-messagerie",
            password="MotDePasseTest!2026",
            role=role_lecteur,
        )
        self.president = Utilisateur.objects.create_user(
            username="president-messagerie",
            password="MotDePasseTest!2026",
            role=role_president,
        )
        candidat = Candidat.objects.create(
            nom="Kalala",
            post_nom="Mbuyi",
            prenom="Jean",
            sexe="M",
            date_naissance="1995-01-01",
            lieu_naissance="Kinshasa",
            profession="Enseignant",
            adresse="Kinshasa",
            telephone="0800000000",
            numero_bapteme="BAP-MSG-001",
            utilisateur=self.lecteur,
        )
        Lecteur.objects.create(
            candidat=candidat,
            utilisateur=self.lecteur,
            numero_lecteur="LECT-MSG-001",
            date_admission="2024-01-01",
            date_integration="2024-02-01",
            statut="ACTIF",
        )

    def test_conversation_refuse_un_participant_identique(self):
        conversation = Conversation(
            lecteur=self.lecteur,
            membre_commission=self.lecteur,
            sujet="Demande",
        )

        with self.assertRaises(ValidationError):
            conversation.full_clean()

    def test_message_identifie_le_destinataire(self):
        conversation = Conversation.objects.create(
            lecteur=self.lecteur,
            membre_commission=self.president,
            sujet="Question sur la formation",
        )
        message = Message.objects.create(
            conversation=conversation,
            expediteur=self.lecteur,
            contenu="Puis-je connaître la prochaine séance ?",
        )

        self.assertEqual(message.destinataire(), self.president)

    def test_message_refuse_un_expediteur_exterieur(self):
        role_formateur, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.FORMATEUR,
        )
        formateur = Utilisateur.objects.create_user(
            username="formateur-exterieur",
            password="MotDePasseTest!2026",
            role=role_formateur,
        )
        conversation = Conversation.objects.create(
            lecteur=self.lecteur,
            membre_commission=self.president,
            sujet="Question",
        )
        message = Message(
            conversation=conversation,
            expediteur=formateur,
            contenu="Message non autorisé.",
        )

        with self.assertRaises(ValidationError):
            message.full_clean()

    def test_lecteur_actif_peut_ecrire_a_la_commission(self):
        form = NouveauMessageForm(utilisateur=self.lecteur)

        self.assertTrue(est_lecteur_actif(self.lecteur))
        self.assertTrue(peut_utiliser_messagerie(self.lecteur))
        self.assertIn("membre_commission", form.fields)
        self.assertNotIn("lecteur", form.fields)
        self.assertIn(self.president, form.fields["membre_commission"].queryset)

    def test_commission_peut_ecrire_a_un_lecteur_actif(self):
        form = NouveauMessageForm(utilisateur=self.president)

        self.assertTrue(peut_utiliser_messagerie(self.president))
        self.assertIn("lecteur", form.fields)
        self.assertNotIn("membre_commission", form.fields)
        self.assertIn(self.lecteur, form.fields["lecteur"].queryset)
