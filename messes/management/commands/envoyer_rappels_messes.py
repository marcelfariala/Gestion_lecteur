"""Commande destinée au planificateur périodique des rappels de messes."""

from django.core.management.base import BaseCommand

from messes.rappels import traiter_rappels_messes


class Command(BaseCommand):
    help = (
        "Envoie les rappels J-1 et H-3 des affectations publiées et confirmées."
    )

    def handle(self, *args, **options):
        bilan = traiter_rappels_messes()
        self.stdout.write(
            self.style.SUCCESS(
                "Rappels traités : "
                f"{bilan['total']} envoyé(s) "
                f"(J-1 : {bilan['J_1']}, H-3 : {bilan['H_3']})."
            )
        )
