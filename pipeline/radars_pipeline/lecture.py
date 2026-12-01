"""Étape 1 : lecture des fichiers bruts et mise au format standard."""
import re
from pathlib import Path

import numpy as np
import pandas as pd

COLONNES_OBLIGATOIRES = ["radar_id", "debut_intervalle", "nb_vehicules", "vitesse_moy", "vitesse_max"]


def _lire_tableau(chemin: Path, sep: str, decimal: str) -> pd.DataFrame:
    chemin = Path(chemin)
    if chemin.suffix.lower() in (".xlsx", ".xls"):
        return pd.read_excel(chemin)
    return pd.read_csv(chemin, sep=sep, decimal=decimal)


def detecter_classes(colonnes, motif: str):
    """Repère les colonnes de classes de vitesse.

    Renvoie une liste triée de tuples (nom_colonne, borne_inf, borne_sup),
    borne_sup = None pour la dernière classe ouverte ("80 et plus").
    """
    classes = []
    for c in colonnes:
        m = re.match(motif, c)
        if m:
            inf = int(m.group(1))
            sup = None if m.group(2) == "plus" else int(m.group(2))
            classes.append((c, inf, sup))
    classes.sort(key=lambda t: t[1])
    if not classes:
        raise ValueError(f"Aucune colonne de classe de vitesse ne correspond au motif {motif!r}")
    for (_, _, sup), (nom, inf, _) in zip(classes[:-1], classes[1:]):
        if sup != inf:
            raise ValueError(f"Classes de vitesse non contiguës autour de {nom}")
    return classes


def lire_export(chemin, cfg):
    """Lit l'export constructeur (1 ligne par radar et par intervalle)."""
    df = _lire_tableau(chemin, cfg.SEPARATEUR_ENTREE, cfg.DECIMALE_ENTREE)
    df = df.rename(columns=cfg.MAPPING_COLONNES)
    manquantes = [c for c in COLONNES_OBLIGATOIRES if c not in df.columns]
    if manquantes:
        raise ValueError(
            f"Colonnes manquantes après renommage : {manquantes}. "
            f"Colonnes trouvées : {list(df.columns)}. Compléter MAPPING_COLONNES dans config.py."
        )
    classes = detecter_classes(df.columns, cfg.MOTIF_CLASSES)
    df["radar_id"] = df["radar_id"].astype(str).str.strip()
    df["debut_intervalle"] = pd.to_datetime(df["debut_intervalle"], format=cfg.FORMAT_HORODATAGE)
    for c in ["nb_vehicules", "vitesse_moy", "vitesse_max"] + [c[0] for c in classes]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    garder = COLONNES_OBLIGATOIRES + [c[0] for c in classes]
    return df[garder], classes


def agreger_passages(passages: pd.DataFrame, classes, pas_minutes: int = 15) -> pd.DataFrame:
    """Transforme des passages individuels (horodatage, radar_id, vitesse_kmh) en export par intervalle.

    Utile si la mairie fournit finalement les passages véhicule par véhicule.
    """
    p = passages.copy()
    p["horodatage"] = pd.to_datetime(p["horodatage"])
    p["debut_intervalle"] = p["horodatage"].dt.floor(f"{pas_minutes}min")
    bornes = [c[1] for c in classes] + [np.inf]
    p["classe"] = pd.cut(p["vitesse_kmh"], bornes, right=False, labels=[c[0] for c in classes])
    g = p.groupby(["radar_id", "debut_intervalle"])
    agg = g["vitesse_kmh"].agg(nb_vehicules="size", vitesse_moy="mean", vitesse_max="max")
    cls = p.pivot_table(index=["radar_id", "debut_intervalle"], columns="classe", values="vitesse_kmh",
                        aggfunc="size", fill_value=0, observed=False)
    return agg.join(cls).reset_index()


def lire_sites(chemin) -> pd.DataFrame:
    sites = pd.read_csv(chemin)
    sites["radar_id"] = sites["radar_id"].astype(str).str.strip()
    sites["date_activation_afficheur"] = pd.to_datetime(sites["date_activation_afficheur"], errors="coerce")
    return sites


def lire_meteo(chemin):
    """Météo journalière (date, pluie). Renvoie None si le fichier n'existe pas."""
    if chemin is None or not Path(chemin).exists():
        return None
    meteo = pd.read_csv(chemin)
    meteo["date"] = pd.to_datetime(meteo["date"])
    meteo["pluie"] = meteo["pluie"].astype(str).str.lower().isin(["true", "1", "oui", "vrai"])
    return meteo[["date", "pluie"]]
