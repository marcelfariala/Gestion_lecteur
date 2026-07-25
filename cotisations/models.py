from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Cotisation(models.Model):

    MOIS = [
        (1, "Janvier"),
        (2, "Février"),
        (3, "Mars"),
        (4, "Avril"),
        (5, "Mai"),
        (6, "Juin"),
        (7, "Juillet"),
        (8, "Août"),
        (9, "Septembre"),
        (10, "Octobre"),
        (11, "Novembre"),
        (12, "Décembre"),
    ]

    DEVISE = [
        ("CDF", "Franc congolais (CDF)"),
        ("USD", "Dollar américain (USD)"),
    ]

    MODE_PAIEMENT = [
        ('ESPECES', 'Espèces'),
        ('MOBILE_MONEY', 'Mobile Money'),
        ('BANQUE', 'Banque'),
        ('AUTRE', 'Autre'),
    ]

    STATUT = [
        ('PAYE', 'Payé'),
        ('PARTIEL', 'Partiellement payé'),
        ('IMPAYE', 'Impayé'),
    ]

    lecteur = models.ForeignKey(
        'lecteurs.Lecteur',
        on_delete=models.CASCADE
    )

    montant = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )

    montant_prevu = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        null=True,
        blank=True,
    )

    devise = models.CharField(
        max_length=3,
        choices=DEVISE,
        null=True,
        blank=True,
    )

    date_paiement = models.DateField()

    periode = models.CharField(max_length=20, blank=True)

    mois = models.PositiveSmallIntegerField(
        choices=MOIS,
        null=True,
        blank=True,
    )

    annee = models.PositiveSmallIntegerField(null=True, blank=True)

    mode_paiement = models.CharField(
        max_length=20,
        choices=MODE_PAIEMENT
    )

    recu = models.CharField(
        max_length=30,
        unique=True
    )

    statut = models.CharField(
        max_length=20,
        choices=STATUT,
        default='PAYE'
    )

    observation = models.TextField(blank=True)

    enregistre_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cotisations_enregistrees",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    @property
    def reste_a_payer(self):
        if self.montant_prevu is None:
            return None
        return max(self.montant_prevu - self.montant, Decimal("0"))

    def actualiser_statut(self):
        """Calcule le statut seulement lorsque le montant attendu est connu."""
        if self.montant_prevu is None:
            return
        if self.montant <= 0:
            self.statut = "IMPAYE"
        elif self.montant < self.montant_prevu:
            self.statut = "PARTIEL"
        else:
            self.statut = "PAYE"

    def save(self, *args, **kwargs):
        if self.mois and self.annee:
            self.periode = f"{self.get_mois_display()} {self.annee}"
        self.actualiser_statut()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.lecteur} - {self.periode or 'Période non renseignée'}"


class Recette(models.Model):
    CATEGORIE = [
        ("OFFRANDE", "Offrande"),
        ("DON", "Don"),
        ("COTISATION", "Cotisation"),
        ("CONTRIBUTION_SPECIALE", "Contribution spéciale"),
        ("AUTRE", "Autre recette"),
    ]

    date = models.DateField()
    categorie = models.CharField(max_length=30, choices=CATEGORIE)
    description = models.CharField(max_length=255)
    montant = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    devise = models.CharField(max_length=3, choices=Cotisation.DEVISE)
    mode_paiement = models.CharField(
        max_length=20,
        choices=Cotisation.MODE_PAIEMENT,
    )
    observation = models.TextField(blank=True)
    enregistre_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recettes_enregistrees",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-date", "-created_at")

    def __str__(self):
        return f"{self.get_categorie_display()} — {self.montant} {self.devise}"


class Depense(models.Model):
    CATEGORIE = [
        ("LIVRES", "Achat de livres"),
        ("SOUTANES", "Achat de soutanes"),
        ("MICROS", "Achat de micros"),
        ("IMPRESSION", "Impression"),
        ("DEPLACEMENT", "Déplacement"),
        ("FORMATION", "Formation"),
        ("AUTRE", "Autre dépense"),
    ]

    date = models.DateField()
    categorie = models.CharField(max_length=20, choices=CATEGORIE)
    description = models.CharField(max_length=255)
    montant = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    devise = models.CharField(max_length=3, choices=Cotisation.DEVISE)
    piece_justificative = models.FileField(
        upload_to="justificatifs_depenses/",
        null=True,
        blank=True,
    )
    observation = models.TextField(blank=True)
    enregistre_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="depenses_enregistrees",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-date", "-created_at")

    def __str__(self):
        return f"{self.get_categorie_display()} — {self.montant} {self.devise}"


class HistoriqueFinancier(models.Model):
    class TypeOperation(models.TextChoices):
        COTISATION = "COTISATION", "Cotisation"
        RECETTE = "RECETTE", "Recette"
        DEPENSE = "DEPENSE", "Dépense"

    class Action(models.TextChoices):
        CREATION = "CREATION", "Création"
        MODIFICATION = "MODIFICATION", "Modification"

    type_operation = models.CharField(max_length=15, choices=TypeOperation.choices)
    operation_id = models.PositiveBigIntegerField()
    action = models.CharField(max_length=15, choices=Action.choices)
    ancienne_valeur = models.JSONField(default=dict, blank=True)
    nouvelle_valeur = models.JSONField(default=dict)
    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="historiques_financiers",
    )
    date_operation = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-date_operation",)

    def __str__(self):
        return f"{self.get_type_operation_display()} — {self.get_action_display()}"

# Create your models here.
