from django.db import models


class Reunion(models.Model):

    TYPE_REUNION = [
        ('ORDINAIRE', 'Réunion ordinaire'),
        ('EXTRAORDINAIRE', 'Réunion extraordinaire'),
        ('FORMATION', 'Réunion de formation'),
        ('LITURGIQUE', 'Préparation liturgique'),
    ]

    STATUT = [
        ('PREVUE', 'Prévue'),
        ('TERMINEE', 'Terminée'),
        ('ANNULEE', 'Annulée'),
    ]

    titre = models.CharField(max_length=150)

    type_reunion = models.CharField(
        max_length=20,
        choices=TYPE_REUNION
    )

    date_reunion = models.DateField()

    heure_debut = models.TimeField()

    heure_fin = models.TimeField()

    lieu = models.CharField(max_length=150)

    ordre_du_jour = models.TextField()

    responsable = models.ForeignKey(
        'comptes.Utilisateur',
        on_delete=models.SET_NULL,
        null=True
    )

    statut = models.CharField(
        max_length=20,
        choices=STATUT,
        default='PREVUE'
    )

    observation = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.titre
    
class Presence(models.Model):

    STATUT_PRESENCE = [
        ('PRESENT', 'Présent'),
        ('ABSENT', 'Absent'),
        ('EXCUSE', 'Excusé'),
    ]

    reunion = models.ForeignKey(
        Reunion,
        on_delete=models.CASCADE
    )

    lecteur = models.ForeignKey(
        'lecteurs.Lecteur',
        on_delete=models.CASCADE
    )

    statut_presence = models.CharField(
        max_length=20,
        choices=STATUT_PRESENCE
    )

    heure_arrivee = models.TimeField(
        blank=True,
        null=True
    )

    observation = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['reunion', 'lecteur'],
                name='unique_presence_par_reunion'
            )
        ]

    def __str__(self):
        return f"{self.lecteur} - {self.statut_presence}"

class CompteRendu(models.Model):

    reunion = models.OneToOneField(
        'reunions.Reunion',
        on_delete=models.CASCADE
    )

    redacteur = models.ForeignKey(
        'comptes.Utilisateur',
        on_delete=models.SET_NULL,
        null=True
    )

    contenu = models.TextField()

    decisions = models.TextField()

    fichier = models.FileField(
        upload_to='compte_rendu/',
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Compte rendu - {self.reunion}"
# Create your models here.
