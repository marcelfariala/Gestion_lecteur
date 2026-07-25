from django.db import models
from comptes.models import Utilisateur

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

    telephone = models.CharField(max_length=20)

    email = models.EmailField(blank=True, null=True)

    numero_bapteme = models.CharField(max_length=50)

    deja_lecteur = models.BooleanField(default=False)

    statut = models.CharField(
        max_length=20,
        choices=STATUT,
        default='ATTENTE'
    )

    motif_refus = models.TextField(blank=True, default="")

    photo = models.ImageField(upload_to='candidats/photos/', blank=True, null=True)

    carte_bapteme = models.FileField(upload_to='documents/bapteme/', blank=True, null=True)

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
