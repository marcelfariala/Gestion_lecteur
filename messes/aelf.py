"""Import ciblé des références de messe depuis l'API officielle AELF."""

import json
import re
import unicodedata
from datetime import date, timedelta
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import (
    CalendrierLiturgique,
    CelebrationLiturgique,
    CouleurLiturgique,
    LectureLiturgique,
    Messe,
    TempsLiturgique,
)
from .synchronisation_lectures import synchroniser_affectations_celebration


class ErreurSynchronisationAelf(RuntimeError):
    """Erreur contrôlée n'empêchant jamais la gestion des messes."""


COULEURS_AELF = {
    "blanc": CouleurLiturgique.BLANC,
    "rouge": CouleurLiturgique.ROUGE,
    "vert": CouleurLiturgique.VERT,
    "violet": CouleurLiturgique.VIOLET,
    "rose": CouleurLiturgique.ROSE,
    "noir": CouleurLiturgique.NOIR,
}

TEMPS_AELF = {
    "avent": TempsLiturgique.Nom.AVENT,
    "noel": TempsLiturgique.Nom.NOEL,
    "ordinaire": TempsLiturgique.Nom.TEMPS_ORDINAIRE,
    "careme": TempsLiturgique.Nom.CAREME,
    "triduum pascal": TempsLiturgique.Nom.TRIDUUM_PASCAL,
    "paques": TempsLiturgique.Nom.TEMPS_PASCAL,
    "temps pascal": TempsLiturgique.Nom.TEMPS_PASCAL,
}

COULEUR_PAR_TEMPS = {
    TempsLiturgique.Nom.AVENT: CouleurLiturgique.VIOLET,
    TempsLiturgique.Nom.NOEL: CouleurLiturgique.BLANC,
    TempsLiturgique.Nom.TEMPS_ORDINAIRE: CouleurLiturgique.VERT,
    TempsLiturgique.Nom.CAREME: CouleurLiturgique.VIOLET,
    TempsLiturgique.Nom.TRIDUUM_PASCAL: CouleurLiturgique.BLANC,
    TempsLiturgique.Nom.TEMPS_PASCAL: CouleurLiturgique.BLANC,
}

TYPES_LECTURE_AELF = {
    "lecture_1": LectureLiturgique.Type.PREMIERE_LECTURE,
    "psaume": LectureLiturgique.Type.PSAUME,
    "cantique": LectureLiturgique.Type.PSAUME,
    "lecture_2": LectureLiturgique.Type.DEUXIEME_LECTURE,
    "evangile": LectureLiturgique.Type.EVANGILE,
}


def _normaliser(valeur):
    valeur = " ".join(str(valeur or "").replace("\xa0", " ").split())
    valeur = unicodedata.normalize("NFKD", valeur)
    return "".join(
        caractere for caractere in valeur if not unicodedata.combining(caractere)
    ).lower()


def _texte_propre(valeur):
    return " ".join(str(valeur or "").replace("\xa0", " ").split())


def _livre_depuis_reference(reference, introduction=""):
    introduction = _texte_propre(introduction)
    if introduction:
        return introduction[:100]
    correspondance = re.match(r"^((?:[1-3]\s*)?[A-Za-zÀ-ÿ]+)", reference)
    return (correspondance.group(1) if correspondance else reference)[:100]


def recuperer_messe_aelf(date_messe, *, zone=None):
    """Récupère une réponse JSON AELF validée sans conserver les textes."""
    zone = zone or settings.AELF_API_ZONE
    url = (
        f"{settings.AELF_API_BASE_URL.rstrip('/')}/messes/"
        f"{date_messe.isoformat()}/{zone}"
    )
    requete = Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "GestionLecteurs/1.0"},
    )
    try:
        with urlopen(requete, timeout=settings.AELF_API_TIMEOUT) as reponse:
            donnees = json.load(reponse)
    except (HTTPError, URLError, OSError, json.JSONDecodeError) as erreur:
        raise ErreurSynchronisationAelf(
            "La source liturgique AELF est temporairement indisponible."
        ) from erreur

    informations = donnees.get("informations")
    messes = donnees.get("messes")
    if not isinstance(informations, dict) or not isinstance(messes, list):
        raise ErreurSynchronisationAelf("Réponse AELF incomplète ou invalide.")
    if not messes:
        raise ErreurSynchronisationAelf(
            f"Aucune messe AELF disponible pour le {date_messe:%d/%m/%Y}."
        )
    if len(messes) == 1:
        messe = messes[0]
    else:
        messes_du_jour = [
            element
            for element in messes
            if "messe du jour" in _normaliser(element.get("nom"))
        ]
        if len(messes_du_jour) != 1:
            raise ErreurSynchronisationAelf(
                "Plusieurs formulaires de messe sont disponibles pour cette date ; "
                "une validation liturgique du responsable est nécessaire."
            )
        messe = messes_du_jour[0]
    if not isinstance(messe.get("lectures"), list) or not messe["lectures"]:
        raise ErreurSynchronisationAelf("La messe AELF ne contient aucune lecture.")
    return informations, messe, url


def _obtenir_temps_liturgique(calendrier, date_messe, nom_temps):
    temps = calendrier.temps_liturgiques.filter(
        nom=nom_temps,
        date_debut__lte=date_messe,
        date_fin__gte=date_messe,
    ).first()
    if temps is not None:
        return temps

    precedent = calendrier.temps_liturgiques.filter(
        nom=nom_temps,
        date_fin=date_messe - timedelta(days=1),
    ).first()
    if precedent is not None:
        precedent.date_fin = date_messe
        precedent.save(update_fields=["date_fin"])
        return precedent

    suivant = calendrier.temps_liturgiques.filter(
        nom=nom_temps,
        date_debut=date_messe + timedelta(days=1),
    ).first()
    if suivant is not None:
        suivant.date_debut = date_messe
        suivant.save(update_fields=["date_debut"])
        return suivant

    return TempsLiturgique.objects.create(
        calendrier=calendrier,
        nom=nom_temps,
        couleur_liturgique=COULEUR_PAR_TEMPS[nom_temps],
        date_debut=date_messe,
        date_fin=date_messe,
        description="Données synchronisées depuis l'API officielle AELF.",
    )


def _deduire_temps_liturgique_omis(calendrier, date_messe):
    """Retrouve la saison voisine lorsque l'AELF l'omet pour une fête."""
    temps = calendrier.temps_liturgiques.filter(
        date_debut__lte=date_messe,
        date_fin__gte=date_messe,
    ).first()
    if temps is None:
        temps = calendrier.temps_liturgiques.filter(
            date_fin=date_messe - timedelta(days=1),
        ).first()
    if temps is None:
        temps = calendrier.temps_liturgiques.filter(
            date_debut=date_messe + timedelta(days=1),
        ).first()
    return temps.nom if temps is not None else None


def _type_et_rang_celebration(informations):
    jour = _normaliser(informations.get("jour"))
    degre = _normaliser(informations.get("degre"))
    if jour == "dimanche":
        return CelebrationLiturgique.Type.DIMANCHE, CelebrationLiturgique.Rang.FETE
    if "solennite" in degre:
        return CelebrationLiturgique.Type.SOLENNITE, CelebrationLiturgique.Rang.SOLENNITE
    if "fete" in degre:
        return CelebrationLiturgique.Type.FETE, CelebrationLiturgique.Rang.FETE
    if "memoire" in degre:
        type_celebration = (
            CelebrationLiturgique.Type.MEMOIRE_FACULTATIVE
            if "facultative" in degre
            else CelebrationLiturgique.Type.MEMOIRE_OBLIGATOIRE
        )
        return type_celebration, CelebrationLiturgique.Rang.MEMOIRE
    return CelebrationLiturgique.Type.FERIAL, CelebrationLiturgique.Rang.FERIE


def _cycle_celebration(calendrier, date_messe, informations):
    annee = _normaliser(informations.get("annee"))
    if annee in {"a", "b", "c"}:
        return annee.upper()
    if annee == "paire":
        return CelebrationLiturgique.Cycle.II
    if annee == "impaire":
        return CelebrationLiturgique.Cycle.I
    if date_messe.weekday() == 6:
        return calendrier.determiner_cycle_dimanche(date_messe)
    return calendrier.determiner_cycle_semaine(date_messe)


@transaction.atomic
def enregistrer_messe_aelf(date_messe, informations, messe_aelf, source_url):
    """Enregistre les références et rattache tous les programmes de la date."""
    annee = date_messe.year
    calendrier, _ = CalendrierLiturgique.objects.get_or_create(
        annee_civile=annee,
        defaults={
            "date_debut": date(annee, 1, 1),
            "date_fin": date(annee, 12, 31),
        },
    )
    calendrier.date_debut = date(annee, 1, 1)
    calendrier.date_fin = date(annee, 12, 31)
    calendrier.statut = CalendrierLiturgique.Statut.ACTIF
    calendrier.source_donnees = "AELF — Association épiscopale liturgique francophone"
    calendrier.reference_source = source_url
    calendrier.importe_le = timezone.now()
    calendrier.full_clean()
    calendrier.save()

    nom_temps = TEMPS_AELF.get(_normaliser(informations.get("temps_liturgique")))
    couleur = COULEURS_AELF.get(_normaliser(informations.get("couleur")))
    if nom_temps is None and not informations.get("temps_liturgique"):
        nom_temps = _deduire_temps_liturgique_omis(calendrier, date_messe)
    if nom_temps is None or couleur is None:
        raise ErreurSynchronisationAelf(
            "Le temps ou la couleur liturgique reçu de l'AELF est inconnu."
        )
    temps = _obtenir_temps_liturgique(calendrier, date_messe, nom_temps)
    type_celebration, rang = _type_et_rang_celebration(informations)
    nom = _texte_propre(
        informations.get("ligne1")
        or informations.get("jour_liturgique_nom")
        or informations.get("fete")
    )
    celebration, _ = CelebrationLiturgique.objects.update_or_create(
        date=date_messe,
        defaults={
            "calendrier": calendrier,
            "temps_liturgique": temps,
            "nom": nom,
            "type_celebration": type_celebration,
            "rang_liturgique": rang,
            "couleur_liturgique": couleur,
            "cycle": _cycle_celebration(calendrier, date_messe, informations),
            "source_url": (
                f"https://www.aelf.org/{date_messe.isoformat()}/"
                f"{settings.AELF_API_ZONE}/messe"
            ),
        },
    )

    lectures_valides = []
    quantites_par_type = {}
    for lecture_aelf in messe_aelf["lectures"]:
        type_lecture = TYPES_LECTURE_AELF.get(
            _normaliser(lecture_aelf.get("type")),
        )
        reference = _texte_propre(lecture_aelf.get("ref"))
        if type_lecture is None or not reference:
            continue
        lectures_valides.append((lecture_aelf, type_lecture, reference))
        quantites_par_type[type_lecture] = (
            quantites_par_type.get(type_lecture, 0) + 1
        )

    types_ambigus = [
        type_lecture
        for type_lecture, quantite in quantites_par_type.items()
        if quantite > 2
    ]
    if types_ambigus:
        raise ErreurSynchronisationAelf(
            "Plus de deux variantes ont été reçues pour une même lecture ; "
            "une validation liturgique est nécessaire."
        )

    lectures_conservees = []
    index_par_type = {}
    acclamation_enregistree = False
    # Libère temporairement les petits numéros d'ordre pour permettre une
    # nouvelle structure AELF (par exemple l'ajout d'une deuxième lecture).
    LectureLiturgique.objects.filter(celebration=celebration).update(
        ordre=F("ordre") + 100,
    )
    ordre = 1
    for lecture_aelf, type_lecture, reference in lectures_valides:
        index_variante = index_par_type.get(type_lecture, 0)
        index_par_type[type_lecture] = index_variante + 1
        if quantites_par_type[type_lecture] == 1:
            variante = LectureLiturgique.Variante.STANDARD
        elif index_variante == 0:
            variante = LectureLiturgique.Variante.LONGUE
        else:
            variante = LectureLiturgique.Variante.BREVE

        lecture, _ = LectureLiturgique.objects.update_or_create(
            celebration=celebration,
            type_lecture=type_lecture,
            variante=variante,
            defaults={
                "titre": _texte_propre(
                    lecture_aelf.get("titre")
                    or lecture_aelf.get("intro_lue")
                )[:300],
                "livre_biblique": _livre_depuis_reference(
                    reference,
                    lecture_aelf.get("intro_lue"),
                ),
                "chapitre": "",
                "versets": "",
                "reference_biblique": reference,
                "texte_lecture": "",
                "ordre": ordre,
            },
        )
        lectures_conservees.append(lecture.pk)
        ordre += 1

        if (
            type_lecture == LectureLiturgique.Type.EVANGILE
            and _texte_propre(lecture_aelf.get("ref_verset"))
            and not acclamation_enregistree
        ):
            reference_acclamation = _texte_propre(lecture_aelf["ref_verset"])
            acclamation, _ = LectureLiturgique.objects.update_or_create(
                celebration=celebration,
                type_lecture=LectureLiturgique.Type.ACCLAMATION,
                variante=LectureLiturgique.Variante.STANDARD,
                defaults={
                    "titre": "Acclamation de l'Évangile",
                    "livre_biblique": _livre_depuis_reference(reference_acclamation),
                    "chapitre": "",
                    "versets": "",
                    "reference_biblique": reference_acclamation,
                    "texte_lecture": "",
                    "ordre": ordre,
                },
            )
            lectures_conservees.append(acclamation.pk)
            acclamation_enregistree = True
            ordre += 1

    if not lectures_conservees:
        raise ErreurSynchronisationAelf("Aucune référence biblique exploitable.")
    LectureLiturgique.objects.filter(celebration=celebration).exclude(
        pk__in=lectures_conservees,
    ).delete()
    synchroniser_affectations_celebration(celebration)
    return celebration


def synchroniser_date_aelf(date_messe, *, zone=None):
    zone_effective = zone or settings.AELF_API_ZONE
    informations, messe_aelf, source_url = recuperer_messe_aelf(
        date_messe,
        zone=zone_effective,
    )
    celebration = enregistrer_messe_aelf(
        date_messe,
        informations,
        messe_aelf,
        source_url,
    )
    lien_officiel = (
        f"https://www.aelf.org/{date_messe.isoformat()}/"
        f"{zone_effective}/messe"
    )
    if celebration.source_url != lien_officiel:
        celebration.source_url = lien_officiel
        celebration.save(update_fields=["source_url"])
    return celebration


def synchroniser_programmes_aelf(*, date_debut, date_fin, zone=None):
    """Précharge chaque jour de la période pour préparer la programmation."""
    bilan = {"dates": 0, "ignorees": 0, "erreurs": []}
    date_messe = date_debut
    while date_messe <= date_fin:
        celebration_existante = CelebrationLiturgique.objects.filter(
            date=date_messe,
            lectures__isnull=False,
        ).distinct().first()
        if celebration_existante is not None:
            synchroniser_affectations_celebration(celebration_existante)
            bilan["ignorees"] += 1
            date_messe += timedelta(days=1)
            continue
        try:
            synchroniser_date_aelf(date_messe, zone=zone)
        except ErreurSynchronisationAelf as erreur:
            bilan["erreurs"].append((date_messe, str(erreur)))
        else:
            bilan["dates"] += 1
        date_messe += timedelta(days=1)
    return bilan
