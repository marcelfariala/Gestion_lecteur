from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib.auth.decorators import login_required
from django.db.models import Q

from .models import Formation
from .forms import FormationForm
from comptes.permissions import acces_requis
from comptes.models import Role
from candidats.models import Candidat


def _est_formateur(utilisateur):
    return (
        not utilisateur.is_staff
        and not utilisateur.is_superuser
        and getattr(utilisateur, "role", None) is not None
        and utilisateur.role.nom_role == Role.Nom.FORMATEUR
    )


@login_required
@acces_requis("formations")
def liste_formations(request):
    recherche = request.GET.get("q", "").strip()
    etat = request.GET.get("etat", "")

    formations = Formation.objects.select_related("candidat", "formateur").order_by(
        "-date_debut",
        "-heure_debut",
    )
    if _est_formateur(request.user):
        formations = formations.filter(formateur=request.user)

    if recherche:
        formations = formations.filter(
            Q(theme__icontains=recherche)
            | Q(candidat__nom__icontains=recherche)
            | Q(candidat__post_nom__icontains=recherche)
            | Q(candidat__prenom__icontains=recherche)
        )

    if etat:
        formations = formations.filter(etat=etat)

    contexte = {
        "formations": formations,
        "recherche": recherche,
        "etat_selectionne": etat,
        "etats": Formation.ETAT,
    }
    return render(request, "formations/liste.html", contexte)


@login_required
@acces_requis("formations")
def ajouter_formation(request):
    utilisateur_formateur = request.user if _est_formateur(request.user) else None
    if request.method == "POST":
        form = FormationForm(request.POST, utilisateur=utilisateur_formateur)
        if form.is_valid():
            form.save()
            return redirect("liste_formations")
    else:
        form = FormationForm(utilisateur=utilisateur_formateur)

    contexte = {
        "form": form,
        "formateurs_disponibles": form.fields["formateur"].queryset.exists(),
        "formateur_connecte": utilisateur_formateur is not None,
    }
    return render(request, "formations/ajouter.html", contexte)


@login_required
@acces_requis("formations")
def candidats_en_formation(request):
    candidats = Candidat.objects.filter(
        statut="FORMATION",
        lecteur__isnull=True,
    ).order_by("nom", "post_nom", "prenom")
    formations = Formation.objects.filter(candidat__in=candidats).order_by(
        "-date_debut",
        "-heure_debut",
    )
    dernieres_formations = {}
    for formation in formations:
        dernieres_formations.setdefault(formation.candidat_id, formation)
    suivis = [
        {
            "candidat": candidat,
            "derniere_formation": dernieres_formations.get(candidat.pk),
        }
        for candidat in candidats
    ]
    return render(
        request,
        "formations/candidats_en_formation.html",
        {"suivis": suivis},
    )


@login_required
@acces_requis("formations")
def candidats_liberes(request):
    """Liste les candidats libérés en attente de confirmation du Président."""
    candidats = Candidat.objects.filter(
        statut="ADMIS",
        lecteur__isnull=True,
    ).order_by("nom", "post_nom", "prenom")
    return render(
        request,
        "formations/candidats_liberes.html",
        {"candidats": candidats},
    )


@login_required
@acces_requis("fin_formation")
def liberer_apres_formation(request, candidat_id):
    candidat = get_object_or_404(Candidat, pk=candidat_id)
    if candidat.statut != "FORMATION":
        messages.info(
            request,
            "Seul un candidat en formation peut être libéré après formation.",
        )
        return redirect("candidats_en_formation")

    if request.method == "POST":
        candidat.statut = "ADMIS"
        candidat.save(update_fields=["statut"])
        messages.success(
            request,
            "La formation est terminée. Le candidat est admis et prêt à être ajouté comme lecteur par le Président ou l’administrateur.",
        )
        return redirect("candidats_en_formation")

    return render(
        request,
        "formations/liberer_apres_formation.html",
        {"candidat": candidat},
    )
