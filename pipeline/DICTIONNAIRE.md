# Dictionnaire des tables de sortie (`output/`)

Conventions communes :
- **Format** : CSV, séparateur `,`, décimale `.`, dates `AAAA-MM-JJ`, horodatages `AAAA-MM-JJ HH:MM:SS`. Séparateur et décimale réglables dans `config.py`.
- **Clé** : `radar_id` (R01…R09 = radars, T01 = point témoin sans afficheur). `date` relie `indicateurs_jour` et `qualite_donnees`.
- **Unités** : vitesses en km/h ; colonnes `*_pct` en pourcentage (0-100) ; écarts de taux en points de pourcentage.
- **Phase** : `avant` = afficheur éteint (mode furtif), `apres` = afficheur allumé. Pour le témoin, la date de référence est celle de l'activation des radars.
- Sauf mention contraire, les tables agrégées n'utilisent que les **jours valides** (`jour_valide = True`).

## Indicateurs (communs à plusieurs tables)

| Colonne | Définition |
|---|---|
| `nb_vehicules` | nombre de véhicules mesurés (un seul sens de circulation) |
| `vitesse_moy` | vitesse moyenne (exacte, pondérée par le nombre de véhicules) |
| `v50` | vitesse médiane (estimée depuis les classes) |
| `v85` | vitesse sous laquelle roulent 85 % des véhicules (estimée, ±0,5 km/h) |
| `vitesse_max` | vitesse maximale mesurée |
| `taux_depassement_pct` | % de véhicules au-dessus de la limite (estimé, ±1 point) |
| `taux_depassement_important_pct` | % de véhicules au-dessus de limite + 10 km/h |

## `effet_corrige_temoin.csv` : radar × indicateur

| Colonne | Définition |
|---|---|
| `indicateur` | `vitesse_moy`, `v85`, `taux_depassement_pct`, `taux_depassement_important_pct` |
| `ecart_brut` | moyenne après − moyenne avant, sur le radar |
| `ecart_temoin` | même calcul sur le témoin |
| `effet_corrige` | **effet attribuable à l'afficheur** : moyenne après − moyenne avant de l'écart quotidien radar − témoin |
| `ic95_bas`, `ic95_haut` | intervalle de confiance à 95 % de `effet_corrige` |
| `significatif` | `True` si l'intervalle ne contient pas 0 |
| `nb_jours_avant`, `nb_jours_apres` | jours valides communs au radar et au témoin |

## `synthese_avant_apres.csv` : radar × indicateur

`avant`, `apres` : moyenne des valeurs journalières. `ecart` = apres − avant. `ecart_relatif_pct` = ecart / avant × 100. L'indicateur `nb_vehicules` (volume journalier moyen) permet de repérer un éventuel report de trafic (baisse sur les radars, hausse sur le témoin).

## `indicateurs_jour.csv` : radar × jour

Indicateurs ci-dessus, plus le contexte :

| Colonne | Définition |
|---|---|
| `emplacement`, `type`, `limite_kmh` | infos du site (`type` = `radar` ou `temoin`) |
| `jour_semaine`, `type_jour` | lundi…dimanche ; `semaine` / `week-end` |
| `jours_depuis_activation`, `semaine_depuis_activation` | négatif = avant l'activation |
| `vacances_scolaires`, `jour_ferie`, `pluie` | booléens |
| `couverture_pct` | % des quarts d'heure présents dans l'export |
| `jour_valide`, `motif_invalidite` | voir `qualite_donnees` |

Cette table contient **tous** les jours : filtrer sur `jour_valide`.

## `effet_dans_le_temps.csv` : radar × semaine depuis l'activation

`vitesse_moy`, `v85`, `taux_depassement_pct` : moyennes de la semaine. `ecart_*` : écart à la moyenne de la période avant (0 = pas d'effet). `semaine_depuis_activation` : −3…−1 avant, 0 = première semaine afficheur allumé.

## `profil_horaire.csv` : radar × phase × type de jour × heure

Indicateurs calculés en regroupant tous les véhicules de l'heure sur les jours valides. `heure` = 0…23. `nb_vehicules_moy_par_jour` = trafic moyen de cette heure. `nb_jours` = nombre de jours regroupés.

## `distribution_vitesses.csv` : radar × phase × classe de vitesse

| Colonne | Définition |
|---|---|
| `classe`, `libelle` | nom technique (`nb_30_40`) et libellé (`30-40`, `80+`) |
| `borne_inf_kmh`, `borne_sup_kmh` | classe [inf, sup[ ; `borne_sup` vide pour la dernière classe |
| `nb_vehicules`, `part_pct` | effectif et % (somme = 100 par radar et par phase) |
| `au_dessus_limite` | classe entièrement au-dessus de la limite |

## `etat_parc.csv` : 1 ligne par radar du référentiel (y compris HS)

`statut` (en service / HS…), `fabricant`, `energie`, `latitude`, `longitude` (à compléter), `nb_jours_valides` / `nb_jours_periode`, `taux_jours_valides_pct`, `premiere_mesure`, `derniere_mesure`, `donnees_disponibles`.

## `qualite_donnees.csv` : radar × jour (tous les jours)

| Colonne | Définition |
|---|---|
| `nb_intervalles_presents` / `nb_intervalles` | quarts d'heure présents dans l'export / attendus (96) |
| `plus_long_trou_h` | plus longue période sans donnée entre 6 h et 22 h |
| `volume_reference`, `ratio_volume` | volume médian du radar pour ce type de jour, et ratio du jour |
| `jour_valide`, `motif_invalidite` | jour écarté si aucune donnée, volume < 30 % de la référence, ou trou > 2 h |

Un quart d'heure absent peut simplement signifier « aucun véhicule » (rue calme la nuit) : ce n'est pas forcément une panne.

## `mesures_15min.csv` : radar × quart d'heure (grille complète)

Table détaillée : colonnes de l'export (`nb_vehicules`, `vitesse_moy`, `vitesse_max`, comptages `nb_<min>_<max>`), plus `present_dans_export` (`False` = intervalle recréé à 0) et tout le contexte (`phase`, `heure`, `periode_journee` = `nuit` / `pointe_matin` / `pointe_soir` / `journee`, `pluie`, `jour_valide`…). `vitesse_moy` est vide quand il n'y a aucun véhicule.

## `metadata.json`

`source_donnees` (`simulee` / `reelle`), `avertissement`, date de génération, période, date d'activation, fichiers d'entrée, nombre de lignes par table. **Le dashboard doit afficher un bandeau si `source_donnees = "simulee"`.**
