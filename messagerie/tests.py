from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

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

    def test_lecteur_voit_aussi_administrateur_dans_la_liste(self):
        administrateur = Utilisateur.objects.create_superuser(
            username="admin-messagerie",
            password="MotDePasseTest!2026",
            email="admin-messagerie@example.com",
        )

        form = NouveauMessageForm(utilisateur=self.lecteur)
        champ = form.fields["membre_commission"]

        self.assertIn(administrateur, champ.queryset)
        self.assertIn(
            "Administration",
            champ.label_from_instance(administrateur),
        )

    def test_commission_peut_ecrire_a_un_lecteur_actif(self):
        form = NouveauMessageForm(utilisateur=self.president)

        self.assertTrue(peut_utiliser_messagerie(self.president))
        self.assertIn("lecteur", form.fields)
        self.assertNotIn("membre_commission", form.fields)
        self.assertIn(self.lecteur, form.fields["lecteur"].queryset)

    def test_utilisateur_anonyme_est_redirige_vers_la_connexion(self):
        response = self.client.get(reverse("liste_conversations"))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_compte_sans_role_ni_lecteur_est_refuse(self):
        utilisateur = Utilisateur.objects.create_user(
            username="sans-acces-messagerie",
            password="MotDePasseTest!2026",
        )
        self.client.force_login(utilisateur)

        response = self.client.get(reverse("liste_conversations"))

        self.assertEqual(response.status_code, 403)

    def test_lecteur_cree_une_conversation_avec_la_commission(self):
        self.client.force_login(self.lecteur)

        response = self.client.post(
            reverse("nouvelle_conversation"),
            {
                "membre_commission": self.president.pk,
                "sujet": "Disponibilité pour dimanche",
                "contenu": "Je souhaite confirmer ma disponibilité.",
            },
        )

        conversation = Conversation.objects.get()
        self.assertRedirects(
            response,
            reverse("detail_conversation", args=[conversation.pk]),
        )
        self.assertEqual(conversation.lecteur, self.lecteur)
        self.assertEqual(conversation.membre_commission, self.president)
        self.assertTrue(
            conversation.messages.filter(
                expediteur=self.lecteur,
                contenu="Je souhaite confirmer ma disponibilité.",
            ).exists()
        )

    def test_commission_cree_une_conversation_avec_un_lecteur(self):
        self.client.force_login(self.president)

        response = self.client.post(
            reverse("nouvelle_conversation"),
            {
                "lecteur": self.lecteur.pk,
                "sujet": "Programme liturgique",
                "contenu": "Merci de consulter votre nouvelle affectation.",
            },
        )

        conversation = Conversation.objects.get()
        self.assertRedirects(
            response,
            reverse("detail_conversation", args=[conversation.pk]),
        )
        self.assertEqual(conversation.lecteur, self.lecteur)
        self.assertEqual(conversation.membre_commission, self.president)
        self.assertEqual(
            conversation.messages.get().expediteur,
            self.president,
        )

    def test_liste_affiche_uniquement_les_conversations_du_participant(self):
        conversation = Conversation.objects.create(
            lecteur=self.lecteur,
            membre_commission=self.president,
            sujet="Conversation visible",
        )
        Message.objects.create(
            conversation=conversation,
            expediteur=self.president,
            contenu="Message à lire.",
        )
        autre_president = Utilisateur.objects.create_user(
            username="autre-president",
            password="MotDePasseTest!2026",
            role=self.president.role,
        )
        autre_lecteur = self._creer_lecteur("autre-lecteur", "LECT-MSG-002")
        Conversation.objects.create(
            lecteur=autre_lecteur,
            membre_commission=autre_president,
            sujet="Conversation masquée",
        )
        self.client.force_login(self.lecteur)

        response = self.client.get(reverse("liste_conversations"))

        self.assertContains(response, "Conversation visible")
        self.assertNotContains(response, "Conversation masquée")
        self.assertEqual(response.context["total_non_lus"], 1)

    def test_ouverture_marque_les_messages_recus_comme_lus(self):
        conversation = Conversation.objects.create(
            lecteur=self.lecteur,
            membre_commission=self.president,
            sujet="Lecture",
        )
        recu = Message.objects.create(
            conversation=conversation,
            expediteur=self.president,
            contenu="Message reçu.",
        )
        envoye = Message.objects.create(
            conversation=conversation,
            expediteur=self.lecteur,
            contenu="Message envoyé.",
        )
        self.client.force_login(self.lecteur)

        response = self.client.get(
            reverse("detail_conversation", args=[conversation.pk])
        )

        self.assertEqual(response.status_code, 200)
        recu.refresh_from_db()
        envoye.refresh_from_db()
        self.assertTrue(recu.lu)
        self.assertIsNotNone(recu.lu_le)
        self.assertFalse(envoye.lu)

    def test_participant_peut_repondre(self):
        conversation = Conversation.objects.create(
            lecteur=self.lecteur,
            membre_commission=self.president,
            sujet="Question",
        )
        self.client.force_login(self.president)

        response = self.client.post(
            reverse("detail_conversation", args=[conversation.pk]),
            {"contenu": "Voici la réponse de la Commission."},
        )

        self.assertRedirects(
            response,
            reverse("detail_conversation", args=[conversation.pk]),
        )
        self.assertTrue(
            conversation.messages.filter(
                expediteur=self.president,
                contenu="Voici la réponse de la Commission.",
            ).exists()
        )

    def test_membre_exterieur_ne_peut_pas_ouvrir_une_conversation(self):
        conversation = Conversation.objects.create(
            lecteur=self.lecteur,
            membre_commission=self.president,
            sujet="Échange confidentiel",
        )
        role_secretaire, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.SECRETAIRE,
        )
        secretaire = Utilisateur.objects.create_user(
            username="secretaire-exterieure",
            password="MotDePasseTest!2026",
            role=role_secretaire,
        )
        self.client.force_login(secretaire)

        response = self.client.get(
            reverse("detail_conversation", args=[conversation.pk])
        )

        self.assertEqual(response.status_code, 404)

    def _creer_lecteur(self, username, numero_lecteur):
        role_lecteur, _ = Role.objects.get_or_create(
            nom_role=Role.Nom.LECTEUR,
        )
        utilisateur = Utilisateur.objects.create_user(
            username=username,
            password="MotDePasseTest!2026",
            role=role_lecteur,
        )
        candidat = Candidat.objects.create(
            nom="Nom",
            post_nom="Postnom",
            prenom=username,
            sexe="F",
            date_naissance="1996-01-01",
            lieu_naissance="Kinshasa",
            profession="Étudiante",
            adresse="Kinshasa",
            telephone=f"08{numero_lecteur[-8:]}",
            numero_bapteme=f"BAP-{numero_lecteur}",
            utilisateur=utilisateur,
        )
        Lecteur.objects.create(
            candidat=candidat,
            utilisateur=utilisateur,
            numero_lecteur=numero_lecteur,
            date_admission="2024-01-01",
            date_integration="2024-02-01",
            statut="ACTIF",
        )
        return utilisateur
