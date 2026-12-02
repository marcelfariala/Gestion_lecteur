"""Détection prudente d'un dossier existant pour éviter les doublons."""

import re
import unicodedata

from .models import Candidat


def normaliser_texte(valeur):
    valeur = unicodedata.normalize("NFKD", valeur or "")
    valeur = "".join(
        caractere for caractere in valeur
        if not unicodedata.combining(caractere)
    )
    return " ".join(valeur.casefold().split())


def normaliser_telephone(valeur):
    return re.sub(r"\D", "", valeur or "")


def trouver_dossier_existant(
    *,
    nom="",
    post_nom="",
    prenom="",
    date_naissance=None,
    email="",
    telephone="",
    exclure_pk=None,
):
    """Retourne le même dossier probable, jamais sur le seul nom complet."""
    identite = tuple(
        normaliser_texte(valeur)
        for valeur in (nom, post_nom, prenom)
    )
    email_normalise = (email or "").strip().casefold()
    telephone_normalise = normaliser_telephone(telephone)
    dossiers = Candidat.objects.all()
    if exclure_pk is not None:
        dossiers = dossiers.exclude(pk=exclure_pk)

    for dossier in dossiers.iterator():
        email_dossier = (dossier.email or "").strip().casefold()
        if email_normalise and email_dossier == email_normalise:
            return dossier

        meme_identite = identite == tuple(
            normaliser_texte(valeur)
            for valeur in (dossier.nom, dossier.post_nom, dossier.prenom)
        )
        if not meme_identite:
            continue

        meme_naissance = bool(
            date_naissance
            and dossier.date_naissance == date_naissance
        )
        meme_telephone = bool(
            telephone_normalise
            and normaliser_telephone(dossier.telephone) == telephone_normalise
        )
        if meme_naissance or meme_telephone:
            return dossier

    return None
