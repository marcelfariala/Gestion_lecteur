from decimal import Decimal

from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Sum
from django.utils.dateparse import parse_date
from django.utils import timezone
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from comptes.models import Role
from lecteurs.models import Lecteur
from .models import Cotisation, Depense, HistoriqueFinancier, Recette
from .forms import CotisationForm, DepenseForm, RecetteForm
from comptes.permissions import acces_requis, espace_lecteur_requis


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
    ).order_by("-date_paiement")

    if recherche:
        cotisations = cotisations.filter(
            Q(recu__icontains=recherche)
            | Q(periode__icontains=recherche)
            | Q(lecteur__numero_lecteur__icontains=recherche)
            | Q(lecteur__candidat__nom__icontains=recherche)
            | Q(lecteur__candidat__post_nom__icontains=recherche)
            | Q(lecteur__candidat__prenom__icontains=recherche)
        )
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
            lecteur__utilisateur__role__nom_role=fonction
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
            utilisateur__lecteur__isnull=False,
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


@login_required
@acces_requis("cotisations")
def rapport_financier_pdf(request):
    titre, cotisations = _cotisations_rapport(request)
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="rapport-financier.pdf"'
    document = SimpleDocTemplate(response, pagesize=landscape(A4), rightMargin=1*cm, leftMargin=1*cm, topMargin=1*cm, bottomMargin=1*cm)
    styles = getSampleStyleSheet()
    data = [["Lecteur", "Période", "Prévu", "Payé", "Reste", "Devise", "Statut"]]
    for cotisation in cotisations:
        data.append([str(cotisation.lecteur.candidat), cotisation.periode, str(cotisation.montant_prevu or "—"), str(cotisation.montant), str(cotisation.reste_a_payer if cotisation.reste_a_payer is not None else "—"), cotisation.devise or "—", cotisation.get_statut_display()])
    if len(data) == 1:
        data.append(["Aucune cotisation.", "", "", "", "", "", ""])
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#073b82")), ("TEXTCOLOR", (0,0), (-1,0), colors.white), ("GRID", (0,0), (-1,-1), .25, colors.grey), ("PADDING", (0,0), (-1,-1), 6)]))
    document.build([Paragraph(titre, styles["Title"]), Spacer(1, .4*cm), table])
    return response


@login_required
@acces_requis("cotisations")
def rapport_financier_excel(request):
    titre, cotisations = _cotisations_rapport(request)
    workbook = Workbook()
    feuille = workbook.active
    feuille.title = "Cotisations"
    feuille.append([titre])
    feuille.append(["Lecteur", "Période", "Prévu", "Payé", "Reste", "Devise", "Statut"])
    for cotisation in cotisations:
        feuille.append([str(cotisation.lecteur.candidat), cotisation.periode, cotisation.montant_prevu, cotisation.montant, cotisation.reste_a_payer, cotisation.devise, cotisation.get_statut_display()])
    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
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
        response, pagesize=landscape(A4), rightMargin=1 * cm, leftMargin=1 * cm,
        topMargin=1 * cm, bottomMargin=1 * cm,
    )
    styles = getSampleStyleSheet()
    donnees_synthese = [["Devise", "Cotisations", "Autres recettes", "Dépenses", "Solde"]]
    for devise in ("CDF", "USD"):
        total = synthese[devise]
        donnees_synthese.append([
            devise, str(total["cotisations"]), str(total["recettes"]),
            str(total["depenses"]), str(total["solde"]),
        ])
    donnees_operations = [["Date", "Type", "Description", "Montant", "Devise"]]
    for operation in operations:
        donnees_operations.append([
            operation["date"].strftime("%d/%m/%Y"), operation["type"],
            operation["description"], str(operation["montant"]), operation["devise"],
        ])
    if len(donnees_operations) == 1:
        donnees_operations.append(["", "", "Aucune opération.", "", ""])

    style_table = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#073b82")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), .25, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 6),
    ])
    table_synthese = Table(donnees_synthese, repeatRows=1)
    table_synthese.setStyle(style_table)
    table_operations = Table(donnees_operations, repeatRows=1)
    table_operations.setStyle(style_table)
    document.build([
        Paragraph(titre, styles["Title"]), Spacer(1, .4 * cm),
        Paragraph("Synthèse par devise", styles["Heading2"]), table_synthese,
        Spacer(1, .5 * cm), Paragraph("Opérations", styles["Heading2"]),
        table_operations,
    ])
    return response


@login_required
@acces_requis("cotisations")
def rapport_tresorerie_excel(request):
    titre, synthese, operations = _rapport_tresorerie(request)
    workbook = Workbook()
    feuille_synthese = workbook.active
    feuille_synthese.title = "Synthèse"
    feuille_synthese.append([titre])
    feuille_synthese.append(["Devise", "Cotisations", "Autres recettes", "Dépenses", "Solde"])
    for devise in ("CDF", "USD"):
        total = synthese[devise]
        feuille_synthese.append([
            devise, total["cotisations"], total["recettes"],
            total["depenses"], total["solde"],
        ])
    feuille_operations = workbook.create_sheet("Opérations")
    feuille_operations.append(["Date", "Type", "Description", "Montant", "Devise"])
    for operation in operations:
        feuille_operations.append([
            operation["date"], operation["type"], operation["description"],
            operation["montant"], operation["devise"],
        ])
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="etat-tresorerie.xlsx"'
    workbook.save(response)
    return response
