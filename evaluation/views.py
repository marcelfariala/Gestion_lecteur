from django.shortcuts import redirect, render
from django.contrib.auth.decorators import login_required
from django.db.models import Q

from .models import Evaluation
from .forms import EvaluationForm
from notifications.services import envoyer_admission
from comptes.permissions import acces_requis
from comptes.models import Role


def _est_formateur(utilisateur):
    return (
        not utilisateur.is_staff
        and not utilisateur.is_superuser
        and getattr(utilisateur, "role", None) is not None
        and utilisateur.role.nom_role == Role.Nom.FORMATEUR
    )


@login_required
@acces_requis("evaluations")
def liste_evaluations(request):
    recherche = request.GET.get("q", "").strip()
    decision = request.GET.get("decision", "")

    evaluations = Evaluation.objects.select_related(
        "candidat",
        "formation",
        "evaluateur",
    ).order_by("-date_evaluation", "-created_at")
    if _est_formateur(request.user):
        evaluations = evaluations.filter(evaluateur=request.user)

    if recherche:
        evaluations = evaluations.filter(
            Q(candidat__nom__icontains=recherche)
            | Q(candidat__post_nom__icontains=recherche)
            | Q(candidat__prenom__icontains=recherche)
            | Q(formation__theme__icontains=recherche)
        )

    if decision:
        evaluations = evaluations.filter(decision=decision)

    contexte = {
        "evaluations": evaluations,
        "recherche": recherche,
        "decision_selectionnee": decision,
        "decisions": Evaluation.DECISION,
    }
    return render(request, "evaluation/liste.html", contexte)


@login_required
@acces_requis("evaluations")
def ajouter_evaluation(request):
    utilisateur_formateur = request.user if _est_formateur(request.user) else None
    if request.method == "POST":
        form = EvaluationForm(request.POST, utilisateur=utilisateur_formateur)
        if form.is_valid():
            evaluation = form.save(commit=False)
            evaluation.evaluateur = request.user
            evaluation.moyenne = form.moyenne_calculee()
            evaluation.save()
            if evaluation.decision == "ADMIS":
                envoyer_admission(evaluation.candidat)
            return redirect("liste_evaluations")
    else:
        form = EvaluationForm(utilisateur=utilisateur_formateur)

    contexte = {
        "form": form,
        "formations_disponibles": form.fields["formation"].queryset.exists(),
    }
    return render(request, "evaluation/ajouter.html", contexte)
