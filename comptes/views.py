from django.shortcuts import get_object_or_404, render, redirect
from django.http import HttpResponse
from django import forms
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.cache import never_cache
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from django.urls import reverse
from datetime import timedelta
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from candidats.models import Candidat
from cotisations.models import Cotisation, Depense, Recette
from discipline.models import Sanction
from evaluation.models import Evaluation
from formations.models import Formation
from lecteurs.models import InscriptionLecteur, Lecteur
from messes.models import Affectation, Messe
from notifications.models import Notification
from notifications.services import envoyer_admission
from reunions.models import CompteRendu, Presence, Reunion
from .models import Role, Utilisateur
from .forms import (
    CompleterUtilisateurForm,
    InscriptionLecteurForm,
    ModifierRoleUtilisateurForm,
    UtilisateurCreationForm,
    ValiderInscriptionLecteurForm,
)
from .permissions import (
    acces_requis,
    est_administrateur_technique,
    est_president_metier,
    peut_gerer_utilisateurs,
    possede_acces,
)
from .rapports_pdf import (
    bloc_signatures_institutionnel,
    entete_rapport_institutionnel,
    note_lecture_rapport,
    pied_page_institutionnel,
)


def _total_par_devise(cotisations):
    """Retourne les montants par devise sans jamais les additionner."""
    return {
        devise: cotisations.filter(devise=devise).aggregate(
            total=Sum("montant")
        )["total"] or 0
        for devise, _ in Cotisation.DEVISE
    }


def _additionner_totaux(*totaux):
    return {
        devise: sum(total[devise] for total in totaux)
        for devise, _ in Cotisation.DEVISE
    }


def _solde_caisse_par_devise():
    """Calcule le solde disponible sans mélanger les devises."""
    total_recettes = _additionner_totaux(
        _total_par_devise(Cotisation.objects.all()),
        _total_par_devise(Recette.objects.all()),
    )
    total_depenses = _total_par_devise(Depense.objects.all())
    return {
        devise: total_recettes[devise] - total_depenses[devise]
        for devise, _ in Cotisation.DEVISE
    }


def _contexte_espace_lecteur(utilisateur, aujourd_hui):
    """Construit les données personnelles d'un compte associé à un lecteur."""
    lecteur = Lecteur.objects.select_related("candidat").filter(
        utilisateur=utilisateur,
    ).first()
    affectations_a_venir = Affectation.objects.none()
    cotisations = Cotisation.objects.none()
    presences = Presence.objects.none()

    if lecteur is not None:
        affectations_a_venir = Affectation.objects.select_related("messe").filter(
            lecteur=lecteur,
            messe__date_messe__gte=aujourd_hui,
        ).order_by("messe__date_messe", "messe__heure_debut", "ordre")
        cotisations = Cotisation.objects.filter(lecteur=lecteur).order_by(
            "-annee",
            "-mois",
            "-date_paiement",
        )
        presences = Presence.objects.select_related("reunion").filter(
            lecteur=lecteur,
        ).order_by("-reunion__date_reunion", "-reunion__heure_debut")

    cotisation_du_mois = cotisations.filter(
        mois=aujourd_hui.month,
        annee=aujourd_hui.year,
    ).first()
    presences_du_mois = presences.filter(
        reunion__date_reunion__year=aujourd_hui.year,
        reunion__date_reunion__month=aujourd_hui.month,
    )
    total_presences = presences_du_mois.count()
    presences_presentes = presences_du_mois.filter(
        statut_presence="PRESENT",
    ).count()

    return {
        "est_lecteur": True,
        "est_lecteur_lie": lecteur is not None,
        "lecteur": {
            "profil": lecteur,
            "prochaine_affectation": affectations_a_venir.first(),
            "affectations_a_venir": affectations_a_venir[:4],
            "cotisation_du_mois": cotisation_du_mois,
            "cotisations_recentes": cotisations[:5],
            "presences_presentes": presences_presentes,
            "presences_total": total_presences,
            "taux_presence": (
                round((presences_presentes / total_presences) * 100)
                if total_presences else None
            ),
            "presences_recentes": presences[:5],
            "reunions_a_venir": Reunion.objects.filter(
                date_reunion__gte=aujourd_hui,
                statut="PREVUE",
            ).order_by("date_reunion", "heure_debut")[:3],
        },
    }


def _contexte_tableau_bord_president(aujourd_hui):
    """Construit les indicateurs globaux du Président à partir des données réelles."""
    lecteurs_actifs = Lecteur.objects.filter(statut="ACTIF")
    solde_caisse = _solde_caisse_par_devise()
    presences_du_jour = Presence.objects.filter(reunion__date_reunion=aujourd_hui)
    presences_presentes = presences_du_jour.filter(statut_presence="PRESENT").count()
    total_presences = presences_du_jour.count()
    cotisants_a_jour = lecteurs_actifs.filter(
        cotisation__mois=aujourd_hui.month,
        cotisation__annee=aujourd_hui.year,
        cotisation__statut="PAYE",
    ).distinct().count()
    total_lecteurs_actifs = lecteurs_actifs.count()

    activites = []
    for lecteur in Lecteur.objects.select_related("candidat").order_by("-created_at")[:5]:
        activites.append({
            "date": lecteur.created_at,
            "icone": "bi-person-plus",
            "titre": "Lecteur ajouté",
            "detail": str(lecteur.candidat),
        })
    for reunion in Reunion.objects.order_by("-created_at")[:5]:
        activites.append({
            "date": reunion.created_at,
            "icone": "bi-calendar-event",
            "titre": "Réunion enregistrée",
            "detail": reunion.titre,
        })
    for cotisation in Cotisation.objects.select_related(
        "lecteur__candidat"
    ).order_by("-created_at")[:5]:
        activites.append({
            "date": cotisation.created_at,
            "icone": "bi-cash-coin",
            "titre": "Cotisation enregistrée",
            "detail": str(cotisation.lecteur.candidat),
        })
    for evaluation in Evaluation.objects.select_related("candidat").order_by(
        "-created_at"
    )[:5]:
        activites.append({
            "date": evaluation.created_at,
            "icone": "bi-clipboard-check",
            "titre": "Évaluation enregistrée",
            "detail": str(evaluation.candidat),
        })
    activites.sort(key=lambda activite: activite["date"], reverse=True)

    evenements = []
    for reunion in Reunion.objects.filter(
        date_reunion__gte=aujourd_hui,
        statut="PREVUE",
    ).order_by("date_reunion", "heure_debut"):
        evenements.append({
            "date": reunion.date_reunion,
            "heure": reunion.heure_debut,
            "icone": "bi-calendar-event",
            "titre": reunion.titre,
            "detail": reunion.get_type_reunion_display(),
        })
    for messe in Messe.objects.filter(date_messe__gte=aujourd_hui).order_by(
        "date_messe", "heure_debut"
    ):
        evenements.append({
            "date": messe.date_messe,
            "heure": messe.heure_debut,
            "icone": "bi-cross",
            "titre": str(messe),
            "detail": messe.get_type_messe_display(),
        })
    for formation in Formation.objects.filter(date_debut__gte=aujourd_hui).order_by(
        "date_debut", "heure_debut"
    ):
        evenements.append({
            "date": formation.date_debut,
            "heure": formation.heure_debut,
            "icone": "bi-mortarboard",
            "titre": formation.theme,
            "detail": "Formation",
        })
    evenements.sort(key=lambda evenement: (evenement["date"], evenement["heure"]))

    return {
        "nombre_lecteurs": Lecteur.objects.count(),
        "nouveaux_lecteurs": Lecteur.objects.filter(
            created_at__year=aujourd_hui.year,
            created_at__month=aujourd_hui.month,
        ).count(),
        "presences_presentes": presences_presentes,
        "presences_total": total_presences,
        "taux_presence": round(
            (presences_presentes / total_presences) * 100
        ) if total_presences else None,
        "reunions_mois": Reunion.objects.filter(
            date_reunion__year=aujourd_hui.year,
            date_reunion__month=aujourd_hui.month,
        ).count(),
        "solde_caisse": solde_caisse,
        "cotisants_a_jour": cotisants_a_jour,
        "lecteurs_actifs": total_lecteurs_actifs,
        "taux_cotisation": round(
            (cotisants_a_jour / total_lecteurs_actifs) * 100
        ) if total_lecteurs_actifs else None,
        "formations_en_cours": Formation.objects.filter(etat="EN_COURS").count(),
        "candidatures_en_attente": Candidat.objects.filter(
            statut="ATTENTE",
            lecteur__isnull=True,
        ).count(),
        "sanctions_en_attente": Sanction.objects.filter(
            statut=Sanction.Statut.EN_ATTENTE,
        ).count(),
        "derniers_lecteurs": Lecteur.objects.select_related("candidat").order_by(
            "-created_at"
        )[:5],
        "prochains_evenements": evenements[:5],
        "activites_recentes": activites[:6],
    }


def _contexte_tableau_bord_formateur(aujourd_hui):
    """Construit la vue opérationnelle du Formateur avec des données réelles."""
    fin_semaine = aujourd_hui + timedelta(days=6 - aujourd_hui.weekday())
    candidats_en_formation = Candidat.objects.filter(
        statut="FORMATION",
        lecteur__isnull=True,
    ).order_by("nom", "post_nom", "prenom")
    formations = Formation.objects.select_related("candidat").order_by(
        "-date_debut",
        "-heure_debut",
    )
    dernieres_formations = {}
    for formation in formations.filter(candidat__in=candidats_en_formation):
        dernieres_formations.setdefault(formation.candidat_id, formation)

    candidats_suivis = [
        {
            "candidat": candidat,
            "derniere_formation": dernieres_formations.get(candidat.pk),
        }
        for candidat in candidats_en_formation[:8]
    ]
    prochaine_formation = Formation.objects.filter(
        date_debut__gte=aujourd_hui,
    ).order_by("date_debut", "heure_debut").first()

    return {
        "candidats_en_formation": candidats_en_formation.count(),
        "formations_en_cours": formations.filter(etat="EN_COURS").count(),
        "candidats_liberes": Candidat.objects.filter(
            statut="ADMIS",
            lecteur__isnull=True,
        ).count(),
        "seances_cette_semaine": Formation.objects.filter(
            date_debut__range=(aujourd_hui, fin_semaine),
        ).count(),
        "candidats_suivis": candidats_suivis,
        "candidats_en_evaluation": Candidat.objects.filter(
            statut="EVALUATION",
            lecteur__isnull=True,
        ).count(),
        "prochaine_formation": prochaine_formation,
    }


@never_cache
def login_view(request):
    if request.user.is_authenticated:
        logout(request)
        return redirect(f"{reverse('login')}?deconnecte=1")

    erreur = None

    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")

        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            return redirect("dashboard")

        erreur = "Nom d'utilisateur ou mot de passe incorrect."

    return render(request, "comptes/login.html", {
        "erreur": erreur,
        "vider_identifiants": request.GET.get("deconnecte") == "1",
    })


@never_cache
def inscription_lecteur(request):
    form = InscriptionLecteurForm(request.POST or None, request.FILES or None)

    if request.method == "POST" and form.is_valid():
        utilisateur = form.save()
        messages.success(
            request,
            "Votre demande d’inscription a été envoyée. Votre compte sera "
            "activé après validation par le Président."
        )
        return redirect("login")

    return render(request, "comptes/inscription_lecteur.html", {"form": form})


@never_cache
@login_required
def logout_view(request):
    if request.method == "POST":
        logout(request)
        return redirect(f"{reverse('login')}?deconnecte=1")
    return redirect("dashboard")


@login_required
def mon_profil(request):
    """Permet à chaque utilisateur de compléter uniquement son propre profil."""
    form = CompleterUtilisateurForm(
        request.POST or None,
        request.FILES or None,
        instance=request.user,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Votre profil a été mis à jour.")
        return redirect("mon_profil")
    return render(request, "comptes/mon_profil.html", {"form": form})


@login_required
@acces_requis("documents")
def liste_documents(request):
    """Centralise les fichiers déjà enregistrés dans les dossiers autorisés."""
    categorie = request.GET.get("categorie", "")
    documents = []
    if categorie in ("", "candidats"):
        for candidat in Candidat.objects.exclude(
            carte_bapteme__isnull=True,
        ).exclude(carte_bapteme="").only(
            "nom", "post_nom", "prenom", "carte_bapteme", "date_inscription",
        ):
            documents.append({
                "categorie": "Candidature",
                "type": "Carte de baptême",
                "titre": str(candidat),
                "date": candidat.date_inscription,
                "url": candidat.carte_bapteme.url,
            })
        for candidat in Candidat.objects.exclude(
            lettre_confirmation__isnull=True,
        ).exclude(lettre_confirmation="").only(
            "nom", "post_nom", "prenom", "lettre_confirmation", "date_inscription",
        ):
            documents.append({
                "categorie": "Candidature",
                "type": "Lettre de confirmation ou transfert",
                "titre": str(candidat),
                "date": candidat.date_inscription,
                "url": candidat.lettre_confirmation.url,
            })
    if categorie in ("", "reunions"):
        for compte_rendu in CompteRendu.objects.exclude(
            fichier__isnull=True,
        ).exclude(fichier="").select_related(
            "reunion",
        ):
            documents.append({
                "categorie": "Réunion",
                "type": "Compte rendu",
                "titre": compte_rendu.reunion.titre,
                "date": compte_rendu.created_at.date(),
                "url": compte_rendu.fichier.url,
            })
    documents.sort(key=lambda document: document["date"], reverse=True)
    return render(request, "comptes/documents.html", {
        "documents": documents,
        "categorie_selectionnee": categorie,
    })


@never_cache
@login_required
def dashboard(request):
    aujourd_hui = timezone.localdate()
    if Candidat.objects.filter(
        utilisateur=request.user,
        lecteur__isnull=True,
    ).exists():
        return redirect("espace_candidat")

    droit_reunions = possede_acces(request.user, "reunions")
    droit_messes = possede_acces(request.user, "messes")
    droit_candidats = possede_acces(request.user, "candidats")
    candidats_en_cours = Candidat.objects.filter(lecteur__isnull=True)

    evenements = [
        {
            "date": reunion.date_reunion,
            "heure": reunion.heure_debut,
            "titre": reunion.titre,
            "lieu": reunion.lieu,
            "type": "Réunion",
        }
        for reunion in Reunion.objects.filter(
            date_reunion__gte=aujourd_hui,
            statut="PREVUE",
        )
    ] if droit_reunions else []
    if droit_messes:
        evenements.extend(
        {
            "date": messe.date_messe,
            "heure": messe.heure_debut,
            "titre": messe.nom,
            "lieu": messe.lieu,
            "type": "Messe",
        }
        for messe in Messe.objects.filter(date_messe__gte=aujourd_hui)
        )
    evenements.sort(key=lambda evenement: (evenement["date"], evenement["heure"]))

    indicateurs = []
    if droit_candidats:
        indicateurs.append({
            "valeur": candidats_en_cours.count(),
            "libelle": "Candidats",
            "icone": "bi-people",
            "couleur": "blue",
        })
    if possede_acces(request.user, "lecteurs"):
        indicateurs.append({
            "valeur": Lecteur.objects.count(),
            "libelle": "Lecteurs",
            "icone": "bi-person-badge",
            "couleur": "green",
        })
    if droit_reunions:
        indicateurs.append({
            "valeur": Reunion.objects.count(),
            "libelle": "Réunions",
            "icone": "bi-calendar-event",
            "couleur": "orange",
        })
    if droit_messes:
        indicateurs.append({
            "valeur": Messe.objects.count(),
            "libelle": "Messes",
            "icone": "bi-cross",
            "couleur": "purple",
        })
    if possede_acces(request.user, "cotisations"):
        indicateurs.append({
            "valeur": Cotisation.objects.aggregate(total=Sum("montant"))["total"] or 0,
            "libelle": "Cotisations",
            "icone": "bi-cash-stack",
            "couleur": "green",
        })
    if possede_acces(request.user, "formations"):
        indicateurs.append({
            "valeur": Formation.objects.count(),
            "libelle": "Formations",
            "icone": "bi-mortarboard",
            "couleur": "blue",
        })
    if possede_acces(request.user, "evaluations"):
        indicateurs.append({
            "valeur": Evaluation.objects.count(),
            "libelle": "Évaluations",
            "icone": "bi-clipboard-check",
            "couleur": "purple",
        })

    role_actuel = request.user.nom_fonction_active
    est_president = est_president_metier(request.user)
    est_administrateur = est_administrateur_technique(request.user)
    descriptions_roles = {
        Role.Nom.PRESIDENT: "Vue globale de pilotage du lectorat.",
        Role.Nom.VICE_PRESIDENT: "Vue de suivi des activités autorisées.",
        Role.Nom.SECRETAIRE: "Vue de coordination administrative et liturgique.",
        Role.Nom.TRESORIER: "Vue de suivi financier et des activités autorisées.",
        Role.Nom.FORMATEUR: "Vue de suivi des formations et évaluations.",
        Role.Nom.DISCIPLINAIRE: "Vue de suivi des lecteurs et réunions.",
        Role.Nom.LECTEUR: "Vue personnelle des réunions et messes accessibles.",
    }

    contexte = {
        "role_actuel": role_actuel,
        "description_tableau_bord": descriptions_roles.get(
            role_actuel,
            "Vue des activités autorisées pour votre compte.",
        ),
        "indicateurs": indicateurs,
        "notifications_non_lues": Notification.objects.filter(
            utilisateur=request.user,
            lu=False,
        ).count(),
        "candidats_recents": (
            candidats_en_cours.order_by("-date_inscription")[:5]
            if droit_candidats else []
        ),
        "afficher_candidats_recents": droit_candidats,
        "prochains_evenements": evenements[:4],
        "est_lecteur_lie": Lecteur.objects.filter(
            utilisateur=request.user,
        ).exists(),
        "est_president": est_president,
        "est_administrateur": est_administrateur,
    }

    if role_actuel in (Role.Nom.VICE_PRESIDENT, Role.Nom.DISCIPLINAIRE):
        presences_mois = Presence.objects.filter(
            reunion__date_reunion__year=aujourd_hui.year,
            reunion__date_reunion__month=aujourd_hui.month,
        )
        presences_total = presences_mois.count()
        presences_presentes = presences_mois.filter(
            statut_presence="PRESENT",
        ).count()
        lecteurs = Lecteur.objects.select_related("candidat")
        lecteurs_a_suivre = lecteurs.exclude(statut="ACTIF").order_by(
            "statut",
            "candidat__nom",
            "candidat__post_nom",
        )
        contexte.update({
            "est_vice_president": role_actuel == Role.Nom.VICE_PRESIDENT,
            "est_disciplinaire": role_actuel == Role.Nom.DISCIPLINAIRE,
            "responsable": {
                "lecteurs_total": lecteurs.count(),
                "lecteurs_actifs": lecteurs.filter(statut="ACTIF").count(),
                "lecteurs_suspendus": lecteurs.filter(statut="SUSPENDU").count(),
                "lecteurs_retires": lecteurs.filter(statut="RETIRE").count(),
                "reunions_a_venir": Reunion.objects.filter(
                    date_reunion__gte=aujourd_hui,
                    statut="PREVUE",
                ).count(),
                "candidatures_en_attente": candidats_en_cours.filter(
                    statut="ATTENTE",
                ).count(),
                "formations_en_cours": Formation.objects.filter(
                    etat="EN_COURS",
                ).count(),
                "presences": {
                    "present": presences_presentes,
                    "absent": presences_mois.filter(
                        statut_presence="ABSENT",
                    ).count(),
                    "excuse": presences_mois.filter(
                        statut_presence="EXCUSE",
                    ).count(),
                    "total": presences_total,
                    "taux": (
                        round((presences_presentes / presences_total) * 100)
                        if presences_total else None
                    ),
                },
                "presences_a_suivre": presences_mois.exclude(
                    statut_presence="PRESENT",
                ).select_related(
                    "lecteur__candidat",
                    "reunion",
                ).order_by(
                    "-reunion__date_reunion",
                    "-reunion__heure_debut",
                )[:5],
                "lecteurs_a_suivre": lecteurs_a_suivre[:5],
            },
        })

    if role_actuel == Role.Nom.TRESORIER:
        cotisations_mois = Cotisation.objects.filter(
            mois=aujourd_hui.month,
            annee=aujourd_hui.year,
        )
        cotisations_annee = Cotisation.objects.filter(annee=aujourd_hui.year)
        lecteurs_actifs = Lecteur.objects.filter(statut="ACTIF")
        cotisants_a_jour = lecteurs_actifs.filter(
            cotisation__mois=aujourd_hui.month,
            cotisation__annee=aujourd_hui.year,
            cotisation__statut="PAYE",
        ).distinct().count()
        nombre_lecteurs_actifs = lecteurs_actifs.count()
        total_cotisations = _total_par_devise(Cotisation.objects.all())
        total_recettes_saisies = _total_par_devise(Recette.objects.all())
        total_recettes = _additionner_totaux(
            total_cotisations,
            total_recettes_saisies,
        )
        total_depenses = _total_par_devise(Depense.objects.all())
        solde = {
            devise: total_recettes[devise] - total_depenses[devise]
            for devise, _ in Cotisation.DEVISE
        }
        operations_recentes = [
            {
                "date": cotisation.date_paiement,
                "created_at": cotisation.created_at,
                "description": f"Cotisation {cotisation.periode}",
                "detail": str(cotisation.lecteur.candidat),
                "type": "Recette",
                "montant": cotisation.montant,
                "devise": cotisation.devise,
                "mode": cotisation.get_mode_paiement_display(),
            }
            for cotisation in Cotisation.objects.select_related(
                "lecteur__candidat"
            )
        ]
        operations_recentes.extend(
            {
                "date": recette.date,
                "created_at": recette.created_at,
                "description": recette.description,
                "detail": recette.get_categorie_display(),
                "type": "Recette",
                "montant": recette.montant,
                "devise": recette.devise,
                "mode": recette.get_mode_paiement_display(),
            }
            for recette in Recette.objects.all()
        )
        operations_recentes.extend(
            {
                "date": depense.date,
                "created_at": depense.created_at,
                "description": depense.description,
                "detail": depense.get_categorie_display(),
                "type": "Dépense",
                "montant": depense.montant,
                "devise": depense.devise,
                "mode": "—",
            }
            for depense in Depense.objects.all()
        )
        operations_recentes.sort(
            key=lambda operation: (operation["date"], operation["created_at"]),
            reverse=True,
        )
        contexte.update({
            "est_tresorier": True,
            "tresorerie": {
                "solde": solde,
                "cotisations_mois": _total_par_devise(cotisations_mois),
                "cotisations_annee": _total_par_devise(cotisations_annee),
                "recettes": total_recettes,
                "depenses": total_depenses,
                "cotisants_a_jour": cotisants_a_jour,
                "cotisants_en_retard": max(
                    nombre_lecteurs_actifs - cotisants_a_jour,
                    0,
                ),
                "nombre_lecteurs_actifs": nombre_lecteurs_actifs,
                "operations_recentes": operations_recentes[:6],
            },
        })

    if role_actuel == Role.Nom.SECRETAIRE:
        presences_mois = Presence.objects.filter(
            reunion__date_reunion__year=aujourd_hui.year,
            reunion__date_reunion__month=aujourd_hui.month,
        )
        lecteurs_actifs = Lecteur.objects.filter(statut="ACTIF")
        cotisations_a_jour = lecteurs_actifs.filter(
            cotisation__mois=aujourd_hui.month,
            cotisation__annee=aujourd_hui.year,
            cotisation__statut="PAYE",
        ).distinct()
        reunions_a_venir = Reunion.objects.filter(
            date_reunion__gte=aujourd_hui,
            statut="PREVUE",
        ).order_by("date_reunion", "heure_debut")
        messes_a_venir = Messe.objects.filter(
            date_messe__gte=aujourd_hui,
        ).prefetch_related(
            "affectation_set__lecteur__candidat",
        ).order_by("date_messe", "heure_debut")
        candidats_en_attente = Candidat.objects.filter(
            statut="ATTENTE",
        ).order_by("-date_inscription")
        contexte.update({
            "est_secretaire": True,
            "secretaire": {
                "nombre_lecteurs": Lecteur.objects.count(),
                "reunions_mois": Reunion.objects.filter(
                    date_reunion__year=aujourd_hui.year,
                    date_reunion__month=aujourd_hui.month,
                ).count(),
                "messes_programmees": messes_a_venir.count(),
                "lecteurs_en_ordre": cotisations_a_jour.count(),
                "nouvelles_candidatures": candidats_en_attente.count(),
                "presences": {
                    "present": presences_mois.filter(
                        statut_presence="PRESENT",
                    ).count(),
                    "absent": presences_mois.filter(
                        statut_presence="ABSENT",
                    ).count(),
                    "excuse": presences_mois.filter(
                        statut_presence="EXCUSE",
                    ).count(),
                    "total": presences_mois.count(),
                },
                "prochaines_reunions": reunions_a_venir[:3],
                "prochaines_messes": messes_a_venir[:4],
                "cotisations_recentes": Cotisation.objects.filter(
                    mois=aujourd_hui.month,
                    annee=aujourd_hui.year,
                    statut="PAYE",
                ).select_related("lecteur__candidat").order_by(
                    "-date_paiement",
                )[:5],
                "candidatures_en_attente": candidats_en_attente[:5],
            },
        })

    if role_actuel == Role.Nom.FORMATEUR:
        contexte.update({
            "est_formateur": True,
            "formateur": _contexte_tableau_bord_formateur(aujourd_hui),
        })

    if est_president:
        contexte["president"] = _contexte_tableau_bord_president(aujourd_hui)

    if role_actuel == Role.Nom.LECTEUR:
        contexte.update(_contexte_espace_lecteur(request.user, aujourd_hui))

    return render(request, "comptes/dashboard.html", contexte)


@never_cache
@login_required
def espace_lecteur(request):
    """Donne accès à l'espace personnel d'un responsable aussi lecteur."""
    aujourd_hui = timezone.localdate()
    contexte = _contexte_espace_lecteur(request.user, aujourd_hui)
    if not contexte["est_lecteur_lie"]:
        messages.error(
            request,
            "Votre compte n’est pas encore associé à une fiche Lecteur.",
        )
        return redirect("dashboard")

    contexte.update({
        "role_actuel": "Espace Lecteur",
        "description_tableau_bord": "Vue personnelle de vos activités de lecteur.",
        "notifications_non_lues": Notification.objects.filter(
            utilisateur=request.user,
            lu=False,
        ).count(),
        "est_espace_lecteur": True,
    })
    return render(request, "comptes/dashboard.html", contexte)


@login_required
@acces_requis("statistiques")
def statistiques(request):
    aujourd_hui = timezone.localdate()
    total_candidats = Candidat.objects.count()
    total_lecteurs = Lecteur.objects.count()
    total_cotisations = Cotisation.objects.count()
    lecteurs_actifs = Lecteur.objects.filter(statut="ACTIF").count()
    cotisations_payees = Cotisation.objects.filter(statut="PAYE").count()
    presences_mois = Presence.objects.filter(
        reunion__date_reunion__year=aujourd_hui.year,
        reunion__date_reunion__month=aujourd_hui.month,
    )
    presences_total = presences_mois.count()
    presences_presentes = presences_mois.filter(
        statut_presence="PRESENT",
    ).count()

    def repartition(modele, choix, total):
        donnees = []
        for valeur, libelle in choix:
            nombre = modele.objects.filter(**{"statut": valeur}).count()
            donnees.append({
                "libelle": libelle,
                "total": nombre,
                "pourcentage": round((nombre / total) * 100) if total else 0,
            })
        return donnees

    contexte = {
        "candidats_par_statut": repartition(
            Candidat,
            Candidat.STATUT,
            total_candidats,
        ),
        "lecteurs_par_statut": repartition(
            Lecteur,
            Lecteur.STATUT,
            total_lecteurs,
        ),
        "cotisations_par_statut": repartition(
            Cotisation,
            Cotisation.STATUT,
            total_cotisations,
        ),
        "total_formations": Formation.objects.count(),
        "formations_en_cours": Formation.objects.filter(etat="EN_COURS").count(),
        "total_evaluations": Evaluation.objects.count(),
        "total_reunions": Reunion.objects.count(),
        "reunions_du_mois": Reunion.objects.filter(
            date_reunion__year=aujourd_hui.year,
            date_reunion__month=aujourd_hui.month,
        ).count(),
        "total_messes": Messe.objects.count(),
        "messes_du_mois": Messe.objects.filter(
            date_messe__year=aujourd_hui.year,
            date_messe__month=aujourd_hui.month,
        ).count(),
        "total_candidats": total_candidats,
        "candidats_en_formation": Candidat.objects.filter(
            statut="FORMATION",
            lecteur__isnull=True,
        ).count(),
        "total_lecteurs": total_lecteurs,
        "lecteurs_actifs": lecteurs_actifs,
        "taux_lecteurs_actifs": (
            round((lecteurs_actifs / total_lecteurs) * 100)
            if total_lecteurs else None
        ),
        "total_cotisations": total_cotisations,
        "montants_cotisations": _total_par_devise(Cotisation.objects.all()),
        "cotisations_payees": cotisations_payees,
        "taux_cotisations_payees": (
            round((cotisations_payees / total_cotisations) * 100)
            if total_cotisations else None
        ),
        "taux_presence": (
            round((presences_presentes / presences_total) * 100)
            if presences_total else None
        ),
        "presences_total": presences_total,
        "date_analyse": aujourd_hui,
    }
    return render(request, "comptes/statistiques.html", contexte)


@login_required
@user_passes_test(peut_gerer_utilisateurs)
def gestion_utilisateurs(request):
    """Affiche les comptes et les rôles prédéfinis."""
    contexte = {
        "utilisateurs": Utilisateur.objects.select_related(
            "role",
            "fonction",
        ).order_by(
            "last_name", "first_name", "username"
        ),
        "roles": Role.objects.filter(
            nom_role__in=Role.Nom.values,
        ).annotate(
            nombre_utilisateurs=Count("utilisateur")
        ).order_by("nom_role"),
        "inscriptions_lecteurs_en_attente": InscriptionLecteur.objects.filter(
            statut=InscriptionLecteur.Statut.ATTENTE
        ).count(),
    }
    return render(request, "comptes/gestion_utilisateurs.html", contexte)


@login_required
@user_passes_test(peut_gerer_utilisateurs)
def liste_inscriptions_lecteurs(request):
    inscriptions = InscriptionLecteur.objects.select_related(
        "utilisateur", "lecteur", "lecteur__candidat"
    )
    return render(
        request,
        "comptes/inscriptions_lecteurs.html",
        {"inscriptions": inscriptions},
    )


@login_required
@user_passes_test(peut_gerer_utilisateurs)
def valider_inscription_lecteur(request, inscription_id):
    inscription = get_object_or_404(
        InscriptionLecteur.objects.select_related("utilisateur"),
        pk=inscription_id,
    )
    if inscription.statut != InscriptionLecteur.Statut.ATTENTE:
        messages.info(request, "Cette inscription a déjà été traitée.")
        return redirect("liste_inscriptions_lecteurs")

    form = ValiderInscriptionLecteurForm(
        request.POST or None,
        request.FILES or None,
        inscription=inscription,
    )
    if request.method == "POST" and form.is_valid():
        try:
            lecteur = form.save(request.user)
        except forms.ValidationError as error:
            form.add_error(None, error)
        else:
            envoyer_admission(lecteur.candidat)
            if inscription.lecteur_id:
                message = (
                    f"Le compte de {lecteur.candidat} a été validé et activé."
                )
            else:
                message = (
                    f"{lecteur.candidat} a été ajouté à la liste des lecteurs."
                )
            messages.success(
                request,
                message,
            )
            return redirect("liste_inscriptions_lecteurs")

    return render(
        request,
        "comptes/valider_inscription_lecteur.html",
        {"form": form, "inscription": inscription},
    )


@login_required
@user_passes_test(peut_gerer_utilisateurs)
def rejeter_inscription_lecteur(request, inscription_id):
    inscription = get_object_or_404(
        InscriptionLecteur.objects.select_related("utilisateur", "lecteur"),
        pk=inscription_id,
    )
    if inscription.statut != InscriptionLecteur.Statut.ATTENTE:
        messages.info(request, "Seule une demande en attente peut être rejetée.")
        return redirect("liste_inscriptions_lecteurs")

    if request.method == "POST":
        with transaction.atomic():
            inscription.statut = InscriptionLecteur.Statut.REFUSEE
            inscription.date_traitement = timezone.now()
            inscription.save(update_fields=["statut", "date_traitement"])
            inscription.utilisateur.is_active = False
            inscription.utilisateur.actif = False
            inscription.utilisateur.save(update_fields=["is_active", "actif"])
        messages.success(request, "La demande d’inscription a été rejetée.")
        return redirect("liste_inscriptions_lecteurs")

    return render(
        request,
        "comptes/rejeter_inscription_lecteur.html",
        {"inscription": inscription},
    )


@login_required
@user_passes_test(peut_gerer_utilisateurs)
def supprimer_inscription_lecteur(request, inscription_id):
    inscription = get_object_or_404(
        InscriptionLecteur.objects.select_related("utilisateur", "lecteur"),
        pk=inscription_id,
    )
    if inscription.statut == InscriptionLecteur.Statut.VALIDEE:
        messages.error(
            request,
            "Une inscription validée ne peut pas être supprimée depuis cette page.",
        )
        return redirect("liste_inscriptions_lecteurs")

    if request.method == "POST":
        username = inscription.utilisateur.username
        with transaction.atomic():
            inscription.utilisateur.delete()
        messages.success(
            request,
            f"La demande et le compte en attente « {username} » ont été supprimés.",
        )
        return redirect("liste_inscriptions_lecteurs")

    return render(
        request,
        "comptes/supprimer_inscription_lecteur.html",
        {"inscription": inscription},
    )


@login_required
@user_passes_test(peut_gerer_utilisateurs)
def ajouter_utilisateur(request):
    form = UtilisateurCreationForm(
        request.POST or None,
        request.FILES or None,
        acteur=request.user,
    )

    if request.method == "POST" and form.is_valid():
        utilisateur = form.save()
        messages.success(
            request,
            f"Le compte de {utilisateur.username} a été créé.",
        )
        return redirect("gestion_utilisateurs")

    return render(request, "comptes/ajouter_utilisateur.html", {"form": form})


@login_required
@user_passes_test(peut_gerer_utilisateurs)
def completer_utilisateur(request, utilisateur_id):
    utilisateur = get_object_or_404(Utilisateur, pk=utilisateur_id)
    form = CompleterUtilisateurForm(
        request.POST or None,
        request.FILES or None,
        instance=utilisateur,
    )

    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(
            request,
            f"Les informations de {utilisateur.username} ont été mises à jour.",
        )
        return redirect("gestion_utilisateurs")

    contexte = {"form": form, "utilisateur": utilisateur}
    return render(request, "comptes/completer_utilisateur.html", contexte)


@login_required
@user_passes_test(peut_gerer_utilisateurs)
def modifier_role_utilisateur(request, utilisateur_id):
    utilisateur = get_object_or_404(Utilisateur, pk=utilisateur_id)
    form = ModifierRoleUtilisateurForm(
        request.POST or None,
        instance=utilisateur,
        acteur=request.user,
    )
    retour_lecteurs = request.GET.get("retour") == "lecteurs" or (
        request.POST.get("retour") == "lecteurs"
    )

    if request.method == "POST" and form.is_valid():
        form.save()
        if form.titulaire_precedent is not None:
            messages.success(
                request,
                (
                    "La fonction Président a été transférée de "
                    f"{form.titulaire_precedent.username} à {utilisateur.username}. "
                    "Leurs rôles principaux et leurs fiches lecteur sont inchangés."
                ),
            )
        else:
            messages.success(
                request,
                (
                    f"Le rôle principal et la fonction de {utilisateur.username} "
                    "ont été mis à jour."
                ),
            )
        return redirect("liste_lecteurs" if retour_lecteurs else "gestion_utilisateurs")

    contexte = {
        "form": form,
        "utilisateur": utilisateur,
        "retour_lecteurs": retour_lecteurs,
    }
    return render(request, "comptes/modifier_role_utilisateur.html", contexte)


@login_required
@acces_requis("rapports")
def rapports(request):
    """Présente les rapports institutionnels réellement disponibles."""
    aujourd_hui = timezone.localdate()
    return render(request, "comptes/rapports.html", {
        "total_candidats": Candidat.objects.count(),
        "total_lecteurs": Lecteur.objects.count(),
        "total_presences": Presence.objects.count(),
        "date_generation": aujourd_hui,
    })


def _cellule_pdf(valeur, style):
    return Paragraph(str(valeur or "—"), style)


def _construire_rapport_tableau_pdf(
    response,
    request,
    titre,
    sous_titre,
    synthese,
    note_lecture,
    entetes,
    lignes,
    largeurs,
):
    """Construit un rapport institutionnel paginé et homogène."""
    document = SimpleDocTemplate(
        response,
        pagesize=landscape(A4),
        rightMargin=1.15 * cm,
        leftMargin=1.15 * cm,
        topMargin=1.1 * cm,
        bottomMargin=1.45 * cm,
        title=titre,
        author="Service du Lectorat",
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="ReportIntro",
        parent=styles["Normal"],
        textColor=colors.HexColor("#5f6e82"),
        fontSize=8.2,
        leading=12,
        spaceAfter=10,
    ))
    styles.add(ParagraphStyle(
        name="ReportCell",
        parent=styles["Normal"],
        textColor=colors.HexColor("#34445a"),
        fontSize=7.2,
        leading=9,
    ))
    styles.add(ParagraphStyle(
        name="ReportCellStrong",
        parent=styles["ReportCell"],
        fontName="Helvetica-Bold",
        textColor=colors.HexColor("#263b56"),
    ))
    styles.add(ParagraphStyle(
        name="ReportSummary",
        parent=styles["Normal"],
        alignment=1,
        textColor=colors.HexColor("#526278"),
        fontSize=7.2,
        leading=10,
    ))

    elements = entete_rapport_institutionnel(
        titre,
        sous_titre,
        request,
        document.width,
    )

    synthese_data = [[
        Paragraph(
            f"<b><font size='13' color='#173f69'>{valeur}</font></b><br/>{libelle}",
            styles["ReportSummary"],
        )
        for libelle, valeur in synthese
    ]]
    synthese_table = Table(
        synthese_data,
        colWidths=[document.width / len(synthese_data[0])] * len(synthese_data[0]),
    )
    synthese_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f3f7fb")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#d5e0eb")),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#dce5ee")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    elements.extend([synthese_table, Spacer(1, 0.42 * cm)])
    elements.extend(note_lecture_rapport(note_lecture, document.width))

    donnees = [[
        _cellule_pdf(entete, styles["ReportCellStrong"])
        for entete in entetes
    ]]
    donnees.extend([
        [
            _cellule_pdf(
                valeur,
                styles["ReportCellStrong"] if colonne == 1 else styles["ReportCell"],
            )
            for colonne, valeur in enumerate(ligne)
        ]
        for ligne in lignes
    ])
    if len(donnees) == 1:
        donnees.append([
            _cellule_pdf("Aucune donnée enregistrée.", styles["ReportCell"])
        ] + [""] * (len(entetes) - 1))

    table = Table(donnees, colWidths=largeurs, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#173f69")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d9e2eb")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            colors.white,
            colors.HexColor("#f6f9fc"),
        ]),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(table)
    elements.extend(bloc_signatures_institutionnel(document.width, request))

    document.build(
        elements,
        onFirstPage=pied_page_institutionnel,
        onLaterPages=pied_page_institutionnel,
    )
    return response


@login_required
@acces_requis("rapports")
def rapport_candidats_pdf(request):
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="rapport-candidats.pdf"'
    candidats = Candidat.objects.order_by("nom", "post_nom", "prenom")
    return _construire_rapport_tableau_pdf(
        response=response,
        request=request,
        titre="Rapport général des candidats",
        sous_titre=(
            "État consolidé des candidatures et de leur progression dans "
            "le parcours d’admission."
        ),
        synthese=[
            ("Total", candidats.count()),
            ("En attente", candidats.filter(statut="ATTENTE").count()),
            ("En formation", candidats.filter(statut="FORMATION").count()),
            ("Libérés à valider", candidats.filter(statut="LIBERE").count()),
            ("Admis", candidats.filter(statut="ADMIS").count()),
        ],
        note_lecture=(
            "Ce rapport présente la situation de chaque candidature à la date "
            "de génération. Les statuts indiquent l’étape atteinte dans le "
            "parcours d’admission et non une évaluation de la personne."
        ),
        entetes=[
            "N°",
            "Nom complet",
            "Sexe",
            "Téléphone",
            "E-mail",
            "Statut",
            "Inscription",
        ],
        lignes=[
            [
                numero,
                str(candidat),
                candidat.get_sexe_display(),
                candidat.telephone,
                candidat.email or "—",
                candidat.get_statut_display(),
                candidat.date_inscription.strftime("%d/%m/%Y"),
            ]
            for numero, candidat in enumerate(candidats, start=1)
        ],
        largeurs=[
            1.1 * cm,
            5.1 * cm,
            1.5 * cm,
            3.1 * cm,
            5.1 * cm,
            3.1 * cm,
            2.5 * cm,
        ],
    )


@login_required
@acces_requis("rapports")
def rapport_lecteurs_pdf(request):
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="registre-lecteurs.pdf"'
    lecteurs = Lecteur.objects.select_related("candidat").order_by(
        "candidat__nom",
        "candidat__post_nom",
        "candidat__prenom",
    )
    return _construire_rapport_tableau_pdf(
        response=response,
        request=request,
        titre="Registre général des lecteurs",
        sous_titre=(
            "Répertoire administratif des lecteurs avec leur niveau, leur "
            "statut et leurs dates d’intégration."
        ),
        synthese=[
            ("Total", lecteurs.count()),
            ("Actifs", lecteurs.filter(statut="ACTIF").count()),
            ("Suspendus", lecteurs.filter(statut="SUSPENDU").count()),
            ("Retirés", lecteurs.filter(statut="RETIRE").count()),
        ],
        note_lecture=(
            "Le registre reprend tous les lecteurs enregistrés. Le statut "
            "permet de distinguer les membres actifs, suspendus et retirés "
            "au moment de la génération."
        ),
        entetes=[
            "N°",
            "Matricule",
            "Nom complet",
            "Niveau",
            "Statut",
            "Admission",
            "Intégration",
        ],
        lignes=[
            [
                numero,
                lecteur.numero_lecteur,
                str(lecteur.candidat),
                lecteur.get_niveau_display(),
                lecteur.get_statut_display(),
                lecteur.date_admission.strftime("%d/%m/%Y"),
                lecteur.date_integration.strftime("%d/%m/%Y"),
            ]
            for numero, lecteur in enumerate(lecteurs, start=1)
        ],
        largeurs=[
            1.1 * cm,
            3.1 * cm,
            6 * cm,
            3.2 * cm,
            2.6 * cm,
            3 * cm,
            3 * cm,
        ],
    )


@login_required
@acces_requis("rapports")
def rapport_assiduite_pdf(request):
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="rapport-assiduite.pdf"'
    lecteurs = Lecteur.objects.select_related("candidat").annotate(
        total_presences=Count("presence"),
        nombre_presents=Count(
            "presence",
            filter=Q(presence__statut_presence="PRESENT"),
        ),
        nombre_absents=Count(
            "presence",
            filter=Q(presence__statut_presence="ABSENT"),
        ),
        nombre_excuses=Count(
            "presence",
            filter=Q(presence__statut_presence="EXCUSE"),
        ),
    ).order_by("candidat__nom", "candidat__post_nom", "candidat__prenom")
    total_pointages = Presence.objects.count()
    total_presents = Presence.objects.filter(statut_presence="PRESENT").count()
    return _construire_rapport_tableau_pdf(
        response=response,
        request=request,
        titre="Synthèse générale d’assiduité",
        sous_titre=(
            "Récapitulatif des présences, absences et excuses enregistrées "
            "pour chaque lecteur."
        ),
        synthese=[
            ("Lecteurs", lecteurs.count()),
            ("Pointages", total_pointages),
            ("Présences", total_presents),
            (
                "Taux global",
                (
                    f"{round((total_presents / total_pointages) * 100)} %"
                    if total_pointages else "—"
                ),
            ),
        ],
        note_lecture=(
            "Le taux d’assiduité correspond au nombre de présences rapporté "
            "au nombre total de pointages enregistrés. L’absence de pointage "
            "n’est pas assimilée automatiquement à une absence."
        ),
        entetes=[
            "N°",
            "Matricule",
            "Lecteur",
            "Présent",
            "Absent",
            "Excusé",
            "Total",
            "Taux",
        ],
        lignes=[
            [
                numero,
                lecteur.numero_lecteur,
                str(lecteur.candidat),
                lecteur.nombre_presents,
                lecteur.nombre_absents,
                lecteur.nombre_excuses,
                lecteur.total_presences,
                (
                    f"{round((lecteur.nombre_presents / lecteur.total_presences) * 100)} %"
                    if lecteur.total_presences else "—"
                ),
            ]
            for numero, lecteur in enumerate(lecteurs, start=1)
        ],
        largeurs=[
            1.1 * cm,
            3.1 * cm,
            6 * cm,
            2.2 * cm,
            2.2 * cm,
            2.2 * cm,
            2.2 * cm,
            2.4 * cm,
        ],
    )


def _montant_par_devise(montant, devise):
    """Présente un montant sans confondre les devises."""
    valeur = f"{montant or 0:,.2f}".replace(",", " ").replace(".", ",")
    return f"{valeur} {devise}"


@login_required
@acces_requis("rapports")
def rapport_etat_groupe_pdf(request):
    """Produit la photographie administrative actuelle du groupe."""
    aujourd_hui = timezone.localdate()
    lecteurs = Lecteur.objects.select_related("candidat").order_by(
        "candidat__nom",
        "candidat__post_nom",
        "candidat__prenom",
    )
    effectif_actuel = lecteurs.exclude(statut="RETIRE")
    lecteurs_actifs = lecteurs.filter(statut="ACTIF")

    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="rapport-etat-groupe.pdf"'
    return _construire_rapport_tableau_pdf(
        response=response,
        request=request,
        titre="Rapport sur l’état du groupe",
        sous_titre=(
            "Photographie des recrutements et de l’effectif de la Commission "
            "des Lecteurs au moment de la génération du document."
        ),
        synthese=[
            (f"Recrutés en {aujourd_hui.year}", lecteurs.filter(
                date_integration__year=aujourd_hui.year,
            ).count()),
            ("Effectif actuel", effectif_actuel.count()),
            ("Lecteurs actifs", lecteurs_actifs.count()),
            ("Suspendus", lecteurs.filter(statut="SUSPENDU").count()),
        ],
        note_lecture=(
            "Les recrutements correspondent aux lecteurs intégrés pendant "
            "l’année en cours. L’effectif actuel exclut les lecteurs retirés ; "
            "les lecteurs actifs constituent le groupe opérationnel."
        ),
        entetes=[
            "N°",
            "Matricule",
            "Lecteur",
            "Niveau",
            "Statut",
            "Date d’intégration",
        ],
        lignes=[
            [
                numero,
                lecteur.numero_lecteur,
                str(lecteur.candidat),
                lecteur.get_niveau_display(),
                lecteur.get_statut_display(),
                lecteur.date_integration.strftime("%d/%m/%Y"),
            ]
            for numero, lecteur in enumerate(lecteurs, start=1)
        ],
        largeurs=[1.1 * cm, 3.1 * cm, 7.2 * cm, 3.4 * cm, 3.2 * cm, 4.2 * cm],
    )


@login_required
@acces_requis("rapports")
def rapport_lecteurs_actifs_pdf(request):
    """Détaille l’assiduité et les cotisations de chaque lecteur actif."""
    lecteurs = Lecteur.objects.select_related("candidat").filter(
        statut="ACTIF",
    ).annotate(
        total_pointages=Count("presence"),
        nombre_presents=Count(
            "presence",
            filter=Q(presence__statut_presence="PRESENT"),
        ),
        nombre_absents=Count(
            "presence",
            filter=Q(presence__statut_presence="ABSENT"),
        ),
        nombre_excuses=Count(
            "presence",
            filter=Q(presence__statut_presence="EXCUSE"),
        ),
    ).order_by("candidat__nom", "candidat__post_nom", "candidat__prenom")
    cotisations = Cotisation.objects.filter(lecteur__statut="ACTIF")
    totaux_cotisations = _total_par_devise(cotisations)

    cotisations_par_lecteur = {}
    for ligne in cotisations.values("lecteur_id", "devise").annotate(
        montant=Sum("montant"),
    ):
        cotisations_par_lecteur.setdefault(ligne["lecteur_id"], {})[
            ligne["devise"]
        ] = ligne["montant"] or 0

    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="rapport-lecteurs-actifs.pdf"'
    return _construire_rapport_tableau_pdf(
        response=response,
        request=request,
        titre="Rapport des lecteurs actifs",
        sous_titre=(
            "Suivi individuel des présences et des cotisations enregistrées. "
            "Les montants sont présentés séparément par devise."
        ),
        synthese=[
            ("Lecteurs actifs", lecteurs.count()),
            ("Présences", Presence.objects.filter(
                lecteur__statut="ACTIF",
                statut_presence="PRESENT",
            ).count()),
            ("Cotisations CDF", _montant_par_devise(totaux_cotisations["CDF"], "CDF")),
            ("Cotisations USD", _montant_par_devise(totaux_cotisations["USD"], "USD")),
        ],
        note_lecture=(
            "Seuls les lecteurs au statut actif figurent dans ce suivi. Les "
            "cotisations correspondent aux paiements enregistrés et les "
            "montants en CDF et en USD restent strictement séparés."
        ),
        entetes=[
            "N°",
            "Matricule",
            "Lecteur",
            "Présent",
            "Absent",
            "Excusé",
            "Taux",
            "Cotisations CDF",
            "Cotisations USD",
        ],
        lignes=[
            [
                numero,
                lecteur.numero_lecteur,
                str(lecteur.candidat),
                lecteur.nombre_presents,
                lecteur.nombre_absents,
                lecteur.nombre_excuses,
                (
                    f"{round((lecteur.nombre_presents / lecteur.total_pointages) * 100)} %"
                    if lecteur.total_pointages else "—"
                ),
                _montant_par_devise(
                    cotisations_par_lecteur.get(lecteur.id, {}).get("CDF"), "CDF",
                ),
                _montant_par_devise(
                    cotisations_par_lecteur.get(lecteur.id, {}).get("USD"), "USD",
                ),
            ]
            for numero, lecteur in enumerate(lecteurs, start=1)
        ],
        largeurs=[1 * cm, 2.6 * cm, 5.4 * cm, 1.7 * cm, 1.7 * cm, 1.7 * cm, 1.6 * cm, 3.5 * cm, 3.5 * cm],
    )
