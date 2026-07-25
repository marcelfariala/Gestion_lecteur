from django.db import models


class Notification(models.Model):

    utilisateur = models.ForeignKey(
        'comptes.Utilisateur',
        on_delete=models.CASCADE
    )

    titre = models.CharField(max_length=150)

    message = models.TextField()

    lu = models.BooleanField(default=False)

    date_notification = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.titre
