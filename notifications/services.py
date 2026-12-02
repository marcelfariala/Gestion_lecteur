"""Notifications métier et e-mails envoyés automatiquement par le système."""

import logging
from smtplib import SMTPException

from django.conf import settings
from django.core.mail import send_mail
from django.utils.dateparse import parse_date, parse_time

from .models import Notification


logger = logging.getLogger(__name__)


def _formater_date(valeur):
    """Formate aussi les dates encore représentées par une chaîne ISO."""
    if isinstance(valeur, str):
        valeur = parse_date(valeur)
    return valeur.strftime("%d/%m/%Y") if valeur is not None else "date inconnue"


def _formater_heure(valeur):
    """Formate aussi les heures encore représentées par une chaîne ISO."""
    if isinstance(valeur, str):
        valeur = parse_time(valeur)
    return valeur.strftime("%H:%M") if valeur is not None else "heure inconnue"


def _creer_notification_unique(utilisateur, titre, message):
    if utilisateur is None:
        return None, False
    return Notification.objects.get_or_create(
        utilisateur=utilisateur,
        titre=titre,
        message=message,
        defaults={"lu": False},
    )


def _description_lecture_affectee(affectation):
    """Formate la lecture exacte sans supposer qu'elle est déjà chargée."""
    if not affectation.lecture_liturgique_id:
        return ""
    lecture = affectation.lecture_liturgique
    variante = (
        f" ({lecture.get_variante_display().lower()})"
        if lecture.variante != lecture.Variante.STANDARD
        else ""
    )
    titre = f" — {lecture.titre}" if lecture.titre else ""
    return f"{lecture.reference_biblique}{variante}{titre}"


def _adresse_email_candidat(candidat):
    """Privilégie l'adresse du compte, puis celle conservée dans le dossier."""
    utilisateur = getattr(candidat, "utilisateur", None)
    adresse = getattr(utilisateur, "email", "") or candidat.email or ""
    return adresse.strip().lower()


def _envoyer_email_candidat(candidat, sujet, message):
    """Envoie sans jamais bloquer la décision métier en cas de panne SMTP."""
    destinataire = _adresse_email_candidat(candidat)
    if not destinataire:
        logger.warning(
            "E-mail non envoyé au candidat %s : aucune adresse disponible.",
            candidat.pk,
        )
        return False

    try:
        resultat = send_mail(
            subject=sujet,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[destinataire],
            fail_silently=False,
        )
    except (SMTPException, OSError) as erreur:
        logger.exception(
            "Échec de l'envoi de l'e-mail au candidat %s : %s",
            candidat.pk,
            erreur,
        )
        return False
    return resultat == 1


def _notifier_candidat(candidat, titre, message):
    """Crée la notification interne et envoie un seul e-mail correspondant."""
    notification, creee = _creer_notification_unique(
        candidat.utilisateur,
        titre,
        message,
    )
    email_envoye = False
    if creee or notification is None:
        email_envoye = _envoyer_email_candidat(candidat, titre, message)
    return notification, creee, email_envoye


def envoyer_acceptation_candidature(candidat):
    """Informe le candidat que son dossier est accepté pour la suite."""
    return _notifier_candidat(
        candidat,
        "Candidature acceptée",
        (
            f"Bonjour {candidat.prenom},\n\n"
            "Votre candidature au service des lecteurs a été acceptée. "
            "Votre dossier peut maintenant poursuivre le parcours de formation "
            "et d’évaluation.\n\n"
            "Vous pouvez consulter l’évolution de votre dossier depuis votre "
            "espace candidat."
        ),
    )


def envoyer_affectation_messe(affectation):
    """Informe un lecteur de sa programmation à une messe."""
    utilisateur = affectation.lecteur.utilisateur
    messe = affectation.messe
    description_lecture = _description_lecture_affectee(affectation)
    precision_lecture = (
        f", pour la lecture {description_lecture}"
        if description_lecture
        else ""
    )
    return _creer_notification_unique(
        utilisateur,
        "Nouvelle affectation à une messe",
        (
            f"Vous êtes programmé(e) pour « {messe} » le "
            f"{_formater_date(messe.date_messe)} à "
            f"{_formater_heure(messe.heure_debut)}, "
            f"comme {affectation.get_role_liturgique_display().lower()}"
            f"{precision_lecture}. Confirmez votre disponibilité depuis "
            "votre espace personnel."
        ),
    )


def envoyer_rappel_messe(affectation, type_rappel):
    """Envoie une seule fois le rappel interne et son e-mail au lecteur."""
    from messes.models import RappelAffectation

    utilisateur = affectation.lecteur.utilisateur
    if utilisateur is None:
        return None, False

    messe = affectation.messe
    description_lecture = _description_lecture_affectee(affectation)
    libelles = {
        RappelAffectation.Type.UN_JOUR: (
            "Rappel de messe — demain",
            "dans un jour",
        ),
        RappelAffectation.Type.TROIS_HEURES: (
            "Rappel de messe — dans 3 heures",
            "dans trois heures",
        ),
    }
    titre, delai = libelles[type_rappel]
    message = (
        f"Rappel : la messe « {messe} », pour laquelle vous avez confirmé "
        f"votre présence, commence {delai}, le "
        f"{_formater_date(messe.date_messe)} à "
        f"{_formater_heure(messe.heure_debut)}"
        f"{f' à {messe.lieu}' if messe.lieu else ''}. "
        f"Votre rôle : {affectation.get_role_liturgique_display()}."
        f"{f' Lecture attribuée : {description_lecture}.' if description_lecture else ''}"
    )

    rappel, cree = RappelAffectation.objects.get_or_create(
        affectation=affectation,
        type_rappel=type_rappel,
    )
    if not cree:
        return rappel, False

    notification, _ = _creer_notification_unique(utilisateur, titre, message)
    rappel.notification = notification

    destinataire = (utilisateur.email or affectation.lecteur.candidat.email or "")
    destinataire = destinataire.strip().lower()
    if destinataire:
        try:
            rappel.email_envoye = send_mail(
                subject=titre,
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[destinataire],
                fail_silently=False,
            ) == 1
        except (SMTPException, OSError) as erreur:
            logger.exception(
                "Échec du rappel e-mail pour l'affectation %s : %s",
                affectation.pk,
                erreur,
            )
    rappel.save(update_fields=["notification", "email_envoye"])
    return rappel, True


def envoyer_annonce_reunion(reunion):
    """Annonce une réunion à tous les lecteurs actifs possédant un compte."""
    from lecteurs.models import Lecteur

    notifications = []
    for lecteur in Lecteur.objects.filter(
        statut="ACTIF",
        utilisateur__isnull=False,
    ).select_related("utilisateur"):
        notification, creee = _creer_notification_unique(
            lecteur.utilisateur,
            f"Nouvelle réunion — {reunion.titre}",
            (
                f"Une réunion est prévue le "
                f"{_formater_date(reunion.date_reunion)} "
                f"de {_formater_heure(reunion.heure_debut)} à "
                f"{_formater_heure(reunion.heure_fin)}, "
                f"à {reunion.lieu}."
            ),
        )
        if creee:
            notifications.append(notification)
    return notifications


def envoyer_admission(candidat):
    """Informe un candidat de son admission après évaluation."""
    return _notifier_candidat(
        candidat,
        "Admission au lectorat",
        (
            f"Bonjour {candidat.prenom},\n\n"
            "Votre évaluation est favorable. Votre candidature au lectorat "
            "est admise et sera finalisée par les responsables.\n\n"
            "Vous recevrez les prochaines informations dans votre espace candidat."
        ),
    )


def envoyer_evaluation_favorable(candidat):
    """Informe sans annoncer une admission encore non validée."""
    return _notifier_candidat(
        candidat,
        "Évaluation favorable",
        (
            f"Bonjour {candidat.prenom},\n\n"
            "Votre évaluation est favorable. Vous devez encore être libéré(e) "
            "de la formation, puis recevoir la validation finale du Président "
            "avant d’apparaître dans la liste des lecteurs."
        ),
    )


def notifier_correction_carte_bapteme(
    utilisateur,
    *,
    motif,
    numero_temporaire="",
):
    """Informe un utilisateur que sa carte de baptême doit être corrigée."""
    if utilisateur is None:
        return None, False

    precision_numero = (
        f" Votre numéro est temporairement indiqué « {numero_temporaire} »."
        if numero_temporaire else ""
    )
    message = (
        f"{motif}{precision_numero} "
        "Veuillez transmettre votre propre carte de baptême, lisible et complète, "
        "avec le numéro correspondant. Votre dossier sera réexaminé dès réception."
    )
    return _creer_notification_unique(
        utilisateur,
        "Correction requise — carte de baptême",
        message,
    )
