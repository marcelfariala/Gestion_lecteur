"""Éléments visuels et signatures communs aux rapports institutionnels."""

from os import path
from html import escape

from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, Paragraph, Spacer, Table, TableStyle

from .models import Role, Utilisateur


BLEU = colors.HexColor("#144E8C")
ORANGE = colors.HexColor("#E65A1B")
VERT = colors.HexColor("#159447")
GRIS = colors.HexColor("#5E6470")


def _styles_institutionnels():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="InstitutionKicker",
        parent=styles["Normal"],
        textColor=BLEU,
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=10.5,
    ))
    styles.add(ParagraphStyle(
        name="InstitutionMeta",
        parent=styles["Normal"],
        textColor=colors.black,
        fontSize=7.3,
        leading=10,
        alignment=TA_RIGHT,
    ))
    styles.add(ParagraphStyle(
        name="InstitutionTitle",
        parent=styles["Normal"],
        textColor=colors.black,
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=17,
        alignment=TA_CENTER,
        spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="InstitutionDescription",
        parent=styles["Normal"],
        textColor=GRIS,
        fontSize=8.2,
        leading=11.5,
        alignment=TA_CENTER,
    ))
    styles.add(ParagraphStyle(
        name="InstitutionAuthor",
        parent=styles["Normal"],
        textColor=GRIS,
        fontSize=7.1,
        leading=9,
        alignment=TA_CENTER,
    ))
    styles.add(ParagraphStyle(
        name="SignatureRole",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.4,
        alignment=TA_CENTER,
        leading=11,
    ))
    styles.add(ParagraphStyle(
        name="SignatureName",
        parent=styles["Normal"],
        fontSize=8.2,
        alignment=TA_CENTER,
        leading=10,
    ))
    return styles


def _date_francaise(date):
    mois = (
        "janvier", "février", "mars", "avril", "mai", "juin",
        "juillet", "août", "septembre", "octobre", "novembre", "décembre",
    )
    return f"{date.day} {mois[date.month - 1]} {date.year}"


def _nom_utilisateur(utilisateur):
    return utilisateur.get_full_name().strip() or utilisateur.username


def _titulaire(fonction):
    titulaire = Utilisateur.objects.filter(
        Q(role__nom_role=fonction) | Q(fonction__nom_role=fonction),
        is_active=True,
        actif=True,
    ).order_by("last_name", "first_name", "username").first()
    return _nom_utilisateur(titulaire) if titulaire else "Non désigné"


def _redacteur(request):
    fonction = request.user.fonction_active
    libelle = fonction.nom_role if fonction else "Administration"
    return f"Rédigé par : {_nom_utilisateur(request.user)} — {libelle}"


def entete_rapport_institutionnel(titre, description, request, largeur):
    """Construit l'en-tête inspiré de la communication du lectorat."""
    styles = _styles_institutionnels()
    aujourd_hui = timezone.localdate()
    largeur_meta = 6.1 * cm
    largeur_logo = 3.2 * cm
    largeur_identite = largeur - largeur_meta - largeur_logo
    image_path = path.join(settings.BASE_DIR, "static", "images", "logo-cathedrale.jpeg")
    if path.exists(image_path):
        visuel = Image(image_path, width=2.6 * cm, height=2.6 * cm, kind="proportional")
    else:
        visuel = Paragraph("", styles["Normal"])

    identite = Paragraph(
        "<font color='#E65A1B'>Cathédrale Notre-Dame du Congo</font><br/>"
        "<font color='#144E8C'>Commission de la Liturgie</font><br/>"
        "<font color='#159447'>Service du Lectorat</font>",
        styles["InstitutionKicker"],
    )
    meta = Paragraph(
        f"Réf. : RPT-{aujourd_hui:%Y%m%d}<br/>"
        f"Kinshasa, le {_date_francaise(aujourd_hui)}",
        styles["InstitutionMeta"],
    )
    bandeau = Table(
        [[visuel, identite, meta]],
        colWidths=[largeur_logo, largeur_identite, largeur_meta],
    )
    bandeau.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LINEBELOW", (0, 0), (-1, -1), .7, colors.black),
    ]))
    return [
        bandeau,
        Spacer(1, .4 * cm),
        Paragraph(titre.upper(), styles["InstitutionTitle"]),
        Paragraph(description, styles["InstitutionDescription"]),
        Paragraph(_redacteur(request), styles["InstitutionAuthor"]),
        Spacer(1, .45 * cm),
    ]


def bloc_signatures_institutionnel(largeur, request):
    """Affiche les signataires requis selon la fonction du rédacteur."""
    styles = _styles_institutionnels()
    redacteur = request.user
    fonction = redacteur.fonction_active
    nom_fonction = fonction.nom_role if fonction else "Administration"
    if nom_fonction == Role.Nom.PRESIDENT:
        signataires = (("Le Président", _nom_utilisateur(redacteur)),)
    else:
        signataires = (
            (f"Rédigé par — {nom_fonction}", _nom_utilisateur(redacteur)),
            ("Le Président", _titulaire(Role.Nom.PRESIDENT)),
        )
    signatures = Table(
        [
            [Paragraph(libelle, styles["SignatureRole"]) for libelle, _ in signataires],
            [Paragraph(nom, styles["SignatureName"]) for _, nom in signataires],
        ],
        colWidths=[largeur / len(signataires)] * len(signataires),
    )
    signatures.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return [Spacer(1, .9 * cm), signatures]


def note_lecture_rapport(texte, largeur):
    """Ajoute une explication concise pour faciliter la lecture du rapport."""
    styles = _styles_institutionnels()
    note = Table(
        [[Paragraph(
            f"<b>NOTE DE LECTURE</b><br/>{escape(texte)}",
            styles["InstitutionAuthor"],
        )]],
        colWidths=[largeur],
    )
    note.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F5F8FC")),
        ("BOX", (0, 0), (-1, -1), .45, colors.HexColor("#B8C9DD")),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return [note, Spacer(1, .45 * cm)]


def pied_page_institutionnel(canvas, document):
    """Dessine le pied commun avec la numérotation des pages."""
    canvas.saveState()
    largeur, _ = canvas._pagesize
    canvas.setStrokeColor(colors.black)
    canvas.setLineWidth(.55)
    canvas.line(document.leftMargin, .82 * cm, largeur - document.rightMargin, .82 * cm)
    canvas.setFillColor(GRIS)
    canvas.setFont("Helvetica", 6.4)
    canvas.drawString(
        document.leftMargin,
        .49 * cm,
        "Archidiocèse de Kinshasa — Cathédrale Notre-Dame du Congo — Service du Lectorat",
    )
    canvas.drawRightString(
        largeur - document.rightMargin,
        .49 * cm,
        f"Page {canvas.getPageNumber()}",
    )
    canvas.restoreState()
