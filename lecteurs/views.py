from django.shortcuts import get_object_or_404, redirect, render
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.utils import timezone

from candidats.models import Candidat
from .models import Lecteur
from .forms import (
    AssocierCompteLecteurForm,
    ChoisirCompteLecteurForm,
    CreerLecteurDepuisCompteForm,
    LecteurForm,
)
from .services import generer_numero_lecteur
from comptes.permissions import acces_requis, possede_acces
from cotisations.models import Cotisation
from discipline.models import Sanction
from evaluation.models import Evaluation
from formations.models import Formation
from messes.models import Affectation
from reunions.models import Presence
from notifications.services import envoyer_admission


def _anciennete_en_annees(date_admission, aujourd_hui):
    return aujourd_hui.year - date_admission.year - (
        (aujourd_hui.month, aujourd_hui.day)
        < (date_admission.month, date_admission.day)
    )


TRANCHES_ANCIENNETE = (
    ("0-4", "Moins de 5 ans"),
    ("5-9", "De 5 à 9 ans"),
    ("10-19", "De 10 à 19 ans"),
    ("20+", "20 ans ou plus"),
)


def _correspond_a_tranche_anciennete(anciennete, tranche):
    bornes = {
        "0-4": (0, 4),
        "5-9": (5, 9),
        "10-19": (10, 19),
        "20+": (20, None),
    }
    minimum, maximum = bornes.get(tranche, (None, None))
    if minimum is None:
        return True
    return anciennete >= minimum and (maximum is None or anciennete <= maximum)


@login_required
@acces_requis("consultation_lecteurs")
def liste_lecteurs(request):
    recherche = request.GET.get("q", "").strip()
    niveau = request.GET.get("niveau", "")
    statut = request.GET.get("statut", "")
    sexe = request.GET.get("sexe", "")
    anciennete = request.GET.get("anciennete", "")

    lecteurs = Lecteur.objects.select_related(
        "candidat",
        "utilisateur",
        "utilisateur__role",
    ).order_by(
        "candidat__nom",
        "candidat__post_nom",
        "candidat__prenom",
    )
    statuts_avec_totaux = [
        {
            "valeur": valeur,
            "libelle": libelle,
            "total": lecteurs.filter(statut=valeur).count(),
        }
        for valeur, libelle in Lecteur.STATUT
    ]

    if recherche:
        lecteurs = lecteurs.filter(
            Q(candidat__nom__icontains=recherche)
            | Q(candidat__post_nom__icontains=recherche)
            | Q(candidat__prenom__icontains=recherche)
            | Q(numero_lecteur__icontains=recherche)
        )

    if niveau:
        lecteurs = lecteurs.filter(niveau=niveau)

    if statut:
        lecteurs = lecteurs.filter(statut=statut)
    if sexe in {valeur for valeur, _ in Candidat.SEXE}:
        lecteurs = lecteurs.filter(candidat__sexe=sexe)

    aujourd_hui = timezone.localdate()
    lecteurs = list(lecteurs)
    for lecteur in lecteurs:
        lecteur.anciennete_annees = _anciennete_en_annees(
            lecteur.date_admission,
            aujourd_hui,
        )
    if anciennete in {valeur for valeur, _ in TRANCHES_ANCIENNETE}:
        lecteurs = [
            lecteur for lecteur in lecteurs
            if _correspond_a_tranche_anciennete(
                lecteur.anciennete_annees,
                anciennete,
            )
        ]

    contexte = {
        "lecteurs": lecteurs,
        "recherche": recherche,
        "niveau_selectionne": niveau,
        "statut_selectionne": statut,
        "sexe_selectionne": sexe,
        "anciennete_selectionnee": anciennete,
        "niveaux": Lecteur.NIVEAU,
        "statuts": Lecteur.STATUT,
        "statuts_avec_totaux": statuts_avec_totaux,
        "nombre_total_lecteurs": sum(
            statut["total"] for statut in statuts_avec_totaux
        ),
        "sexes": Candidat.SEXE,
        "tranches_anciennete": TRANCHES_ANCIENNETE,
    }
    return render(request, "lecteurs/liste.html", contexte)


@login_required
@acces_requis("creation_lecteurs")
def ajouter_lecteur(request):
    candidat_id = request.GET.get("candidat")
    if request.method == "POST":
        form = LecteurForm(request.POST)
        if form.is_valid():
            lecteur = form.save(commit=False)
            lecteur.numero_lecteur = generer_numero_lecteur()
            lecteur.save()
            lecteur.candidat.deja_lecteur = True
            lecteur.candidat.statut = "ADMIS"
            lecteur.candidat.save(update_fields=["deja_lecteur", "statut"])
            envoyer_admission(lecteur.candidat)
            messages.success(
                request,
                "La validation présidentielle est terminée. Le lecteur est "
                "maintenant visible dans la liste.",
            )
            return redirect("liste_lecteurs")
    else:
        form = LecteurForm(initial={"candidat": candidat_id} if candidat_id else None)

    return render(request, "lecteurs/ajouter.html", {"form": form})


@login_required
@acces_requis("creation_lecteurs")
def choisir_compte_nouveau_lecteur(request):
    messages.info(
        request,
        "La création directe a été désactivée. Toute inscription comme lecteur "
        "doit rester en attente jusqu’à sa validation présidentielle.",
    )
    return redirect("liste_inscriptions_lecteurs")


@login_required
@acces_requis("creation_lecteurs")
def creer_lecteur_depuis_compte(request, utilisateur_id):
    messages.info(
        request,
        "La création directe depuis un compte est désactivée. Utilisez une "
        "demande d’inscription lecteur soumise à la validation du Président.",
    )
    return redirect("liste_inscriptions_lecteurs")


@login_required
@acces_requis("creation_lecteurs")
def associer_compte_lecteur(request, lecteur_id):
    """Réserve au Président la liaison d'un compte existant à un lecteur."""
    lecteur = get_object_or_404(
        Lecteur.objects.select_related("candidat", "utilisateur"),
        pk=lecteur_id,
    )
    if lecteur.utilisateur_id is not None:
        messages.info(request, "Cette fiche Lecteur est déjà associée à un compte.")
        return redirect("liste_lecteurs")

    form = AssocierCompteLecteurForm(
        request.POST or None,
        lecteur=lecteur,
    )
    if request.method == "POST" and form.is_valid():
        try:
            lecteur = form.save()
        except forms.ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(
                request,
                f"Le compte a été associé à {lecteur.candidat}.",
            )
            return redirect("liste_lecteurs")

    return render(request, "lecteurs/associer_compte.html", {
        "form": form,
        "lecteur": lecteur,
    })


@login_required
@acces_requis("creation_lecteurs")
def dissocier_compte_lecteur(request, lecteur_id):
    """Retire uniquement la liaison entre une fiche Lecteur et son compte."""
    lecteur = get_object_or_404(
        Lecteur.objects.select_related("candidat", "utilisateur__role"),
        pk=lecteur_id,
    )
    if lecteur.utilisateur_id is None:
        messages.info(request, "Cette fiche Lecteur n’est liée à aucun compte.")
        return redirect("liste_lecteurs")

    if request.method == "POST":
        utilisateur = lecteur.utilisateur
        lecteur.utilisateur = None
        lecteur.save(update_fields=["utilisateur"])
        messages.success(
            request,
            f"Le compte {utilisateur.username} a été dissocié de {lecteur.candidat}.",
        )
        return redirect("liste_lecteurs")

    return render(request, "lecteurs/dissocier_compte.html", {
        "lecteur": lecteur,
    })


@login_required
@acces_requis("consultation_lecteurs")
def archives_lecteur(request, lecteur_id):
    lecteur = Lecteur.objects.select_related(
        "candidat",
        "utilisateur__role",
    ).filter(
        pk=lecteur_id,
    ).first()
    if lecteur is None:
        messages.error(
            request,
            "Cette archive n’est plus disponible, car le lecteur a été supprimé.",
        )
        return redirect("liste_lecteurs")
    formations = list(
        Formation.objects.filter(candidat=lecteur.candidat).select_related(
            "formateur",
        ).order_by("-date_debut", "-heure_debut")
    )
    evaluations = list(
        Evaluation.objects.filter(candidat=lecteur.candidat).select_related(
            "formation",
            "evaluateur",
        ).order_by("-date_evaluation")
    )
    affectations = list(
        Affectation.objects.filter(lecteur=lecteur).select_related(
            "messe",
        ).order_by("-messe__date_messe", "-messe__heure_debut")
    )
    presences = list(
        Presence.objects.filter(lecteur=lecteur).select_related(
            "reunion",
        ).order_by("-reunion__date_reunion", "-reunion__heure_debut")
    )
    cotisations = list(
        Cotisation.objects.filter(lecteur=lecteur).order_by(
            "-annee",
            "-mois",
            "-date_paiement",
        )
    )
    peut_consulter_discipline = possede_acces(request.user, "sanctions")
    sanctions = (
        list(
            Sanction.objects.filter(lecteur=lecteur).select_related(
                "reglement", "decidee_par", "validee_par", "levee_par"
            ).prefetch_related("evenements__acteur")
        )
        if peut_consulter_discipline
        else []
    )

    historique = [
        {
            "date": lecteur.candidat.date_inscription,
            "type": "Dossier",
            "titre": "Inscription comme candidat",
            "detail": "Ouverture du dossier au sein de la Commission.",
            "icone": "bi-folder-plus",
            "couleur": "blue",
        },
        {
            "date": lecteur.date_admission,
            "type": "Admission",
            "titre": "Admission au lectorat",
            "detail": f"Niveau initial : {lecteur.get_niveau_display()}.",
            "icone": "bi-person-check",
            "couleur": "green",
        },
        {
            "date": lecteur.date_integration,
            "type": "Intégration",
            "titre": "Intégration dans la Commission",
            "detail": f"Matricule attribué : {lecteur.numero_lecteur}.",
            "icone": "bi-person-badge",
            "couleur": "purple",
        },
    ]
    historique.extend({
        "date": formation.date_debut,
        "type": "Formation",
        "titre": formation.theme,
        "detail": (
            f"{formation.get_etat_display()} · "
            f"{formation.salle or 'Salle non renseignée'}"
        ),
        "icone": "bi-mortarboard",
        "couleur": "orange",
    } for formation in formations)
    historique.extend({
        "date": evaluation.date_evaluation,
        "type": "Évaluation",
        "titre": evaluation.formation.theme,
        "detail": (
            f"Moyenne : {evaluation.moyenne}/10 · "
            f"Décision : {evaluation.get_decision_display()}"
        ),
        "icone": "bi-clipboard2-check",
        "couleur": "purple",
    } for evaluation in evaluations)
    historique.extend({
        "date": affectation.messe.date_messe,
        "type": "Messe",
        "titre": affectation.messe.nom,
        "detail": (
            f"{affectation.get_role_liturgique_display()} · "
            f"{affectation.messe.heure_debut:%H:%M}"
        ),
        "icone": "bi-book-half",
        "couleur": "gold",
    } for affectation in affectations)
    historique.extend({
        "date": presence.reunion.date_reunion,
        "type": "Présence",
        "titre": presence.reunion.titre,
        "detail": presence.get_statut_presence_display(),
        "icone": "bi-calendar-check",
        "couleur": (
            "green" if presence.statut_presence == "PRESENT"
            else "red" if presence.statut_presence == "ABSENT"
            else "gray"
        ),
    } for presence in presences)
    historique.extend({
        "date": cotisation.date_paiement,
        "type": "Cotisation",
        "titre": cotisation.periode or "Période non renseignée",
        "detail": (
            f"{cotisation.montant} {cotisation.devise} · "
            f"{cotisation.get_statut_display()}"
        ),
        "icone": "bi-wallet2",
        "couleur": "green",
    } for cotisation in cotisations)
    historique.extend({
        "date": sanction.date_decision,
        "type": "Discipline",
        "titre": sanction.get_type_sanction_display(),
        "detail": f"{sanction.get_statut_display()} · {sanction.motif}",
        "icone": "bi-shield-exclamation",
        "couleur": "red" if sanction.statut == Sanction.Statut.ACTIVE else "gray",
    } for sanction in sanctions)
    historique.sort(
        key=lambda evenement: evenement["date"] or lecteur.date_admission,
        reverse=True,
    )

    total_presents = sum(
        presence.statut_presence == "PRESENT"
        for presence in presences
    )
    contexte = {
        "lecteur": lecteur,
        "anciennete_annees": _anciennete_en_annees(
            lecteur.date_admission,
            timezone.localdate(),
        ),
        "age": _anciennete_en_annees(
            lecteur.candidat.date_naissance,
            timezone.localdate(),
        ),
        "moyenne_evaluations": (
            round(
                sum(evaluation.moyenne for evaluation in evaluations)
                / len(evaluations),
                1,
            )
            if evaluations else None
        ),
        "formations": formations,
        "evaluations": evaluations,
        "affectations": affectations,
        "presences": presences,
        "cotisations": cotisations,
        "sanctions": sanctions,
        "peut_consulter_discipline": peut_consulter_discipline,
        "historique": historique,
        "total_messes": len(affectations),
        "total_formations": len(formations),
        "total_cotisations": len(cotisations),
        "total_sanctions": len(sanctions),
        "sanctions_actives": sum(
            sanction.statut == Sanction.Statut.ACTIVE for sanction in sanctions
        ),
        "total_presents": total_presents,
        "total_absents": sum(
            presence.statut_presence == "ABSENT"
            for presence in presences
        ),
        "total_excuses": sum(
            presence.statut_presence == "EXCUSE"
            for presence in presences
        ),
        "taux_presence": (
            round((total_presents / len(presences)) * 100)
            if presences else None
        ),
        "nombre_documents": sum(bool(document) for document in (
            lecteur.candidat.carte_bapteme,
            lecteur.candidat.lettre_confirmation,
        )),
    }
    return render(request, "lecteurs/archives.html", contexte)


@login_required
@acces_requis("lecteurs")
def modifier_lecteur(request, lecteur_id):
    lecteur = get_object_or_404(Lecteur, pk=lecteur_id)
    form = LecteurForm(request.POST or None, instance=lecteur)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Les informations du lecteur ont été mises à jour.")
        return redirect("liste_lecteurs")
    return render(request, "lecteurs/modifier.html", {"form": form, "lecteur": lecteur})


@login_required
@acces_requis("lecteurs")
def supprimer_lecteur(request, lecteur_id):
    lecteur = get_object_or_404(Lecteur, pk=lecteur_id)
    possede_historique = (
        Affectation.objects.filter(lecteur=lecteur).exists()
        or Presence.objects.filter(lecteur=lecteur).exists()
        or Sanction.objects.filter(lecteur=lecteur).exists()
    )
    if request.method == "POST":
        if possede_historique:
            lecteur.statut = "RETIRE"
            lecteur.save(update_fields=["statut"])
            messages.success(
                request,
                "Le lecteur a été retiré. Ses archives sont conservées.",
            )
            return redirect("liste_lecteurs")
        candidat = lecteur.candidat
        lecteur.delete()
        candidat.deja_lecteur = False
        candidat.save(update_fields=["deja_lecteur"])
        messages.success(request, "Le lecteur a été supprimé. Son dossier candidat est conservé.")
        return redirect("liste_lecteurs")
    return render(request, "lecteurs/supprimer.html", {
        "lecteur": lecteur,
        "possede_historique": possede_historique,
    })
