# Format d’importation du calendrier liturgique

La commande n’effectue aucun téléchargement et n’invente aucune lecture. Le
responsable doit utiliser un fichier provenant d’une publication liturgique
vérifiable.

## Commandes

Validation complète sans conserver les données :

```powershell
python manage.py importer_calendrier_liturgique calendrier.json --simulation
```

Importation JSON :

```powershell
python manage.py importer_calendrier_liturgique calendrier.json
```

Importation CSV :

```powershell
python manage.py importer_calendrier_liturgique calendrier.csv `
  --source "Nom de la publication" `
  --reference-source "https://adresse-de-la-source.example"
```

L’importation est transactionnelle : une seule erreur annule tout le fichier.
Réimporter le même fichier met à jour les éléments identifiés par année, date
et type de lecture, sans créer de doublons.

## Structure JSON

Le document principal contient :

- `source` : objet contenant `nom` et facultativement `reference`;
- `calendriers` : liste des calendriers.

Chaque calendrier contient :

- `annee_civile`, `date_debut`, `date_fin`;
- `cycle_dimanche` (`A`, `B` ou `C`), facultatif;
- `cycle_semaine` (`I` ou `II`), facultatif;
- `statut` (`BROUILLON`, `ACTIF` ou `ARCHIVE`);
- `temps_liturgiques`.

Chaque temps contient :

- `nom` : `AVENT`, `NOEL`, `TEMPS_ORDINAIRE`, `CAREME`,
  `TRIDUUM_PASCAL` ou `TEMPS_PASCAL`;
- `couleur_liturgique`;
- `date_debut`, `date_fin`, `description`;
- `celebrations`.

Chaque célébration contient :

- `date`, `nom`, `type_celebration`, `rang_liturgique`;
- `couleur_liturgique`, `cycle`;
- `lectures`.

Chaque lecture contient :

- `type_lecture`;
- `livre_biblique`, `chapitre`, `versets`, `reference_biblique`;
- `texte_lecture`, facultatif;
- `ordre`.

## Colonnes CSV

Chaque ligne représente une lecture. Les informations du calendrier, du temps
et de la célébration sont répétées pour toutes les lectures concernées.

Colonnes obligatoires :

`calendrier_annee`, `calendrier_date_debut`, `calendrier_date_fin`,
`temps_nom`, `temps_couleur`, `temps_date_debut`, `temps_date_fin`,
`celebration_date`, `celebration_nom`, `celebration_type`,
`celebration_rang`, `celebration_couleur`, `celebration_cycle`,
`lecture_type`, `livre_biblique`, `reference_biblique`, `ordre`.

Colonnes facultatives :

`calendrier_cycle_dimanche`, `calendrier_cycle_semaine`,
`calendrier_statut`, `temps_description`, `chapitre`, `versets`,
`texte_lecture`.

Toutes les dates utilisent le format `AAAA-MM-JJ`. Les couleurs autorisées
sont `BLANC`, `ROUGE`, `VERT`, `VIOLET`, `ROSE` et `NOIR`.
