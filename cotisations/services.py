"""Génération et envoi automatique des reçus de cotisation."""

import logging
from io import BytesIO
from smtplib import SMTPException

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.mail import EmailMessage
from django.utils.dateparse import parse_date
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

from notifications.models import Notification

from .models import Cotisation


logger = logging.getLogger(__name__)


def _nom_lecteur(cotisation):
    return str(cotisation.lecteur.candidat)


def _adresse_lecteur(cotisation):
    utilisateur = cotisation.lecteur.utilisateur
    return (
        getattr(utilisateur, "email", "")
        or cotisation.lecteur.candidat.email
        or ""
    ).strip().lower()


def nom_fichier_recu(cotisation):
    numero = "".join(
        caractere if caractere.isalnum() or caractere in "-_" else "-"
        for caractere in cotisation.recu
    ).strip("-")
    return f"recu-cotisation-{numero or cotisation.pk}.pdf"


def _formater_date(valeur):
    if isinstance(valeur, str):
        valeur = parse_date(valeur)
    return valeur.strftime("%d/%m/%Y") if valeur is not None else "—"


def generer_recu_pdf(cotisation):
    """Construit un reçu PDF officiel, directement depuis les données validées."""
    flux = BytesIO()
    document = canvas.Canvas(flux, pagesize=A4)
    largeur, hauteur = A4

    bleu = colors.HexColor("#082F63")
    bleu_clair = colors.HexColor("#EAF3FF")
    vert = colors.HexColor("#16834A")
    gris = colors.HexColor("#64748B")
    bordure = colors.HexColor("#D8E2EF")

    document.setFillColor(bleu)
    document.roundRect(1.4 * cm, hauteur - 5.1 * cm, largeur - 2.8 * cm, 3.6 * cm, .35 * cm, fill=1, stroke=0)
    document.setFillColor(colors.white)
    document.setFont("Helvetica-Bold", 17)
    document.drawString(2 * cm, hauteur - 2.65 * cm, "CATHÉDRALE NOTRE-DAME DU CONGO")
    document.setFont("Helvetica", 10)
    document.drawString(2 * cm, hauteur - 3.25 * cm, "Commission liturgique — Service du lectorat")
    document.setFont("Helvetica-Bold", 13)
    document.drawString(2 * cm, hauteur - 4.15 * cm, "REÇU DE COTISATION")
    document.setFillColor(colors.HexColor("#D6E9FF"))
    document.setFont("Helvetica-Bold", 10)
    document.drawRightString(largeur - 2 * cm, hauteur - 4.1 * cm, f"N° {cotisation.recu}")

    y = hauteur - 6.2 * cm
    document.setFillColor(bleu_clair)
    document.roundRect(1.4 * cm, y - 1.25 * cm, largeur - 2.8 * cm, 1.65 * cm, .22 * cm, fill=1, stroke=0)
    document.setFillColor(bleu)
    document.setFont("Helvetica-Bold", 12)
    document.drawString(2 * cm, y - .25 * cm, _nom_lecteur(cotisation))
    document.setFont("Helvetica", 9)
    document.setFillColor(gris)
    document.drawString(2 * cm, y - .8 * cm, f"Code lecteur : {cotisation.lecteur.numero_lecteur}")

    lignes = (
        ("Période", cotisation.periode or "Non renseignée"),
        ("Type de cotisation", cotisation.libelle_type_cotisation),
        ("Date du paiement", _formater_date(cotisation.date_paiement)),
        ("Montant versé", f"{cotisation.montant:,.2f} {cotisation.devise or ''}".replace(",", " ").strip()),
        ("Montant prévu", f"{cotisation.montant_prevu:,.2f} {cotisation.devise or ''}".replace(",", " ").strip() if cotisation.montant_prevu is not None else "—"),
        ("Reste à payer", f"{cotisation.reste_a_payer:,.2f} {cotisation.devise or ''}".replace(",", " ").strip() if cotisation.reste_a_payer is not None else "—"),
        ("Mode de paiement", cotisation.get_mode_paiement_display()),
        ("Statut", cotisation.get_statut_display()),
    )
    y -= 2.2 * cm
    for index, (libelle, valeur) in enumerate(lignes):
        if index % 2 == 0:
            document.setFillColor(colors.HexColor("#F8FAFD"))
            document.rect(1.55 * cm, y - .55 * cm, largeur - 3.1 * cm, .85 * cm, fill=1, stroke=0)
        document.setFillColor(gris)
        document.setFont("Helvetica", 9)
        document.drawString(1.9 * cm, y - .25 * cm, libelle)
        document.setFillColor(vert if libelle == "Statut" else bleu)
        document.setFont("Helvetica-Bold", 10)
        document.drawRightString(largeur - 1.9 * cm, y - .25 * cm, str(valeur))
        y -= .9 * cm

    document.setStrokeColor(bordure)
    document.line(1.55 * cm, y - .2 * cm, largeur - 1.55 * cm, y - .2 * cm)
    document.setFillColor(gris)
    document.setFont("Helvetica", 8.5)
    document.drawString(1.7 * cm, y - .8 * cm, "Ce reçu est généré automatiquement par le système de gestion des lecteurs.")
    document.drawString(1.7 * cm, y - 1.25 * cm, "Conservez-le comme preuve de l’enregistrement de votre paiement.")
    document.setFillColor(bleu)
    document.setFont("Helvetica-Bold", 9)
    document.drawRightString(largeur - 1.7 * cm, y - 1.25 * cm, "La Trésorerie")

    document.setTitle(f"Reçu de cotisation {cotisation.recu}")
    document.setAuthor("Cathédrale Notre-Dame du Congo")
    document.showPage()
    document.save()
    return flux.getvalue()


def enregistrer_recu_pdf(cotisation):
    """Génère puis conserve le reçu afin de le réutiliser sans le recréer."""
    contenu = generer_recu_pdf(cotisation)
    nom = f"recus_cotisations/{nom_fichier_recu(cotisation)}"
    stockage = cotisation.fichier_recu.storage
    try:
        if stockage.exists(nom):
            stockage.delete(nom)
        nom_enregistre = stockage.save(nom, ContentFile(contenu))
        Cotisation.objects.filter(pk=cotisation.pk).update(
            fichier_recu=nom_enregistre,
        )
        cotisation.fichier_recu.name = nom_enregistre
    except OSError as erreur:
        logger.exception(
            "Échec de l’enregistrement du reçu %s : %s",
            cotisation.recu,
            erreur,
        )
    return contenu


def envoyer_recu_cotisation(cotisation_id):
    """Notifie le lecteur puis envoie son reçu PDF sans bloquer le paiement."""
    cotisation = Cotisation.objects.select_related(
        "lecteur__candidat", "lecteur__utilisateur"
    ).filter(pk=cotisation_id).first()
    if cotisation is None or cotisation.montant <= 0:
        return False

    contenu_recu = enregistrer_recu_pdf(cotisation)

    utilisateur = cotisation.lecteur.utilisateur
    titre = f"Reçu de cotisation — {cotisation.periode or cotisation.recu}"
    message = (
        f"Votre paiement de {cotisation.montant:,.2f} "
        f"{cotisation.devise or ''} a été enregistré. "
        f"Numéro du reçu : {cotisation.recu}. "
        "Vous pouvez aussi télécharger ce reçu depuis votre espace Cotisations."
    ).replace(",", " ")
    notification_creee = False
    if utilisateur is not None:
        _, notification_creee = Notification.objects.get_or_create(
            utilisateur=utilisateur,
            titre=titre,
            message=message,
            defaults={"lu": False},
        )

    destinataire = _adresse_lecteur(cotisation)
    if not destinataire:
        logger.warning(
            "Reçu %s non envoyé : aucune adresse e-mail pour le lecteur %s.",
            cotisation.recu,
            cotisation.lecteur_id,
        )
        return notification_creee

    try:
        email = EmailMessage(
            subject=titre,
            body=(
                f"Bonjour {_nom_lecteur(cotisation)},\n\n{message}\n\n"
                "Le reçu officiel est joint à ce message."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[destinataire],
        )
        email.attach(
            nom_fichier_recu(cotisation),
            contenu_recu,
            "application/pdf",
        )
        return email.send(fail_silently=False) == 1
    except (SMTPException, OSError) as erreur:
        logger.exception(
            "Échec de l’envoi du reçu %s au lecteur %s : %s",
            cotisation.recu,
            cotisation.lecteur_id,
            erreur,
        )
        return notification_creee
