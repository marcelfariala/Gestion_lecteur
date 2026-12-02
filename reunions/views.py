from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from .models import Presence, Reunion
from .forms import PresenceForm, ReunionForm
from lecteurs.models import Lecteur
from notifications.services import envoyer_annonce_reunion
from comptes.permissions import acces_requis, espace_lecteur_requis


def _cloturer_reunions_passees():
    """Place dans l'historique les réunions prévues dont la date est passée."""
    Reunion.objects.filter(
        statut="PREVUE",
        date_reunion__lt=timezone.localdate(),
    ).update(statut="TERMINEE")


@login_required
@acces_requis("reunions")
def liste_reunions(request):
    _cloturer_reunions_passees()
    recherche = request.GET.get("q", "").strip()
    type_reunion = request.GET.get("type", "")
    statut = request.GET.get("statut", "")

    reunions = Reunion.objects.select_related("responsable").order_by(
        "-date_reunion",
        "-heure_debut",
    )

    if recherche:
        reunions = reunions.filter(
            Q(titre__icontains=recherche) | Q(lieu__icontains=recherche)
        )

    if type_reunion:
        reunions = reunions.filter(type_reunion=type_reunion)

    if statut:
        reunions = reunions.filter(statut=statut)

    contexte = {
        "reunions": reunions,
        "recherche": recherche,
        "type_selectionne": type_reunion,
        "statut_selectionne": statut,
        "types_reunion": Reunion.TYPE_REUNION,
        "statuts": Reunion.STATUT,
    }
    return render(request, "reunions/liste.html", contexte)


@login_required
@acces_requis("gestion_reunions")
def ajouter_reunion(request):
    if request.method == "POST":
        form = ReunionForm(request.POST)
        if form.is_valid():
            reunion = form.save()
            envoyer_annonce_reunion(reunion)
            messages.success(
                request,
                "La réunion est programmée. Sa feuille de présence est prête à être renseignée.",
            )
            return redirect("saisir_presences_reunion", reunion_id=reunion.pk)
    else:
        form = ReunionForm()

    return render(request, "reunions/ajouter.html", {"form": form})


@login_required
@acces_requis("presences")
def liste_presences(request):
    _cloturer_reunions_passees()
    recherche = request.GET.get("q", "").strip()
    statut = request.GET.get("statut", "")
    reunion_id = request.GET.get("reunion")

    presences = Presence.objects.select_related(
        "reunion",
        "lecteur__candidat",
    ).order_by("-reunion__date_reunion", "lecteur__candidat__nom")

    if recherche:
        presences = presences.filter(
            Q(reunion__titre__icontains=recherche)
            | Q(lecteur__numero_lecteur__icontains=recherche)
            | Q(lecteur__candidat__nom__icontains=recherche)
            | Q(lecteur__candidat__post_nom__icontains=recherche)
            | Q(lecteur__candidat__prenom__icontains=recherche)
        )

    if statut:
        presences = presences.filter(statut_presence=statut)
    if reunion_id:
        presences = presences.filter(reunion_id=reunion_id)

    return render(request, "reunions/presences_liste.html", {
        "presences": presences,
        "recherche": recherche,
        "statut_selectionne": statut,
        "statuts_presence": Presence.STATUT_PRESENCE,
        "reunion_selectionnee": Reunion.objects.filter(pk=reunion_id).first(),
    })


@login_required
@espace_lecteur_requis
def mes_presences(request):
    """Affiche exclusivement les présences du lecteur connecté."""
    lecteur = Lecteur.objects.select_related("candidat").filter(
        utilisateur=request.user,
    ).first()
    presences = Presence.objects.none()
    if lecteur is not None:
        presences = Presence.objects.select_related("reunion").filter(
            lecteur=lecteur,
        ).order_by("-reunion__date_reunion", "-reunion__heure_debut")

    return render(request, "reunions/mes_presences.html", {
        "lecteur": lecteur,
        "presences": presences,
        "nombre_present": presences.filter(statut_presence="PRESENT").count(),
        "nombre_absent": presences.filter(statut_presence="ABSENT").count(),
        "nombre_excuse": presences.filter(statut_presence="EXCUSE").count(),
    })


@login_required
@acces_requis("presences")
def ajouter_presence(request):
    _cloturer_reunions_passees()
    if request.method == "POST":
        form = PresenceForm(request.POST)
        if form.is_valid():
            if form.cleaned_data["reunion"].statut != "PREVUE":
                form.add_error(
                    "reunion",
                    "Les présences d’une réunion terminée ou annulée ne peuvent plus être modifiées.",
                )
            else:
                form.save()
                return redirect("liste_presences")
    else:
        form = PresenceForm()

    return render(request, "reunions/presences_ajouter.html", {"form": form})


@login_required
@acces_requis("presences")
def feuilles_presences(request):
    """Liste les réunions avec l'accès à leur feuille de présence."""
    _cloturer_reunions_passees()
    reunions = Reunion.objects.annotate(
        nombre_presences=Count("presence"),
    ).order_by("-date_reunion", "-heure_debut")
    return render(request, "reunions/feuilles_presences.html", {
        "reunions": reunions,
    })


@login_required
@acces_requis("presences")
def saisir_presences_reunion(request, reunion_id):
    """Enregistre une feuille complète, une seule présence par lecteur."""
    _cloturer_reunions_passees()
    reunion = get_object_or_404(Reunion, pk=reunion_id)
    lecteurs = list(Lecteur.objects.filter(
        statut="ACTIF",
    ).select_related("candidat").order_by(
        "candidat__nom", "candidat__post_nom", "candidat__prenom",
    ))
    presences_existantes = {
        presence.lecteur_id: presence
        for presence in Presence.objects.filter(reunion=reunion)
    }
    modifiable = reunion.statut == "PREVUE"

    if request.method == "POST":
        if not modifiable:
            messages.error(
                request,
                "Cette réunion est clôturée ou annulée : ses présences ne peuvent plus être modifiées.",
            )
            return redirect("saisir_presences_reunion", reunion_id=reunion.pk)

        statuts_valides = {valeur for valeur, _ in Presence.STATUT_PRESENCE}
        with transaction.atomic():
            for lecteur in lecteurs:
                statut = request.POST.get(f"statut_{lecteur.pk}", "")
                if statut not in statuts_valides:
                    continue
                Presence.objects.update_or_create(
                    reunion=reunion,
                    lecteur=lecteur,
                    defaults={"statut_presence": statut},
                )
        messages.success(request, "La feuille de présence a été enregistrée.")
        return redirect("saisir_presences_reunion", reunion_id=reunion.pk)

    for lecteur in lecteurs:
        lecteur.presence_reunion = presences_existantes.get(lecteur.pk)

    return render(request, "reunions/saisir_presences_reunion.html", {
        "reunion": reunion,
        "lecteurs": lecteurs,
        "statuts_presence": Presence.STATUT_PRESENCE,
        "modifiable": modifiable,
        "nombre_presences": len(presences_existantes),
    })
