"""Précharge le calendrier liturgique avec l'API officielle AELF."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from messes.aelf import synchroniser_programmes_aelf


class Command(BaseCommand):
    help = "Précharge les références AELF de chaque jour de la période."

    def add_arguments(self, parser):
        parser.add_argument(
            "--jours",
            type=int,
            default=90,
            help="Nombre de jours futurs à synchroniser (90 par défaut).",
        )
        parser.add_argument(
            "--zone",
            default=None,
            help="Zone AELF ; la zone configurée est utilisée par défaut.",
        )

    def handle(self, *args, **options):
        jours = options["jours"]
        if jours < 0 or jours > 366:
            self.stderr.write("Le nombre de jours doit être compris entre 0 et 366.")
            return
        debut = timezone.localdate()
        bilan = synchroniser_programmes_aelf(
            date_debut=debut,
            date_fin=debut + timedelta(days=jours),
            zone=options["zone"],
        )
        for date_messe, erreur in bilan["erreurs"]:
            self.stderr.write(f"{date_messe:%d/%m/%Y} : {erreur}")
        self.stdout.write(
            self.style.SUCCESS(
                f"Dates synchronisées : {bilan['dates']} ; "
                f"déjà présentes : {bilan['ignorees']} ; "
                f"erreurs : {len(bilan['erreurs'])}."
            )
        )
