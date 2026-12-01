#!/usr/bin/env python3
"""
Pipeline radars pédagogiques : export brut -> tables propres pour le dashboard.

    python run_pipeline.py                       # chemins de config.py
    python run_pipeline.py --export vrai.xlsx    # autre fichier d'entrée

Étapes : 1. lecture  2. nettoyage  3. enrichissement  4. indicateurs  5. export
"""
import argparse
from pathlib import Path

import config
from radars_pipeline import enrichissement, export, indicateurs, lecture, nettoyage


def executer(cfg=config, fichier_export=None, fichier_sites=None, fichier_meteo=None, dossier_sortie=None,
             verbeux=True):
    fichier_export = Path(fichier_export or cfg.FICHIER_EXPORT)
    fichier_sites = Path(fichier_sites or cfg.FICHIER_SITES)
    fichier_meteo = fichier_meteo or cfg.FICHIER_METEO
    dossier_sortie = Path(dossier_sortie or cfg.DOSSIER_SORTIE)
    log = print if verbeux else (lambda *a, **k: None)
    journal = nettoyage.Journal()

    log(f"[1/5] Lecture de {fichier_export.name}")
    brut, classes = lecture.lire_export(fichier_export, cfg)
    sites = lecture.lire_sites(fichier_sites)
    meteo = lecture.lire_meteo(fichier_meteo)
    journal.note("lecture", f"Lignes lues dans {fichier_export.name}", len(brut))
    log(f"      {len(brut):,} lignes, {brut['radar_id'].nunique()} radars, {len(classes)} classes de vitesse")

    log("[2/5] Nettoyage et complétion des intervalles manquants")
    propre = nettoyage.nettoyer(brut, classes, cfg, journal)
    propre = nettoyage.completer_grille(propre, classes, cfg, journal)
    qualite = nettoyage.qualite_jours(propre, cfg)
    log(f"      {int((~qualite['jour_valide']).sum())} jour(s) écarté(s) sur {len(qualite)}")

    log("[3/5] Enrichissement (site, phase, calendrier, météo)")
    mesures = enrichissement.enrichir(propre, sites, meteo, cfg, journal)
    mesures = mesures.merge(qualite[["radar_id", "date", "jour_valide"]], on=["radar_id", "date"])
    date_activation = enrichissement.date_reference_activation(sites)

    log("[4/5] Calcul des indicateurs")
    jour = indicateurs.table_indicateurs_jour(mesures, qualite, classes, cfg)
    tables = {
        "mesures_15min": mesures,
        "indicateurs_jour": jour,
        "synthese_avant_apres": indicateurs.table_synthese(jour),
        "effet_corrige_temoin": indicateurs.table_effet_corrige(jour),
        "effet_dans_le_temps": indicateurs.table_effet_temps(jour),
        "profil_horaire": indicateurs.table_profil_horaire(mesures, qualite, classes, cfg),
        "distribution_vitesses": indicateurs.table_distribution(mesures, qualite, classes),
        "qualite_donnees": qualite,
        "etat_parc": indicateurs.table_etat_parc(sites, qualite),
    }

    log(f"[5/5] Écriture dans {dossier_sortie}")
    tailles = export.ecrire_tables(tables, dossier_sortie, cfg)
    periode = (mesures["date"].min(), mesures["date"].max())
    meta = export.ecrire_metadata(dossier_sortie, cfg, tailles, periode, date_activation,
                                  {"export": fichier_export, "sites": fichier_sites, "meteo": fichier_meteo})
    export.ecrire_rapport(dossier_sortie, journal, qualite, tables["etat_parc"], meta)
    for nom, n in tailles.items():
        log(f"      {nom + '.csv':<28} {n:>7,} lignes")
    if meta["avertissement"]:
        log(f"\n  ⚠️  {meta['avertissement']}")
    return tables


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--export", help="export radar (CSV ou Excel)")
    ap.add_argument("--sites", help="référentiel des radars")
    ap.add_argument("--meteo", help="météo journalière (optionnel)")
    ap.add_argument("--out", help="dossier de sortie")
    a = ap.parse_args()
    executer(config, a.export, a.sites, a.meteo, a.out)


if __name__ == "__main__":
    main()
