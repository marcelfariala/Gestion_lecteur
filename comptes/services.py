"""Services de cohérence entre le compte et les dossiers métier."""

from django.db import transaction

from candidats.models import Candidat
from lecteurs.models import InscriptionLecteur


@transaction.atomic
def synchroniser_profil_lecteur(utilisateur):
    """Répercute le profil du compte dans toutes ses fiches liées."""
    candidat = (
        Candidat.objects.select_for_update()
        .filter(utilisateur=utilisateur)
        .first()
    )
    if candidat is None:
        candidat = (
            Candidat.objects.select_for_update()
            .filter(lecteur__utilisateur=utilisateur)
            .first()
        )

    if candidat is not None:
        candidat.nom = utilisateur.last_name.strip()
        candidat.post_nom = utilisateur.post_nom.strip()
        candidat.prenom = utilisateur.first_name.strip()
        candidat.sexe = utilisateur.sexe
        candidat.telephone = utilisateur.telephone.strip()
        candidat.adresse = utilisateur.adresse.strip()
        candidat.email = utilisateur.email or None
        candidat.photo = utilisateur.photo.name if utilisateur.photo else None
        candidat.save(update_fields=[
            "nom",
            "post_nom",
            "prenom",
            "sexe",
            "telephone",
            "adresse",
            "email",
            "photo",
        ])

    inscription = (
        InscriptionLecteur.objects.select_for_update()
        .filter(utilisateur=utilisateur)
        .first()
    )
    if inscription is not None:
        inscription.sexe = utilisateur.sexe
        inscription.telephone = utilisateur.telephone.strip()
        inscription.adresse = utilisateur.adresse.strip()
        inscription.save(update_fields=["sexe", "telephone", "adresse"])

    return candidat
