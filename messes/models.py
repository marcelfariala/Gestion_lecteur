from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from lecteurs.models import Lecteur


class CouleurLiturgique(models.TextChoices):
    BLANC = "BLANC", "Blanc"
    ROUGE = "ROUGE", "Rouge"
    VERT = "VERT", "Vert"
    VIOLET = "VIOLET", "Violet"
    ROSE = "ROSE", "Rose"
    NOIR = "NOIR", "Noir"


class CalendrierLiturgique(models.Model):
    class CycleDimanche(models.TextChoices):
        A = "A", "Année A"
        B = "B", "Année B"
        C = "C", "Année C"

    class CycleSemaine(models.TextChoices):
        I = "I", "Cycle I"
        II = "II", "Cycle II"

    class Statut(models.TextChoices):
        BROUILLON = "BROUILLON", "Brouillon"
        ACTIF = "ACTIF", "Actif"
        ARCHIVE = "ARCHIVE", "Archivé"

    annee_civile = models.PositiveSmallIntegerField(
        unique=True,
        verbose_name="année liturgique de référence",
        help_text=(
            "Année civile dans laquelle se termine la majeure partie "
            "de l’année liturgique."
        ),
    )
    date_debut = models.DateField()
    date_fin = models.DateField()
    cycle_dimanche = models.CharField(
        max_length=1,
        choices=CycleDimanche.choices,
        blank=True,
    )
    cycle_semaine = models.CharField(
        max_length=2,
        choices=CycleSemaine.choices,
        blank=True,
    )
    statut = models.CharField(
        max_length=12,
        choices=Statut.choices,
        default=Statut.BROUILLON,
    )
    source_donnees = models.CharField(
        max_length=200,
        blank=True,
        help_text="Organisme ou publication ayant fourni les données.",
    )
    reference_source = models.URLField(
        max_length=500,
        blank=True,
        help_text="Adresse permettant de vérifier la source des données.",
    )
    empreinte_source = models.CharField(
        max_length=64,
        blank=True,
        editable=False,
        help_text="Empreinte SHA-256 du dernier fichier importé.",
    )
    importe_le = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        ordering = ("-annee_civile",)
        verbose_name = "calendrier liturgique"
        verbose_name_plural = "calendriers liturgiques"

    @staticmethod
    def _premier_dimanche_avent(annee):
        """Retourne le premier dimanche de l’Avent d’une année civile."""
        debut_possible = date(annee, 11, 27)
        jours_jusqu_au_dimanche = (6 - debut_possible.weekday()) % 7
        return debut_possible + timedelta(days=jours_jusqu_au_dimanche)

    def determiner_cycle_dimanche(self, pour_date=None):
        """Détermine A, B ou C selon l’année liturgique de la date."""
        if pour_date is None:
            annee_liturgique = self.annee_civile
        else:
            annee_liturgique = pour_date.year
            if pour_date >= self._premier_dimanche_avent(pour_date.year):
                annee_liturgique += 1

        reste = annee_liturgique % 3
        return {
            1: self.CycleDimanche.A,
            2: self.CycleDimanche.B,
            0: self.CycleDimanche.C,
        }[reste]

    def determiner_cycle_semaine(self, pour_date=None):
        """Détermine le cycle férial I ou II selon l’année civile."""
        annee = pour_date.year if pour_date is not None else self.annee_civile
        return (
            self.CycleSemaine.I
            if annee % 2
            else self.CycleSemaine.II
        )

    def rechercher_celebration(self, date_recherchee):
        return self.celebrations.filter(date=date_recherchee).first()

    def generer_calendrier(self):
        """Initialise les cycles calculables sans inventer de célébrations."""
        self.cycle_dimanche = self.determiner_cycle_dimanche()
        self.cycle_semaine = self.determiner_cycle_semaine()
        self.save(update_fields=["cycle_dimanche", "cycle_semaine"])
        return self

    def clean(self):
        super().clean()
        erreurs = {}
        if self.date_debut and self.date_fin and self.date_fin < self.date_debut:
            erreurs["date_fin"] = (
                "La date de fin doit être postérieure à la date de début."
            )
        if (
            self.date_debut
            and self.date_fin
            and CalendrierLiturgique.objects.exclude(pk=self.pk).filter(
                date_debut__lte=self.date_fin,
                date_fin__gte=self.date_debut,
            ).exists()
        ):
            erreurs["date_debut"] = (
                "Cette période chevauche déjà un autre calendrier liturgique."
            )
        if erreurs:
            raise ValidationError(erreurs)

    def save(self, *args, **kwargs):
        if not self.cycle_dimanche:
            self.cycle_dimanche = self.determiner_cycle_dimanche()
        if not self.cycle_semaine:
            self.cycle_semaine = self.determiner_cycle_semaine()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"Calendrier liturgique {self.annee_civile} "
            f"({self.cycle_dimanche}, {self.cycle_semaine})"
        )


class TempsLiturgique(models.Model):
    class Nom(models.TextChoices):
        AVENT = "AVENT", "Avent"
        NOEL = "NOEL", "Noël"
        TEMPS_ORDINAIRE = "TEMPS_ORDINAIRE", "Temps ordinaire"
        CAREME = "CAREME", "Carême"
        TRIDUUM_PASCAL = "TRIDUUM_PASCAL", "Triduum pascal"
        TEMPS_PASCAL = "TEMPS_PASCAL", "Temps pascal"

    calendrier = models.ForeignKey(
        CalendrierLiturgique,
        on_delete=models.CASCADE,
        related_name="temps_liturgiques",
    )
    nom = models.CharField(max_length=30, choices=Nom.choices)
    couleur_liturgique = models.CharField(
        max_length=10,
        choices=CouleurLiturgique.choices,
    )
    date_debut = models.DateField()
    date_fin = models.DateField()
    description = models.TextField(blank=True)

    class Meta:
        ordering = ("date_debut",)
        constraints = [
            models.UniqueConstraint(
                fields=("calendrier", "nom", "date_debut"),
                name="unique_periode_temps_liturgique",
            ),
        ]
        verbose_name = "temps liturgique"
        verbose_name_plural = "temps liturgiques"

    def clean(self):
        super().clean()
        erreurs = {}
        if self.date_debut and self.date_fin and self.date_fin < self.date_debut:
            erreurs["date_fin"] = (
                "La date de fin doit être postérieure à la date de début."
            )
        if self.calendrier_id and self.date_debut and self.date_fin:
            if (
                self.date_debut < self.calendrier.date_debut
                or self.date_fin > self.calendrier.date_fin
            ):
                erreurs["date_debut"] = (
                    "La période doit rester comprise dans le calendrier associé."
                )
        if erreurs:
            raise ValidationError(erreurs)

    def __str__(self):
        return (
            f"{self.get_nom_display()} "
            f"({self.date_debut:%d/%m/%Y} – {self.date_fin:%d/%m/%Y})"
        )


class CelebrationLiturgique(models.Model):
    class Type(models.TextChoices):
        DIMANCHE = "DIMANCHE", "Dimanche"
        SOLENNITE = "SOLENNITE", "Solennité"
        FETE = "FETE", "Fête"
        MEMOIRE_OBLIGATOIRE = "MEMOIRE_OBLIGATOIRE", "Mémoire obligatoire"
        MEMOIRE_FACULTATIVE = "MEMOIRE_FACULTATIVE", "Mémoire facultative"
        FERIAL = "FERIAL", "Férial"

    class Rang(models.TextChoices):
        SOLENNITE = "SOLENNITE", "Solennité"
        FETE = "FETE", "Fête"
        MEMOIRE = "MEMOIRE", "Mémoire"
        FERIE = "FERIE", "Férie"

    class Cycle(models.TextChoices):
        A = "A", "Année A"
        B = "B", "Année B"
        C = "C", "Année C"
        I = "I", "Cycle I"
        II = "II", "Cycle II"

    calendrier = models.ForeignKey(
        CalendrierLiturgique,
        on_delete=models.CASCADE,
        related_name="celebrations",
    )
    temps_liturgique = models.ForeignKey(
        TempsLiturgique,
        on_delete=models.PROTECT,
        related_name="celebrations",
    )
    nom = models.CharField(max_length=200)
    date = models.DateField(unique=True, db_index=True)
    type_celebration = models.CharField(max_length=25, choices=Type.choices)
    rang_liturgique = models.CharField(
        max_length=15,
        choices=Rang.choices,
        default=Rang.FERIE,
    )
    couleur_liturgique = models.CharField(
        max_length=10,
        choices=CouleurLiturgique.choices,
    )
    cycle = models.CharField(max_length=2, choices=Cycle.choices)
    source_url = models.URLField(
        max_length=500,
        blank=True,
        verbose_name="lien vers le texte officiel",
    )

    class Meta:
        ordering = ("date",)
        verbose_name = "célébration liturgique"
        verbose_name_plural = "célébrations liturgiques"

    def clean(self):
        super().clean()
        erreurs = {}
        if self.calendrier_id and self.date and not (
            self.calendrier.date_debut <= self.date <= self.calendrier.date_fin
        ):
            erreurs["date"] = (
                "La date doit être comprise dans le calendrier liturgique."
            )
        if self.temps_liturgique_id:
            if (
                self.calendrier_id
                and self.temps_liturgique.calendrier_id != self.calendrier_id
            ):
                erreurs["temps_liturgique"] = (
                    "Le temps liturgique doit appartenir au même calendrier."
                )
            if self.date and not (
                self.temps_liturgique.date_debut
                <= self.date
                <= self.temps_liturgique.date_fin
            ):
                erreurs["date"] = (
                    "La date doit être comprise dans le temps liturgique choisi."
                )
        if erreurs:
            raise ValidationError(erreurs)

    def __str__(self):
        return f"{self.date:%d/%m/%Y} — {self.nom}"


class LectureLiturgique(models.Model):
    class Type(models.TextChoices):
        PREMIERE_LECTURE = "PREMIERE_LECTURE", "Première lecture"
        PSAUME = "PSAUME", "Psaume responsorial"
        DEUXIEME_LECTURE = "DEUXIEME_LECTURE", "Deuxième lecture"
        ACCLAMATION = "ACCLAMATION", "Acclamation"
        EVANGILE = "EVANGILE", "Évangile"

    class Variante(models.TextChoices):
        STANDARD = "STANDARD", "Standard"
        LONGUE = "LONGUE", "Forme longue"
        BREVE = "BREVE", "Forme brève"

    celebration = models.ForeignKey(
        CelebrationLiturgique,
        on_delete=models.CASCADE,
        related_name="lectures",
    )
    type_lecture = models.CharField(max_length=20, choices=Type.choices)
    variante = models.CharField(
        max_length=10,
        choices=Variante.choices,
        default=Variante.STANDARD,
    )
    titre = models.CharField(max_length=300, blank=True)
    livre_biblique = models.CharField(max_length=100)
    chapitre = models.CharField(max_length=30, blank=True)
    versets = models.CharField(max_length=80, blank=True)
    reference_biblique = models.CharField(max_length=150)
    texte_lecture = models.TextField(blank=True)
    ordre = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1)]
    )

    class Meta:
        ordering = ("celebration__date", "ordre")
        constraints = [
            models.UniqueConstraint(
                fields=("celebration", "type_lecture", "variante"),
                name="unique_variante_lecture_par_celebration",
            ),
            models.UniqueConstraint(
                fields=("celebration", "ordre"),
                name="unique_ordre_lecture_par_celebration",
            ),
        ]
        verbose_name = "lecture liturgique"
        verbose_name_plural = "lectures liturgiques"

    def __str__(self):
        variante = (
            f" · {self.get_variante_display()}"
            if self.variante != self.Variante.STANDARD
            else ""
        )
        return f"{self.get_type_lecture_display()}{variante} — {self.reference_biblique}"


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

    class Statut(models.TextChoices):
        BROUILLON = "BROUILLON", "Brouillon"
        VALIDEE = "VALIDEE", "Validée"
        PUBLIEE = "PUBLIEE", "Publiée"
        ANNULEE = "ANNULEE", "Annulée"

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
    celebration_liturgique = models.ForeignKey(
        CelebrationLiturgique,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="programmes_messe",
    )
    lectures_chargees_automatiquement = models.BooleanField(default=False)
    statut = models.CharField(
        max_length=10,
        choices=Statut.choices,
        default=Statut.BROUILLON,
    )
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

    @property
    def lectures_liturgiques(self):
        if not self.celebration_liturgique_id:
            return LectureLiturgique.objects.none()
        return self.celebration_liturgique.lectures.all()

    @property
    def lectures_resume_calendrier(self):
        """Première lecture et Évangile pour les cartes compactes."""
        if not self.celebration_liturgique_id:
            return ()
        types_resume = {
            LectureLiturgique.Type.PREMIERE_LECTURE,
            LectureLiturgique.Type.EVANGILE,
        }
        return tuple(
            lecture
            for lecture in self.celebration_liturgique.lectures.all()
            if lecture.type_lecture in types_resume
        )

    def lectures_pour_role(self, role_liturgique):
        """Retourne toutes les variantes compatibles avec un poste."""
        if not self.celebration_liturgique_id:
            return LectureLiturgique.objects.none()
        types_par_role = {
            "LECTEUR_UNIQUE": LectureLiturgique.Type.PREMIERE_LECTURE,
            "PREMIERE_LECTURE": LectureLiturgique.Type.PREMIERE_LECTURE,
            "DEUXIEME_LECTURE": LectureLiturgique.Type.DEUXIEME_LECTURE,
            "PSAUME": LectureLiturgique.Type.PSAUME,
        }
        type_lecture = types_par_role.get(role_liturgique)
        if type_lecture is None:
            return LectureLiturgique.objects.none()
        return self.celebration_liturgique.lectures.filter(
            type_lecture=type_lecture
        ).order_by(
            models.Case(
                models.When(
                    variante=LectureLiturgique.Variante.STANDARD,
                    then=0,
                ),
                models.When(
                    variante=LectureLiturgique.Variante.LONGUE,
                    then=1,
                ),
                models.When(
                    variante=LectureLiturgique.Variante.BREVE,
                    then=2,
                ),
                default=3,
                output_field=models.IntegerField(),
            ),
            "ordre",
        )

    def lecture_pour_role(self, role_liturgique, variante=None):
        """Retourne la variante demandée ou la lecture par défaut du poste."""
        lectures = self.lectures_pour_role(role_liturgique)
        if variante is not None:
            lectures = lectures.filter(variante=variante)
        return lectures.first()

    def _synchroniser_celebration_liturgique(self):
        celebration = None
        if self.date_messe:
            celebration = CelebrationLiturgique.objects.filter(
                date=self.date_messe
            ).first()
        self.celebration_liturgique = celebration
        self.lectures_chargees_automatiquement = celebration is not None
        return celebration

    def charger_lectures_automatiquement(self, enregistrer=True):
        """Associe la célébration correspondant à la date de la messe."""
        self._synchroniser_celebration_liturgique()
        if enregistrer and self.pk:
            self.save(
                update_fields=[
                    "celebration_liturgique",
                    "lectures_chargees_automatiquement",
                    "updated_at",
                ]
            )
        return self.lectures_liturgiques

    def clean(self):
        super().clean()
        self.appliquer_nombre_lecteurs()

    def save(self, *args, **kwargs):
        self.appliquer_nombre_lecteurs()
        self._synchroniser_celebration_liturgique()
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = set(kwargs["update_fields"]) | {
                "nombre_lecteurs_requis",
                "celebration_liturgique",
                "lectures_chargees_automatiquement",
            }
        super().save(*args, **kwargs)


class Affectation(models.Model):

    ROLE = [
        ('LECTEUR_UNIQUE', 'Lecteur unique'),
        ('ANNONCIATEUR', 'Annonciateur'),
        ('PREMIERE_LECTURE', 'Première lecture'),
        ('DEUXIEME_LECTURE', 'Deuxième lecture'),
        ('PSAUME', 'Psaume'),
        ('PRIERE_UNIVERSELLE', 'Prière universelle'),
        ('COMMENTAIRE', 'Commentaire'),
        ('ANNONCES', 'Annonces'),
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

    lecture_liturgique = models.ForeignKey(
        LectureLiturgique,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="affectations",
    )

    ordre = models.PositiveSmallIntegerField(default=1)

    confirme = models.BooleanField(default=False)
    confirme_le = models.DateTimeField(null=True, blank=True, editable=False)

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
            models.UniqueConstraint(
                fields=["messe", "lecture_liturgique"],
                condition=Q(lecture_liturgique__isnull=False),
                name="unique_lecture_liturgique_par_messe",
            ),
        ]

    def clean(self):
        super().clean()
        if (
            self.lecture_liturgique_id
            and self.messe_id
            and self.messe.celebration_liturgique_id
            != self.lecture_liturgique.celebration_id
        ):
            raise ValidationError(
                {
                    "lecture_liturgique": (
                        "Cette lecture n’appartient pas à la célébration "
                        "associée à la messe."
                    )
                }
            )
        if self.lecture_liturgique_id:
            roles_compatibles = {
                LectureLiturgique.Type.PREMIERE_LECTURE: {
                    "LECTEUR_UNIQUE",
                    "PREMIERE_LECTURE",
                },
                LectureLiturgique.Type.DEUXIEME_LECTURE: {
                    "DEUXIEME_LECTURE",
                },
                LectureLiturgique.Type.PSAUME: {"PSAUME"},
            }
            roles_autorises = roles_compatibles.get(
                self.lecture_liturgique.type_lecture
            )
            if roles_autorises is None:
                raise ValidationError(
                    {
                        "lecture_liturgique": (
                            "Ce type de lecture n’est pas affecté à un "
                            "lecteur dans le système."
                        )
                    }
                )
            if self.role_liturgique not in roles_autorises:
                raise ValidationError(
                    {
                        "role_liturgique": (
                            "Le rôle ne correspond pas à la lecture choisie."
                        )
                    }
                )

    def __str__(self):
        return f"{self.messe} - {self.lecteur} ({self.role_liturgique}, poste {self.ordre})"


class RappelAffectation(models.Model):
    """Trace un rappel afin qu'une échéance ne soit jamais envoyée deux fois."""

    class Type(models.TextChoices):
        UN_JOUR = "J_1", "Un jour avant"
        TROIS_HEURES = "H_3", "Trois heures avant"

    affectation = models.ForeignKey(
        Affectation,
        on_delete=models.CASCADE,
        related_name="rappels",
    )
    type_rappel = models.CharField(max_length=3, choices=Type.choices)
    notification = models.ForeignKey(
        "notifications.Notification",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rappels_messe",
    )
    email_envoye = models.BooleanField(default=False)
    envoye_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["affectation", "type_rappel"],
                name="unique_rappel_par_affectation_et_echeance",
            ),
        ]
        ordering = ("-envoye_le",)
        verbose_name = "rappel d'affectation"
        verbose_name_plural = "rappels d'affectation"

    def __str__(self):
        return f"{self.get_type_rappel_display()} — {self.affectation}"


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
        CONFIRMATION = "CONFIRMATION", "Confirmation du lecteur"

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
