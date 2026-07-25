from django.db import models


class Evaluation(models.Model):

    DECISION = [
        ('ADMIS', 'Admis'),
        ('RENFORCER', 'À renforcer'),
        ('REFUSE', 'Refusé'),
    ]

    candidat = models.ForeignKey('candidats.Candidat', on_delete=models.CASCADE)

    formation = models.ForeignKey('formations.Formation', on_delete=models.CASCADE)

    evaluateur = models.ForeignKey(
        'comptes.Utilisateur',
        on_delete=models.SET_NULL,
        null=True
    )

    date_evaluation = models.DateField()

    lecture = models.PositiveSmallIntegerField()

    diction = models.PositiveSmallIntegerField()

    voix = models.PositiveSmallIntegerField()

    comprehension = models.PositiveSmallIntegerField()

    comportement = models.PositiveSmallIntegerField()

    ponctualite = models.PositiveSmallIntegerField()

    moyenne = models.DecimalField(max_digits=4, decimal_places=2)

    decision = models.CharField(
        max_length=20,
        choices=DECISION
    )

    observation = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.candidat} - {self.decision}"