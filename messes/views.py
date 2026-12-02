from calendar import Calendar
from datetime import date, datetime, time, timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_GET, require_POST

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
    CelebrationLiturgique,
    DisponibiliteLecteur,
    HistoriqueMesse,
    Messe,
    RemplacementMesse,
)
from notifications.services import envoyer_affectation_messe
from comptes.permissions import (
    acces_requis,
    espace_lecteur_requis,
    possede_acces,
)


@login_required
@acces_requis("gestion_messes")
@require_GET
def informations_liturgiques_date(request):
    """Retourne les données liturgiques fiables associées à une date."""
    date_texte = request.GET.get("date", "").strip()
    date_recherchee = parse_date(date_texte)
    if date_recherchee is None:
        return JsonResponse(
            {
                "trouve": False,
                "message": "Veuillez sélectionner une date valide.",
            },
            status=400,
        )

    celebration = (
        CelebrationLiturgique.objects.select_related(
            "temps_liturgique",
            "calendrier",
        )
        .prefetch_related("lectures")
        .filter(date=date_recherchee)
        .first()
    )
    if celebration is None:
        return JsonResponse(
            {
                "trouve": False,
                "date": date_recherchee.isoformat(),
                "message": (
                    "Aucune donnée liturgique n’est encore importée "
                    "pour cette date."
                ),
            }
        )

    lectures = [
        {
            "type": lecture.type_lecture,
            "libelle": lecture.get_type_lecture_display(),
            "variante": lecture.variante,
            "libelle_variante": lecture.get_variante_display(),
            "titre": lecture.titre,
            "livre_biblique": lecture.livre_biblique,
            "chapitre": lecture.chapitre,
            "versets": lecture.versets,
            "reference_biblique": lecture.reference_biblique,
            "texte_lecture": lecture.texte_lecture,
            "ordre": lecture.ordre,
        }
        for lecture in celebration.lectures.all()
    ]
    return JsonResponse(
        {
            "trouve": True,
            "date": celebration.date.isoformat(),
            "celebration": {
                "nom": celebration.nom,
                "type": celebration.get_type_celebration_display(),
                "rang": celebration.get_rang_liturgique_display(),
                "cycle": celebration.get_cycle_display(),
                "cycle_code": celebration.cycle,
                "couleur": celebration.get_couleur_liturgique_display(),
                "couleur_code": celebration.couleur_liturgique,
                "temps_liturgique": (
                    celebration.temps_liturgique.get_nom_display()
                ),
                "source": celebration.calendrier.source_donnees,
                "reference_source": (
                    celebration.source_url
                    or celebration.calendrier.reference_source
                ),
            },
            "lectures": lectures,
        }
    )


def _messes_visibles_par(utilisateur):
    """Les responsables voient les brouillons, les autres seulement le publié."""
    messes = Messe.objects.all()
    if possede_acces(utilisateur, "gestion_messes"):
        return messes
    return messes.filter(statut=Messe.Statut.PUBLIEE)


@login_required
@acces_requis("messes")
def liste_messes(request):
    recherche = request.GET.get("q", "").strip()
    messes = _messes_visibles_par(request.user).annotate(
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

    messes_visibles = _messes_visibles_par(request.user)
    messes_semaine = messes_visibles.filter(
        date_messe__range=(debut_semaine, fin_semaine)
    )
    prochaines_messes = messes_visibles.filter(
        date_messe__gte=aujourd_hui
    ).annotate(
        nombre_affectations=Count("affectation")
    ).order_by("date_messe", "heure_debut")[:10]

    contexte = {
        "debut_semaine": debut_semaine,
        "fin_semaine": fin_semaine,
        "messes_semaine": messes_semaine.count(),
        "messes_mois": messes_visibles.filter(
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
            affectation__messe__in=messes_visibles,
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

    messes = (
        _messes_visibles_par(request.user).filter(
            date_messe__range=(debut, fin)
        )
        .select_related(
            "celebration_liturgique__temps_liturgique",
        )
        .prefetch_related("celebration_liturgique__lectures")
        .annotate(nombre_affectations=Count("affectation"))
        .order_by("date_messe", "heure_debut")
    )
    if type_messe:
        messes = messes.filter(type_messe=type_messe)

    messes_par_jour = {}
    for messe in messes:
        messes_par_jour.setdefault(messe.date_messe, []).append(messe)

    celebrations = CelebrationLiturgique.objects.filter(
        date__range=(debut, fin),
    ).select_related(
        "temps_liturgique",
    ).prefetch_related("lectures")
    celebrations_par_jour = {
        celebration.date: celebration for celebration in celebrations
    }

    calendrier = [
        [
            {
                "date": jour,
                "est_dans_periode": debut <= jour <= fin,
                "est_aujourdhui": jour == aujourd_hui,
                "messes": messes_par_jour.get(jour, []),
                "celebration": celebrations_par_jour.get(jour),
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
        affectations = Affectation.objects.select_related(
            "messe",
            "messe__celebration_liturgique",
            "lecture_liturgique__celebration",
        ).filter(
            lecteur=lecteur,
            messe__statut=Messe.Statut.PUBLIEE,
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
        "aujourdhui": aujourd_hui,
    })


@login_required
@espace_lecteur_requis
@acces_requis("messes")
@require_POST
def confirmer_affectation(request, affectation_id):
    """Permet uniquement au lecteur concerné de confirmer sa disponibilité."""
    lecteur = getattr(request.user, "lecteur", None)
    if lecteur is None:
        messages.error(
            request,
            "Aucune fiche lecteur n’est associée à votre compte.",
        )
        return redirect("mes_programmations")

    with transaction.atomic():
        affectation = get_object_or_404(
            Affectation.objects.select_for_update().select_related("messe"),
            pk=affectation_id,
            lecteur=lecteur,
            messe__statut=Messe.Statut.PUBLIEE,
        )
        if affectation.messe.date_messe < timezone.localdate():
            messages.warning(
                request,
                "Une programmation passée ne peut plus être confirmée.",
            )
        elif affectation.confirme:
            messages.info(
                request,
                "Cette programmation est déjà confirmée.",
            )
        else:
            affectation.confirme = True
            affectation.confirme_le = timezone.now()
            affectation.save(
                update_fields=["confirme", "confirme_le", "updated_at"]
            )
            HistoriqueMesse.objects.create(
                messe=affectation.messe,
                affectation=affectation,
                lecteur_initial=lecteur,
                lecteur_final=lecteur,
                role_liturgique=affectation.role_liturgique,
                action=HistoriqueMesse.Action.CONFIRMATION,
                modifie_par=request.user,
                observation="Disponibilité confirmée par le lecteur.",
            )
            messages.success(
                request,
                "Votre disponibilité pour cette messe est confirmée.",
            )

    return redirect(
        f"{reverse('mes_programmations')}?"
        f"mois={affectation.messe.date_messe:%Y-%m}"
    )


@login_required
@acces_requis("messes")
def detail_messe(request, messe_id):
    """Présente la programmation et la traçabilité d'une célébration."""
    messe = get_object_or_404(
        _messes_visibles_par(request.user).select_related(
            "celebration_liturgique__temps_liturgique",
            "celebration_liturgique__calendrier",
        ).prefetch_related("celebration_liturgique__lectures"),
        pk=messe_id,
    )
    affectations = Affectation.objects.select_related(
        "lecteur__candidat",
        "lecture_liturgique",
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
        "celebration": messe.celebration_liturgique,
        "lectures": messe.lectures_liturgiques,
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
def modifier_messe(request, messe_id):
    messe = get_object_or_404(Messe, pk=messe_id)
    if (
        messe.statut == Messe.Statut.PUBLIEE
        and not possede_acces(request.user, "publication_messes")
    ):
        messages.error(
            request,
            "Un programme publié ne peut être modifié que par le Président.",
        )
        return redirect("detail_messe", messe_id=messe.pk)

    form = MesseForm(request.POST or None, instance=messe)
    if request.method == "POST" and form.is_valid():
        champs_modifies = bool(form.changed_data)
        messe = form.save(commit=False)
        if champs_modifies:
            messe.statut = Messe.Statut.BROUILLON
        messe.save()
        if champs_modifies:
            Affectation.objects.filter(messe=messe).update(
                confirme=False,
                confirme_le=None,
                updated_at=timezone.now(),
            )
            messages.success(
                request,
                "La messe a été modifiée et replacée en brouillon.",
            )
        else:
            messages.info(request, "Aucune modification n’a été détectée.")
        return redirect("detail_messe", messe_id=messe.pk)
    return render(
        request,
        "messes/modifier.html",
        {"form": form, "messe": messe},
    )


@login_required
@acces_requis("validation_messes")
@require_POST
def valider_messe(request, messe_id):
    with transaction.atomic():
        messe = get_object_or_404(
            Messe.objects.select_for_update(),
            pk=messe_id,
        )
        if messe.statut == Messe.Statut.BROUILLON:
            notifications_creees = _publier_messe_et_notifier(messe)
            messages.success(
                request,
                "Le programme de messe est validé et publié automatiquement. "
                f"{notifications_creees} notification(s) envoyée(s).",
            )
        elif messe.statut == Messe.Statut.VALIDEE:
            notifications_creees = _publier_messe_et_notifier(messe)
            messages.success(
                request,
                "Le programme de messe déjà validé est maintenant publié. "
                f"{notifications_creees} notification(s) envoyée(s).",
            )
        elif messe.statut == Messe.Statut.PUBLIEE:
            messages.info(request, "Cette messe est déjà validée et publiée.")
        else:
            messages.warning(
                request,
                "Seul un brouillon peut être validé.",
            )
    return redirect("detail_messe", messe_id=messe.pk)


def _publier_messe_et_notifier(messe):
    """Publie une messe validée et notifie une seule fois ses lecteurs."""
    messe.statut = Messe.Statut.PUBLIEE
    messe.save(update_fields=["statut", "updated_at"])
    notifications_creees = 0
    affectations = Affectation.objects.select_related(
        "lecteur__utilisateur",
        "lecture_liturgique",
    ).filter(messe=messe)
    for affectation in affectations:
        _, creee = envoyer_affectation_messe(affectation)
        notifications_creees += int(creee)
    return notifications_creees


@login_required
@acces_requis("publication_messes")
@require_POST
def publier_messe(request, messe_id):
    with transaction.atomic():
        messe = get_object_or_404(
            Messe.objects.select_for_update(),
            pk=messe_id,
        )
        if messe.statut != Messe.Statut.VALIDEE:
            messages.warning(
                request,
                "La messe doit être validée avant sa publication.",
            )
            return redirect("detail_messe", messe_id=messe.pk)

        notifications_creees = _publier_messe_et_notifier(messe)
        messages.success(
            request,
            "La messe est publiée. "
            f"{notifications_creees} notification(s) envoyée(s).",
        )
    return redirect("detail_messe", messe_id=messe.pk)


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
        "lecture_liturgique",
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
    messe_initiale = request.GET.get("messe")
    form = AffectationForm(
        request.POST or None,
        initial={"messe": messe_initiale} if messe_initiale else None,
    )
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
                (
                    "Les lecteurs ont été programmés. Ils seront notifiés "
                    "lors de la publication."
                    if messe.statut != Messe.Statut.PUBLIEE
                    else "Les lecteurs ont été programmés et notifiés."
                ),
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
            if affectation.messe.statut == Messe.Statut.PUBLIEE:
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
        lecture_initiale_id = affectation.lecture_liturgique_id
        affectation = form.save(commit=False)
        affectation_modifiee = (
            lecteur_initial.pk != affectation.lecteur_id
            or role_initial != affectation.role_liturgique
            or lecture_initiale_id != affectation.lecture_liturgique_id
        )
        if affectation_modifiee:
            affectation.confirme = False
            affectation.confirme_le = None
        affectation.save()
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
        if (
            lecteur_initial != affectation.lecteur
            and affectation.messe.statut == Messe.Statut.PUBLIEE
        ):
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
        messe_id = affectation.messe_id
        mois = affectation.messe.date_messe.strftime("%Y-%m")
        HistoriqueMesse.objects.create(
            messe=affectation.messe,
            lecteur_initial=affectation.lecteur,
            role_liturgique=affectation.role_liturgique,
            action=HistoriqueMesse.Action.SUPPRESSION,
            modifie_par=request.user,
        )
        affectation.delete()
        messages.success(request, "Le lecteur a été retiré du programme.")
        if request.POST.get("retour_detail") == "1":
            return redirect("detail_messe", messe_id=messe_id)
        return redirect(f"{reverse('liste_affectations')}?mois={mois}")
    return render(request, "messes/affectations_supprimer.html", {
        "affectation": affectation,
        "retour_detail": request.GET.get("retour") == "detail",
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
