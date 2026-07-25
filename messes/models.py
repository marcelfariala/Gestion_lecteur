from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from lecteurs.models import Lecteur


class Messe(models.Model):
    class Type(models.TextChoices):
        SEMAINE = "SEMAINE", "Messe de semaine"
        SAMEDI = "SAMEDI", "Messe du samedi"
        DOMINICALE = "DOMINICALE", "Messe dominicale"
        SOLENNELLE = "SOLENNELLE", "Messe solennelle"
        MARIAGE = "MARIAGE", "Mariage"
        BAPTEME = "BAPTEME", "Baptême"
        FUNERAILLES = "FUNERAILLES", "Funérailles"
        CONFIRMATION = "CONFIRMATION", "Confirmation"
        VEILLEE = "VEILLEE", "Veillée"
        AUTRE = "AUTRE", "Autre"

    TYPES_A_NOMBRE_LIBRE = {
        Type.SOLENNELLE,
        Type.MARIAGE,
        Type.BAPTEME,
        Type.FUNERAILLES,
        Type.CONFIRMATION,
        Type.VEILLEE,
        Type.AUTRE,
    }

    NOMBRES_AUTOMATIQUES = {
        Type.SEMAINE: 1,
        Type.SAMEDI: 3,
        Type.DOMINICALE: 3,
    }

    nom = models.CharField(max_length=100, blank=True)
    type_messe = models.CharField(
        max_length=20,
        choices=Type.choices,
        default=Type.SEMAINE,
    )
    date_messe = models.DateField()
    heure_debut = models.TimeField()
    heure_fin = models.TimeField()
    nombre_lecteurs_requis = models.PositiveSmallIntegerField(
        default=3,
        validators=[MinValueValidator(1)],
    )
    lieu = models.CharField(max_length=150, blank=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.nom or self.get_type_messe_display()

    @property
    def est_celebration_exceptionnelle(self):
        return self.type_messe in self.TYPES_A_NOMBRE_LIBRE

    @property
    def roles_liturgiques_requis(self):
        return tuple(role for _, role in self.postes_liturgiques_requis)

    @property
    def postes_liturgiques_requis(self):
        """Retourne les postes à pourvoir dans leur ordre liturgique."""
        if self.nombre_lecteurs_requis == 1:
            return ((1, "LECTEUR_UNIQUE"),)
        if self.nombre_lecteurs_requis == 2:
            return (
                (1, "PREMIERE_LECTURE"),
                (2, "DEUXIEME_LECTURE"),
            )

        postes = [
            (1, "ANNONCIATEUR"),
            (2, "PREMIERE_LECTURE"),
            (3, "DEUXIEME_LECTURE"),
        ]
        postes.extend(
            (numero, "LECTEUR_SUPPLEMENTAIRE")
            for numero in range(4, self.nombre_lecteurs_requis + 1)
        )
        return tuple(postes)

    def appliquer_nombre_lecteurs(self):
        nombre_automatique = self.NOMBRES_AUTOMATIQUES.get(self.type_messe)
        if nombre_automatique is not None:
            self.nombre_lecteurs_requis = nombre_automatique

    def clean(self):
        super().clean()
        self.appliquer_nombre_lecteurs()

    def save(self, *args, **kwargs):
        self.appliquer_nombre_lecteurs()
        super().save(*args, **kwargs)


class Affectation(models.Model):

    ROLE = [
        ('LECTEUR_UNIQUE', 'Lecteur unique'),
        ('ANNONCIATEUR', 'Annonciateur'),
        ('PREMIERE_LECTURE', 'Première lecture'),
        ('DEUXIEME_LECTURE', 'Deuxième lecture'),
        ('LECTEUR_SUPPLEMENTAIRE', 'Lecteur supplémentaire'),
    ]

    messe = models.ForeignKey(
        'messes.Messe',
        on_delete=models.CASCADE
    )

    lecteur = models.ForeignKey(
        'lecteurs.Lecteur',
        on_delete=models.CASCADE
    )

    role_liturgique = models.CharField(
        max_length=30,
        choices=ROLE
    )

    ordre = models.PositiveSmallIntegerField(default=1)

    confirme = models.BooleanField(default=False)

    observation = models.TextField(
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['messe', 'lecteur'],
                name='unique_lecteur_par_messe'
            ),
            models.UniqueConstraint(
                fields=['messe', 'ordre'],
                name='unique_ordre_par_messe'
            ),
            models.UniqueConstraint(
                fields=['messe', 'role_liturgique'],
                condition=~Q(role_liturgique='LECTEUR_SUPPLEMENTAIRE'),
                name='unique_role_standard_par_messe'
            ),
        ]

    def __str__(self):
        return f"{self.messe} - {self.lecteur} ({self.role_liturgique}, poste {self.ordre})"


class DisponibiliteLecteur(models.Model):
    class Statut(models.TextChoices):
        DISPONIBLE = "DISPONIBLE", "Disponible"
        INDISPONIBLE = "INDISPONIBLE", "Indisponible"
        CONGE = "CONGE", "En congé"
        SUSPENDU = "SUSPENDU", "Suspendu"

    STATUTS_INDISPONIBLES = (
        Statut.INDISPONIBLE,
        Statut.CONGE,
        Statut.SUSPENDU,
    )

    lecteur = models.ForeignKey(
        Lecteur,
        on_delete=models.CASCADE,
        related_name="disponibilites_messes",
    )
    statut = models.CharField(max_length=20, choices=Statut.choices)
    date_debut = models.DateField()
    date_fin = models.DateField(null=True, blank=True)
    observation = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-date_debut", "lecteur__candidat__nom")
        verbose_name = "disponibilité de lecteur"
        verbose_name_plural = "disponibilités des lecteurs"

    def clean(self):
        super().clean()
        if self.date_fin and self.date_fin < self.date_debut:
            from django.core.exceptions import ValidationError

            raise ValidationError(
                {"date_fin": "La date de fin doit être postérieure à la date de début."}
            )

    def couvre(self, date_messe):
        return self.date_debut <= date_messe and (
            self.date_fin is None or date_messe <= self.date_fin
        )

    @classmethod
    def lecteurs_disponibles_pour(cls, date_messe):
        indisponibilites = Q(
            disponibilites_messes__statut__in=cls.STATUTS_INDISPONIBLES,
            disponibilites_messes__date_debut__lte=date_messe,
        ) & (
            Q(disponibilites_messes__date_fin__isnull=True)
            | Q(disponibilites_messes__date_fin__gte=date_messe)
        )
        return Lecteur.objects.filter(statut="ACTIF").exclude(
            indisponibilites
        ).distinct()

    @classmethod
    def lecteur_est_indisponible(cls, lecteur, date_messe):
        return cls.objects.filter(
            lecteur=lecteur,
            statut__in=cls.STATUTS_INDISPONIBLES,
            date_debut__lte=date_messe,
        ).filter(
            Q(date_fin__isnull=True) | Q(date_fin__gte=date_messe)
        ).exists()

    def __str__(self):
        return f"{self.lecteur} - {self.get_statut_display()}"


class RemplacementMesse(models.Model):
    class Statut(models.TextChoices):
        EN_ATTENTE = "EN_ATTENTE", "En attente de remplacement"
        ACCEPTE = "ACCEPTE", "Remplacement effectué"
        ANNULE = "ANNULE", "Annulé"

    affectation = models.OneToOneField(
        Affectation,
        on_delete=models.CASCADE,
        related_name="remplacement",
    )
    disponibilite = models.ForeignKey(
        DisponibiliteLecteur,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="remplacements",
    )
    lecteur_initial = models.ForeignKey(
        Lecteur,
        on_delete=models.SET_NULL,
        null=True,
        related_name="remplacements_a_remplacer",
    )
    lecteur_remplacant = models.ForeignKey(
        Lecteur,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="remplacements_effectues",
    )
    statut = models.CharField(
        max_length=20,
        choices=Statut.choices,
        default=Statut.EN_ATTENTE,
    )
    cree_le = models.DateTimeField(auto_now_add=True)
    traite_le = models.DateTimeField(null=True, blank=True)
    traite_par = models.ForeignKey(
        "comptes.Utilisateur",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="remplacements_traites",
    )

    class Meta:
        ordering = ("-cree_le",)
        verbose_name = "remplacement de messe"
        verbose_name_plural = "remplacements de messes"

    def __str__(self):
        return f"Remplacement {self.affectation}"


class HistoriqueMesse(models.Model):
    class Action(models.TextChoices):
        PROGRAMMATION = "PROGRAMMATION", "Programmation initiale"
        REMPLACEMENT = "REMPLACEMENT", "Remplacement"
        MODIFICATION = "MODIFICATION", "Modification"
        SUPPRESSION = "SUPPRESSION", "Suppression"

    messe = models.ForeignKey(
        Messe,
        on_delete=models.CASCADE,
        related_name="historique",
    )
    affectation = models.ForeignKey(
        Affectation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="historique",
    )
    lecteur_initial = models.ForeignKey(
        Lecteur,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="historiques_comme_lecteur_initial",
    )
    lecteur_final = models.ForeignKey(
        Lecteur,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="historiques_comme_lecteur_final",
    )
    role_liturgique = models.CharField(max_length=30, choices=Affectation.ROLE)
    action = models.CharField(max_length=20, choices=Action.choices)
    modifie_par = models.ForeignKey(
        "comptes.Utilisateur",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="modifications_messes",
    )
    observation = models.TextField(blank=True)
    date_modification = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-date_modification",)
        verbose_name = "historique de messe"
        verbose_name_plural = "historique des messes"

    def __str__(self):
        return f"{self.messe} - {self.get_action_display()}"

# Create your models here.
