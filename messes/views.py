from calendar import Calendar
from datetime import date, datetime, time, timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone

from .forms import (
    AffectationForm,
    ChoisirRemplacantForm,
    DisponibiliteLecteurForm,
    MesseForm,
    ProgrammationMesseForm,
    ProgrammeHebdomadaireForm,
)
from .models import (
    Affectation,
    DisponibiliteLecteur,
    HistoriqueMesse,
    Messe,
    RemplacementMesse,
)
from notifications.services import envoyer_affectation_messe
from comptes.permissions import acces_requis, espace_lecteur_requis


@login_required
@acces_requis("messes")
def liste_messes(request):
    recherche = request.GET.get("q", "").strip()
    messes = Messe.objects.annotate(
        nombre_affectations=Count("affectation")
    ).order_by("-date_messe", "-heure_debut")

    if recherche:
        messes = messes.filter(
            Q(nom__icontains=recherche) | Q(lieu__icontains=recherche)
        )

    return render(request, "messes/liste.html", {
        "messes": messes,
        "recherche": recherche,
    })


@login_required
@acces_requis("messes")
def tableau_bord_messes(request):
    """Affiche les indicateurs et les prochaines messes du module."""
    aujourd_hui = timezone.localdate()
    debut_semaine = aujourd_hui - timedelta(days=aujourd_hui.weekday())
    fin_semaine = debut_semaine + timedelta(days=6)
    debut_mois = aujourd_hui.replace(day=1)
    if aujourd_hui.month == 12:
        fin_mois = aujourd_hui.replace(year=aujourd_hui.year + 1, month=1, day=1)
    else:
        fin_mois = aujourd_hui.replace(month=aujourd_hui.month + 1, day=1)

    messes_semaine = Messe.objects.filter(
        date_messe__range=(debut_semaine, fin_semaine)
    )
    prochaines_messes = Messe.objects.filter(
        date_messe__gte=aujourd_hui
    ).annotate(
        nombre_affectations=Count("affectation")
    ).order_by("date_messe", "heure_debut")[:10]

    contexte = {
        "debut_semaine": debut_semaine,
        "fin_semaine": fin_semaine,
        "messes_semaine": messes_semaine.count(),
        "messes_mois": Messe.objects.filter(
            date_messe__gte=debut_mois,
            date_messe__lt=fin_mois,
        ).count(),
        "lecteurs_assignes": Affectation.objects.filter(
            messe__date_messe__range=(debut_semaine, fin_semaine)
        ).count(),
        "lecteurs_disponibles": DisponibiliteLecteur.lecteurs_disponibles_pour(
            aujourd_hui
        ).count(),
        "remplacements_a_traiter": RemplacementMesse.objects.filter(
            statut=RemplacementMesse.Statut.EN_ATTENTE,
            affectation__messe__date_messe__gte=aujourd_hui,
        ).count(),
        "messes_semaine_0600": messes_semaine.filter(
            type_messe=Messe.Type.SEMAINE
        ).count(),
        "messes_samedi_dimanche": messes_semaine.filter(
            type_messe__in=(Messe.Type.SAMEDI, Messe.Type.DOMINICALE)
        ).count(),
        "prochaines_messes": prochaines_messes,
    }
    return render(request, "messes/tableau_bord.html", contexte)


@login_required
@acces_requis("messes")
def calendrier_messes(request):
    """Calendrier mensuel ou hebdomadaire, filtrable par type de messe."""
    aujourd_hui = timezone.localdate()
    vue = request.GET.get("vue", "mois")
    type_messe = request.GET.get("type_messe", "")
    try:
        date_reference = date.fromisoformat(
            request.GET.get("date_reference", aujourd_hui.isoformat())
        )
    except ValueError:
        date_reference = aujourd_hui

    if vue == "semaine":
        debut = date_reference - timedelta(days=date_reference.weekday())
        fin = debut + timedelta(days=6)
        semaines = [[debut + timedelta(days=index) for index in range(7)]]
        titre_periode = (
            f"Semaine du {debut.strftime('%d/%m/%Y')} "
            f"au {fin.strftime('%d/%m/%Y')}"
        )
    else:
        vue = "mois"
        debut = date_reference.replace(day=1)
        if debut.month == 12:
            premier_mois_suivant = debut.replace(
                year=debut.year + 1,
                month=1,
            )
        else:
            premier_mois_suivant = debut.replace(month=debut.month + 1)
        fin = premier_mois_suivant - timedelta(days=1)
        semaines = Calendar(firstweekday=0).monthdatescalendar(
            date_reference.year,
            date_reference.month,
        )
        titre_periode = debut.strftime("%B %Y").capitalize()

    messes = Messe.objects.filter(date_messe__range=(debut, fin)).annotate(
        nombre_affectations=Count("affectation")
    ).order_by("date_messe", "heure_debut")
    if type_messe:
        messes = messes.filter(type_messe=type_messe)

    messes_par_jour = {}
    for messe in messes:
        messes_par_jour.setdefault(messe.date_messe, []).append(messe)

    calendrier = [
        [
            {
                "date": jour,
                "est_dans_periode": debut <= jour <= fin,
                "est_aujourdhui": jour == aujourd_hui,
                "messes": messes_par_jour.get(jour, []),
            }
            for jour in semaine
        ]
        for semaine in semaines
    ]
    return render(request, "messes/calendrier.html", {
        "calendrier": calendrier,
        "date_reference": date_reference.isoformat(),
        "type_messe": type_messe,
        "types_messe": Messe.Type.choices,
        "titre_periode": titre_periode,
        "vue": vue,
    })


@login_required
@espace_lecteur_requis
@acces_requis("messes")
def mes_programmations(request):
    """Affiche les messes du lecteur lié au compte connecté."""
    aujourd_hui = timezone.localdate()
    mois_parametre = request.GET.get("mois", aujourd_hui.strftime("%Y-%m"))
    try:
        date_reference = datetime.strptime(mois_parametre, "%Y-%m").date()
    except ValueError:
        date_reference = aujourd_hui.replace(day=1)
        mois_parametre = date_reference.strftime("%Y-%m")

    debut = date_reference.replace(day=1)
    if debut.month == 12:
        fin = debut.replace(year=debut.year + 1, month=1, day=1) - timedelta(
            days=1
        )
    else:
        fin = debut.replace(month=debut.month + 1, day=1) - timedelta(days=1)

    lecteur = getattr(request.user, "lecteur", None)
    affectations = Affectation.objects.none()
    if lecteur is not None:
        affectations = Affectation.objects.select_related("messe").filter(
            lecteur=lecteur,
            messe__date_messe__range=(debut, fin),
        ).order_by("messe__date_messe", "messe__heure_debut", "ordre")

    affectations_par_jour = {}
    for affectation in affectations:
        affectations_par_jour.setdefault(
            affectation.messe.date_messe,
            [],
        ).append(affectation)
    calendrier = [
        [
            {
                "date": jour,
                "est_dans_mois": jour.month == debut.month,
                "est_aujourdhui": jour == aujourd_hui,
                "affectations": affectations_par_jour.get(jour, []),
            }
            for jour in semaine
        ]
        for semaine in Calendar(firstweekday=0).monthdatescalendar(
            debut.year,
            debut.month,
        )
    ]
    return render(request, "messes/mes_programmations.html", {
        "lecteur": lecteur,
        "affectations": affectations,
        "calendrier": calendrier,
        "mois": mois_parametre,
        "titre_mois": debut.strftime("%B %Y").capitalize(),
    })


@login_required
@acces_requis("messes")
def detail_messe(request, messe_id):
    """Présente la programmation et la traçabilité d'une célébration."""
    messe = get_object_or_404(Messe, pk=messe_id)
    affectations = Affectation.objects.select_related(
        "lecteur__candidat",
        "remplacement__lecteur_initial__candidat",
        "remplacement__lecteur_remplacant__candidat",
    ).filter(messe=messe).order_by("ordre")
    historique = HistoriqueMesse.objects.select_related(
        "lecteur_initial__candidat",
        "lecteur_final__candidat",
        "modifie_par",
    ).filter(messe=messe)
    return render(request, "messes/detail.html", {
        "messe": messe,
        "affectations": affectations,
        "historique": historique,
    })


@login_required
@acces_requis("gestion_messes")
def ajouter_messe(request):
    form = MesseForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        messe = form.save()
        if messe.roles_liturgiques_requis:
            return redirect("programmer_messe", messe_id=messe.pk)
        return redirect("liste_messes")
    return render(request, "messes/ajouter.html", {"form": form})


@login_required
@acces_requis("gestion_messes")
def liste_affectations(request):
    recherche = request.GET.get("q", "").strip()
    mois = request.GET.get("mois", date.today().strftime("%Y-%m"))
    try:
        mois_date = datetime.strptime(mois, "%Y-%m").date()
    except ValueError:
        mois_date = date.today().replace(day=1)
        mois = mois_date.strftime("%Y-%m")
    affectations = Affectation.objects.select_related(
        "messe",
        "lecteur__candidat",
    ).filter(
        messe__date_messe__year=mois_date.year,
        messe__date_messe__month=mois_date.month,
    ).order_by("messe__date_messe", "messe__heure_debut")

    if recherche:
        affectations = affectations.filter(
            Q(messe__nom__icontains=recherche)
            | Q(lecteur__numero_lecteur__icontains=recherche)
            | Q(lecteur__candidat__nom__icontains=recherche)
            | Q(lecteur__candidat__post_nom__icontains=recherche)
            | Q(lecteur__candidat__prenom__icontains=recherche)
        )

    return render(request, "messes/affectations_liste.html", {
        "affectations": affectations,
        "recherche": recherche,
        "mois": mois,
    })


@login_required
@acces_requis("gestion_messes")
def ajouter_affectation(request):
    form = AffectationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        affectation = form.save()
        HistoriqueMesse.objects.filter(
            affectation=affectation,
            action=HistoriqueMesse.Action.PROGRAMMATION,
        ).update(modifie_par=request.user)
        return redirect("liste_affectations")

    return render(request, "messes/affectations_ajouter.html", {"form": form})


@login_required
@acces_requis("gestion_messes")
def programmer_messe(request, messe_id):
    messe = get_object_or_404(Messe, pk=messe_id)
    form = ProgrammationMesseForm(request.POST or None, messe=messe)
    if request.method == "POST" and form.is_valid():
        try:
            form.save(modifie_par=request.user)
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(
                request,
                "Les lecteurs ont été programmés et notifiés.",
            )
            return redirect("liste_messes")

    return render(
        request,
        "messes/programmer_messe.html",
        {"form": form, "messe": messe},
    )


@login_required
@acces_requis("gestion_messes")
def liste_disponibilites(request):
    disponibilites = DisponibiliteLecteur.objects.select_related(
        "lecteur__candidat"
    )
    return render(
        request,
        "messes/disponibilites_liste.html",
        {"disponibilites": disponibilites},
    )


@login_required
@acces_requis("gestion_messes")
def ajouter_disponibilite(request):
    form = DisponibiliteLecteurForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "La disponibilité du lecteur a été enregistrée.")
        return redirect("liste_disponibilites")
    return render(request, "messes/disponibilites_ajouter.html", {"form": form})


@login_required
@acces_requis("gestion_messes")
def liste_remplacements(request):
    remplacements = RemplacementMesse.objects.select_related(
        "affectation__messe",
        "lecteur_initial__candidat",
        "lecteur_remplacant__candidat",
    )
    return render(
        request,
        "messes/remplacements_liste.html",
        {"remplacements": remplacements},
    )


@login_required
@acces_requis("gestion_messes")
def choisir_remplacant(request, remplacement_id):
    remplacement = get_object_or_404(
        RemplacementMesse.objects.select_related(
            "affectation__messe",
            "lecteur_initial",
        ),
        pk=remplacement_id,
    )
    if remplacement.statut != RemplacementMesse.Statut.EN_ATTENTE:
        messages.info(request, "Ce remplacement a déjà été traité.")
        return redirect("liste_remplacements")

    form = ChoisirRemplacantForm(
        request.POST or None,
        remplacement=remplacement,
    )
    if request.method == "POST" and form.is_valid():
        try:
            affectation = form.save(request.user)
        except ValidationError as error:
            form.add_error(None, error)
        else:
            envoyer_affectation_messe(affectation)
            messages.success(request, "Le remplaçant a été programmé et notifié.")
            return redirect("liste_remplacements")

    return render(
        request,
        "messes/choisir_remplacant.html",
        {"form": form, "remplacement": remplacement},
    )


@login_required
@acces_requis("gestion_messes")
def historique_messes(request):
    historique = HistoriqueMesse.objects.select_related(
        "messe",
        "lecteur_initial__candidat",
        "lecteur_final__candidat",
        "modifie_par",
    )
    return render(request, "messes/historique_liste.html", {"historique": historique})


@login_required
@acces_requis("gestion_messes")
def modifier_affectation(request, affectation_id):
    affectation = get_object_or_404(Affectation, pk=affectation_id)
    form = AffectationForm(request.POST or None, instance=affectation)
    if request.method == "POST" and form.is_valid():
        lecteur_initial = affectation.lecteur
        role_initial = affectation.role_liturgique
        affectation = form.save()
        HistoriqueMesse.objects.create(
            messe=affectation.messe,
            affectation=affectation,
            lecteur_initial=lecteur_initial,
            lecteur_final=affectation.lecteur,
            role_liturgique=affectation.role_liturgique,
            action=HistoriqueMesse.Action.MODIFICATION,
            modifie_par=request.user,
            observation=(
                f"Rôle précédent : {role_initial}."
                if role_initial != affectation.role_liturgique else ""
            ),
        )
        if lecteur_initial != affectation.lecteur:
            envoyer_affectation_messe(affectation)
        messages.success(request, "La programmation a été modifiée.")
        return redirect(
            f"{reverse('liste_affectations')}?mois="
            f"{affectation.messe.date_messe:%Y-%m}"
        )
    return render(request, "messes/affectations_modifier.html", {
        "form": form,
        "affectation": affectation,
    })


@login_required
@acces_requis("gestion_messes")
def supprimer_affectation(request, affectation_id):
    affectation = get_object_or_404(Affectation, pk=affectation_id)
    if request.method == "POST":
        mois = affectation.messe.date_messe.strftime("%Y-%m")
        HistoriqueMesse.objects.create(
            messe=affectation.messe,
            lecteur_initial=affectation.lecteur,
            role_liturgique=affectation.role_liturgique,
            action=HistoriqueMesse.Action.SUPPRESSION,
            modifie_par=request.user,
        )
        affectation.delete()
        messages.success(request, "La programmation a été supprimée.")
        return redirect(f"{reverse('liste_affectations')}?mois={mois}")
    return render(request, "messes/affectations_supprimer.html", {
        "affectation": affectation,
    })


@login_required
@acces_requis("gestion_messes")
def generer_programme_hebdomadaire(request):
    form = ProgrammeHebdomadaireForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        lundi = form.cleaned_data["date_lundi"]
        lieu = form.cleaned_data["lieu"]
        messes_a_creer = []

        for decalage in range(6):
            messes_a_creer.append(
                (
                    lundi + timedelta(days=decalage),
                    time(6, 0),
                    time(6, 40),
                    "Messe de semaine",
                    Messe.Type.SEMAINE,
                )
            )
        messes_a_creer.append(
            (
                lundi + timedelta(days=5),
                time(18, 0),
                form.cleaned_data["fin_samedi_soir"],
                "Messe du samedi soir",
                Messe.Type.SAMEDI,
            )
        )
        dimanche = lundi + timedelta(days=6)
        messes_a_creer.extend(
            [
                (dimanche, time(6, 30), form.cleaned_data["fin_dimanche_0630"], "Messe dominicale — 06h30", Messe.Type.DOMINICALE),
                (dimanche, time(9, 0), form.cleaned_data["fin_dimanche_0900"], "Messe dominicale — 09h00", Messe.Type.DOMINICALE),
                (dimanche, time(11, 0), form.cleaned_data["fin_dimanche_1100"], "Messe dominicale — 11h00", Messe.Type.DOMINICALE),
                (dimanche, time(18, 30), form.cleaned_data["fin_dimanche_1830"], "Messe dominicale — 18h30", Messe.Type.DOMINICALE),
            ]
        )
        deja_programmees = [
            date_messe.strftime("%d/%m/%Y à %H:%M")
            for date_messe, heure_debut, _, _, _ in messes_a_creer
            if Messe.objects.filter(date_messe=date_messe, heure_debut=heure_debut).exists()
        ]
        if deja_programmees:
            form.add_error(None, "Des messes existent déjà : " + ", ".join(deja_programmees) + ".")
        else:
            with transaction.atomic():
                for date_messe, heure_debut, heure_fin, nom, type_messe in messes_a_creer:
                    Messe.objects.create(
                        nom=nom,
                        type_messe=type_messe,
                        date_messe=date_messe,
                        heure_debut=heure_debut,
                        heure_fin=heure_fin,
                        lieu=lieu,
                    )
            messages.success(request, "Le programme hebdomadaire a été créé avec succès.")
            return redirect("liste_messes")
    return render(request, "messes/programme_hebdomadaire.html", {"form": form})
