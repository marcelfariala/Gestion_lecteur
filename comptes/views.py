from django.shortcuts import get_object_or_404, render, redirect
from django.http import HttpResponse
from django import forms
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.cache import never_cache
from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone
from datetime import timedelta
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from candidats.models import Candidat
from cotisations.models import Cotisation, Depense, Recette
from evaluation.models import Evaluation
from formations.models import Formation
from lecteurs.models import InscriptionLecteur, Lecteur
from messes.models import Affectation, Messe
from notifications.models import Notification
from reunions.models import CompteRendu, Presence, Reunion
from .models import Role, Utilisateur
from .forms import (
    CompleterUtilisateurForm,
    InscriptionLecteurForm,
    ModifierRoleUtilisateurForm,
    UtilisateurCreationForm,
    ValiderInscriptionLecteurForm,
)
from .permissions import acces_requis, peut_gerer_utilisateurs, possede_acces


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
        return redirect("login")

    erreur = None

    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")

        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            return redirect("dashboard")

        erreur = "Nom d'utilisateur ou mot de passe incorrect."

    return render(request, "comptes/login.html", {"erreur": erreur})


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
        return redirect("login")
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

    role_actuel = request.user.role.nom_role if request.user.role else "Administration"
    est_president = (
        role_actuel == Role.Nom.PRESIDENT or request.user.is_superuser
    )
    if est_president:
        role_actuel = Role.Nom.PRESIDENT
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
    }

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
    contexte = {
        "candidats_par_statut": [
            (libelle, Candidat.objects.filter(statut=valeur).count())
            for valeur, libelle in Candidat.STATUT
        ],
        "lecteurs_par_statut": [
            (libelle, Lecteur.objects.filter(statut=valeur).count())
            for valeur, libelle in Lecteur.STATUT
        ],
        "cotisations_par_statut": [
            (libelle, Cotisation.objects.filter(statut=valeur).count())
            for valeur, libelle in Cotisation.STATUT
        ],
        "total_formations": Formation.objects.count(),
        "total_evaluations": Evaluation.objects.count(),
        "total_reunions": Reunion.objects.count(),
        "total_messes": Messe.objects.count(),
        "total_candidats": Candidat.objects.count(),
        "total_lecteurs": Lecteur.objects.count(),
        "total_cotisations": Cotisation.objects.count(),
        "montant_cotisations": Cotisation.objects.aggregate(
            total=Sum("montant")
        )["total"] or 0,
    }
    return render(request, "comptes/statistiques.html", contexte)


@login_required
@user_passes_test(peut_gerer_utilisateurs)
def gestion_utilisateurs(request):
    """Affiche les comptes et les rôles prédéfinis."""
    contexte = {
        "utilisateurs": Utilisateur.objects.select_related("role").order_by(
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
    form = UtilisateurCreationForm(request.POST or None, request.FILES or None)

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
    form = ModifierRoleUtilisateurForm(request.POST or None, instance=utilisateur)
    retour_lecteurs = request.GET.get("retour") == "lecteurs" or (
        request.POST.get("retour") == "lecteurs"
    )

    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(
            request,
            f"Le rôle de {utilisateur.username} a été mis à jour.",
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
    """Présente les rapports PDF réellement disponibles."""
    return render(request, "comptes/rapports.html")


@login_required
@acces_requis("rapports")
def rapport_candidats_pdf(request):
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="rapport-candidats.pdf"'

    document = SimpleDocTemplate(
        response,
        pagesize=landscape(A4),
        rightMargin=1.2 * cm,
        leftMargin=1.2 * cm,
        topMargin=1.2 * cm,
        bottomMargin=1.2 * cm,
    )
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("Rapport des candidats", styles["Title"]),
        Paragraph(
            f"Généré le {timezone.localdate():%d/%m/%Y}",
            styles["Normal"],
        ),
        Spacer(1, 0.5 * cm),
    ]
    data = [["Nom complet", "Téléphone", "E-mail", "Statut", "Inscription"]]
    for candidat in Candidat.objects.order_by("nom", "post_nom", "prenom"):
        data.append([
            str(candidat),
            candidat.telephone,
            candidat.email or "—",
            candidat.get_statut_display(),
            candidat.date_inscription.strftime("%d/%m/%Y"),
        ])
    if len(data) == 1:
        data.append(["Aucun candidat enregistré.", "", "", "", ""])

    table = Table(data, colWidths=[6 * cm, 3.5 * cm, 6 * cm, 3.5 * cm, 3 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#073b82")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#dbe3ef")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7faff")]),
        ("PADDING", (0, 0), (-1, -1), 7),
    ]))
    elements.append(table)
    document.build(elements)
    return response
