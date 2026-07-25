from django.conf import settings
from django.core.mail import send_mail

from lecteurs.models import Lecteur


def envoyer_admission(candidat):
    if not candidat.email:
        return 0
    return send_mail(
        "Décision de votre évaluation",
        (
            f"Bonjour {candidat.prenom},\n\n"
            "Nous avons le plaisir de vous informer que votre évaluation "
            "pour le service de lecteur a été déclarée favorable.\n\n"
            "Nous vous félicitons pour votre engagement. Les prochaines "
            "étapes concernant votre intégration ou votre formation vous "
            "seront communiquées prochainement.\n\n"
            "Que le Seigneur vous bénisse.\n\n"
            "Cordialement,\nGestion des Lecteurs\n"
            "Cathédrale Notre-Dame du Congo"
        ),
        settings.DEFAULT_FROM_EMAIL,
        [candidat.email],
        fail_silently=True,
    )


def envoyer_annonce_reunion(reunion):
    destinataires = list(
        Lecteur.objects.filter(statut="ACTIF", candidat__email__isnull=False)
        .exclude(candidat__email="")
        .values_list("candidat__email", flat=True)
    )
    if not destinataires:
        return 0
    return send_mail(
        f"Convocation à la réunion — {reunion.titre}",
        (
            "Bonjour,\n\nVous êtes invité(e) à participer à la réunion "
            "suivante :\n\n"
            f"- Réunion : {reunion.titre}\n"
            f"- Date : {reunion.date_reunion:%d/%m/%Y}\n"
            f"- Heure : {reunion.heure_debut:%H:%M}\n"
            f"- Lieu : {reunion.lieu}\n\n"
            "Votre présence est importante. En cas d’empêchement, veuillez "
            "prévenir les responsables.\n\n"
            "Cordialement,\nGestion des Lecteurs\n"
            "Cathédrale Notre-Dame du Congo"
        ),
        settings.DEFAULT_FROM_EMAIL,
        destinataires,
        fail_silently=True,
    )


def envoyer_affectation_messe(affectation):
    email = affectation.lecteur.candidat.email
    if not email:
        return 0
    return send_mail(
        f"Affectation à la messe du {affectation.messe.date_messe:%d/%m/%Y}",
        (
            f"Bonjour {affectation.lecteur.candidat.prenom},\n\n"
            "Vous avez été programmé(e) pour assurer le rôle suivant lors "
            "de la prochaine messe :\n\n"
            f"- Messe : {affectation.messe.nom}\n"
            f"- Date : {affectation.messe.date_messe:%d/%m/%Y}\n"
            f"- Heure : {affectation.messe.heure_debut:%H:%M}\n"
            f"- Rôle liturgique : {affectation.get_role_liturgique_display()}\n"
            f"- Lieu : {affectation.messe.lieu}\n\n"
            "Merci de confirmer votre disponibilité et de vous présenter à "
            "l’heure convenue.\n\n"
            "Que le Seigneur vous accompagne dans ce service.\n\n"
            "Cordialement,\nGestion des Lecteurs\n"
            "Cathédrale Notre-Dame du Congo"
        ),
        settings.DEFAULT_FROM_EMAIL,
        [email],
        fail_silently=True,
    )
