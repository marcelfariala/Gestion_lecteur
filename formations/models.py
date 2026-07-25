from django.db import models


class Formation(models.Model):

    ETAT = [
        ('PLANIFIEE', 'Planifiée'),
        ('EN_COURS', 'En cours'),
        ('TERMINEE', 'Terminée'),
    ]

    candidat = models.ForeignKey('candidats.Candidat', on_delete=models.CASCADE)

    formateur = models.ForeignKey(
        'comptes.Utilisateur',
        on_delete=models.SET_NULL,
        null=True,
        limit_choices_to={'role__nom_role': 'Formateur'}
    )

    theme = models.CharField(max_length=150)

    description = models.TextField(blank=True)

    date_debut = models.DateField()

    date_fin = models.DateField()

    heure_debut = models.TimeField()

    heure_fin = models.TimeField()

    salle = models.CharField(max_length=100)

    etat = models.CharField(
        max_length=20,
        choices=ETAT,
        default='PLANIFIEE'
    )

    remarque = models.TextField(blank=True)

    def __str__(self):
        return f"{self.theme} - {self.candidat}"

# Create your models here.
