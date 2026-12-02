from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils import timezone


class ReglementInterieur(models.Model):
    class Statut(models.TextChoices):
        BROUILLON = "BROUILLON", "Brouillon"
        PUBLIE = "PUBLIE", "Publié"
        ARCHIVE = "ARCHIVE", "Archivé"

    titre = models.CharField(max_length=180)
    version = models.PositiveIntegerField(default=1)
    contenu = models.TextField(blank=True)
    fichier = models.FileField(
        upload_to="discipline/reglements/",
        blank=True,
        null=True,
        validators=[FileExtensionValidator(["pdf"])],
        help_text="Document PDF facultatif si le règlement est rédigé en ligne.",
    )
    statut = models.CharField(
        max_length=12,
        choices=Statut.choices,
        default=Statut.BROUILLON,
    )
    cree_par = models.ForeignKey(
        "comptes.Utilisateur",
        on_delete=models.SET_NULL,
        null=True,
        related_name="reglements_crees",
    )
    publie_par = models.ForeignKey(
        "comptes.Utilisateur",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reglements_publies",
    )
    date_publication = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-date_publication", "-created_at")
        constraints = [
            models.UniqueConstraint(
                fields=("titre", "version"),
                name="discipline_reglement_titre_version_unique",
            ),
        ]
        verbose_name = "règlement d’ordre intérieur"
        verbose_name_plural = "règlements d’ordre intérieur"

    def __str__(self):
        return f"{self.titre} — version {self.version}"

    def clean(self):
        super().clean()
        if not self.contenu.strip() and not self.fichier:
            raise ValidationError(
                "Rédigez le règlement ou joignez un document PDF."
            )
        if self.statut == self.Statut.PUBLIE:
            erreurs = {}
            if self.publie_par_id is None:
                erreurs["publie_par"] = "Indiquez la personne qui publie le règlement."
            if self.date_publication is None:
                erreurs["date_publication"] = "Indiquez la date de publication."
            if erreurs:
                raise ValidationError(erreurs)


class Sanction(models.Model):
    class Type(models.TextChoices):
        AVERTISSEMENT = "AVERTISSEMENT", "Avertissement"
        BLAME = "BLAME", "Blâme"
        SUSPENSION = "SUSPENSION", "Suspension temporaire"
        RETRAIT = "RETRAIT", "Retrait du lectorat"

    class Statut(models.TextChoices):
        EN_ATTENTE = "EN_ATTENTE", "En attente de validation"
        ACTIVE = "ACTIVE", "Active"
        REJETEE = "REJETEE", "Rejetée"
        LEVEE = "LEVEE", "Levée"
        ANNULEE = "ANNULEE", "Annulée"

    lecteur = models.ForeignKey(
        "lecteurs.Lecteur",
        on_delete=models.CASCADE,
        related_name="sanctions",
    )
    reglement = models.ForeignKey(
        ReglementInterieur,
        on_delete=models.PROTECT,
        related_name="sanctions",
    )
    article_reference = models.CharField(
        max_length=120,
        blank=True,
        verbose_name="article ou disposition enfreinte",
    )
    type_sanction = models.CharField(max_length=20, choices=Type.choices)
    motif = models.CharField(max_length=255)
    faits = models.TextField()
    piece_jointe = models.FileField(
        upload_to="discipline/sanctions/",
        blank=True,
        null=True,
        help_text="Pièce justificative facultative.",
    )
    date_decision = models.DateField(default=timezone.localdate)
    date_debut = models.DateField(default=timezone.localdate)
    date_fin = models.DateField(null=True, blank=True)
    statut = models.CharField(
        max_length=12,
        choices=Statut.choices,
        default=Statut.EN_ATTENTE,
    )
    decidee_par = models.ForeignKey(
        "comptes.Utilisateur",
        on_delete=models.SET_NULL,
        null=True,
        related_name="sanctions_decidees",
    )
    validee_par = models.ForeignKey(
        "comptes.Utilisateur",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sanctions_validees",
    )
    date_validation = models.DateTimeField(null=True, blank=True)
    levee_par = models.ForeignKey(
        "comptes.Utilisateur",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sanctions_levees",
    )
    date_levee = models.DateTimeField(null=True, blank=True)
    motif_levee = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-date_decision", "-created_at")
        verbose_name = "sanction disciplinaire"
        verbose_name_plural = "sanctions disciplinaires"

    def __str__(self):
        return f"{self.get_type_sanction_display()} — {self.lecteur}"

    @property
    def est_grave(self):
        return self.type_sanction in (self.Type.SUSPENSION, self.Type.RETRAIT)

    def clean(self):
        super().clean()
        erreurs = {}
        if self.type_sanction == self.Type.SUSPENSION and self.date_fin is None:
            erreurs["date_fin"] = "La date de fin est obligatoire pour une suspension."
        if self.date_fin and self.date_fin <= self.date_debut:
            erreurs["date_fin"] = "La date de fin doit être postérieure à la date de début."
        if self.est_grave and self.statut == self.Statut.ACTIVE:
            if self.validee_par_id is None or self.date_validation is None:
                erreurs["statut"] = (
                    "Une suspension ou un retrait doit être validé par le Président."
                )
        if erreurs:
            raise ValidationError(erreurs)


class EvenementSanction(models.Model):
    class Action(models.TextChoices):
        CREEE = "CREEE", "Création"
        VALIDEE = "VALIDEE", "Validation"
        REJETEE = "REJETEE", "Rejet"
        LEVEE = "LEVEE", "Levée"
        ANNULEE = "ANNULEE", "Annulation"

    sanction = models.ForeignKey(
        Sanction,
        on_delete=models.CASCADE,
        related_name="evenements",
    )
    action = models.CharField(max_length=10, choices=Action.choices)
    acteur = models.ForeignKey(
        "comptes.Utilisateur",
        on_delete=models.SET_NULL,
        null=True,
        related_name="evenements_disciplinaires",
    )
    commentaire = models.TextField(blank=True)
    date_evenement = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("date_evenement", "pk")
        verbose_name = "événement de sanction"
        verbose_name_plural = "événements de sanction"

    def __str__(self):
        return f"{self.get_action_display()} — {self.sanction}"
