"""Lecture, validation et import transactionnel des données liturgiques."""

import csv
import hashlib
import json
from collections import OrderedDict
from pathlib import Path

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_date

from .models import (
    CalendrierLiturgique,
    CelebrationLiturgique,
    CouleurLiturgique,
    LectureLiturgique,
    TempsLiturgique,
)


TAILLE_MAXIMALE_FICHIER = 50 * 1024 * 1024

COLONNES_CSV_REQUISES = {
    "calendrier_annee",
    "calendrier_date_debut",
    "calendrier_date_fin",
    "temps_nom",
    "temps_couleur",
    "temps_date_debut",
    "temps_date_fin",
    "celebration_date",
    "celebration_nom",
    "celebration_type",
    "celebration_rang",
    "celebration_couleur",
    "celebration_cycle",
    "lecture_type",
    "livre_biblique",
    "reference_biblique",
    "ordre",
}


class ErreurImportationLiturgique(ValueError):
    """Erreur compréhensible empêchant un import partiel ou ambigu."""


def calculer_empreinte_source(chemin):
    empreinte = hashlib.sha256()
    with Path(chemin).open("rb") as fichier:
        for bloc in iter(lambda: fichier.read(1024 * 1024), b""):
            empreinte.update(bloc)
    return empreinte.hexdigest()


def _valeur_requise(donnees, champ, contexte):
    valeur = donnees.get(champ)
    if valeur is None or (isinstance(valeur, str) and not valeur.strip()):
        raise ErreurImportationLiturgique(
            f"{contexte} : le champ « {champ} » est obligatoire."
        )
    return valeur.strip() if isinstance(valeur, str) else valeur


def _date_requise(donnees, champ, contexte):
    valeur = _valeur_requise(donnees, champ, contexte)
    if not isinstance(valeur, str):
        valeur = str(valeur)
    date_convertie = parse_date(valeur)
    if date_convertie is None:
        raise ErreurImportationLiturgique(
            f"{contexte} : « {champ} » doit respecter le format AAAA-MM-JJ."
        )
    return date_convertie


def _entier_requis(donnees, champ, contexte, minimum=None):
    valeur = _valeur_requise(donnees, champ, contexte)
    try:
        valeur = int(valeur)
    except (TypeError, ValueError) as erreur:
        raise ErreurImportationLiturgique(
            f"{contexte} : « {champ} » doit être un nombre entier."
        ) from erreur
    if minimum is not None and valeur < minimum:
        raise ErreurImportationLiturgique(
            f"{contexte} : « {champ} » doit être supérieur ou égal à {minimum}."
        )
    return valeur


def _choix_requis(donnees, champ, choix, contexte):
    valeur = str(_valeur_requise(donnees, champ, contexte)).strip().upper()
    valeurs_valides = {code for code, _ in choix}
    if valeur not in valeurs_valides:
        valeurs = ", ".join(sorted(valeurs_valides))
        raise ErreurImportationLiturgique(
            f"{contexte} : valeur « {valeur} » invalide pour « {champ} ». "
            f"Valeurs autorisées : {valeurs}."
        )
    return valeur


def _liste_requise(donnees, champ, contexte):
    valeur = donnees.get(champ)
    if not isinstance(valeur, list) or not valeur:
        raise ErreurImportationLiturgique(
            f"{contexte} : « {champ} » doit être une liste non vide."
        )
    return valeur


def _verifier_coherence(existant, nouveau, champs, contexte):
    for champ in champs:
        if str(existant.get(champ, "")).strip() != str(
            nouveau.get(champ, "")
        ).strip():
            raise ErreurImportationLiturgique(
                f"{contexte} : deux lignes donnent des valeurs différentes "
                f"pour « {champ} »."
            )


def _charger_json(chemin):
    try:
        with chemin.open("r", encoding="utf-8-sig") as fichier:
            donnees = json.load(fichier)
    except json.JSONDecodeError as erreur:
        raise ErreurImportationLiturgique(
            f"JSON invalide à la ligne {erreur.lineno}, colonne {erreur.colno}."
        ) from erreur

    if not isinstance(donnees, dict):
        raise ErreurImportationLiturgique(
            "Le contenu JSON principal doit être un objet."
        )
    _liste_requise(donnees, "calendriers", "Fichier JSON")
    source = donnees.get("source", {})
    if source is not None and not isinstance(source, dict):
        raise ErreurImportationLiturgique(
            "Le champ JSON « source » doit être un objet."
        )
    return donnees


def _charger_csv(chemin):
    with chemin.open("r", encoding="utf-8-sig", newline="") as fichier:
        lecteur = csv.DictReader(fichier)
        colonnes = set(lecteur.fieldnames or [])
        manquantes = sorted(COLONNES_CSV_REQUISES - colonnes)
        if manquantes:
            raise ErreurImportationLiturgique(
                "Colonnes CSV manquantes : " + ", ".join(manquantes) + "."
            )

        calendriers = OrderedDict()
        nombre_lignes = 0
        for numero_ligne, ligne in enumerate(lecteur, start=2):
            if not any(str(valeur or "").strip() for valeur in ligne.values()):
                continue
            nombre_lignes += 1
            contexte = f"Ligne CSV {numero_ligne}"
            ligne = {
                cle: valeur.strip() if isinstance(valeur, str) else valeur
                for cle, valeur in ligne.items()
            }

            annee = _entier_requis(
                ligne,
                "calendrier_annee",
                contexte,
                minimum=1,
            )
            calendrier_nouveau = {
                "annee_civile": annee,
                "date_debut": ligne["calendrier_date_debut"],
                "date_fin": ligne["calendrier_date_fin"],
                "cycle_dimanche": ligne.get("calendrier_cycle_dimanche", ""),
                "cycle_semaine": ligne.get("calendrier_cycle_semaine", ""),
                "statut": ligne.get("calendrier_statut", "BROUILLON")
                or "BROUILLON",
                "_temps": OrderedDict(),
            }
            calendrier = calendriers.setdefault(annee, calendrier_nouveau)
            _verifier_coherence(
                calendrier,
                calendrier_nouveau,
                (
                    "date_debut",
                    "date_fin",
                    "cycle_dimanche",
                    "cycle_semaine",
                    "statut",
                ),
                contexte,
            )

            cle_temps = (ligne["temps_nom"], ligne["temps_date_debut"])
            temps_nouveau = {
                "nom": ligne["temps_nom"],
                "couleur_liturgique": ligne["temps_couleur"],
                "date_debut": ligne["temps_date_debut"],
                "date_fin": ligne["temps_date_fin"],
                "description": ligne.get("temps_description", ""),
                "_celebrations": OrderedDict(),
            }
            temps = calendrier["_temps"].setdefault(cle_temps, temps_nouveau)
            _verifier_coherence(
                temps,
                temps_nouveau,
                (
                    "nom",
                    "couleur_liturgique",
                    "date_debut",
                    "date_fin",
                    "description",
                ),
                contexte,
            )

            cle_celebration = ligne["celebration_date"]
            celebration_nouvelle = {
                "date": ligne["celebration_date"],
                "nom": ligne["celebration_nom"],
                "type_celebration": ligne["celebration_type"],
                "rang_liturgique": ligne["celebration_rang"],
                "couleur_liturgique": ligne["celebration_couleur"],
                "cycle": ligne["celebration_cycle"],
                "lectures": [],
            }
            celebration = temps["_celebrations"].setdefault(
                cle_celebration,
                celebration_nouvelle,
            )
            _verifier_coherence(
                celebration,
                celebration_nouvelle,
                (
                    "date",
                    "nom",
                    "type_celebration",
                    "rang_liturgique",
                    "couleur_liturgique",
                    "cycle",
                ),
                contexte,
            )
            celebration["lectures"].append(
                {
                    "type_lecture": ligne["lecture_type"],
                    "livre_biblique": ligne["livre_biblique"],
                    "chapitre": ligne.get("chapitre", ""),
                    "versets": ligne.get("versets", ""),
                    "reference_biblique": ligne["reference_biblique"],
                    "texte_lecture": ligne.get("texte_lecture", ""),
                    "ordre": ligne["ordre"],
                }
            )

    if not nombre_lignes:
        raise ErreurImportationLiturgique(
            "Le fichier CSV ne contient aucune ligne de données."
        )

    resultat = []
    for calendrier in calendriers.values():
        temps_liturgiques = []
        for temps in calendrier.pop("_temps").values():
            temps["celebrations"] = list(
                temps.pop("_celebrations").values()
            )
            temps_liturgiques.append(temps)
        calendrier["temps_liturgiques"] = temps_liturgiques
        resultat.append(calendrier)
    return {"source": {}, "calendriers": resultat}


def charger_fichier_liturgique(chemin):
    chemin = Path(chemin)
    if not chemin.is_file():
        raise ErreurImportationLiturgique(
            f"Fichier introuvable : {chemin}."
        )
    if chemin.stat().st_size > TAILLE_MAXIMALE_FICHIER:
        raise ErreurImportationLiturgique(
            "Le fichier dépasse la taille maximale autorisée de 50 Mo."
        )

    extension = chemin.suffix.lower()
    if extension == ".json":
        donnees = _charger_json(chemin)
    elif extension == ".csv":
        donnees = _charger_csv(chemin)
    else:
        raise ErreurImportationLiturgique(
            "Format non pris en charge. Utilisez un fichier .json ou .csv."
        )
    return donnees, calculer_empreinte_source(chemin)


def _sauvegarder_modele(instance, contexte):
    try:
        instance.full_clean()
        instance.save()
    except (ValidationError, IntegrityError) as erreur:
        if isinstance(erreur, ValidationError):
            detail = "; ".join(erreur.messages)
        else:
            detail = str(erreur)
        raise ErreurImportationLiturgique(
            f"{contexte} : {detail}"
        ) from erreur


def _compter(statistiques, objet, cree):
    nom = objet._meta.model_name
    suffixe = "crees" if cree else "mis_a_jour"
    statistiques[f"{nom}_{suffixe}"] += 1


def importer_calendriers_liturgiques(
    donnees,
    *,
    source_donnees,
    reference_source="",
    empreinte_source="",
    simulation=False,
):
    """Importe toutes les données ou annule l’ensemble à la première erreur."""
    source_donnees = str(source_donnees or "").strip()
    if not source_donnees:
        raise ErreurImportationLiturgique(
            "Le nom de la source est obligatoire."
        )

    calendriers = _liste_requise(
        donnees,
        "calendriers",
        "Données d’importation",
    )
    statistiques = {
        f"{modele}_{action}": 0
        for modele in (
            "calendrierliturgique",
            "tempsliturgique",
            "celebrationliturgique",
            "lectureliturgique",
        )
        for action in ("crees", "mis_a_jour")
    }

    with transaction.atomic():
        for index_calendrier, brut_calendrier in enumerate(
            calendriers,
            start=1,
        ):
            if not isinstance(brut_calendrier, dict):
                raise ErreurImportationLiturgique(
                    f"Calendrier {index_calendrier} : un objet est attendu."
                )
            contexte_calendrier = f"Calendrier {index_calendrier}"
            annee = _entier_requis(
                brut_calendrier,
                "annee_civile",
                contexte_calendrier,
                minimum=1,
            )
            date_debut_calendrier = _date_requise(
                brut_calendrier,
                "date_debut",
                contexte_calendrier,
            )
            date_fin_calendrier = _date_requise(
                brut_calendrier,
                "date_fin",
                contexte_calendrier,
            )
            calendrier, cree = CalendrierLiturgique.objects.get_or_create(
                annee_civile=annee,
                defaults={
                    "date_debut": date_debut_calendrier,
                    "date_fin": date_fin_calendrier,
                },
            )
            calendrier.date_debut = date_debut_calendrier
            calendrier.date_fin = date_fin_calendrier
            cycle_dimanche = str(
                brut_calendrier.get("cycle_dimanche", "")
            ).strip().upper()
            cycle_semaine = str(
                brut_calendrier.get("cycle_semaine", "")
            ).strip().upper()
            calendrier.cycle_dimanche = (
                cycle_dimanche or calendrier.determiner_cycle_dimanche()
            )
            calendrier.cycle_semaine = (
                cycle_semaine or calendrier.determiner_cycle_semaine()
            )
            calendrier.statut = str(
                brut_calendrier.get(
                    "statut",
                    CalendrierLiturgique.Statut.BROUILLON,
                )
            ).strip().upper()
            calendrier.source_donnees = source_donnees
            calendrier.reference_source = str(reference_source or "").strip()
            calendrier.empreinte_source = empreinte_source
            calendrier.importe_le = timezone.now()
            _sauvegarder_modele(calendrier, contexte_calendrier)
            _compter(statistiques, calendrier, cree)

            temps_liturgiques = _liste_requise(
                brut_calendrier,
                "temps_liturgiques",
                contexte_calendrier,
            )
            for index_temps, brut_temps in enumerate(
                temps_liturgiques,
                start=1,
            ):
                if not isinstance(brut_temps, dict):
                    raise ErreurImportationLiturgique(
                        f"{contexte_calendrier}, temps {index_temps} : "
                        "un objet est attendu."
                    )
                contexte_temps = (
                    f"{contexte_calendrier}, temps {index_temps}"
                )
                nom_temps = _choix_requis(
                    brut_temps,
                    "nom",
                    TempsLiturgique.Nom.choices,
                    contexte_temps,
                )
                date_debut_temps = _date_requise(
                    brut_temps,
                    "date_debut",
                    contexte_temps,
                )
                temps, cree = TempsLiturgique.objects.get_or_create(
                    calendrier=calendrier,
                    nom=nom_temps,
                    date_debut=date_debut_temps,
                    defaults={
                        "date_fin": date_debut_temps,
                        "couleur_liturgique": CouleurLiturgique.VERT,
                    },
                )
                temps.date_fin = _date_requise(
                    brut_temps,
                    "date_fin",
                    contexte_temps,
                )
                temps.couleur_liturgique = _choix_requis(
                    brut_temps,
                    "couleur_liturgique",
                    CouleurLiturgique.choices,
                    contexte_temps,
                )
                temps.description = str(
                    brut_temps.get("description", "")
                ).strip()
                _sauvegarder_modele(temps, contexte_temps)
                _compter(statistiques, temps, cree)

                celebrations = _liste_requise(
                    brut_temps,
                    "celebrations",
                    contexte_temps,
                )
                for index_celebration, brut_celebration in enumerate(
                    celebrations,
                    start=1,
                ):
                    if not isinstance(brut_celebration, dict):
                        raise ErreurImportationLiturgique(
                            f"{contexte_temps}, célébration "
                            f"{index_celebration} : un objet est attendu."
                        )
                    contexte_celebration = (
                        f"{contexte_temps}, célébration {index_celebration}"
                    )
                    date_celebration = _date_requise(
                        brut_celebration,
                        "date",
                        contexte_celebration,
                    )
                    celebration, cree = (
                        CelebrationLiturgique.objects.get_or_create(
                            date=date_celebration,
                            defaults={
                                "calendrier": calendrier,
                                "temps_liturgique": temps,
                                "nom": "",
                                "type_celebration": (
                                    CelebrationLiturgique.Type.FERIAL
                                ),
                                "rang_liturgique": (
                                    CelebrationLiturgique.Rang.FERIE
                                ),
                                "couleur_liturgique": (
                                    temps.couleur_liturgique
                                ),
                                "cycle": calendrier.determiner_cycle_semaine(
                                    date_celebration
                                ),
                            },
                        )
                    )
                    celebration.calendrier = calendrier
                    celebration.temps_liturgique = temps
                    celebration.nom = str(
                        _valeur_requise(
                            brut_celebration,
                            "nom",
                            contexte_celebration,
                        )
                    ).strip()
                    celebration.type_celebration = _choix_requis(
                        brut_celebration,
                        "type_celebration",
                        CelebrationLiturgique.Type.choices,
                        contexte_celebration,
                    )
                    celebration.rang_liturgique = _choix_requis(
                        brut_celebration,
                        "rang_liturgique",
                        CelebrationLiturgique.Rang.choices,
                        contexte_celebration,
                    )
                    celebration.couleur_liturgique = _choix_requis(
                        brut_celebration,
                        "couleur_liturgique",
                        CouleurLiturgique.choices,
                        contexte_celebration,
                    )
                    celebration.cycle = _choix_requis(
                        brut_celebration,
                        "cycle",
                        CelebrationLiturgique.Cycle.choices,
                        contexte_celebration,
                    )
                    _sauvegarder_modele(
                        celebration,
                        contexte_celebration,
                    )
                    _compter(statistiques, celebration, cree)

                    lectures = _liste_requise(
                        brut_celebration,
                        "lectures",
                        contexte_celebration,
                    )
                    types_vus = set()
                    ordres_vus = set()
                    for index_lecture, brut_lecture in enumerate(
                        lectures,
                        start=1,
                    ):
                        if not isinstance(brut_lecture, dict):
                            raise ErreurImportationLiturgique(
                                f"{contexte_celebration}, lecture "
                                f"{index_lecture} : un objet est attendu."
                            )
                        contexte_lecture = (
                            f"{contexte_celebration}, lecture {index_lecture}"
                        )
                        type_lecture = _choix_requis(
                            brut_lecture,
                            "type_lecture",
                            LectureLiturgique.Type.choices,
                            contexte_lecture,
                        )
                        ordre = _entier_requis(
                            brut_lecture,
                            "ordre",
                            contexte_lecture,
                            minimum=1,
                        )
                        if type_lecture in types_vus:
                            raise ErreurImportationLiturgique(
                                f"{contexte_lecture} : le type de lecture "
                                "est présent plusieurs fois."
                            )
                        if ordre in ordres_vus:
                            raise ErreurImportationLiturgique(
                                f"{contexte_lecture} : l’ordre {ordre} "
                                "est présent plusieurs fois."
                            )
                        types_vus.add(type_lecture)
                        ordres_vus.add(ordre)

                        lecture, cree = (
                            LectureLiturgique.objects.get_or_create(
                                celebration=celebration,
                                type_lecture=type_lecture,
                                defaults={"ordre": ordre},
                            )
                        )
                        lecture.livre_biblique = str(
                            _valeur_requise(
                                brut_lecture,
                                "livre_biblique",
                                contexte_lecture,
                            )
                        ).strip()
                        lecture.chapitre = str(
                            brut_lecture.get("chapitre", "")
                        ).strip()
                        lecture.versets = str(
                            brut_lecture.get("versets", "")
                        ).strip()
                        lecture.reference_biblique = str(
                            _valeur_requise(
                                brut_lecture,
                                "reference_biblique",
                                contexte_lecture,
                            )
                        ).strip()
                        lecture.texte_lecture = str(
                            brut_lecture.get("texte_lecture", "")
                        ).strip()
                        lecture.ordre = ordre
                        _sauvegarder_modele(lecture, contexte_lecture)
                        _compter(statistiques, lecture, cree)

        if simulation:
            transaction.set_rollback(True)

    return statistiques
