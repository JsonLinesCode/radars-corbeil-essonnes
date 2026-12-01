"""Étape 5 : écriture des tables, des métadonnées et du rapport qualité."""
import json
from datetime import datetime
from pathlib import Path

import pandas as pd


def _preparer(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            if (df[c].dropna() == df[c].dropna().dt.normalize()).all():
                df[c] = df[c].dt.strftime("%Y-%m-%d")
            else:
                df[c] = df[c].dt.strftime("%Y-%m-%d %H:%M:%S")
        elif pd.api.types.is_float_dtype(df[c]):
            df[c] = df[c].round(2)
    return df


def ecrire_tables(tables: dict, dossier: Path, cfg) -> dict:
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    tailles = {}
    for nom, df in tables.items():
        _preparer(df).to_csv(dossier / f"{nom}.csv", index=False, sep=cfg.SEPARATEUR_SORTIE,
                             decimal=cfg.DECIMALE_SORTIE)
        tailles[nom] = len(df)
    return tailles


def ecrire_metadata(dossier: Path, cfg, tailles: dict, periode, date_activation, fichiers: dict):
    meta = {
        "source_donnees": cfg.SOURCE_DONNEES,
        "avertissement": ("DONNÉES SIMULÉES : ne pas présenter comme des résultats."
                          if cfg.SOURCE_DONNEES == "simulee" else ""),
        "genere_le": datetime.now().isoformat(timespec="seconds"),
        "periode": {"debut": str(periode[0].date()), "fin": str(periode[1].date())},
        "date_activation_afficheur": str(date_activation.date()),
        "fichiers_entree": {k: str(v) for k, v in fichiers.items()},
        "tables": tailles,
    }
    (Path(dossier) / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


def ecrire_rapport(dossier: Path, journal, qualite: pd.DataFrame, etat_parc: pd.DataFrame, meta: dict):
    lignes = ["# Rapport qualité des données", ""]
    if meta["avertissement"]:
        lignes += [f"> ⚠️ {meta['avertissement']}", ""]
    lignes += [f"Généré le {meta['genere_le']}. Période : {meta['periode']['debut']} → {meta['periode']['fin']}, "
               f"afficheurs activés le {meta['date_activation_afficheur']}.", "",
               "## Corrections appliquées", "", "| Étape | Opération | Lignes |", "|---|---|---|"]
    lignes += [f"| {e['etape']} | {e['message']} | {e['nb_lignes']} |" for e in journal]
    lignes += ["", "## État du parc", "", "| Radar | Emplacement | Statut | Jours valides | Taux |", "|---|---|---|---|---|"]
    for _, r in etat_parc.iterrows():
        taux = "" if pd.isna(r["taux_jours_valides_pct"]) else f"{r['taux_jours_valides_pct']:.0f} %"
        lignes.append(f"| {r['radar_id']} | {r['emplacement']} | {r['statut']} | {r['nb_jours_valides']} | {taux} |")
    invalides = qualite[~qualite["jour_valide"]]
    lignes += ["", f"## Jours écartés ({len(invalides)})", ""]
    if invalides.empty:
        lignes.append("Aucun.")
    else:
        lignes += ["| Radar | Date | Véhicules | Motif |", "|---|---|---|---|"]
        lignes += [f"| {r.radar_id} | {r.date.date()} | {r.nb_vehicules} | {r.motif_invalidite} |"
                   for r in invalides.itertuples()]
    (Path(dossier) / "rapport_qualite.md").write_text("\n".join(lignes) + "\n", encoding="utf-8")
