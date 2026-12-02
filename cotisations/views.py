from decimal import Decimal
from html import escape

from django.http import HttpResponse
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q, Sum
from django.utils.dateparse import parse_date
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from comptes.models import Role
from comptes.rapports_pdf import (
    bloc_signatures_institutionnel,
    entete_rapport_institutionnel,
    note_lecture_rapport,
    pied_page_institutionnel,
)
from lecteurs.models import Lecteur
from .models import Cotisation, Depense, HistoriqueFinancier, Recette
from .forms import CotisationForm, DepenseForm, RecetteForm, SoldeCotisationForm
from .services import enregistrer_recu_pdf, generer_recu_pdf, nom_fichier_recu
from comptes.permissions import acces_requis, espace_lecteur_requis, possede_acces


COULEUR_FINANCE_FONCEE = colors.HexColor("#083E34")
COULEUR_FINANCE = colors.HexColor("#117158")
COULEUR_FINANCE_CLAIRE = colors.HexColor("#EAF6F0")
COULEUR_OR = colors.HexColor("#D3A13A")
COULEUR_TEXTE = colors.HexColor("#294A3E")
COULEUR_SECONDAIRE = colors.HexColor("#6F837A")
COULEUR_BORDURE = colors.HexColor("#D8E5DF")
COULEUR_DEPENSE = colors.HexColor("#A84343")

EXCEL_VERT_FONCE = "083E34"
EXCEL_VERT = "117158"
EXCEL_VERT_CLAIR = "EAF6F0"
EXCEL_OR = "D3A13A"
EXCEL_TEXTE = "294A3E"
EXCEL_SECONDAIRE = "6F837A"
EXCEL_BORDURE = "D8E5DF"
EXCEL_DEPENSE = "A84343"


@login_required
@acces_requis("consultation_cotisations")
def liste_cotisations(request):
    recherche = request.GET.get("q", "").strip()
    statut = request.GET.get("statut", "")
    mois = request.GET.get("mois", "")
    annee = request.GET.get("annee", "")
    devise = request.GET.get("devise", "")
    fonction = request.GET.get("fonction", "")
    cotisations = Cotisation.objects.select_related(
        "lecteur__candidat",
        "lecteur__utilisateur__role",
        "lecteur__utilisateur__fonction",
    ).filter(cotisation_initiale__isnull=True).order_by("-date_paiement")

    if recherche:
        cotisations = cotisations.filter(
            Q(recu__icontains=recherche)
            | Q(versements_complementaires__recu__icontains=recherche)
            | Q(periode__icontains=recherche)
            | Q(lecteur__numero_lecteur__icontains=recherche)
            | Q(lecteur__candidat__nom__icontains=recherche)
            | Q(lecteur__candidat__post_nom__icontains=recherche)
            | Q(lecteur__candidat__prenom__icontains=recherche)
        )
        cotisations = cotisations.distinct()
    if statut:
        cotisations = cotisations.filter(statut=statut)
    if mois:
        cotisations = cotisations.filter(mois=mois)
    if annee:
        cotisations = cotisations.filter(annee=annee)
    if devise:
        cotisations = cotisations.filter(devise=devise)
    if fonction:
        cotisations = cotisations.filter(
            Q(lecteur__utilisateur__role__nom_role=fonction)
            | Q(lecteur__utilisateur__fonction__nom_role=fonction)
        )

    return render(request, "cotisations/liste.html", {
        "cotisations": cotisations,
        "recherche": recherche,
        "statut_selectionne": statut,
        "mois_selectionne": mois,
        "annee_selectionnee": annee,
        "devise_selectionnee": devise,
        "fonction_selectionnee": fonction,
        "statuts": Cotisation.STATUT,
        "mois": Cotisation.MOIS,
        "devises": Cotisation.DEVISE,
        "fonctions": Role.objects.filter(
            Q(utilisateur__lecteur__isnull=False)
            | Q(titulaire__lecteur__isnull=False),
        ).distinct().order_by("nom_role"),
    })


@login_required
@espace_lecteur_requis
def mes_cotisations(request):
    """Affiche exclusivement les cotisations du lecteur connecté."""
    lecteur = Lecteur.objects.select_related("candidat").filter(
        utilisateur=request.user,
    ).first()
    cotisations = Cotisation.objects.none()
    if lecteur is not None:
        cotisations = Cotisation.objects.filter(lecteur=lecteur).order_by(
            "-annee",
            "-mois",
            "-date_paiement",
        )

    return render(request, "cotisations/mes_cotisations.html", {
        "lecteur": lecteur,
        "cotisations": cotisations,
    })


@login_required
def telecharger_recu_cotisation(request, cotisation_id):
    cotisation = get_object_or_404(
        Cotisation.objects.select_related(
            "lecteur__candidat", "lecteur__utilisateur"
        ),
        pk=cotisation_id,
    )
    est_proprietaire = (
        cotisation.lecteur.utilisateur_id == request.user.pk
    )
    if not est_proprietaire and not possede_acces(
        request.user, "consultation_cotisations"
    ):
        raise PermissionDenied("Ce reçu appartient à un autre lecteur.")

    contenu = enregistrer_recu_pdf(cotisation)
    response = HttpResponse(contenu, content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="{nom_fichier_recu(cotisation)}"'
    )
    return response


@login_required
@acces_requis("cotisations")
def ajouter_cotisation(request):
    form = CotisationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save(utilisateur=request.user)
        return redirect("liste_cotisations")
    return render(request, "cotisations/ajouter.html", {"form": form})


@login_required
@acces_requis("cotisations")
def modifier_cotisation(request, cotisation_id):
    cotisation = get_object_or_404(Cotisation, pk=cotisation_id)
    form = CotisationForm(request.POST or None, instance=cotisation)
    if request.method == "POST" and form.is_valid():
        form.save(utilisateur=request.user)
        return redirect("liste_cotisations")
    return render(request, "cotisations/ajouter.html", {
        "form": form,
        "mode_modification": True,
    })


@login_required
@acces_requis("consultation_cotisations")
def historique_cotisation(request, cotisation_id):
    cotisation = get_object_or_404(
        Cotisation.objects.select_related(
            "lecteur__candidat",
            "cotisation_initiale",
        ),
        pk=cotisation_id,
    )
    cotisation_initiale = cotisation.cotisation_initiale or cotisation
    versements = list(
        Cotisation.objects.filter(
            Q(pk=cotisation_initiale.pk)
            | Q(cotisation_initiale=cotisation_initiale),
        ).select_related("enregistre_par").order_by("date_paiement", "created_at"),
    )
    total_cumule = Decimal("0")
    for versement in versements:
        total_cumule += versement.montant
        versement.total_cumule = total_cumule
        versement.reste_apres_versement = max(
            (cotisation_initiale.montant_prevu or Decimal("0")) - total_cumule,
            Decimal("0"),
        )
    return render(request, "cotisations/historique_cotisation.html", {
        "cotisation": cotisation_initiale,
        "versements": versements,
    })


@login_required
@acces_requis("cotisations")
def solder_cotisation(request, cotisation_id):
    cotisation = get_object_or_404(
        Cotisation.objects.select_related("lecteur__candidat", "cotisation_initiale"),
        pk=cotisation_id,
    )
    cotisation_initiale = cotisation.cotisation_initiale or cotisation
    reste = cotisation_initiale.reste_a_payer
    if reste is None or reste <= 0:
        messages.info(request, "Cette cotisation est déjà entièrement réglée.")
        return redirect("liste_cotisations")

    form = SoldeCotisationForm(
        request.POST or None,
        initial={"montant": reste},
    )
    if request.method == "POST" and form.is_valid():
        montant = form.cleaned_data["montant"]
        if montant > reste:
            form.add_error(
                "montant",
                "Le versement ne peut pas dépasser le reste à payer.",
            )
        else:
            with transaction.atomic():
                versement_complementaire = Cotisation(
                    lecteur=cotisation_initiale.lecteur,
                    type_cotisation=cotisation_initiale.type_cotisation,
                    precision_type=cotisation_initiale.precision_type,
                    montant=montant,
                    devise=cotisation_initiale.devise,
                    date_paiement=form.cleaned_data["date_paiement"],
                    periode=cotisation_initiale.periode,
                    mois=cotisation_initiale.mois,
                    annee=cotisation_initiale.annee,
                    mode_paiement=form.cleaned_data["mode_paiement"],
                    observation=(
                        f"Versement complémentaire de {cotisation_initiale.recu}. "
                        f"{form.cleaned_data['observation']}"
                    ).strip(),
                    cotisation_initiale=cotisation_initiale,
                    enregistre_par=request.user,
                )
                versement_complementaire._utilisateur_modification = request.user
                versement_complementaire.save()
                cotisation_initiale.refresh_from_db()
                cotisation_initiale.actualiser_statut()
                cotisation_initiale._utilisateur_modification = request.user
                cotisation_initiale.save(update_fields=["statut", "updated_at"])
            messages.success(request, "Versement enregistré : un nouveau reçu a été généré.")
            return redirect("liste_cotisations")

    return render(request, "cotisations/solder.html", {
        "form": form,
        "cotisation": cotisation_initiale,
        "reste": reste,
    })


@login_required
@acces_requis("cotisations")
def liste_recettes(request):
    return _liste_operations_financieres(
        request, Recette, "Recettes", "ajouter_recette", "recette",
    )


@login_required
@acces_requis("cotisations")
def ajouter_recette(request):
    form = RecetteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save(utilisateur=request.user)
        return redirect("liste_recettes")
    return render(request, "cotisations/operation_ajouter.html", {
        "form": form,
        "titre": "Enregistrer une recette",
        "retour_url": "liste_recettes",
    })


@login_required
@acces_requis("cotisations")
def modifier_recette(request, recette_id):
    recette = get_object_or_404(Recette, pk=recette_id)
    form = RecetteForm(request.POST or None, instance=recette)
    if request.method == "POST" and form.is_valid():
        form.save(utilisateur=request.user)
        return redirect("liste_recettes")
    return render(request, "cotisations/operation_ajouter.html", {
        "form": form,
        "titre": "Modifier une recette",
        "retour_url": "liste_recettes",
        "mode_modification": True,
    })


@login_required
@acces_requis("cotisations")
def liste_depenses(request):
    return _liste_operations_financieres(
        request, Depense, "Dépenses", "ajouter_depense", "depense",
    )


def _liste_operations_financieres(request, modele, titre, ajouter_url, type_operation):
    """Construit les listes de recettes et dépenses avec filtres communs."""
    recherche = request.GET.get("q", "").strip()
    categorie = request.GET.get("categorie", "")
    devise = request.GET.get("devise", "")
    date_debut = request.GET.get("date_debut", "")
    date_fin = request.GET.get("date_fin", "")
    operations = modele.objects.select_related("enregistre_par")

    if recherche:
        operations = operations.filter(
            Q(description__icontains=recherche)
            | Q(observation__icontains=recherche)
        )
    categories_autorisees = {valeur for valeur, _ in modele.CATEGORIE}
    if categorie in categories_autorisees:
        operations = operations.filter(categorie=categorie)
    if devise in {valeur for valeur, _ in Cotisation.DEVISE}:
        operations = operations.filter(devise=devise)
    if parse_date(date_debut):
        operations = operations.filter(date__gte=date_debut)
    if parse_date(date_fin):
        operations = operations.filter(date__lte=date_fin)

    totaux_par_devise = {
        total["devise"]: total["total"] or 0
        for total in operations.values("devise").annotate(total=Sum("montant"))
    }
    return render(request, "cotisations/operations_liste.html", {
        "operations": operations,
        "titre": titre,
        "ajouter_url": ajouter_url,
        "type_operation": type_operation,
        "categories": modele.CATEGORIE,
        "devises": Cotisation.DEVISE,
        "recherche": recherche,
        "categorie_selectionnee": categorie,
        "devise_selectionnee": devise,
        "date_debut": date_debut,
        "date_fin": date_fin,
        "totaux": {
            "CDF": totaux_par_devise.get("CDF", 0),
            "USD": totaux_par_devise.get("USD", 0),
        },
    })


@login_required
@acces_requis("cotisations")
def ajouter_depense(request):
    form = DepenseForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        form.save(utilisateur=request.user)
        return redirect("liste_depenses")
    return render(request, "cotisations/operation_ajouter.html", {
        "form": form,
        "titre": "Enregistrer une dépense",
        "retour_url": "liste_depenses",
    })


@login_required
@acces_requis("cotisations")
def modifier_depense(request, depense_id):
    depense = get_object_or_404(Depense, pk=depense_id)
    form = DepenseForm(request.POST or None, request.FILES or None, instance=depense)
    if request.method == "POST" and form.is_valid():
        form.save(utilisateur=request.user)
        return redirect("liste_depenses")
    return render(request, "cotisations/operation_ajouter.html", {
        "form": form,
        "titre": "Modifier une dépense",
        "retour_url": "liste_depenses",
        "mode_modification": True,
    })


@login_required
@acces_requis("cotisations")
def centre_rapports_financiers(request):
    """Propose les filtres avant de générer les exports de cotisations."""
    return render(request, "cotisations/centre_rapports.html", {
        "lecteurs": Cotisation.objects.select_related(
            "lecteur__candidat",
        ).values_list(
            "lecteur_id",
            "lecteur__candidat__nom",
            "lecteur__candidat__post_nom",
            "lecteur__candidat__prenom",
        ).distinct().order_by(
            "lecteur__candidat__nom",
            "lecteur__candidat__post_nom",
        ),
        "devises": Cotisation.DEVISE,
        "mois": Cotisation.MOIS,
        "annees": range(timezone.localdate().year - 4, timezone.localdate().year + 2),
        "annee_actuelle": timezone.localdate().year,
    })


@login_required
@acces_requis("cotisations")
def historique_financier(request):
    """Affiche en lecture seule la traçabilité des opérations financières."""
    type_operation = request.GET.get("type", "")
    action = request.GET.get("action", "")
    historiques = HistoriqueFinancier.objects.select_related("utilisateur")
    if type_operation in HistoriqueFinancier.TypeOperation.values:
        historiques = historiques.filter(type_operation=type_operation)
    if action in HistoriqueFinancier.Action.values:
        historiques = historiques.filter(action=action)

    return render(request, "cotisations/historique_financier.html", {
        "historiques": historiques,
        "types_operation": HistoriqueFinancier.TypeOperation.choices,
        "actions": HistoriqueFinancier.Action.choices,
        "type_selectionne": type_operation,
        "action_selectionnee": action,
    })


def _totaux_mensuels_par_devise(queryset, annee, champ_date):
    """Prépare douze totaux sans jamais mélanger les devises."""
    resultats = {"CDF": [], "USD": []}
    for mois, _ in Cotisation.MOIS:
        filtres = {
            f"{champ_date}__year": annee,
            f"{champ_date}__month": mois,
        }
        totaux = queryset.filter(**filtres).values("devise").annotate(
            total=Sum("montant"),
        )
        par_devise = {total["devise"]: total["total"] for total in totaux}
        for devise in resultats:
            resultats[devise].append(float(par_devise.get(devise, 0) or 0))
    return resultats


@login_required
@acces_requis("cotisations")
def statistiques_financieres(request):
    """Affiche l'évolution annuelle des opérations financières."""
    annee_actuelle = timezone.localdate().year
    try:
        annee = int(request.GET.get("annee", annee_actuelle))
    except (TypeError, ValueError):
        annee = annee_actuelle

    if not 2000 <= annee <= annee_actuelle + 1:
        annee = annee_actuelle

    cotisations = Cotisation.objects.filter(date_paiement__year=annee)
    recettes = Recette.objects.filter(date__year=annee)
    depenses = Depense.objects.filter(date__year=annee)
    evolution = {
        "cotisations": _totaux_mensuels_par_devise(
            cotisations, annee, "date_paiement",
        ),
        "recettes": _totaux_mensuels_par_devise(recettes, annee, "date"),
        "depenses": _totaux_mensuels_par_devise(depenses, annee, "date"),
    }
    totaux = {}
    for devise in ("CDF", "USD"):
        cotisations_total = sum(evolution["cotisations"][devise])
        recettes_total = sum(evolution["recettes"][devise])
        depenses_total = sum(evolution["depenses"][devise])
        totaux[devise] = {
            "cotisations": cotisations_total,
            "recettes": recettes_total,
            "depenses": depenses_total,
            "solde": cotisations_total + recettes_total - depenses_total,
        }

    return render(request, "cotisations/statistiques_financieres.html", {
        "annee": annee,
        "annees": range(annee_actuelle - 4, annee_actuelle + 2),
        "mois": [libelle for _, libelle in Cotisation.MOIS],
        "evolution": evolution,
        "totaux": totaux,
    })


def _cotisations_rapport(request):
    rapport = request.GET.get("type", "mensuel")
    aujourd_hui = timezone.localdate()
    cotisations = Cotisation.objects.select_related("lecteur__candidat")
    titre = "Rapport des cotisations"
    if rapport == "annuel":
        cotisations = cotisations.filter(annee=aujourd_hui.year)
        titre = f"Rapport annuel {aujourd_hui.year}"
    elif rapport == "retards":
        cotisations = cotisations.exclude(statut="PAYE")
        titre = "Rapport des cotisations en retard"
    elif rapport == "devise":
        devise = request.GET.get("devise", "CDF")
        cotisations = cotisations.filter(devise=devise)
        titre = f"Rapport des cotisations en {devise}"
    elif rapport == "lecteur":
        lecteur_id = request.GET.get("lecteur")
        if lecteur_id:
            cotisations = cotisations.filter(lecteur_id=lecteur_id)
        titre = "Rapport par lecteur"
    else:
        cotisations = cotisations.filter(
            mois=aujourd_hui.month,
            annee=aujourd_hui.year,
        )
        titre = f"Rapport mensuel {aujourd_hui.strftime('%B %Y')}"
    return titre, cotisations.order_by("lecteur__candidat__nom", "date_paiement")


def _styles_pdf_financier():
    styles = getSampleStyleSheet()
    return {
        "institution": ParagraphStyle(
            "Institution",
            parent=styles["Normal"],
            textColor=colors.white,
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=13,
        ),
        "institution_detail": ParagraphStyle(
            "InstitutionDetail",
            parent=styles["Normal"],
            textColor=colors.HexColor("#CBE2D9"),
            fontSize=6.8,
            leading=9,
        ),
        "document_type": ParagraphStyle(
            "DocumentType",
            parent=styles["Normal"],
            textColor=colors.HexColor("#F0D48A"),
            fontName="Helvetica-Bold",
            fontSize=6.5,
            leading=8,
            alignment=TA_RIGHT,
        ),
        "date": ParagraphStyle(
            "DocumentDate",
            parent=styles["Normal"],
            textColor=colors.white,
            fontSize=6.5,
            leading=9,
            alignment=TA_RIGHT,
        ),
        "title": ParagraphStyle(
            "FinancialTitle",
            parent=styles["Title"],
            textColor=COULEUR_FINANCE_FONCEE,
            fontName="Helvetica-Bold",
            fontSize=16,
            leading=20,
            spaceAfter=3,
        ),
        "subtitle": ParagraphStyle(
            "FinancialSubtitle",
            parent=styles["Normal"],
            textColor=COULEUR_SECONDAIRE,
            fontSize=7,
            leading=10,
        ),
        "section": ParagraphStyle(
            "FinancialSection",
            parent=styles["Heading2"],
            textColor=COULEUR_FINANCE_FONCEE,
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=13,
            spaceBefore=4,
            spaceAfter=7,
        ),
        "cell": ParagraphStyle(
            "FinancialCell",
            parent=styles["Normal"],
            textColor=COULEUR_TEXTE,
            fontSize=6.4,
            leading=8,
        ),
        "cell_center": ParagraphStyle(
            "FinancialCellCenter",
            parent=styles["Normal"],
            textColor=COULEUR_TEXTE,
            fontSize=6.4,
            leading=8,
            alignment=TA_CENTER,
        ),
        "cell_right": ParagraphStyle(
            "FinancialCellRight",
            parent=styles["Normal"],
            textColor=COULEUR_TEXTE,
            fontSize=6.4,
            leading=8,
            alignment=TA_RIGHT,
        ),
        "metric_label": ParagraphStyle(
            "MetricLabel",
            parent=styles["Normal"],
            textColor=COULEUR_SECONDAIRE,
            fontSize=6,
            leading=8,
        ),
        "metric_value": ParagraphStyle(
            "MetricValue",
            parent=styles["Normal"],
            textColor=COULEUR_FINANCE_FONCEE,
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11,
        ),
    }


def _texte_pdf(valeur, style):
    return Paragraph(escape(str(valeur or "—")), style)


def _montant_pdf(valeur):
    if valeur is None:
        return "—"
    return f"{Decimal(valeur):,.2f}".replace(",", " ")


def _entete_rapport_financier(titre, description, styles, request):
    return entete_rapport_institutionnel(
        titre,
        description,
        request,
        27.3 * cm,
    )


def _pied_page_financier(canvas, document):
    pied_page_institutionnel(canvas, document)


def _style_tableau_financier(nombre_lignes, colonnes_montant=()):
    commandes = [
        ("BACKGROUND", (0, 0), (-1, 0), COULEUR_FINANCE_FONCEE),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 6.4),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), .35, COULEUR_BORDURE),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    for ligne in range(1, nombre_lignes):
        if ligne % 2 == 0:
            commandes.append(
                ("BACKGROUND", (0, ligne), (-1, ligne), colors.HexColor("#F5FAF7"))
            )
    for colonne in colonnes_montant:
        commandes.append(("ALIGN", (colonne, 1), (colonne, -1), "RIGHT"))
    return TableStyle(commandes)


@login_required
@acces_requis("cotisations")
def rapport_financier_pdf(request):
    titre, queryset = _cotisations_rapport(request)
    cotisations = list(queryset)
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="rapport-financier.pdf"'
    document = SimpleDocTemplate(
        response,
        pagesize=landscape(A4),
        rightMargin=1.2 * cm,
        leftMargin=1.2 * cm,
        topMargin=1.1 * cm,
        bottomMargin=1.45 * cm,
        title=titre,
        author="Service du Lectorat",
    )
    styles = _styles_pdf_financier()
    contenu = _entete_rapport_financier(
        titre,
        "Détail des cotisations correspondant aux critères sélectionnés.",
        styles,
        request,
    )
    contenu.extend(note_lecture_rapport(
        "Les lignes retenues respectent les filtres choisis. Un paiement "
        "partiel peut laisser un reste à payer ; les montants CDF et USD "
        "sont présentés séparément et ne sont jamais additionnés.",
        document.width,
    ))

    synthese = []
    for devise in ("CDF", "USD"):
        elements = [cotisation for cotisation in cotisations if cotisation.devise == devise]
        paye = sum((cotisation.montant or Decimal("0") for cotisation in elements), Decimal("0"))
        reste = sum(
            (
                cotisation.reste_a_payer or Decimal("0")
                for cotisation in elements
            ),
            Decimal("0"),
        )
        synthese.append([
            _texte_pdf(f"{devise} — {len(elements)} ligne(s)", styles["metric_label"]),
            _texte_pdf(f"{_montant_pdf(paye)} payé", styles["metric_value"]),
            _texte_pdf(f"{_montant_pdf(reste)} restant", styles["metric_label"]),
        ])
    table_synthese = Table(synthese, colWidths=[4.3 * cm, 4.3 * cm, 4.3 * cm])
    table_synthese.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F7FBF9")),
        ("BOX", (0, 0), (-1, -1), .45, COULEUR_BORDURE),
        ("INNERGRID", (0, 0), (-1, -1), .35, COULEUR_BORDURE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    contenu.extend([
        Paragraph("Synthèse du rapport", styles["section"]),
        table_synthese,
        Spacer(1, .4 * cm),
        Paragraph("Détail des cotisations", styles["section"]),
    ])

    data = [["Lecteur", "Type", "Période", "Prévu", "Payé", "Reste", "Devise", "Statut"]]
    for cotisation in cotisations:
        data.append([
            _texte_pdf(cotisation.lecteur.candidat, styles["cell"]),
            _texte_pdf(cotisation.libelle_type_cotisation, styles["cell"]),
            _texte_pdf(cotisation.periode, styles["cell_center"]),
            _texte_pdf(_montant_pdf(cotisation.montant_prevu), styles["cell_right"]),
            _texte_pdf(_montant_pdf(cotisation.montant), styles["cell_right"]),
            _texte_pdf(_montant_pdf(cotisation.reste_a_payer), styles["cell_right"]),
            _texte_pdf(cotisation.devise, styles["cell_center"]),
            _texte_pdf(cotisation.get_statut_display(), styles["cell_center"]),
        ])
    if len(data) == 1:
        data.append([
            _texte_pdf("Aucune cotisation correspondant aux critères.", styles["cell"]),
            "", "", "", "", "", "", "",
        ])
    table = Table(
        data,
        repeatRows=1,
        colWidths=[4.2 * cm, 3.5 * cm, 3 * cm, 2.7 * cm, 2.7 * cm, 2.7 * cm, 1.7 * cm, 2.5 * cm],
    )
    table.setStyle(_style_tableau_financier(len(data), colonnes_montant=(3, 4, 5)))
    if len(data) == 2 and not cotisations:
        table.setStyle(TableStyle([("SPAN", (0, 1), (-1, 1))]))
    contenu.append(table)
    contenu.extend(bloc_signatures_institutionnel(document.width, request))
    document.build(
        contenu,
        onFirstPage=_pied_page_financier,
        onLaterPages=_pied_page_financier,
    )
    return response


def _configurer_classeur_financier(workbook, titre):
    workbook.properties.title = titre
    workbook.properties.subject = "Rapport financier du Service du Lectorat"
    workbook.properties.creator = "Gestion des Lecteurs"
    workbook.properties.keywords = "trésorerie, cotisations, CDF, USD"
    workbook.properties.description = (
        "Document généré automatiquement à partir des données financières."
    )


def _preparer_feuille_financiere(
    feuille,
    titre,
    description,
    entetes,
    largeurs,
):
    derniere_colonne = len(entetes)
    derniere_lettre = get_column_letter(derniere_colonne)
    feuille.sheet_view.showGridLines = False
    feuille.freeze_panes = "A6"
    feuille.auto_filter.ref = f"A5:{derniere_lettre}5"
    feuille.print_title_rows = "1:5"
    feuille.page_setup.orientation = "landscape"
    feuille.page_setup.fitToWidth = 1
    feuille.page_setup.fitToHeight = 0
    feuille.sheet_properties.pageSetUpPr.fitToPage = True
    feuille.oddFooter.center.text = (
        "Service du Lectorat — Document financier confidentiel"
    )
    feuille.oddFooter.right.text = "Page &P / &N"

    feuille.merge_cells(start_row=1, start_column=1, end_row=1, end_column=derniere_colonne)
    cellule_titre = feuille.cell(row=1, column=1, value=titre)
    cellule_titre.fill = PatternFill("solid", fgColor=EXCEL_VERT_FONCE)
    cellule_titre.font = Font(color="FFFFFF", bold=True, size=16)
    cellule_titre.alignment = Alignment(vertical="center")
    feuille.row_dimensions[1].height = 30
    for colonne in range(2, derniere_colonne + 1):
        feuille.cell(row=1, column=colonne).fill = PatternFill(
            "solid", fgColor=EXCEL_VERT_FONCE
        )

    feuille.merge_cells(start_row=2, start_column=1, end_row=2, end_column=derniere_colonne)
    cellule_description = feuille.cell(row=2, column=1, value=description)
    cellule_description.fill = PatternFill("solid", fgColor=EXCEL_VERT_CLAIR)
    cellule_description.font = Font(color=EXCEL_TEXTE, italic=True, size=10)
    cellule_description.alignment = Alignment(vertical="center")
    for colonne in range(2, derniere_colonne + 1):
        feuille.cell(row=2, column=colonne).fill = PatternFill(
            "solid", fgColor=EXCEL_VERT_CLAIR
        )

    feuille.merge_cells(start_row=3, start_column=1, end_row=3, end_column=derniere_colonne)
    cellule_meta = feuille.cell(
        row=3,
        column=1,
        value=(
            f"Généré le {timezone.localtime().strftime('%d/%m/%Y à %H:%M')} — "
            "CDF et USD présentés séparément"
        ),
    )
    cellule_meta.font = Font(color=EXCEL_SECONDAIRE, size=9)
    cellule_meta.alignment = Alignment(vertical="center")

    bordure = Side(style="thin", color=EXCEL_BORDURE)
    for index, libelle in enumerate(entetes, start=1):
        cellule = feuille.cell(row=5, column=index, value=libelle)
        cellule.fill = PatternFill("solid", fgColor=EXCEL_VERT)
        cellule.font = Font(color="FFFFFF", bold=True, size=10)
        cellule.alignment = Alignment(horizontal="center", vertical="center")
        cellule.border = Border(bottom=bordure)
    feuille.row_dimensions[5].height = 23

    for index, largeur in enumerate(largeurs, start=1):
        feuille.column_dimensions[get_column_letter(index)].width = largeur


def _styliser_donnees_financieres(
    feuille,
    premiere_ligne,
    derniere_ligne,
    colonnes_montants=(),
):
    bordure = Side(style="thin", color=EXCEL_BORDURE)
    for ligne in range(premiere_ligne, derniere_ligne + 1):
        remplissage = "FFFFFF" if ligne % 2 == 0 else "F5FAF7"
        for cellule in feuille[ligne]:
            cellule.fill = PatternFill("solid", fgColor=remplissage)
            cellule.font = Font(color=EXCEL_TEXTE, size=9)
            cellule.alignment = Alignment(vertical="center", wrap_text=True)
            cellule.border = Border(bottom=bordure)
        for colonne in colonnes_montants:
            cellule = feuille.cell(row=ligne, column=colonne)
            cellule.number_format = '#,##0.00'
            cellule.alignment = Alignment(horizontal="right", vertical="center")
        feuille.row_dimensions[ligne].height = 21


@login_required
@acces_requis("cotisations")
def rapport_financier_excel(request):
    titre, queryset = _cotisations_rapport(request)
    cotisations = list(queryset)
    workbook = Workbook()
    _configurer_classeur_financier(workbook, titre)

    feuille_synthese = workbook.active
    feuille_synthese.title = "Synthèse"
    _preparer_feuille_financiere(
        feuille_synthese,
        titre,
        "Vue récapitulative des cotisations sélectionnées, séparée par devise.",
        ["Devise", "Nombre de lignes", "Montant payé", "Reste à payer"],
        [16, 18, 22, 22],
    )
    for devise in ("CDF", "USD"):
        elements = [
            cotisation
            for cotisation in cotisations
            if cotisation.devise == devise
        ]
        feuille_synthese.append([
            devise,
            len(elements),
            sum(
                (cotisation.montant or Decimal("0") for cotisation in elements),
                Decimal("0"),
            ),
            sum(
                (
                    cotisation.reste_a_payer or Decimal("0")
                    for cotisation in elements
                ),
                Decimal("0"),
            ),
        ])
    _styliser_donnees_financieres(
        feuille_synthese,
        6,
        7,
        colonnes_montants=(3, 4),
    )
    for ligne in (6, 7):
        feuille_synthese.cell(ligne, 1).font = Font(
            color=EXCEL_VERT_FONCE,
            bold=True,
            size=10,
        )

    feuille = workbook.create_sheet("Cotisations")
    _preparer_feuille_financiere(
        feuille,
        titre,
        "Détail des cotisations correspondant aux critères du rapport.",
        ["Lecteur", "Type", "Période", "Prévu", "Payé", "Reste", "Devise", "Statut"],
        [26, 20, 18, 16, 16, 16, 11, 16],
    )
    for cotisation in cotisations:
        feuille.append([
            str(cotisation.lecteur.candidat),
            cotisation.libelle_type_cotisation,
            cotisation.periode,
            cotisation.montant_prevu,
            cotisation.montant,
            cotisation.reste_a_payer,
            cotisation.devise,
            cotisation.get_statut_display(),
        ])
    if cotisations:
        _styliser_donnees_financieres(
            feuille,
            6,
            5 + len(cotisations),
            colonnes_montants=(4, 5, 6),
        )
        for ligne, cotisation in enumerate(cotisations, start=6):
            statut = feuille.cell(ligne, 8)
            if cotisation.statut == "PAYE":
                statut.fill = PatternFill("solid", fgColor="E5F7ED")
                statut.font = Font(color=EXCEL_VERT, bold=True, size=9)
            elif cotisation.statut == "PARTIEL":
                statut.fill = PatternFill("solid", fgColor="FFF0D7")
                statut.font = Font(color="A66B10", bold=True, size=9)
            else:
                statut.fill = PatternFill("solid", fgColor="FBE9E9")
                statut.font = Font(color=EXCEL_DEPENSE, bold=True, size=9)
            statut.alignment = Alignment(horizontal="center", vertical="center")
        feuille.auto_filter.ref = f"A5:H{5 + len(cotisations)}"
    else:
        feuille.append(["Aucune cotisation correspondant aux critères."])
        feuille.merge_cells("A6:H6")
        cellule_vide = feuille["A6"]
        cellule_vide.font = Font(color=EXCEL_SECONDAIRE, italic=True, size=10)
        cellule_vide.alignment = Alignment(horizontal="center", vertical="center")
        feuille.row_dimensions[6].height = 34

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = 'attachment; filename="rapport-financier.xlsx"'
    workbook.save(response)
    return response


def _rapport_tresorerie(request):
    """Prépare un état de trésorerie sans convertir ni mélanger les devises."""
    aujourd_hui = timezone.localdate()
    try:
        annee = int(request.GET.get("annee", aujourd_hui.year))
    except (TypeError, ValueError):
        annee = aujourd_hui.year
    if not 2000 <= annee <= aujourd_hui.year + 1:
        annee = aujourd_hui.year

    try:
        mois = int(request.GET.get("mois", ""))
    except (TypeError, ValueError):
        mois = None
    if mois not in range(1, 13):
        mois = None
    devise = request.GET.get("devise", "")
    if devise not in {valeur for valeur, _ in Cotisation.DEVISE}:
        devise = ""

    def filtrer(queryset, champ_date):
        filtres = {f"{champ_date}__year": annee}
        if mois:
            filtres[f"{champ_date}__month"] = mois
        if devise:
            filtres["devise"] = devise
        return queryset.filter(**filtres)

    cotisations = filtrer(
        Cotisation.objects.select_related("lecteur__candidat"), "date_paiement",
    )
    recettes = filtrer(Recette.objects.all(), "date")
    depenses = filtrer(Depense.objects.all(), "date")

    def totaux(queryset):
        resultat = {"CDF": Decimal("0"), "USD": Decimal("0")}
        for total in queryset.values("devise").annotate(total=Sum("montant")):
            if total["devise"] in resultat:
                resultat[total["devise"]] = total["total"] or Decimal("0")
        return resultat

    totaux_cotisations = totaux(cotisations)
    totaux_recettes = totaux(recettes)
    totaux_depenses = totaux(depenses)
    synthese = {
        monnaie: {
            "cotisations": totaux_cotisations[monnaie],
            "recettes": totaux_recettes[monnaie],
            "depenses": totaux_depenses[monnaie],
            "solde": (
                totaux_cotisations[monnaie]
                + totaux_recettes[monnaie]
                - totaux_depenses[monnaie]
            ),
        }
        for monnaie in ("CDF", "USD")
    }
    operations = []
    for cotisation in cotisations:
        operations.append({
            "date": cotisation.date_paiement,
            "type": "Cotisation",
            "description": f"{cotisation.lecteur.candidat} — {cotisation.periode}",
            "montant": cotisation.montant,
            "devise": cotisation.devise or "—",
        })
    for recette in recettes:
        operations.append({
            "date": recette.date,
            "type": "Recette",
            "description": recette.description,
            "montant": recette.montant,
            "devise": recette.devise,
        })
    for depense in depenses:
        operations.append({
            "date": depense.date,
            "type": "Dépense",
            "description": depense.description,
            "montant": depense.montant,
            "devise": depense.devise,
        })
    operations.sort(key=lambda operation: operation["date"], reverse=True)
    periode = str(annee)
    if mois:
        periode = f"{dict(Cotisation.MOIS)[mois]} {annee}"
    if devise:
        periode = f"{periode} — {devise}"
    return f"État de trésorerie — {periode}", synthese, operations


@login_required
@acces_requis("cotisations")
def rapport_tresorerie_pdf(request):
    titre, synthese, operations = _rapport_tresorerie(request)
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="etat-tresorerie.pdf"'
    document = SimpleDocTemplate(
        response,
        pagesize=landscape(A4),
        rightMargin=1.2 * cm,
        leftMargin=1.2 * cm,
        topMargin=1.1 * cm,
        bottomMargin=1.45 * cm,
        title=titre,
        author="Service du Lectorat",
    )
    styles = _styles_pdf_financier()
    contenu = _entete_rapport_financier(
        titre,
        "Synthèse des entrées, des sorties et du solde disponible par devise.",
        styles,
        request,
    )
    contenu.extend(note_lecture_rapport(
        "Le solde est calculé, pour chaque devise, à partir des cotisations "
        "et recettes, moins les dépenses. Les devises sont volontairement "
        "séparées afin de conserver une lecture financière fiable.",
        document.width,
    ))
    donnees_synthese = [["Devise", "Cotisations", "Autres recettes", "Dépenses", "Solde"]]
    for devise in ("CDF", "USD"):
        total = synthese[devise]
        donnees_synthese.append([
            _texte_pdf(devise, styles["cell_center"]),
            _texte_pdf(_montant_pdf(total["cotisations"]), styles["cell_right"]),
            _texte_pdf(_montant_pdf(total["recettes"]), styles["cell_right"]),
            _texte_pdf(_montant_pdf(total["depenses"]), styles["cell_right"]),
            _texte_pdf(_montant_pdf(total["solde"]), styles["cell_right"]),
        ])
    donnees_operations = [["Date", "Type", "Description", "Montant", "Devise"]]
    for operation in operations:
        signe = "- " if operation["type"] == "Dépense" else "+ "
        donnees_operations.append([
            _texte_pdf(operation["date"].strftime("%d/%m/%Y"), styles["cell_center"]),
            _texte_pdf(operation["type"], styles["cell_center"]),
            _texte_pdf(operation["description"], styles["cell"]),
            _texte_pdf(
                f"{signe}{_montant_pdf(operation['montant'])}",
                styles["cell_right"],
            ),
            _texte_pdf(operation["devise"], styles["cell_center"]),
        ])
    if len(donnees_operations) == 1:
        donnees_operations.append([
            "", "", _texte_pdf("Aucune opération pour cette période.", styles["cell"]), "", "",
        ])

    table_synthese = Table(
        donnees_synthese,
        repeatRows=1,
        colWidths=[2.7 * cm, 5.2 * cm, 5.2 * cm, 5.2 * cm, 5.2 * cm],
    )
    table_synthese.setStyle(
        _style_tableau_financier(len(donnees_synthese), colonnes_montant=(1, 2, 3, 4))
    )
    table_synthese.setStyle(TableStyle([
        ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
        ("TEXTCOLOR", (-1, 1), (-1, -1), COULEUR_FINANCE),
    ]))
    table_operations = Table(
        donnees_operations,
        repeatRows=1,
        colWidths=[3.1 * cm, 3 * cm, 10.5 * cm, 5 * cm, 2.4 * cm],
    )
    table_operations.setStyle(
        _style_tableau_financier(len(donnees_operations), colonnes_montant=(3,))
    )
    for index, operation in enumerate(operations, start=1):
        couleur = COULEUR_DEPENSE if operation["type"] == "Dépense" else COULEUR_FINANCE
        table_operations.setStyle(TableStyle([
            ("TEXTCOLOR", (1, index), (1, index), couleur),
            ("TEXTCOLOR", (3, index), (3, index), couleur),
        ]))
    if len(donnees_operations) == 2 and not operations:
        table_operations.setStyle(TableStyle([("SPAN", (0, 1), (-1, 1))]))

    contenu.extend([
        Paragraph("Synthèse par devise", styles["section"]),
        table_synthese,
        Spacer(1, .5 * cm),
        Paragraph(f"Journal des opérations — {len(operations)} entrée(s)", styles["section"]),
        table_operations,
    ])
    contenu.extend(bloc_signatures_institutionnel(document.width, request))
    document.build(
        contenu,
        onFirstPage=_pied_page_financier,
        onLaterPages=_pied_page_financier,
    )
    return response


@login_required
@acces_requis("cotisations")
def rapport_tresorerie_excel(request):
    titre, synthese, operations = _rapport_tresorerie(request)
    workbook = Workbook()
    _configurer_classeur_financier(workbook, titre)

    feuille_synthese = workbook.active
    feuille_synthese.title = "Synthèse"
    _preparer_feuille_financiere(
        feuille_synthese,
        titre,
        "Cotisations, autres recettes, dépenses et solde disponible par devise.",
        ["Devise", "Cotisations", "Autres recettes", "Dépenses", "Solde"],
        [15, 20, 20, 20, 20],
    )
    for devise in ("CDF", "USD"):
        total = synthese[devise]
        feuille_synthese.append([
            devise, total["cotisations"], total["recettes"],
            total["depenses"], total["solde"],
        ])
    _styliser_donnees_financieres(
        feuille_synthese,
        6,
        7,
        colonnes_montants=(2, 3, 4, 5),
    )
    for ligne in (6, 7):
        feuille_synthese.cell(ligne, 1).font = Font(
            color=EXCEL_VERT_FONCE,
            bold=True,
            size=10,
        )
        cellule_solde = feuille_synthese.cell(ligne, 5)
        cellule_solde.fill = PatternFill("solid", fgColor="E5F7ED")
        cellule_solde.font = Font(color=EXCEL_VERT, bold=True, size=10)

    feuille_operations = workbook.create_sheet("Opérations")
    _preparer_feuille_financiere(
        feuille_operations,
        titre,
        "Journal chronologique des opérations incluses dans l’état de trésorerie.",
        ["Date", "Type", "Description", "Montant", "Devise"],
        [15, 16, 42, 20, 12],
    )
    for operation in operations:
        feuille_operations.append([
            operation["date"], operation["type"], operation["description"],
            operation["montant"], operation["devise"],
        ])
    if operations:
        _styliser_donnees_financieres(
            feuille_operations,
            6,
            5 + len(operations),
            colonnes_montants=(4,),
        )
        for ligne, operation in enumerate(operations, start=6):
            cellule_date = feuille_operations.cell(ligne, 1)
            cellule_date.number_format = "dd/mm/yyyy"
            cellule_type = feuille_operations.cell(ligne, 2)
            cellule_montant = feuille_operations.cell(ligne, 4)
            if operation["type"] == "Dépense":
                cellule_type.fill = PatternFill("solid", fgColor="FBE9E9")
                cellule_type.font = Font(color=EXCEL_DEPENSE, bold=True, size=9)
                cellule_montant.font = Font(color=EXCEL_DEPENSE, bold=True, size=9)
                cellule_montant.value = -abs(operation["montant"])
            else:
                cellule_type.fill = PatternFill("solid", fgColor="E5F7ED")
                cellule_type.font = Font(color=EXCEL_VERT, bold=True, size=9)
                cellule_montant.font = Font(color=EXCEL_VERT, bold=True, size=9)
            cellule_type.alignment = Alignment(
                horizontal="center",
                vertical="center",
            )
        feuille_operations.auto_filter.ref = f"A5:E{5 + len(operations)}"
    else:
        feuille_operations.append(["Aucune opération pour cette période."])
        feuille_operations.merge_cells("A6:E6")
        cellule_vide = feuille_operations["A6"]
        cellule_vide.font = Font(color=EXCEL_SECONDAIRE, italic=True, size=10)
        cellule_vide.alignment = Alignment(
            horizontal="center",
            vertical="center",
        )
        feuille_operations.row_dimensions[6].height = 34

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="etat-tresorerie.xlsx"'
    workbook.save(response)
    return response
