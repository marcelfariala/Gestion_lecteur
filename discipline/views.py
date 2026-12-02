from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from comptes.permissions import acces_requis, possede_acces

from .forms import ReglementInterieurForm, SanctionForm
from .models import EvenementSanction, ReglementInterieur, Sanction
from .services import (
    appliquer_effet_sanction,
    enregistrer_evenement,
    notifier_publication_reglement,
    notifier_rejet_sanction,
    notifier_sanction_en_attente,
    notifier_sanction_lecteur,
    retirer_effet_sanction,
)


def _publier_reglement(reglement, utilisateur):
    reglement.statut = ReglementInterieur.Statut.PUBLIE
    reglement.publie_par = utilisateur
    reglement.date_publication = timezone.now()
    reglement.full_clean()
    ReglementInterieur.objects.filter(
        titre=reglement.titre,
        statut=ReglementInterieur.Statut.PUBLIE,
    ).exclude(pk=reglement.pk).update(statut=ReglementInterieur.Statut.ARCHIVE)
    reglement.save()
    transaction.on_commit(lambda: notifier_publication_reglement(reglement))


@login_required
@acces_requis("consultation_reglements")
def liste_reglements(request):
    recherche = request.GET.get("q", "").strip()
    statut = request.GET.get("statut", "").strip()
    peut_gerer = possede_acces(request.user, "gestion_reglements")
    reglements = ReglementInterieur.objects.select_related(
        "cree_par", "publie_par"
    )
    if not peut_gerer:
        reglements = reglements.filter(statut=ReglementInterieur.Statut.PUBLIE)
    elif statut:
        reglements = reglements.filter(statut=statut)
    if recherche:
        reglements = reglements.filter(
            Q(titre__icontains=recherche) | Q(contenu__icontains=recherche)
        )
    return render(request, "discipline/reglements_liste.html", {
        "reglements": reglements,
        "recherche": recherche,
        "statut_selectionne": statut,
        "statuts": ReglementInterieur.Statut.choices,
        "peut_gerer": peut_gerer,
        "nombre_publies": ReglementInterieur.objects.filter(
            statut=ReglementInterieur.Statut.PUBLIE,
        ).count(),
        "nombre_brouillons": ReglementInterieur.objects.filter(
            statut=ReglementInterieur.Statut.BROUILLON,
        ).count() if peut_gerer else 0,
    })


@login_required
@acces_requis("consultation_reglements")
def detail_reglement(request, reglement_id):
    reglement = get_object_or_404(
        ReglementInterieur.objects.select_related("cree_par", "publie_par"),
        pk=reglement_id,
    )
    if (
        reglement.statut != ReglementInterieur.Statut.PUBLIE
        and not possede_acces(request.user, "gestion_reglements")
    ):
        messages.error(request, "Ce règlement n’est pas encore publié.")
        return redirect("liste_reglements")
    return render(request, "discipline/reglement_detail.html", {
        "reglement": reglement,
        "peut_gerer": possede_acces(request.user, "gestion_reglements"),
    })


@login_required
@acces_requis("gestion_reglements")
def creer_reglement(request):
    if request.method == "POST":
        form = ReglementInterieurForm(request.POST, request.FILES)
        if form.is_valid():
            reglement = form.save(commit=False)
            reglement.cree_par = request.user
            try:
                with transaction.atomic():
                    if request.POST.get("action") == "publier":
                        _publier_reglement(reglement, request.user)
                        messages.success(request, "Le règlement a été publié.")
                    else:
                        reglement.statut = ReglementInterieur.Statut.BROUILLON
                        reglement.full_clean()
                        reglement.save()
                        messages.success(request, "Le brouillon a été enregistré.")
                return redirect("detail_reglement", reglement_id=reglement.pk)
            except ValidationError as erreur:
                form.add_error(None, erreur)
    else:
        form = ReglementInterieurForm()
    return render(request, "discipline/reglement_form.html", {
        "form": form,
        "titre_page": "Nouveau règlement",
        "reglement": None,
    })


@login_required
@acces_requis("gestion_reglements")
def modifier_reglement(request, reglement_id):
    reglement = get_object_or_404(ReglementInterieur, pk=reglement_id)
    if reglement.statut != ReglementInterieur.Statut.BROUILLON:
        messages.info(
            request,
            "Un règlement publié ou archivé ne peut plus être modifié. Créez une nouvelle version.",
        )
        return redirect("detail_reglement", reglement_id=reglement.pk)
    if request.method == "POST":
        form = ReglementInterieurForm(request.POST, request.FILES, instance=reglement)
        if form.is_valid():
            reglement = form.save(commit=False)
            try:
                with transaction.atomic():
                    if request.POST.get("action") == "publier":
                        _publier_reglement(reglement, request.user)
                        messages.success(request, "Le règlement a été publié.")
                    else:
                        reglement.full_clean()
                        reglement.save()
                        messages.success(request, "Le brouillon a été mis à jour.")
                return redirect("detail_reglement", reglement_id=reglement.pk)
            except ValidationError as erreur:
                form.add_error(None, erreur)
    else:
        form = ReglementInterieurForm(instance=reglement)
    return render(request, "discipline/reglement_form.html", {
        "form": form,
        "titre_page": "Modifier le brouillon",
        "reglement": reglement,
    })


@require_POST
@login_required
@acces_requis("gestion_reglements")
def publier_reglement(request, reglement_id):
    with transaction.atomic():
        reglement = get_object_or_404(
            ReglementInterieur.objects.select_for_update(),
            pk=reglement_id,
        )
        if reglement.statut != ReglementInterieur.Statut.BROUILLON:
            messages.info(request, "Ce règlement n’est plus un brouillon.")
        else:
            _publier_reglement(reglement, request.user)
            messages.success(request, "Le règlement a été publié.")
    return redirect("detail_reglement", reglement_id=reglement.pk)


@require_POST
@login_required
@acces_requis("gestion_reglements")
def archiver_reglement(request, reglement_id):
    reglement = get_object_or_404(ReglementInterieur, pk=reglement_id)
    if reglement.statut == ReglementInterieur.Statut.ARCHIVE:
        messages.info(request, "Ce règlement est déjà archivé.")
    else:
        reglement.statut = ReglementInterieur.Statut.ARCHIVE
        reglement.save(update_fields=("statut", "updated_at"))
        messages.success(request, "Le règlement a été archivé.")
    return redirect("detail_reglement", reglement_id=reglement.pk)


@login_required
@acces_requis("sanctions")
def liste_sanctions(request):
    recherche = request.GET.get("q", "").strip()
    statut = request.GET.get("statut", "").strip()
    type_sanction = request.GET.get("type", "").strip()
    sanctions = Sanction.objects.select_related(
        "lecteur__candidat", "reglement", "decidee_par", "validee_par"
    )
    if recherche:
        sanctions = sanctions.filter(
            Q(lecteur__candidat__nom__icontains=recherche)
            | Q(lecteur__candidat__post_nom__icontains=recherche)
            | Q(lecteur__candidat__prenom__icontains=recherche)
            | Q(motif__icontains=recherche)
        )
    if statut:
        sanctions = sanctions.filter(statut=statut)
    if type_sanction:
        sanctions = sanctions.filter(type_sanction=type_sanction)
    return render(request, "discipline/sanctions_liste.html", {
        "sanctions": sanctions,
        "recherche": recherche,
        "statut_selectionne": statut,
        "type_selectionne": type_sanction,
        "statuts": Sanction.Statut.choices,
        "types": Sanction.Type.choices,
        "peut_gerer": possede_acces(request.user, "gestion_sanctions"),
        "nombre_actives": Sanction.objects.filter(statut=Sanction.Statut.ACTIVE).count(),
        "nombre_attente": Sanction.objects.filter(statut=Sanction.Statut.EN_ATTENTE).count(),
    })


@login_required
@acces_requis("gestion_sanctions")
def creer_sanction(request):
    if request.method == "POST":
        form = SanctionForm(request.POST, request.FILES)
        if form.is_valid():
            sanction = form.save(commit=False)
            sanction.decidee_par = request.user
            sanction.statut = (
                Sanction.Statut.EN_ATTENTE
                if sanction.est_grave
                else Sanction.Statut.ACTIVE
            )
            try:
                with transaction.atomic():
                    sanction.full_clean()
                    sanction.save()
                    enregistrer_evenement(
                        sanction,
                        EvenementSanction.Action.CREEE,
                        request.user,
                        (
                            "Sanction grave transmise au Président pour validation."
                            if sanction.est_grave
                            else "Sanction appliquée par le Disciplinaire."
                        ),
                    )
                    if sanction.est_grave:
                        transaction.on_commit(
                            lambda: notifier_sanction_en_attente(sanction)
                        )
                    else:
                        transaction.on_commit(
                            lambda: notifier_sanction_lecteur(sanction)
                        )
                if sanction.est_grave:
                    messages.success(
                        request,
                        "La sanction a été transmise au Président pour validation.",
                    )
                else:
                    messages.success(request, "La sanction a été enregistrée.")
                return redirect("detail_sanction", sanction_id=sanction.pk)
            except ValidationError as erreur:
                form.add_error(None, erreur)
    else:
        form = SanctionForm()
    return render(request, "discipline/sanction_form.html", {"form": form})


@login_required
@acces_requis("sanctions")
def detail_sanction(request, sanction_id):
    sanction = get_object_or_404(
        Sanction.objects.select_related(
            "lecteur__candidat",
            "reglement",
            "decidee_par",
            "validee_par",
            "levee_par",
        ).prefetch_related("evenements__acteur"),
        pk=sanction_id,
    )
    return render(request, "discipline/sanction_detail.html", {
        "sanction": sanction,
        "peut_valider": possede_acces(request.user, "validation_sanctions"),
        "peut_gerer": possede_acces(request.user, "gestion_sanctions"),
    })


@require_POST
@login_required
@acces_requis("validation_sanctions")
def valider_sanction(request, sanction_id):
    with transaction.atomic():
        sanction = get_object_or_404(
            Sanction.objects.select_for_update().select_related(
                "lecteur", "lecteur__utilisateur", "reglement"
            ),
            pk=sanction_id,
        )
        if sanction.statut != Sanction.Statut.EN_ATTENTE:
            messages.info(request, "Cette proposition a déjà été traitée.")
            return redirect("detail_sanction", sanction_id=sanction.pk)
        if not sanction.est_grave:
            messages.error(
                request,
                "Seules les sanctions graves nécessitent une validation présidentielle.",
            )
            return redirect("detail_sanction", sanction_id=sanction.pk)

        sanction.statut = Sanction.Statut.ACTIVE
        sanction.validee_par = request.user
        sanction.date_validation = timezone.now()
        sanction.full_clean()
        sanction.save(update_fields=(
            "statut", "validee_par", "date_validation", "updated_at",
        ))
        appliquer_effet_sanction(sanction)
        commentaire = request.POST.get("commentaire", "").strip()
        enregistrer_evenement(
            sanction,
            EvenementSanction.Action.VALIDEE,
            request.user,
            commentaire or "Sanction validée par le Président.",
        )
        transaction.on_commit(lambda: notifier_sanction_lecteur(sanction))
    messages.success(
        request,
        "La sanction a été validée et le lecteur a été informé de la cause.",
    )
    return redirect("detail_sanction", sanction_id=sanction.pk)


@require_POST
@login_required
@acces_requis("validation_sanctions")
def rejeter_sanction(request, sanction_id):
    commentaire = request.POST.get("commentaire", "").strip()
    if not commentaire:
        messages.error(request, "Le motif du rejet est obligatoire.")
        return redirect("detail_sanction", sanction_id=sanction_id)
    with transaction.atomic():
        sanction = get_object_or_404(
            Sanction.objects.select_for_update().select_related(
                "lecteur__candidat", "decidee_par"
            ),
            pk=sanction_id,
        )
        if sanction.statut != Sanction.Statut.EN_ATTENTE:
            messages.info(request, "Cette proposition a déjà été traitée.")
            return redirect("detail_sanction", sanction_id=sanction.pk)
        sanction.statut = Sanction.Statut.REJETEE
        sanction.save(update_fields=("statut", "updated_at"))
        enregistrer_evenement(
            sanction,
            EvenementSanction.Action.REJETEE,
            request.user,
            commentaire,
        )
        transaction.on_commit(
            lambda: notifier_rejet_sanction(sanction, commentaire)
        )
    messages.success(request, "La proposition de sanction a été rejetée.")
    return redirect("detail_sanction", sanction_id=sanction.pk)


@require_POST
@login_required
@acces_requis("gestion_sanctions")
def lever_sanction(request, sanction_id):
    motif = request.POST.get("motif_levee", "").strip()
    if not motif:
        messages.error(request, "Le motif de la levée est obligatoire.")
        return redirect("detail_sanction", sanction_id=sanction_id)
    with transaction.atomic():
        sanction = get_object_or_404(
            Sanction.objects.select_for_update().select_related(
                "lecteur", "lecteur__utilisateur", "reglement"
            ),
            pk=sanction_id,
        )
        if sanction.statut != Sanction.Statut.ACTIVE:
            messages.info(request, "Cette sanction n’est pas active.")
            return redirect("detail_sanction", sanction_id=sanction.pk)
        if sanction.est_grave and not possede_acces(
            request.user, "validation_sanctions"
        ):
            messages.error(
                request,
                "Seul le Président peut lever une suspension ou un retrait.",
            )
            return redirect("detail_sanction", sanction_id=sanction.pk)

        sanction.statut = Sanction.Statut.LEVEE
        sanction.levee_par = request.user
        sanction.date_levee = timezone.now()
        sanction.motif_levee = motif
        sanction.save(update_fields=(
            "statut", "levee_par", "date_levee", "motif_levee", "updated_at",
        ))
        retirer_effet_sanction(sanction)
        enregistrer_evenement(
            sanction,
            EvenementSanction.Action.LEVEE,
            request.user,
            motif,
        )
        transaction.on_commit(
            lambda: notifier_sanction_lecteur(sanction, levee=True)
        )
    messages.success(request, "La sanction a été levée et le lecteur informé.")
    return redirect("detail_sanction", sanction_id=sanction.pk)
