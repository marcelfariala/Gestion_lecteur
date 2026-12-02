"""Services métier du module disciplinaire.

Les notifications internes constituent la source fiable. L'envoi par e-mail
reste volontairement non bloquant afin qu'une panne SMTP n'annule jamais une
décision disciplinaire enregistrée dans la base.
"""

import logging
from smtplib import SMTPException

from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Q

from comptes.models import Role, Utilisateur
from notifications.models import Notification

from .models import EvenementSanction, Sanction


logger = logging.getLogger(__name__)


def _creer_notification(utilisateur, titre, message):
    if utilisateur is None:
        return
    Notification.objects.create(
        utilisateur=utilisateur,
        titre=titre,
        message=message,
    )


def _envoyer_email(utilisateur, sujet, message):
    adresse = getattr(utilisateur, "email", None)
    if not adresse:
        return
    try:
        send_mail(
            sujet,
            message,
            getattr(settings, "DEFAULT_FROM_EMAIL", None),
            [adresse],
            fail_silently=False,
        )
    except (SMTPException, OSError) as erreur:
        logger.warning(
            "Echec de l'envoi de l'e-mail disciplinaire à %s : %s",
            adresse,
            erreur,
        )


def _reference_reglement(sanction):
    reference = str(sanction.reglement)
    if sanction.article_reference:
        reference += f" ({sanction.article_reference})"
    return reference


def enregistrer_evenement(sanction, action, acteur, commentaire):
    return EvenementSanction.objects.create(
        sanction=sanction,
        action=action,
        acteur=acteur,
        commentaire=commentaire,
    )


def notifier_publication_reglement(reglement):
    """Informe tous les lecteurs disposant encore d'un compte actif."""
    utilisateurs = Utilisateur.objects.filter(
        lecteur__isnull=False,
        lecteur__statut__in=("ACTIF", "SUSPENDU"),
        is_active=True,
    ).distinct()
    titre = "Nouveau règlement d'ordre intérieur"
    message = (
        f"Le règlement « {reglement.titre} », version {reglement.version}, "
        "vient d'être publié. Consultez-le dans la rubrique Règlements."
    )
    for utilisateur in utilisateurs.iterator():
        _creer_notification(utilisateur, titre, message)


def notifier_sanction_en_attente(sanction):
    """Alerte le Président qu'une décision grave exige sa validation."""
    presidents = Utilisateur.objects.filter(
        Q(role__nom_role=Role.Nom.PRESIDENT)
        | Q(fonction__nom_role=Role.Nom.PRESIDENT)
        | Q(is_superuser=True)
        | Q(is_staff=True),
        is_active=True,
    ).distinct()
    nom = str(sanction.lecteur.candidat)
    for president in presidents.iterator():
        _creer_notification(
            president,
            "Sanction grave à valider",
            (
                f"Une {sanction.get_type_sanction_display().lower()} concernant "
                f"{nom} attend votre décision. Cause : {sanction.motif}."
            ),
        )


def notifier_sanction_lecteur(sanction, *, levee=False):
    """Notifie le lecteur avec la cause et la base réglementaire."""
    utilisateur = sanction.lecteur.utilisateur
    if utilisateur is None:
        return
    nature = sanction.get_type_sanction_display()
    if levee:
        titre = "Levée de votre sanction disciplinaire"
        message = (
            f"La sanction « {nature} », motivée par « {sanction.motif} », "
            f"a été levée. Motif de la levée : "
            f"{sanction.motif_levee or 'décision du responsable'}."
        )
    else:
        titre = "Décision disciplinaire vous concernant"
        message = (
            f"Décision : {nature}. Cause : {sanction.motif}. "
            f"Faits retenus : {sanction.faits}. "
            f"Base réglementaire : {_reference_reglement(sanction)}. "
            f"Prise d'effet : {sanction.date_debut:%d/%m/%Y}."
        )
        if sanction.date_fin:
            message += f" Fin prévue : {sanction.date_fin:%d/%m/%Y}."
    _creer_notification(utilisateur, titre, message)
    _envoyer_email(utilisateur, titre, message)


def notifier_rejet_sanction(sanction, commentaire):
    """Informe l'auteur de la proposition rejetée par le Président."""
    utilisateur = sanction.decidee_par
    if utilisateur is None:
        return
    _creer_notification(
        utilisateur,
        "Proposition de sanction rejetée",
        (
            f"La proposition concernant {sanction.lecteur.candidat} a été "
            f"rejetée. Motif : {commentaire}."
        ),
    )


def appliquer_effet_sanction(sanction):
    """Répercute une sanction grave validée sur le statut du lecteur."""
    if sanction.type_sanction == Sanction.Type.SUSPENSION:
        nouveau_statut = "SUSPENDU"
    elif sanction.type_sanction == Sanction.Type.RETRAIT:
        nouveau_statut = "RETIRE"
    else:
        return
    if sanction.lecteur.statut != nouveau_statut:
        sanction.lecteur.statut = nouveau_statut
        sanction.lecteur.save(update_fields=("statut", "updated_at"))


def retirer_effet_sanction(sanction):
    """Réactive le lecteur s'il ne reste aucune autre sanction grave active."""
    autre_sanction_grave = Sanction.objects.filter(
        lecteur=sanction.lecteur,
        statut=Sanction.Statut.ACTIVE,
        type_sanction__in=(Sanction.Type.SUSPENSION, Sanction.Type.RETRAIT),
    ).exclude(pk=sanction.pk).exists()
    if not autre_sanction_grave and sanction.lecteur.statut != "ACTIF":
        sanction.lecteur.statut = "ACTIF"
        sanction.lecteur.save(update_fields=("statut", "updated_at"))
