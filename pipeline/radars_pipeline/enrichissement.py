"""Étape 3 : ajout du contexte (site, limite, phase avant/après, calendrier, météo)."""
import numpy as np
import pandas as pd

JOURS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def date_reference_activation(sites: pd.DataFrame) -> pd.Timestamp:
    """Date d'activation commune, utilisée pour les points sans afficheur (témoin)."""
    dates = sites.loc[sites["type"] == "radar", "date_activation_afficheur"].dropna()
    if dates.empty:
        raise ValueError("Aucune date d'activation d'afficheur dans sites.csv")
    return dates.min()


def periode_journee(heure: pd.Series, periodes: dict) -> pd.Series:
    res = pd.Series("journee", index=heure.index, dtype=object)
    for nom, (debut, fin) in periodes.items():
        if debut < fin:
            masque = (heure >= debut) & (heure < fin)
        else:  # passe minuit
            masque = (heure >= debut) | (heure < fin)
        res[masque] = nom
    return res


def enrichir(df: pd.DataFrame, sites: pd.DataFrame, meteo, cfg, journal) -> pd.DataFrame:
    ref = date_reference_activation(sites)
    s = sites[["radar_id", "emplacement", "type", "limite_kmh", "date_activation_afficheur"]].copy()
    sans_date = s["date_activation_afficheur"].isna()
    s["date_activation"] = s["date_activation_afficheur"].fillna(ref)
    if (sans_date & (s["type"] == "radar")).any():
        journal.note("enrichissement", f"Radars sans date d'activation : date de référence {ref.date()} utilisée",
                     (sans_date & (s["type"] == "radar")).sum())

    inconnus = sorted(set(df["radar_id"]) - set(s["radar_id"]))
    if inconnus:
        raise ValueError(f"Radars présents dans l'export mais absents de sites.csv : {inconnus}")

    df = df.merge(s.drop(columns="date_activation_afficheur"), on="radar_id", how="left")
    t = df["debut_intervalle"]
    df["date"] = t.dt.normalize()
    df["heure"] = t.dt.hour
    wd = t.dt.day_of_week
    df["jour_semaine"] = wd.map(dict(enumerate(JOURS_FR)))
    df["type_jour"] = np.where(wd >= 5, "week-end", "semaine")
    df["periode_journee"] = periode_journee(df["heure"], cfg.PERIODES_JOURNEE)

    df["jours_depuis_activation"] = (df["date"] - df["date_activation"]).dt.days
    df["semaine_depuis_activation"] = np.floor(df["jours_depuis_activation"] / 7).astype(int)
    df["phase"] = np.where(df["jours_depuis_activation"] >= 0, "apres", "avant")

    vacances = pd.Series(False, index=df.index)
    for debut, fin in cfg.VACANCES_SCOLAIRES:
        vacances |= df["date"].between(pd.Timestamp(debut), pd.Timestamp(fin))
    df["vacances_scolaires"] = vacances
    df["jour_ferie"] = df["date"].isin(pd.to_datetime(cfg.JOURS_FERIES))

    if meteo is not None:
        df = df.merge(meteo, on="date", how="left")
        manquants = df["pluie"].isna()
        if manquants.any():
            journal.note("enrichissement", "Jours sans information météo", df.loc[manquants, "date"].nunique())
    else:
        df["pluie"] = pd.NA
        journal.note("enrichissement", "Pas de fichier météo : colonne pluie vide")
    return df
