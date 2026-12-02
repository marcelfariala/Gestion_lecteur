"""Commande d’importation contrôlée du calendrier liturgique."""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from messes.importation_liturgique import (
    ErreurImportationLiturgique,
    charger_fichier_liturgique,
    importer_calendriers_liturgiques,
)


class Command(BaseCommand):
    help = (
        "Importe un calendrier liturgique fiable depuis un fichier JSON ou CSV."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "fichier",
            help="Chemin du fichier .json ou .csv à importer.",
        )
        parser.add_argument(
            "--source",
            help=(
                "Nom de l’organisme ou de la publication source. "
                "Obligatoire pour le CSV et prioritaire sur le JSON."
            ),
        )
        parser.add_argument(
            "--reference-source",
            default="",
            help="Adresse web permettant de vérifier la source.",
        )
        parser.add_argument(
            "--simulation",
            action="store_true",
            help=(
                "Valide tout le fichier et affiche le bilan sans conserver "
                "aucune donnée."
            ),
        )

    def handle(self, *args, **options):
        chemin = Path(options["fichier"]).expanduser()
        try:
            donnees, empreinte = charger_fichier_liturgique(chemin)
            meta_source = donnees.get("source") or {}
            source = options.get("source") or meta_source.get("nom")
            reference = (
                options.get("reference_source")
                or meta_source.get("reference")
                or ""
            )
            statistiques = importer_calendriers_liturgiques(
                donnees,
                source_donnees=source,
                reference_source=reference,
                empreinte_source=empreinte,
                simulation=options["simulation"],
            )
        except (ErreurImportationLiturgique, OSError) as erreur:
            raise CommandError(str(erreur)) from erreur

        mode = (
            "Simulation réussie — aucune donnée conservée"
            if options["simulation"]
            else "Importation réussie"
        )
        self.stdout.write(self.style.SUCCESS(mode))
        libelles = {
            "calendrierliturgique": "Calendriers",
            "tempsliturgique": "Temps liturgiques",
            "celebrationliturgique": "Célébrations",
            "lectureliturgique": "Lectures",
        }
        for modele, libelle in libelles.items():
            crees = statistiques[f"{modele}_crees"]
            mis_a_jour = statistiques[f"{modele}_mis_a_jour"]
            self.stdout.write(
                f"{libelle} : {crees} créé(s), "
                f"{mis_a_jour} mis à jour."
            )
        self.stdout.write(f"Empreinte SHA-256 : {empreinte}")
