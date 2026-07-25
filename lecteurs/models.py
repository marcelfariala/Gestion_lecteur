from django.db import models
from candidats.models import Candidat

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
        return self.numero_lecteur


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
    telephone = models.CharField(max_length=20, blank=True)
    numero_bapteme = models.CharField(max_length=50, blank=True)
    carte_bapteme = models.FileField(
        upload_to="documents/bapteme/",
        blank=True,
        null=True,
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
