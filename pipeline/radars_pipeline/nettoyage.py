"""Étape 2 : nettoyage, complétion des intervalles manquants, validité des jours."""
import numpy as np
import pandas as pd


class Journal:
    """Garde la trace de ce que le nettoyage a corrigé (pour le rapport qualité)."""

    def __init__(self):
        self.entrees = []

    def note(self, etape: str, message: str, nb_lignes: int = 0):
        self.entrees.append({"etape": etape, "message": message, "nb_lignes": int(nb_lignes)})

    def __iter__(self):
        return iter(self.entrees)


def nettoyer(df: pd.DataFrame, classes, cfg, journal: Journal) -> pd.DataFrame:
    cols_classes = [c[0] for c in classes]
    n0 = len(df)

    # 1. Lignes inutilisables (radar ou horodatage absent)
    inutilisables = df["radar_id"].isna() | df["debut_intervalle"].isna()
    if inutilisables.any():
        journal.note("nettoyage", "Lignes sans radar ou sans horodatage supprimées", inutilisables.sum())
    df = df[~inutilisables].copy()

    # 2. Horodatages non alignés sur le pas de temps
    pas = f"{cfg.PAS_MINUTES}min"
    aligne = df["debut_intervalle"].dt.floor(pas)
    decales = aligne != df["debut_intervalle"]
    if decales.any():
        journal.note("nettoyage", f"Horodatages ramenés au début de l'intervalle de {pas}", decales.sum())
    df["debut_intervalle"] = aligne

    # 3. Doublons (même radar, même intervalle) : on garde la première ligne
    doublons = df.duplicated(["radar_id", "debut_intervalle"], keep="first")
    if doublons.any():
        journal.note("nettoyage", "Doublons radar × intervalle supprimés", doublons.sum())
    df = df[~doublons]

    # 4. Comptages négatifs ou manquants dans les classes -> ligne aberrante
    df[cols_classes] = df[cols_classes].fillna(0)
    negatifs = (df[cols_classes] < 0).any(axis=1)
    # 5. Vitesse moyenne hors bornes physiques
    hors_bornes = (df["nb_vehicules"] > 0) & ~df["vitesse_moy"].between(cfg.VITESSE_MOY_MIN, cfg.VITESSE_MOY_MAX)
    aberrantes = negatifs | hors_bornes
    if aberrantes.any():
        journal.note("nettoyage", "Lignes aberrantes supprimées (comptage négatif ou vitesse hors bornes)",
                     aberrantes.sum())
    df = df[~aberrantes]

    # 6. Cohérence total / somme des classes : les classes font foi
    somme = df[cols_classes].sum(axis=1)
    incoherent = somme != df["nb_vehicules"]
    if incoherent.any():
        journal.note("nettoyage", "nb_vehicules recalculé depuis les classes (total incohérent)", incoherent.sum())
    df["nb_vehicules"] = somme.astype(int)
    df[cols_classes] = df[cols_classes].astype(int)

    journal.note("nettoyage", f"Lignes conservées : {len(df)} / {n0}", len(df))
    return df.reset_index(drop=True)


def completer_grille(df: pd.DataFrame, classes, cfg, journal: Journal) -> pd.DataFrame:
    """Recrée les intervalles absents de l'export (aucun véhicule) avec des comptages à 0.

    La grille couvre toute la période d'étude pour chaque radar, pour qu'un radar
    tombé en panne apparaisse avec des jours vides au lieu de disparaître.
    """
    cols_classes = [c[0] for c in classes]
    pas = f"{cfg.PAS_MINUTES}min"
    debut = df["debut_intervalle"].min().normalize()
    fin = df["debut_intervalle"].max().normalize() + pd.Timedelta(days=1) - pd.Timedelta(pas)
    temps = pd.date_range(debut, fin, freq=pas)
    grille = pd.MultiIndex.from_product([sorted(df["radar_id"].unique()), temps],
                                        names=["radar_id", "debut_intervalle"])
    df = df.set_index(["radar_id", "debut_intervalle"])
    present = pd.Series(True, index=df.index)
    df = df.reindex(grille)
    df["present_dans_export"] = present.reindex(grille, fill_value=False).to_numpy()
    df[["nb_vehicules"] + cols_classes] = df[["nb_vehicules"] + cols_classes].fillna(0).astype(int)
    ajoutes = int((~df["present_dans_export"]).sum())
    journal.note("completion", f"Intervalles absents recréés à 0 véhicule (grille de {pas})", ajoutes)
    return df.reset_index()


def _plus_long_trou(present: np.ndarray) -> int:
    """Nombre maximal d'intervalles consécutifs sans donnée."""
    best = run = 0
    for p in present:
        run = 0 if p else run + 1
        best = max(best, run)
    return best


def qualite_jours(df: pd.DataFrame, cfg) -> pd.DataFrame:
    """Une ligne par radar × jour : couverture, volume, validité et motif d'invalidité."""
    d = df.assign(date=df["debut_intervalle"].dt.normalize(), heure=df["debut_intervalle"].dt.hour)
    q = d.groupby(["radar_id", "date"]).agg(
        nb_vehicules=("nb_vehicules", "sum"),
        nb_intervalles_presents=("present_dans_export", "sum"),
        nb_intervalles=("present_dans_export", "size"),
    ).reset_index()

    controle = d[(d["heure"] >= cfg.HEURE_DEBUT_CONTROLE) & (d["heure"] < cfg.HEURE_FIN_CONTROLE)]
    trous = (controle.sort_values("debut_intervalle")
             .groupby(["radar_id", "date"])["present_dans_export"]
             .agg(lambda s: _plus_long_trou(s.to_numpy()))
             .rename("plus_long_trou_intervalles").reset_index())
    q = q.merge(trous, on=["radar_id", "date"], how="left")
    q["plus_long_trou_h"] = q["plus_long_trou_intervalles"] * cfg.PAS_MINUTES / 60
    q["couverture_pct"] = 100 * q["nb_intervalles_presents"] / q["nb_intervalles"]

    # volume de référence : médiane du radar pour le même type de jour (semaine / samedi / dimanche)
    wd = q["date"].dt.day_of_week
    q["_type"] = np.select([wd == 5, wd == 6], ["samedi", "dimanche"], "semaine")
    mediane = q[q["nb_vehicules"] > 0].groupby(["radar_id", "_type"])["nb_vehicules"].median()
    q["volume_reference"] = q.set_index(["radar_id", "_type"]).index.map(mediane)
    q["ratio_volume"] = q["nb_vehicules"] / q["volume_reference"]

    motif = np.select(
        [q["nb_vehicules"] == 0,
         q["ratio_volume"] < cfg.SEUIL_VOLUME_JOUR,
         q["plus_long_trou_h"] > cfg.TROU_MAX_HEURES],
        ["aucune donnée (radar éteint ou en panne)",
         f"volume < {cfg.SEUIL_VOLUME_JOUR:.0%} du volume habituel",
         f"trou de données > {cfg.TROU_MAX_HEURES:g} h en journée"],
        "",
    )
    q["motif_invalidite"] = motif
    q["jour_valide"] = q["motif_invalidite"] == ""
    return q.drop(columns=["_type", "plus_long_trou_intervalles"])
