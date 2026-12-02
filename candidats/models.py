from django.core.exceptions import ValidationError
from django.db import models
from comptes.models import Utilisateur

from .verification_bapteme import (
    carte_bapteme_deja_utilisee,
    calculer_empreinte_fichier,
    normaliser_numero_bapteme,
    numero_bapteme_deja_utilise,
)

class Candidat(models.Model):

    SEXE = [
        ('M', 'Masculin'),
        ('F', 'Féminin'),
    ]

    STATUT = [
        ('ATTENTE', 'Nouvelle / en attente'),
        ('ACCEPTEE', 'Acceptée'),
        ('FORMATION', 'En formation'),
        ('EVALUATION', 'En évaluation'),
        ('LIBERE', 'Libéré — validation du Président requise'),
        ('ADMIS', 'Admis'),
        ('REFUSE', 'Refusée'),
        ('REORIENTE', 'Réorienté'),
    ]

    nom = models.CharField(max_length=50)
    post_nom = models.CharField(max_length=50)
    prenom = models.CharField(max_length=50)

    sexe = models.CharField(max_length=1, choices=SEXE)

    date_naissance = models.DateField()

    lieu_naissance = models.CharField(max_length=100)

    profession = models.CharField(max_length=100)

    adresse = models.CharField(max_length=150)

    commune = models.CharField(max_length=100, blank=True)

    avenue = models.CharField(max_length=150, blank=True)

    telephone = models.CharField(max_length=20)

    email = models.EmailField(blank=True, null=True)

    numero_bapteme = models.CharField(max_length=50)
    numero_bapteme_normalise = models.CharField(
        max_length=50,
        unique=True,
        null=True,
        blank=True,
        editable=False,
    )

    deja_lecteur = models.BooleanField(default=False)

    statut = models.CharField(
        max_length=20,
        choices=STATUT,
        default='ATTENTE'
    )

    motif_refus = models.TextField(blank=True, default="")

    photo = models.ImageField(upload_to='candidats/photos/', blank=True, null=True)

    carte_bapteme = models.FileField(upload_to='documents/bapteme/', blank=True, null=True)
    empreinte_carte_bapteme = models.CharField(
        max_length=64,
        unique=True,
        null=True,
        blank=True,
        editable=False,
    )

    lettre_confirmation = models.FileField(upload_to='documents/lettres/', blank=True, null=True)

    date_inscription = models.DateField(auto_now_add=True)

    enregistre_par = models.ForeignKey(
        'comptes.Utilisateur',
        on_delete=models.SET_NULL,
        null=True
    )

    utilisateur = models.OneToOneField(
        'comptes.Utilisateur',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='candidature',
        help_text=(
            "Compte choisi par le candidat lors du dépôt de sa demande."
        ),
    )

    def __str__(self):
        return f"{self.nom} {self.post_nom} {self.prenom}"

    def clean(self):
        super().clean()
        self.numero_bapteme_normalise = normaliser_numero_bapteme(
            self.numero_bapteme,
        )
        if not self.numero_bapteme_normalise:
            raise ValidationError({
                "numero_bapteme": "Veuillez saisir un numéro de baptême valide.",
            })

        if numero_bapteme_deja_utilise(
            self.numero_bapteme,
            candidat_id=self.pk,
        ):
            raise ValidationError({
                "numero_bapteme": (
                    "Ce numéro de baptême est déjà associé à une autre personne."
                ),
            })

        if self.carte_bapteme:
            try:
                empreinte = calculer_empreinte_fichier(self.carte_bapteme)
            except (FileNotFoundError, OSError, ValueError):
                empreinte = self.empreinte_carte_bapteme or ""
            if empreinte:
                self.empreinte_carte_bapteme = empreinte
                if carte_bapteme_deja_utilisee(
                    empreinte,
                    candidat_id=self.pk,
                ):
                    raise ValidationError({
                        "carte_bapteme": (
                            "Cette carte de baptême est déjà utilisée dans un autre dossier."
                        ),
                    })

    def save(self, *args, **kwargs):
        self.numero_bapteme_normalise = normaliser_numero_bapteme(
            self.numero_bapteme,
        ) or None
        if self.carte_bapteme and not self.empreinte_carte_bapteme:
            try:
                self.empreinte_carte_bapteme = (
                    calculer_empreinte_fichier(self.carte_bapteme) or None
                )
            except (FileNotFoundError, OSError, ValueError):
                pass

        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "numero_bapteme" in update_fields:
            kwargs["update_fields"] = set(update_fields) | {
                "numero_bapteme_normalise",
            }
        super().save(*args, **kwargs)
