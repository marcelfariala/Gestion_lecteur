from django.db import models
from django.contrib.auth.models import AbstractUser, UserManager
from django.core.exceptions import ValidationError


class UtilisateurManager(UserManager):
    """Conserve les e-mails facultatifs à NULL pour respecter l'unicité."""

    def _create_user(self, username, email=None, password=None, **extra_fields):
        utilisateur = self._create_user_object(
            username,
            email,
            password,
            **extra_fields,
        )
        if not email:
            utilisateur.email = None
        utilisateur.save(using=self._db)
        return utilisateur


class Role(models.Model):
    class Nom(models.TextChoices):
        PRESIDENT = "Président", "Président"
        VICE_PRESIDENT = "Vice-président", "Vice-président"
        SECRETAIRE = "Secrétaire", "Secrétaire"
        TRESORIER = "Trésorier", "Trésorier"
        FORMATEUR = "Formateur", "Formateur"
        DISCIPLINAIRE = "Disciplinaire", "Disciplinaire"
        LECTEUR = "Lecteur", "Lecteur"

    nom_role = models.CharField(
        max_length=50,
        unique=True,
        choices=Nom.choices,
    )
    description = models.TextField(blank=True, null=True)

    def __str__(self):
        return self.nom_role

class Utilisateur(AbstractUser):

    SEXE = (
        ('M', 'Masculin'),
        ('F', 'Féminin'),
    )

    role = models.ForeignKey(
        Role,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="rôle principal",
    )

    fonction = models.OneToOneField(
        Role,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="titulaire",
        verbose_name="fonction de responsabilité",
        help_text=(
            "Fonction supplémentaire exercée dans la commission, "
            "sans remplacer le rôle principal du compte."
        ),
    )

    email = models.EmailField(
        "adresse e-mail",
        unique=True,
        blank=True,
        null=True,
    )

    post_nom = models.CharField(max_length=50, blank=True)
    sexe = models.CharField(max_length=1, choices=SEXE, blank=True)
    telephone = models.CharField(max_length=20, blank=True)
    adresse = models.CharField(max_length=150, blank=True)
    photo = models.ImageField(upload_to='photos/', blank=True, null=True)
    actif = models.BooleanField(default=True)

    objects = UtilisateurManager()

    @property
    def fonction_active(self):
        """Retourne la responsabilité prioritaire, sinon le rôle principal."""
        return self.fonction or self.role

    @property
    def nom_fonction_active(self):
        fonction = self.fonction_active
        return fonction.nom_role if fonction else "Administration"

    def clean(self):
        super().clean()
        if (
            self.fonction_id
            and self.fonction.nom_role == Role.Nom.LECTEUR
        ):
            raise ValidationError({
                "fonction": (
                    "Lecteur est un rôle principal et ne peut pas être "
                    "attribué comme fonction de responsabilité."
                ),
            })

    def __str__(self):
        return f"{self.first_name} {self.last_name}"
