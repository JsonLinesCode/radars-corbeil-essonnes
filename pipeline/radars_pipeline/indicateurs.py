"""Étape 4 : calcul des indicateurs et construction des tables pour le dashboard.

Les vitesses individuelles ne sont pas disponibles dans un export par intervalle :
V50 / V85 et taux de dépassement sont donc ESTIMÉS à partir des comptages par
classe de vitesse. On reconstruit la fonction de répartition (part cumulée des
véhicules) aux bornes des classes, puis on la lisse par une spline monotone
(PCHIP) pour lire les quantiles et les parts au-dessus d'un seuil.

Validé sur les données simulées (où les vitesses exactes sont connues) :
V85 à ±0,5 km/h en moyenne, taux de dépassement à ~1 point près.
Une interpolation linéaire (vitesses uniformes dans chaque classe) donnait
un biais de +1,2 km/h sur la V85.
"""
import numpy as np
import pandas as pd
from scipy.interpolate import PchipInterpolator

NB_POINTS_GRILLE = 4000


# -----------------------------------------------------------------------------
# Estimations à partir des classes de vitesse
# -----------------------------------------------------------------------------
def bornes(classes, borne_sup_derniere: float):
    lo = np.array([c[1] for c in classes], dtype=float)
    hi = np.array([c[2] if c[2] is not None else borne_sup_derniere for c in classes], dtype=float)
    return lo, hi


def _noeuds(lo, hi) -> np.ndarray:
    """Bornes des classes sur l'échelle continue.

    Les vitesses sont des entiers : la vitesse v représente [v - 0.5, v + 0.5[,
    donc la classe [a, b[ (vitesses a..b-1) couvre [a - 0.5, b - 0.5[.
    """
    return np.concatenate([lo - 0.5, [hi[-1] - 0.5]])


def _repartitions(comptes, lo, hi):
    """Une fonction de répartition lissée (ou None si aucun véhicule) par ligne de `comptes`."""
    comptes = np.atleast_2d(np.asarray(comptes, dtype=float))
    x = _noeuds(lo, hi)
    fonctions = []
    for ligne in comptes:
        total = ligne.sum()
        if total <= 0:
            fonctions.append(None)
            continue
        F = np.concatenate([[0.0], np.cumsum(ligne)]) / total
        fonctions.append(PchipInterpolator(x, F))
    return x, fonctions


def quantile_classes(comptes, lo, hi, q: float) -> np.ndarray:
    """Quantile q (0-1) estimé à partir des comptages par classe. comptes : (n, k) -> (n,)."""
    x, fonctions = _repartitions(comptes, lo, hi)
    grille = np.linspace(x[0], x[-1], NB_POINTS_GRILLE)
    res = np.full(len(fonctions), np.nan)
    for i, f in enumerate(fonctions):
        if f is not None:
            Fg = np.maximum.accumulate(np.clip(f(grille), 0, 1))
            res[i] = np.interp(q, Fg, grille)
    return res


def part_au_dessus(comptes, lo, hi, seuil) -> np.ndarray:
    """Part des véhicules roulant strictement au-dessus de `seuil` (km/h entier) : 1 - F(seuil + 0.5)."""
    x, fonctions = _repartitions(comptes, lo, hi)
    seuil = np.broadcast_to(np.asarray(seuil, dtype=float), (len(fonctions),))
    res = np.full(len(fonctions), np.nan)
    for i, f in enumerate(fonctions):
        if f is not None:
            res[i] = 1 - float(np.clip(f(np.clip(seuil[i] + 0.5, x[0], x[-1])), 0, 1))
    return res


def calculer_indicateurs(df: pd.DataFrame, cles: list, classes, cfg) -> pd.DataFrame:
    """Agrège df par `cles` et calcule les indicateurs de vitesse.

    df doit contenir nb_vehicules, vitesse_moy, vitesse_max, limite_kmh et les classes.
    """
    cols = [c[0] for c in classes]
    d = df.assign(_somme_v=df["vitesse_moy"].fillna(0) * df["nb_vehicules"])
    g = d.groupby(cles, observed=True)
    agg = g[["nb_vehicules", "_somme_v"] + cols].sum()
    agg["vitesse_max"] = g["vitesse_max"].max()
    agg["limite_kmh"] = g["limite_kmh"].first()

    lo, hi = bornes(classes, cfg.BORNE_SUP_DERNIERE_CLASSE)
    m = agg[cols].to_numpy()
    lim = agg["limite_kmh"].to_numpy()
    res = pd.DataFrame(index=agg.index)
    res["nb_vehicules"] = agg["nb_vehicules"]
    res["vitesse_moy"] = np.where(agg["nb_vehicules"] > 0, agg["_somme_v"] / agg["nb_vehicules"].replace(0, 1),
                                  np.nan)
    res["v50"] = quantile_classes(m, lo, hi, 0.50)
    res["v85"] = quantile_classes(m, lo, hi, 0.85)
    res["vitesse_max"] = agg["vitesse_max"]
    res["taux_depassement_pct"] = 100 * part_au_dessus(m, lo, hi, lim)
    res["taux_depassement_important_pct"] = 100 * part_au_dessus(m, lo, hi, lim + cfg.MARGE_DEPASSEMENT_IMPORTANT)
    return res.reset_index()


# -----------------------------------------------------------------------------
# Tables pour le dashboard
# -----------------------------------------------------------------------------
CONTEXTE_JOUR = ["emplacement", "type", "limite_kmh", "phase", "jour_semaine", "type_jour",
                 "jours_depuis_activation", "semaine_depuis_activation", "vacances_scolaires",
                 "jour_ferie", "pluie"]
INDICATEURS = ["vitesse_moy", "v85", "taux_depassement_pct", "taux_depassement_important_pct", "nb_vehicules"]


def table_indicateurs_jour(df, qualite, classes, cfg):
    ind = calculer_indicateurs(df, ["radar_id", "date"], classes, cfg)
    contexte = df.groupby(["radar_id", "date"])[CONTEXTE_JOUR].first().reset_index()
    q = qualite[["radar_id", "date", "couverture_pct", "jour_valide", "motif_invalidite"]]
    return contexte.merge(ind, on=["radar_id", "date"]).merge(q, on=["radar_id", "date"])


def table_synthese(jour: pd.DataFrame) -> pd.DataFrame:
    """Moyenne des indicateurs journaliers (jours valides) avant / après, au format long."""
    v = jour[jour["jour_valide"]]
    moy = v.groupby(["radar_id", "phase"])[INDICATEURS].mean()
    nb_jours = v.groupby(["radar_id", "phase"]).size()
    long = moy.stack().rename("valeur").reset_index().rename(columns={"level_2": "indicateur"})
    t = long.pivot_table(index=["radar_id", "indicateur"], columns="phase", values="valeur").reset_index()
    t["ecart"] = t["apres"] - t["avant"]
    t["ecart_relatif_pct"] = 100 * t["ecart"] / t["avant"]
    t["nb_jours_avant"] = t["radar_id"].map(nb_jours.xs("avant", level="phase"))
    t["nb_jours_apres"] = t["radar_id"].map(nb_jours.xs("apres", level="phase"))
    infos = jour.groupby("radar_id")[["emplacement", "type", "limite_kmh"]].first().reset_index()
    t = infos.merge(t, on="radar_id")
    t.columns.name = None
    return t[["radar_id", "emplacement", "type", "limite_kmh", "indicateur", "avant", "apres", "ecart",
              "ecart_relatif_pct", "nb_jours_avant", "nb_jours_apres"]]


def table_effet_corrige(jour: pd.DataFrame) -> pd.DataFrame:
    """Effet de l'afficheur corrigé par le point témoin (différence de différences).

    Pour chaque jour valide on calcule D = indicateur(radar) - indicateur(témoin).
    Effet = moyenne(D après) - moyenne(D avant) : ce qui a bougé sur le radar mais
    PAS sur le témoin (météo, rentrée, vacances... s'annulent). IC à 95 %
    par approximation normale (test de Welch).
    """
    temoins = jour.loc[jour["type"] == "temoin", "radar_id"].unique()
    if len(temoins) == 0:
        return pd.DataFrame()
    tid = temoins[0]
    v = jour[jour["jour_valide"]]
    t = v[v["radar_id"] == tid].set_index("date")
    lignes = []
    for rid, r in v[v["type"] == "radar"].groupby("radar_id"):
        r = r.set_index("date")
        communs = r.index.intersection(t.index)
        r, tt = r.loc[communs], t.loc[communs]
        apres = r["phase"] == "apres"
        for ind in ["vitesse_moy", "v85", "taux_depassement_pct", "taux_depassement_important_pct"]:
            dlt = r[ind] - tt[ind]
            da, db = dlt[apres], dlt[~apres]
            effet = da.mean() - db.mean()
            se = np.sqrt(da.var(ddof=1) / len(da) + db.var(ddof=1) / len(db))
            brut = r.loc[apres, ind].mean() - r.loc[~apres, ind].mean()
            lignes.append({
                "radar_id": rid, "emplacement": r["emplacement"].iloc[0], "temoin_id": tid,
                "indicateur": ind, "ecart_brut": brut,
                "ecart_temoin": tt.loc[apres, ind].mean() - tt.loc[~apres, ind].mean(),
                "effet_corrige": effet, "ic95_bas": effet - 1.96 * se, "ic95_haut": effet + 1.96 * se,
                "significatif": bool(abs(effet) > 1.96 * se),
                "nb_jours_avant": int((~apres).sum()), "nb_jours_apres": int(apres.sum()),
            })
    return pd.DataFrame(lignes)


def table_effet_temps(jour: pd.DataFrame) -> pd.DataFrame:
    """Évolution semaine par semaine, en écart à la moyenne de la période avant."""
    v = jour[jour["jour_valide"]]
    sem = v.groupby(["radar_id", "semaine_depuis_activation"])[["vitesse_moy", "v85", "taux_depassement_pct"]].mean()
    ref = v[v["phase"] == "avant"].groupby("radar_id")[["vitesse_moy", "v85", "taux_depassement_pct"]].mean()
    ecart = sem - ref.reindex(sem.index.get_level_values("radar_id")).to_numpy()
    out = sem.join(ecart.add_prefix("ecart_")).reset_index()
    out["phase"] = np.where(out["semaine_depuis_activation"] >= 0, "apres", "avant")
    out["nb_jours"] = v.groupby(["radar_id", "semaine_depuis_activation"]).size().to_numpy()
    return out


def table_profil_horaire(df, qualite, classes, cfg) -> pd.DataFrame:
    """Profil sur 24 h par radar × phase × type de jour (jours valides, valeurs regroupées)."""
    ok = qualite.loc[qualite["jour_valide"], ["radar_id", "date"]]
    d = df.merge(ok, on=["radar_id", "date"])
    cles = ["radar_id", "phase", "type_jour", "heure"]
    ind = calculer_indicateurs(d, cles, classes, cfg)
    nb_jours = d.groupby(["radar_id", "phase", "type_jour"])["date"].nunique().rename("nb_jours").reset_index()
    ind = ind.merge(nb_jours, on=["radar_id", "phase", "type_jour"])
    ind["nb_vehicules_moy_par_jour"] = ind["nb_vehicules"] / ind["nb_jours"]
    return ind.drop(columns="nb_vehicules")


def table_distribution(df, qualite, classes) -> pd.DataFrame:
    """Répartition des véhicules par classe de vitesse, avant / après (jours valides)."""
    ok = qualite.loc[qualite["jour_valide"], ["radar_id", "date"]]
    d = df.merge(ok, on=["radar_id", "date"])
    cols = [c[0] for c in classes]
    s = d.groupby(["radar_id", "phase"])[cols].sum()
    long = s.stack().rename("nb_vehicules").reset_index().rename(columns={"level_2": "classe"})
    info = {c[0]: (c[1], c[2]) for c in classes}
    long["borne_inf_kmh"] = long["classe"].map(lambda c: info[c][0])
    long["borne_sup_kmh"] = long["classe"].map(lambda c: info[c][1]).astype("Int64")
    long["libelle"] = long["classe"].map(lambda c: f"{info[c][0]}-{info[c][1]}" if info[c][1] is not None
                                         else f"{info[c][0]}+")
    long["part_pct"] = 100 * long["nb_vehicules"] / long.groupby(["radar_id", "phase"])["nb_vehicules"].transform("sum")
    lim = d.groupby("radar_id")["limite_kmh"].first()
    long["limite_kmh"] = long["radar_id"].map(lim)
    long["au_dessus_limite"] = long["borne_inf_kmh"] >= long["limite_kmh"]
    return long


def table_etat_parc(sites, qualite) -> pd.DataFrame:
    """Tous les radars du référentiel, y compris HS, avec leur couverture de données."""
    q = qualite.groupby("radar_id").agg(
        nb_jours_periode=("date", "size"),
        nb_jours_valides=("jour_valide", "sum"),
        premiere_mesure=("date", lambda s: s[qualite.loc[s.index, "nb_vehicules"] > 0].min()),
        derniere_mesure=("date", lambda s: s[qualite.loc[s.index, "nb_vehicules"] > 0].max()),
    ).reset_index()
    e = sites[["radar_id", "emplacement", "fabricant", "energie", "statut", "type", "limite_kmh",
               "latitude", "longitude"]].merge(q, on="radar_id", how="left")
    e["nb_jours_periode"] = qualite["date"].nunique()
    e["nb_jours_valides"] = e["nb_jours_valides"].fillna(0).astype(int)
    e["taux_jours_valides_pct"] = 100 * e["nb_jours_valides"] / e["nb_jours_periode"]
    e["donnees_disponibles"] = e["nb_jours_valides"] > 0
    return e
