# Pipeline radars pédagogiques — Corbeil-Essonnes

Transforme l'export brut des radars (1 ligne par radar et par quart d'heure) en **tables propres** prêtes pour le dashboard.

> ⚠️ Tant que `SOURCE_DONNEES = "simulee"` dans `config.py`, les sorties sont calculées sur les **données simulées** d'Arthur (`../radars_sim/`). Ne pas les présenter comme des résultats.

## Lancer

```bash
# environnement : M2DS/venv (uv)  ->  pandas, numpy, scipy (+ matplotlib/jupyter pour le guide)
cd pipeline
../../venv/.venv/bin/python run_pipeline.py                 # chemins définis dans config.py
../../venv/.venv/bin/python run_pipeline.py --export vrai_export.xlsx --out output_reel
../../venv/.venv/bin/python -m pytest -q                    # 15 tests
```

Durée : environ 2 s. Les sorties sont écrites dans `output/`.

## Ce que fait la pipeline

```
export brut ─► 1. lecture ─► 2. nettoyage ─► 3. enrichissement ─► 4. indicateurs ─► 5. export ─► output/*.csv
 (CSV/Excel)   renommage     doublons,        site, limite,        V85, taux de       CSV + metadata.json
               des colonnes  aberrations,     phase avant/après,   dépassement,       + rapport_qualite.md
               (config.py)   intervalles      calendrier, météo    effet corrigé
                             manquants → 0,                        par le témoin
                             jours de panne
```

| Étape | Fichier | Points importants |
|---|---|---|
| Lecture | `radars_pipeline/lecture.py` | Colonnes renommées via `MAPPING_COLONNES` ; classes de vitesse détectées automatiquement (`nb_30_40`…). `agreger_passages()` convertit des passages individuels si la mairie les fournit. |
| Nettoyage | `radars_pipeline/nettoyage.py` | Doublons, vitesses aberrantes, total ≠ somme des classes (les classes font foi). **Les quarts d'heure sans véhicule, absents de l'export, sont recréés à 0.** Un jour est écarté s'il a < 30 % du volume habituel ou un trou > 2 h entre 6 h et 22 h. |
| Enrichissement | `radars_pipeline/enrichissement.py` | Limite, phase avant/après, semaine depuis l'activation, semaine / week-end, période de la journée, vacances, jours fériés, pluie. |
| Indicateurs | `radars_pipeline/indicateurs.py` | V50 / V85 / taux de dépassement **estimés depuis les classes** (spline monotone sur la répartition cumulée). Effet corrigé par le témoin (différence de différences) avec IC 95 %. |
| Export | `radars_pipeline/export.py` | CSV (séparateur réglable), `metadata.json`, `rapport_qualite.md`. |

## Tables produites (`output/`)

Le détail des colonnes est dans [DICTIONNAIRE.md](DICTIONNAIRE.md), et un exemple commenté de lecture et de graphiques dans [exemple_nathan/guide_dashboard.ipynb](exemple_nathan/guide_dashboard.ipynb).

| Table | Grain | Pour |
|---|---|---|
| `effet_corrige_temoin` | radar × indicateur | chiffres clés, effet + IC |
| `synthese_avant_apres` | radar × indicateur | tableau récapitulatif |
| `indicateurs_jour` | radar × jour | courbes dans le temps |
| `effet_dans_le_temps` | radar × semaine | effet de nouveauté |
| `profil_horaire` | radar × phase × type de jour × heure | journée type |
| `distribution_vitesses` | radar × phase × classe | histogrammes |
| `etat_parc` | radar (les 10, y compris HS) | état du parc |
| `qualite_donnees` | radar × jour | fiabilité, jours écartés |
| `mesures_15min` | radar × 15 min | table détaillée enrichie |

## Quand les vraies données arrivent

1. Déposer l'export et compléter `sites.csv` (limites, dates d'activation, coordonnées GPS).
2. Dans `config.py` : chemins, `MAPPING_COLONNES` (noms de colonnes de l'export Evolis), `SEPARATEUR_ENTREE`, `FORMAT_HORODATAGE`, `PAS_MINUTES`, `SOURCE_DONNEES = "reelle"`. Si les classes de vitesse ne s'appellent pas `nb_<min>_<max>`, ajouter leur renommage dans `MAPPING_COLONNES`.
3. Relancer `run_pipeline.py`, puis lire `output/rapport_qualite.md`.

Le test `test_export_au_format_different` vérifie déjà qu'un export avec d'autres noms de colonnes, un séparateur `;`, des dates `jj/mm/aaaa`, des doublons et un jour de panne passe correctement.

## Validation et limites

Les données simulées contiennent les vitesses exactes de chaque véhicule : on peut donc vérifier les estimations de la pipeline (calculées, elles, à partir des classes de 10 km/h).

| Indicateur journalier | Écart moyen à la vraie valeur |
|---|---|
| nb de véhicules, vitesse moyenne, vitesse max | exact (< 0,01) |
| V50 | 0,35 km/h |
| V85 | 0,44 km/h (biais +0,3) |
| taux de dépassement | 1,1 point (biais +1,1) |

- Une interpolation linéaire simple dans les classes donnait un biais de +1,2 km/h sur la V85, d'où le choix de la spline monotone.
- **Demander à la mairie des classes de 5 km/h, ou les passages individuels**, améliorerait la précision.
- Le radar ne mesure qu'**un sens** de circulation.
- L'effet corrigé repose sur l'hypothèse que, sans afficheur, radars et témoin auraient évolué de la même façon. **T01 est fictif** : il faut un vrai point de comptage sans afficheur pour que la correction ait un sens sur les vraies données.
- Hypothèses à vérifier dans `config.py` : dates des vacances, jours fériés, seuils de validité des jours.
