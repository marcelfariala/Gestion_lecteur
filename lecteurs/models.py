from django.core.exceptions import ValidationError
from django.db import models
from candidats.models import Candidat
from candidats.verification_bapteme import (
    carte_bapteme_deja_utilisee,
    calculer_empreinte_fichier,
    normaliser_numero_bapteme,
    numero_bapteme_deja_utilise,
)

class Lecteur(models.Model):

    NIVEAU = [
        ('DEBUTANT', 'Débutant'),
        ('INTERMEDIAIRE', 'Intermédiaire'),
        ('CONFIRME', 'Confirmé'),
    ]

    STATUT = [
        ('ACTIF', 'Actif'),
        ('SUSPENDU', 'Suspendu'),
        ('RETIRE', 'Retiré'),
    ]

    candidat = models.OneToOneField(
        Candidat,
        on_delete=models.CASCADE
    )

    utilisateur = models.OneToOneField(
        'comptes.Utilisateur',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='lecteur',
    )

    numero_lecteur = models.CharField(
        max_length=20,
        unique=True
    )

    date_admission = models.DateField()

    date_integration = models.DateField()

    niveau = models.CharField(
        max_length=20,
        choices=NIVEAU,
        default='DEBUTANT'
    )

    statut = models.CharField(
        max_length=20,
        choices=STATUT,
        default='ACTIF'
    )

    remarque = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return str(self.candidat)


class InscriptionLecteur(models.Model):
    """Demande d'un lecteur existant avant son ajout à la liste interne."""

    class Statut(models.TextChoices):
        ATTENTE = "ATTENTE", "En attente"
        VALIDEE = "VALIDEE", "Ajoutée à la liste des lecteurs"
        REFUSEE = "REFUSEE", "Refusée"

    utilisateur = models.OneToOneField(
        "comptes.Utilisateur",
        on_delete=models.CASCADE,
        related_name="demande_inscription_lecteur",
    )
    sexe = models.CharField(max_length=1, choices=Candidat.SEXE, blank=True)
    date_naissance = models.DateField(null=True, blank=True)
    lieu_naissance = models.CharField(max_length=100, blank=True)
    profession = models.CharField(max_length=100, blank=True)
    adresse = models.CharField(max_length=150, blank=True)
    commune = models.CharField(max_length=100, blank=True)
    avenue = models.CharField(max_length=150, blank=True)
    telephone = models.CharField(max_length=20, blank=True)
    numero_bapteme = models.CharField(max_length=50, blank=True)
    numero_bapteme_normalise = models.CharField(
        max_length=50,
        unique=True,
        blank=True,
        null=True,
        editable=False,
    )
    carte_bapteme = models.FileField(
        upload_to="documents/bapteme/",
        blank=True,
        null=True,
    )
    empreinte_carte_bapteme = models.CharField(
        max_length=64,
        unique=True,
        blank=True,
        null=True,
        editable=False,
    )
    lettre_confirmation = models.FileField(
        upload_to="documents/lettres/",
        blank=True,
        null=True,
    )
    lecteur = models.OneToOneField(
        Lecteur,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="demande_inscription",
    )
    statut = models.CharField(
        max_length=10,
        choices=Statut.choices,
        default=Statut.ATTENTE,
    )
    date_inscription = models.DateTimeField(auto_now_add=True)
    date_traitement = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "demande d'inscription lecteur"
        verbose_name_plural = "demandes d'inscription lecteur"
        ordering = ("-date_inscription",)

    def __str__(self):
        return self.utilisateur.get_full_name() or self.utilisateur.username

    def clean(self):
        super().clean()
        if self.lecteur_id or self.statut != self.Statut.ATTENTE:
            return

        self.numero_bapteme_normalise = normaliser_numero_bapteme(
            self.numero_bapteme,
        )
        if self.numero_bapteme_normalise:
            if numero_bapteme_deja_utilise(
                self.numero_bapteme,
                inscription_id=self.pk,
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
                    inscription_id=self.pk,
                ):
                    raise ValidationError({
                        "carte_bapteme": (
                            "Cette carte de baptême est déjà utilisée dans un autre dossier."
                        ),
                    })

    def save(self, *args, **kwargs):
        self.numero_bapteme_normalise = (
            normaliser_numero_bapteme(self.numero_bapteme) or None
        )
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
