import io
import json
from datetime import date
from unittest.mock import patch

from django.test import TestCase, override_settings

from candidats.models import Candidat
from comptes.models import Utilisateur
from lecteurs.models import Lecteur

from .aelf import (
    ErreurSynchronisationAelf,
    synchroniser_date_aelf,
    synchroniser_programmes_aelf,
)
from .models import Affectation, CelebrationLiturgique, LectureLiturgique, Messe


REPONSE_AELF = {
    "informations": {
        "date": "2026-08-18",
        "zone": "romain",
        "couleur": "vert",
        "annee": "Paire",
        "temps_liturgique": "ordinaire",
        "jour": "mardi",
        "jour_liturgique_nom": "de la férie",
        "degre": "",
        "ligne1": "mardi, 20ème Semaine du Temps Ordinaire",
    },
    "messes": [
        {
            "nom": "Messe du jour",
            "lectures": [
                {
                    "type": "lecture_1",
                    "ref": "Ez 28, 1-10",
                    "intro_lue": "Lecture du livre du prophète Ézékiel",
                    "contenu": "Texte non conservé dans l'application.",
                },
                {
                    "type": "cantique",
                    "ref": "Dt 32, 26-27ab, 27cd.28, 30, 35cd-36ab",
                    "intro_lue": "",
                },
                {
                    "type": "evangile",
                    "ref": "Mt 19, 23-30",
                    "intro_lue": "Évangile de Jésus Christ selon saint Matthieu",
                    "ref_verset": "2 Co 8, 9",
                },
            ],
        }
    ],
}


class ReponseJson(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


@override_settings(
    AELF_API_BASE_URL="https://api.aelf.test/v1",
    AELF_API_ZONE="romain",
    AELF_API_TIMEOUT=2,
)
class SynchronisationAelfTests(TestCase):
    def creer_lecteur(self, indice):
        utilisateur = Utilisateur.objects.create_user(
            username=f"lecteur-aelf-{indice}",
            password="MotDePasseTest!2026",
        )
        candidat = Candidat.objects.create(
            nom=f"Lecteur{indice}",
            post_nom="AELF",
            prenom="Test",
            sexe="M",
            date_naissance="1990-01-01",
            lieu_naissance="Kinshasa",
            profession="Lecteur",
            adresse="Kinshasa",
            telephone=f"0810000{indice:03d}",
            numero_bapteme=f"BAP-AELF-{indice}",
            statut="ADMIS",
            utilisateur=utilisateur,
        )
        return Lecteur.objects.create(
            candidat=candidat,
            utilisateur=utilisateur,
            numero_lecteur=f"LECT-AELF-{indice}",
            date_admission="2025-01-01",
            date_integration="2025-01-01",
            niveau="CONFIRME",
            statut="ACTIF",
        )

    @patch("messes.aelf.urlopen")
    def test_tous_les_lecteurs_des_messes_de_la_date_recoivent_la_reference(
        self,
        ouvrir_mock,
    ):
        ouvrir_mock.return_value = ReponseJson(
            json.dumps(REPONSE_AELF).encode("utf-8"),
        )
        lecteurs = [self.creer_lecteur(1), self.creer_lecteur(2)]
        messes = [
            Messe.objects.create(
                type_messe=Messe.Type.SEMAINE,
                date_messe="2026-08-18",
                heure_debut=heure,
                heure_fin=fin,
            )
            for heure, fin in (("06:00", "06:40"), ("18:00", "18:40"))
        ]
        affectations = [
            Affectation.objects.create(
                messe=messe,
                lecteur=lecteur,
                role_liturgique="LECTEUR_UNIQUE",
                confirme=True,
            )
            for messe, lecteur in zip(messes, lecteurs)
        ]

        celebration = synchroniser_date_aelf(date(2026, 8, 18))

        self.assertEqual(celebration.date, date(2026, 8, 18))
        for messe, affectation in zip(messes, affectations):
            messe.refresh_from_db()
            affectation.refresh_from_db()
            self.assertEqual(messe.celebration_liturgique, celebration)
            self.assertEqual(
                affectation.lecture_liturgique.reference_biblique,
                "Ez 28, 1-10",
            )
            self.assertTrue(affectation.confirme)

    @patch("messes.aelf.urlopen")
    def test_references_sont_enregistrees_sans_copier_les_textes(
        self,
        ouvrir_mock,
    ):
        ouvrir_mock.return_value = ReponseJson(
            json.dumps(REPONSE_AELF).encode("utf-8"),
        )

        synchroniser_date_aelf(date(2026, 8, 18))

        references = set(
            LectureLiturgique.objects.values_list("reference_biblique", flat=True)
        )
        self.assertIn("Ez 28, 1-10", references)
        self.assertIn("Mt 19, 23-30", references)
        self.assertFalse(
            LectureLiturgique.objects.exclude(texte_lecture="").exists()
        )

    def test_nouvelle_affectation_recoit_la_lecture_deja_chargee(self):
        lecteur = self.creer_lecteur(3)
        celebration = CelebrationLiturgique.objects.none()
        with patch("messes.aelf.urlopen") as ouvrir_mock:
            ouvrir_mock.return_value = ReponseJson(
                json.dumps(REPONSE_AELF).encode("utf-8"),
            )
            celebration = synchroniser_date_aelf(date(2026, 8, 18))
        messe = Messe.objects.create(
            type_messe=Messe.Type.SEMAINE,
            date_messe="2026-08-18",
            heure_debut="06:00",
            heure_fin="06:40",
        )

        affectation = Affectation.objects.create(
            messe=messe,
            lecteur=lecteur,
            role_liturgique="LECTEUR_UNIQUE",
        )
        affectation.refresh_from_db()

        self.assertEqual(messe.celebration_liturgique, celebration)
        self.assertEqual(
            affectation.lecture_liturgique.reference_biblique,
            "Ez 28, 1-10",
        )

    @patch("messes.aelf.urlopen")
    def test_resynchronisation_accepte_une_nouvelle_deuxieme_lecture(
        self,
        ouvrir_mock,
    ):
        ouvrir_mock.return_value = ReponseJson(
            json.dumps(REPONSE_AELF).encode("utf-8"),
        )
        synchroniser_date_aelf(date(2026, 8, 18))

        donnees_modifiees = json.loads(json.dumps(REPONSE_AELF))
        donnees_modifiees["messes"][0]["lectures"].insert(
            2,
            {
                "type": "lecture_2",
                "ref": "Référence de test",
                "intro_lue": "Deuxième lecture de test",
            },
        )
        ouvrir_mock.return_value = ReponseJson(
            json.dumps(donnees_modifiees).encode("utf-8"),
        )

        synchroniser_date_aelf(date(2026, 8, 18))

        lectures = LectureLiturgique.objects.order_by("ordre")
        self.assertEqual(lectures.count(), 5)
        self.assertEqual(
            lectures.get(type_lecture=LectureLiturgique.Type.DEUXIEME_LECTURE).ordre,
            3,
        )

    @patch("messes.aelf.urlopen")
    def test_plusieurs_formulaires_sans_messe_du_jour_sont_refuses(
        self,
        ouvrir_mock,
    ):
        donnees = dict(REPONSE_AELF)
        donnees["messes"] = [
            {"nom": "Messe de la nuit", "lectures": [{"type": "evangile"}]},
            {"nom": "Messe de l'aurore", "lectures": [{"type": "evangile"}]},
        ]
        ouvrir_mock.return_value = ReponseJson(json.dumps(donnees).encode("utf-8"))

        with self.assertRaisesMessage(
            ErreurSynchronisationAelf,
            "Plusieurs formulaires",
        ):
            synchroniser_date_aelf(date(2026, 12, 25))

    @patch("messes.aelf.urlopen")
    def test_formes_longue_et_breve_sont_conservees(self, ouvrir_mock):
        donnees = json.loads(json.dumps(REPONSE_AELF))
        donnees["messes"][0]["lectures"][0]["titre"] = "Forme longue"
        donnees["messes"][0]["lectures"].insert(
            1,
            {
                "type": "lecture_1",
                "ref": "Ez 28, 1-5",
                "titre": "Forme brève",
                "intro_lue": "Lecture brève du livre du prophète Ézékiel",
            },
        )
        ouvrir_mock.return_value = ReponseJson(
            json.dumps(donnees).encode("utf-8"),
        )

        celebration = synchroniser_date_aelf(date(2026, 8, 18))

        premieres_lectures = celebration.lectures.filter(
            type_lecture=LectureLiturgique.Type.PREMIERE_LECTURE,
        )
        self.assertEqual(premieres_lectures.count(), 2)
        self.assertEqual(
            premieres_lectures.get(
                variante=LectureLiturgique.Variante.LONGUE,
            ).reference_biblique,
            "Ez 28, 1-10",
        )
        self.assertEqual(
            premieres_lectures.get(
                variante=LectureLiturgique.Variante.BREVE,
            ).titre,
            "Forme brève",
        )
        self.assertEqual(
            celebration.source_url,
            "https://www.aelf.org/2026-08-18/romain/messe",
        )

    @patch("messes.aelf.synchroniser_date_aelf")
    def test_prechargement_parcourt_tous_les_jours_sans_messe(
        self,
        synchroniser_mock,
    ):
        bilan = synchroniser_programmes_aelf(
            date_debut=date(2026, 9, 1),
            date_fin=date(2026, 9, 3),
        )

        self.assertEqual(synchroniser_mock.call_count, 3)
        self.assertEqual(bilan["dates"], 3)
        self.assertEqual(bilan["ignorees"], 0)

    @patch("messes.aelf.urlopen")
    def test_fete_sans_temps_reutilise_la_saison_du_jour_voisin(
        self,
        ouvrir_mock,
    ):
        donnees_veille = json.loads(json.dumps(REPONSE_AELF))
        donnees_veille["informations"]["date"] = "2026-08-14"
        ouvrir_mock.return_value = ReponseJson(
            json.dumps(donnees_veille).encode("utf-8"),
        )
        veille = synchroniser_date_aelf(date(2026, 8, 14))

        donnees_fete = json.loads(json.dumps(REPONSE_AELF))
        donnees_fete["informations"]["date"] = "2026-08-15"
        donnees_fete["informations"]["temps_liturgique"] = None
        donnees_fete["informations"]["ligne1"] = (
            "Assomption de la Vierge Marie"
        )
        ouvrir_mock.return_value = ReponseJson(
            json.dumps(donnees_fete).encode("utf-8"),
        )

        fete = synchroniser_date_aelf(date(2026, 8, 15))

        self.assertEqual(fete.temps_liturgique.nom, veille.temps_liturgique.nom)
