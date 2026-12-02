from django.contrib import messages
from django.shortcuts import get_object_or_404, render, redirect
from django.contrib.auth.decorators import login_required
from django.db import transaction

from candidats.models import Candidat
from .forms import (
    CandidatForm,
    DossierCandidatForm,
    InscriptionCandidatForm,
    ProfilCandidatForm,
    RefuserCandidatureForm,
)
from django.db.models import Q
from comptes.permissions import (
    acces_requis,
    possede_acces,
    possede_role_ou_fonction,
)
from comptes.models import Role
from lecteurs.forms import TransformationLecteurForm
from lecteurs.models import Lecteur
from lecteurs.services import generer_numero_lecteur
from formations.models import Formation
from notifications.models import Notification
from notifications.services import (
    envoyer_acceptation_candidature,
    envoyer_admission,
)


def _est_formateur(utilisateur):
    return (
        not utilisateur.is_staff
        and not utilisateur.is_superuser
        and possede_role_ou_fonction(utilisateur, Role.Nom.FORMATEUR)
    )


def inscription_candidat(request):
    """Enregistre une demande et son compte candidat limité."""
    form = InscriptionCandidatForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(
            request,
            "Votre demande a été envoyée. Vous pouvez désormais vous connecter "
            "à votre espace candidat pour suivre son évolution.",
        )
        return redirect("login")

    return render(request, "inscription.html", {"form": form})


@login_required
def espace_candidat(request):
    """Affiche uniquement les informations du dossier du candidat connecté."""
    candidat = Candidat.objects.select_related("utilisateur").filter(
        utilisateur=request.user,
        lecteur__isnull=True,
    ).first()
    if candidat is None:
        messages.error(
            request,
            "Votre compte n’est pas associé à un dossier candidat en cours.",
        )
        return redirect("dashboard")

    formations = Formation.objects.filter(candidat=candidat).select_related(
        "formateur",
    ).order_by("date_debut", "heure_debut")
    documents = (
        {
            "libelle": "Carte de baptême",
            "fichier": candidat.carte_bapteme,
        },
        {
            "libelle": "Lettre de confirmation ou de transfert",
            "fichier": candidat.lettre_confirmation,
        },
    )
    etapes = {
        "ATTENTE": 2,
        "ACCEPTEE": 3,
        "FORMATION": 4,
        "EVALUATION": 5,
        "LIBERE": 6,
        "ADMIS": 7,
        "REFUSE": 2,
        "REORIENTE": 2,
    }
    return render(request, "espace_candidat.html", {
        "candidat": candidat,
        "formations": formations,
        "prochaine_formation": formations.exclude(etat="TERMINEE").first(),
        "notifications": Notification.objects.filter(
            utilisateur=request.user,
        ).order_by("-date_notification")[:3],
        "notifications_non_lues": Notification.objects.filter(
            utilisateur=request.user,
            lu=False,
        ).count(),
        "documents": documents,
        "documents_manquants": sum(
            1 for document in documents if not document["fichier"]
        ),
        "etape_actuelle": etapes.get(candidat.statut, 1),
    })


@login_required
def dossier_candidat(request):
    """Permet au candidat de compléter seulement ses documents autorisés."""
    candidat = Candidat.objects.filter(
        utilisateur=request.user,
        lecteur__isnull=True,
    ).first()
    if candidat is None:
        messages.error(
            request,
            "Votre compte n’est pas associé à un dossier candidat en cours.",
        )
        return redirect("dashboard")

    form = DossierCandidatForm(
        request.POST or None,
        request.FILES or None,
        instance=candidat,
    )
    if request.method == "POST" and form.is_valid():
        candidat = form.save()
        if candidat.photo:
            request.user.photo = candidat.photo.name
            request.user.save(update_fields=["photo"])
        messages.success(request, "Votre dossier documentaire a été mis à jour.")
        return redirect("dossier_candidat")

    return render(request, "dossier_candidat.html", {
        "candidat": candidat,
        "form": form,
    })


@login_required
def profil_candidat(request):
    """Permet au candidat de corriger ses coordonnées personnelles."""
    candidat = Candidat.objects.filter(
        utilisateur=request.user,
        lecteur__isnull=True,
    ).first()
    if candidat is None:
        messages.error(
            request,
            "Votre compte n’est pas associé à un dossier candidat en cours.",
        )
        return redirect("dashboard")

    form = ProfilCandidatForm(
        request.POST or None,
        request.FILES or None,
        instance=candidat,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Vos informations personnelles ont été mises à jour.")
        return redirect("profil_candidat")

    return render(request, "profil_candidat.html", {
        "candidat": candidat,
        "form": form,
    })


@login_required
@acces_requis("creation_candidats")
def ajouter_candidat(request):
    if request.method == "POST":
        form = CandidatForm(request.POST, request.FILES)

        if form.is_valid():
            candidat = form.save(commit=False)
            candidat.enregistre_par = request.user
            candidat.save()

            return redirect("liste_candidats")

    else:
        form = CandidatForm()

    return render(request, "ajoute.html", {"form": form})

@login_required
@acces_requis("candidats")
def liste_candidats(request):
    recherche = request.GET.get("q", "").strip()
    statut = request.GET.get("statut", "")
    sexe = request.GET.get("sexe", "")

    candidats = Candidat.objects.filter(lecteur__isnull=True)
    if _est_formateur(request.user):
        candidats = candidats.filter(statut__in=("FORMATION", "LIBERE"))

    if recherche:
        candidats = candidats.filter(
            Q(nom__icontains=recherche) |
            Q(post_nom__icontains=recherche) |
            Q(prenom__icontains=recherche) |
            Q(telephone__icontains=recherche)
        )

    if statut:
        candidats = candidats.filter(statut=statut)

    if sexe:
        candidats = candidats.filter(sexe=sexe)

    return render(request, "liste.html", {
        "candidats": candidats,
        "recherche": recherche,
        "statut_selectionne": statut,
        "sexe_selectionne": sexe,
        "statuts": Candidat.STATUT,
        "sexes": Candidat.SEXE,
    })


@login_required
@acces_requis("candidats")
def detail_candidat(request, candidat_id):
    candidat = get_object_or_404(Candidat, pk=candidat_id)
    if _est_formateur(request.user) and (
        candidat.statut not in ("FORMATION", "LIBERE")
        or Lecteur.objects.filter(candidat=candidat).exists()
    ):
        messages.error(
            request,
            "Le Formateur peut consulter uniquement les candidats en formation ou libérés.",
        )
        return redirect("candidats_en_formation")
    return render(request, "detail.html", {"candidat": candidat})


@login_required
@acces_requis("modification_candidats")
def modifier_candidat(request, candidat_id):
    candidat = get_object_or_404(Candidat, pk=candidat_id)
    form = CandidatForm(request.POST or None, request.FILES or None, instance=candidat)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Les informations du candidat ont été mises à jour.")
        return redirect("detail_candidat", candidat_id=candidat.pk)
    return render(request, "modifier.html", {"candidat": candidat, "form": form})


@login_required
@acces_requis("suppression_candidats")
def supprimer_candidat(request, candidat_id):
    candidat = get_object_or_404(Candidat, pk=candidat_id)
    if request.method == "POST":
        candidat.delete()
        messages.success(request, "Le candidat a été supprimé.")
        return redirect("liste_candidats")
    return render(request, "supprimer.html", {"candidat": candidat})


@login_required
@acces_requis("traitement_candidatures")
def accepter_candidature(request, candidat_id):
    candidat = get_object_or_404(Candidat, pk=candidat_id)
    if candidat.statut != "ATTENTE":
        messages.info(request, "Seule une candidature en attente peut être acceptée.")
        return redirect("detail_candidat", candidat_id=candidat.pk)
    if request.method == "POST":
        candidat.statut = "ACCEPTEE"
        candidat.motif_refus = ""
        candidat.save(update_fields=["statut", "motif_refus"])
        envoyer_acceptation_candidature(candidat)
        messages.success(request, "La candidature a été acceptée.")
        return redirect("detail_candidat", candidat_id=candidat.pk)
    return render(request, "accepter_candidature.html", {"candidat": candidat})


@login_required
@acces_requis("traitement_candidatures")
def refuser_candidature(request, candidat_id):
    candidat = get_object_or_404(Candidat, pk=candidat_id)
    if candidat.statut not in ("ATTENTE", "ACCEPTEE"):
        messages.info(request, "Cette candidature ne peut plus être refusée à cette étape.")
        return redirect("detail_candidat", candidat_id=candidat.pk)
    form = RefuserCandidatureForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        candidat.statut = "REFUSE"
        candidat.motif_refus = form.cleaned_data["motif_refus"]
        candidat.save(update_fields=["statut", "motif_refus"])
        messages.success(request, "La candidature a été refusée avec son motif.")
        return redirect("detail_candidat", candidat_id=candidat.pk)
    return render(request, "refuser_candidature.html", {
        "candidat": candidat,
        "form": form,
    })


@login_required
@acces_requis("validation_formation")
def valider_pour_formation(request, candidat_id):
    candidat = get_object_or_404(Candidat, pk=candidat_id)
    if candidat.statut not in ("ATTENTE", "ACCEPTEE"):
        messages.info(
            request,
            "Seul un candidat en attente ou accepté peut être validé pour la formation.",
        )
        return redirect("detail_candidat", candidat_id=candidat.pk)

    if request.method == "POST":
        candidat.statut = "FORMATION"
        candidat.save(update_fields=["statut"])
        messages.success(
            request,
            "Le candidat est maintenant en formation. Vous pouvez planifier sa formation.",
        )
        return redirect("detail_candidat", candidat_id=candidat.pk)

    return render(
        request,
        "valider_pour_formation.html",
        {"candidat": candidat},
    )


@login_required
@acces_requis("creation_lecteurs")
def transformer_en_lecteur(request, candidat_id):
    candidat = get_object_or_404(Candidat, pk=candidat_id)
    if candidat.statut != "LIBERE":
        messages.error(
            request,
            "Seul un candidat libéré après sa formation et en attente de "
            "validation présidentielle peut devenir lecteur.",
        )
        return redirect("detail_candidat", candidat_id=candidat.pk)

    lecteur_existant = Lecteur.objects.filter(candidat=candidat).first()
    if lecteur_existant:
        return redirect("archives_lecteur", lecteur_id=lecteur_existant.pk)

    form = TransformationLecteurForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            lecteur = form.save(commit=False)
            lecteur.candidat = candidat
            lecteur.utilisateur = candidat.utilisateur
            lecteur.numero_lecteur = generer_numero_lecteur()
            lecteur.save()
            candidat.deja_lecteur = True
            candidat.statut = "ADMIS"
            candidat.save(update_fields=["deja_lecteur", "statut"])
            if candidat.utilisateur_id:
                role_lecteur, _ = Role.objects.get_or_create(
                    nom_role=Role.Nom.LECTEUR,
                )
                candidat.utilisateur.role = role_lecteur
                candidat.utilisateur.is_active = True
                candidat.utilisateur.actif = True
                candidat.utilisateur.save(
                    update_fields=["role", "is_active", "actif"]
                )
        envoyer_admission(candidat)
        messages.success(request, "Le candidat est maintenant enregistré comme lecteur.")
        if possede_acces(request.user, "lecteurs"):
            return redirect("liste_lecteurs")
        return redirect("liste_formations")

    return render(request, "transformer_en_lecteur.html", {
        "candidat": candidat,
        "form": form,
    })
