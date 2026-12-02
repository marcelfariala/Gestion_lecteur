"""Outils communs de sécurisation des cartes de baptême."""

import hashlib
import unicodedata


def normaliser_numero_bapteme(numero):
    """Retourne une clé stable pour comparer les numéros saisis."""
    texte = unicodedata.normalize("NFKD", str(numero or ""))
    return "".join(caractere for caractere in texte.upper() if caractere.isalnum())


def calculer_empreinte_fichier(fichier):
    """Calcule le SHA-256 d'un fichier sans modifier sa position de lecture."""
    if not fichier:
        return ""

    source = getattr(fichier, "file", fichier)
    position = None
    try:
        if hasattr(source, "tell"):
            position = source.tell()
        if hasattr(source, "seek"):
            source.seek(0)

        empreinte = hashlib.sha256()
        if hasattr(source, "chunks"):
            for bloc in source.chunks():
                empreinte.update(bloc)
        else:
            while True:
                bloc = source.read(1024 * 1024)
                if not bloc:
                    break
                empreinte.update(bloc)
        return empreinte.hexdigest()
    finally:
        if position is not None and hasattr(source, "seek"):
            source.seek(position)


def numero_bapteme_deja_utilise(
    numero,
    *,
    candidat_id=None,
    inscription_id=None,
):
    """Vérifie le numéro dans les dossiers et dans les demandes historiques."""
    from candidats.models import Candidat
    from lecteurs.models import InscriptionLecteur

    numero_normalise = normaliser_numero_bapteme(numero)
    if not numero_normalise:
        return False

    candidats = Candidat.objects.filter(
        numero_bapteme_normalise=numero_normalise,
    )
    if candidat_id is not None:
        candidats = candidats.exclude(pk=candidat_id)
    if candidats.exists():
        return True

    inscriptions = InscriptionLecteur.objects.filter(
        numero_bapteme_normalise=numero_normalise,
    )
    if inscription_id is not None:
        inscriptions = inscriptions.exclude(pk=inscription_id)
    if candidat_id is not None:
        inscriptions = inscriptions.exclude(lecteur__candidat_id=candidat_id)
    return inscriptions.exists()


def carte_bapteme_deja_utilisee(
    empreinte,
    *,
    candidat_id=None,
    inscription_id=None,
):
    """Vérifie qu'une image de carte n'a pas été réutilisée."""
    empreinte = (empreinte or "").strip().lower()
    if not empreinte:
        return False

    from candidats.models import Candidat
    from lecteurs.models import InscriptionLecteur

    candidats = Candidat.objects.filter(
        empreinte_carte_bapteme__iexact=empreinte,
    )
    if candidat_id is not None:
        candidats = candidats.exclude(pk=candidat_id)
    if candidats.exists():
        return True

    inscriptions = InscriptionLecteur.objects.filter(
        empreinte_carte_bapteme__iexact=empreinte,
    )
    if inscription_id is not None:
        inscriptions = inscriptions.exclude(pk=inscription_id)
    if candidat_id is not None:
        inscriptions = inscriptions.exclude(lecteur__candidat_id=candidat_id)
    return inscriptions.exists()
