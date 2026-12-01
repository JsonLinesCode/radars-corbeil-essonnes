# Données SIMULÉES – radars pédagogiques Corbeil-Essonnes

> ⚠️ Ces données sont fictives. Elles servent à développer le pipeline et le dashboard en attendant les vraies données de la mairie (problème d'extraction côté pôle Voirie). Il ne faut **pas** les présenter comme des résultats.

Pour régénérer : `python3 generer_donnees.py --seed 42 --out data` (pandas et numpy, environ 10 s). Toutes les hypothèses sont regroupées en tête du script, dans la section PARAMETRES.

## Scénario simulé
- **Période** : 8 semaines, du 07/09/2026 au 01/11/2026.
  - 3 semaines « avant » : radar en mode furtif, afficheur éteint. C'est la référence.
  - 5 semaines « après » : afficheur allumé à partir du **28/09/2026**.
- **Points simulés** : les 4 radars Elan Cité en service (R01 à R04), plus **T01**, un point témoin **fictif** placé sur un axe adjacent sans afficheur. T01 sert à illustrer l'indicateur de report de trafic.
- **Radars HS** (R05 à R09) : ils figurent dans `sites.csv` mais n'ont aucune donnée, comme dans la réalité. Pour les simuler quand même (scénario « tout réparé »), passer `INCLURE_HS = True`.
- **Effets modélisés** :
  - baisse de vitesse de 4 km/h au départ, qui décroît vers 1,5 km/h (effet de nouveauté, τ = 14 j) ;
  - les véhicules en excès ralentissent davantage ;
  - −3 % de volume sur les axes équipés, +3 % sur le témoin (report de trafic) ;
  - pluie (35 % des jours) : −2 km/h et −5 % de volume ;
  - week-end moins chargé, profil horaire avec pointes à 8 h et 18 h ;
  - vitesses plus élevées la nuit, congestion aux heures de pointe ;
  - environ 2 % de grands excès.

## Fichiers (dossier `data/`)
| Fichier | Grain | Usage |
|---|---|---|
| `sites.csv` | 1 ligne par radar | Référentiel : emplacement, fabricant, énergie, statut, limite, hypothèses, date d'activation. Lat/lon à compléter. |
| `passages_simules.csv.gz` | 1 ligne par véhicule (≈ 760 000) | `horodatage, radar_id, vitesse_kmh`. Donnée brute la plus fine. |
| `export_radar_15min.csv` | radar × 15 min | Format proche d'un export constructeur : `nb_vehicules, vitesse_moy, vitesse_max` et comptages par classe de vitesse (`nb_0_20` … `nb_80_plus`). **C'est probablement le format à cibler pour le pipeline.** |
| `indicateurs_journaliers.csv` | radar × jour | Indicateurs de la note d'impact : vitesse moyenne, V30, V50, V85, Vmax, taux de dépassement (> limite) et taux de dépassement important (> limite + 10), phase avant/après, pluie. |
| `synthese_avant_apres.csv` | radar × phase | Moyennes avant/après, pour le tableau récapitulatif. |
| `meteo_simulee.csv` | jour | Pluie oui/non (variable de contrôle). |

## Notes pour le pipeline et le dashboard
- Un radar pédagogique Doppler mesure les véhicules **dans un seul sens**, celui qui s'approche de l'afficheur.
- Dans l'export 15 min, les intervalles sans véhicule sont **absents** au lieu d'être à 0. Il faut les gérer côté pipeline.
- À partir de l'export par classes, la V85 se calcule par interpolation dans les classes. À partir des passages, elle se calcule directement.
- Le vrai export Evolis aura sûrement d'autres noms de colonnes ou un autre pas de temps. Prévoir une étape de mapping.

## Hypothèses à vérifier
1. **Limites de vitesse** : j'ai mis 30 km/h pour les rues et 50 km/h pour les boulevards et avenues. À corriger avec la carte des limitations jointe au mail.
2. **Volumes (TMJA par sens) et vitesses de base** : ce sont des ordres de grandeur pour la ville. Si la mairie a d'anciens comptages, il faut caler dessus.
3. **Nombre de radars** : la note d'impact parle de 8 radars dont 3 HS, alors que le mail de la mairie en liste 9 dont 5 HS (1 Elan Cité vandalisé et 4 anciens modèles). À harmoniser.
4. **Ampleur de l'effet** : la baisse de 2 à 4 km/h avec atténuation dans le temps correspond à ce qu'on lit généralement sur les radars pédagogiques. À sourcer dans le rapport.
