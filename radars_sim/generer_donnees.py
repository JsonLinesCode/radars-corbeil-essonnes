#!/usr/bin/env python3
"""
Simulation de données de radars pédagogiques - Corbeil-Essonnes (projet ENV5001).

Objectif : disposer d'un jeu de données réaliste, au format proche d'un export
radar (Elan Cité Evolis), en attendant les vraies données de la mairie, pour que
le pipeline (data eng) et le dashboard (UI) puissent être développés dès maintenant.

Toutes les hypothèses sont regroupées dans la section PARAMETRES ci-dessous.
Usage :  python3 generer_donnees.py [--seed 42] [--out ./data]
"""
import argparse
import os
from datetime import date, timedelta

import numpy as np
import pandas as pd

# =============================================================================
# PARAMETRES (hypothèses, à remplacer dès que les vraies données arrivent)
# =============================================================================

DEBUT = date(2026, 9, 7)        # lundi
NB_JOURS_AVANT = 21             # 3 semaines en mode "furtif" (afficheur éteint) = référence
NB_JOURS_APRES = 35             # 5 semaines afficheur allumé
# -> total 8 semaines

# Liste des radars d'après le mail de la mairie.
# limite_kmh : HYPOTHESE (rues -> 30, boulevards/avenues -> 50) à vérifier avec la
#              carte des limitations jointe au mail.
# tmja_sens  : véhicules/jour dans le sens mesuré (un radar Doppler pédagogique
#              ne mesure que les véhicules qui s'approchent). HYPOTHESE.
# v_libre    : vitesse moyenne "libre" (hors congestion, avant radar). HYPOTHESE.
SITES = [
    # id,   rue,                                 fabricant,   energie,  statut,               limite, tmja_sens, v_libre, type
    ("R01", "Rue Waldeck Rousseau",              "Elan Cité", "solaire", "en service",          30, 1300, 36.0, "radar"),
    ("R02", "Boulevard de Fontainebleau",        "Elan Cité", "solaire", "en service",          50, 4800, 52.0, "radar"),
    ("R03", "Boulevard Henri Dunant",            "Elan Cité", "solaire", "en service",          50, 3600, 50.0, "radar"),
    ("R04", "Avenue du 8 mai 1945",              "Elan Cité", "solaire", "en service",          50, 3100, 49.0, "radar"),
    ("R05", "Rue Saint Spire",                   "Elan Cité", "solaire", "HS (vandalisé)",      30,  900, 34.0, "radar"),
    ("R06", "Rue de la Papeterie (n°100)",       "ARP Signal / Luxys", "secteur", "HS (remplacement prévu)", 30, 1500, 37.0, "radar"),
    ("R07", "Rue de la Papeterie (n°153)",       "ARP Signal / Luxys", "secteur", "HS (remplacement prévu)", 30, 1500, 37.0, "radar"),
    ("R08", "Rue du Bas-Coudray (1)",            "ARP Signal / Luxys", "secteur", "HS (remplacement prévu)", 30, 1100, 36.0, "radar"),
    ("R09", "Rue du Bas-Coudray (2)",            "ARP Signal / Luxys", "secteur", "HS (remplacement prévu)", 30, 1100, 36.0, "radar"),
    # Point témoin FICTIF : axe adjacent sans afficheur, pour illustrer l'indicateur
    # de report de trafic (à remplacer par un vrai comptage si la mairie en a un).
    ("T01", "Axe adjacent témoin (fictif)",      "-",         "-",       "fictif",              50, 2500, 48.0, "temoin"),
]

INCLURE_HS = False              # True = simuler aussi les radars HS (scénario "tout réparé")

# Effet de l'afficheur : baisse de vitesse qui s'atténue (effet de nouveauté)
EFFET_INITIAL_KMH = 4.0         # baisse moyenne le 1er jour
EFFET_LONG_TERME_KMH = 1.5      # baisse résiduelle
TAU_JOURS = 14.0                # constante de décroissance
SURPLUS_EFFET_EXCES = 0.6       # les véhicules en excès ralentissent 60 % de plus
REPORT_TRAFIC = 0.03            # -3 % de volume sur les radars, +x % sur le témoin

P_PLUIE = 0.35                  # probabilité d'un jour de pluie (automne IdF)
EFFET_PLUIE_KMH = -2.0
EFFET_PLUIE_VOLUME = -0.05
FACTEUR_WEEKEND = {5: 0.80, 6: 0.60}   # samedi, dimanche

CLASSES = [0, 20, 30, 40, 50, 60, 70, 80, 300]   # bornes des classes de vitesse (km/h)

# =============================================================================


JOURS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def profil_horaire(jour_semaine: int) -> np.ndarray:
    """Part du trafic journalier par heure (somme = 1)."""
    h = np.arange(24) + 0.5
    if jour_semaine < 5:
        p = (0.15
             + 1.6 * np.exp(-((h - 8.2) ** 2) / 1.5)
             + 1.3 * np.exp(-((h - 17.8) ** 2) / 2.5)
             + 0.7 * np.exp(-((h - 12.8) ** 2) / 4.0))
    else:
        p = 0.10 + 0.9 * np.exp(-((h - 14.0) ** 2) / 18.0)
    p[(h < 6) | (h > 22)] *= 0.25
    return p / p.sum()


def effet_afficheur(jours_depuis_activation: float) -> float:
    if jours_depuis_activation < 0:
        return 0.0
    return EFFET_LONG_TERME_KMH + (EFFET_INITIAL_KMH - EFFET_LONG_TERME_KMH) * np.exp(
        -jours_depuis_activation / TAU_JOURS)


def vitesse_horaire(v_libre: float, limite: int, heure: int, part_heure: float) -> float:
    """Vitesse moyenne attendue à une heure donnée (nuit plus rapide, pointe congestionnée)."""
    v = v_libre
    if heure < 6 or heure >= 22:
        v += 4.0
    # congestion proportionnelle à l'intensité horaire (plus forte sur les axes à 50)
    congestion = max(0.0, part_heure - 1 / 24) * 24
    v -= congestion * (4.0 if limite >= 50 else 2.0)
    return v


def simuler_site(site, jours, meteo, rng):
    sid, _, _, _, _, limite, tmja, v_libre, typ = site
    lignes = []
    for d in jours:
        idx = (d - DEBUT).days
        apres = idx >= NB_JOURS_AVANT
        pluie = meteo[d]
        vol = tmja * FACTEUR_WEEKEND.get(d.weekday(), 1.0)
        vol *= 1 + (EFFET_PLUIE_VOLUME if pluie else 0)
        if apres:
            vol *= (1 + REPORT_TRAFIC) if typ == "temoin" else (1 - REPORT_TRAFIC)
        n_jour = rng.poisson(vol)
        prof = profil_horaire(d.weekday())
        n_heures = rng.multinomial(n_jour, prof)
        effet = effet_afficheur(idx - NB_JOURS_AVANT) if (apres and typ == "radar") else 0.0
        bruit_jour = rng.normal(0, 0.8)           # variabilité jour à jour
        for h, n in enumerate(n_heures):
            if n == 0:
                continue
            mu = vitesse_horaire(v_libre, limite, h, prof[h]) + bruit_jour
            mu += EFFET_PLUIE_KMH if pluie else 0
            sd = 0.14 * mu
            v = rng.normal(mu, sd, n)
            # queue de distribution : ~2 % de grands excès
            rapides = rng.random(n) < 0.02
            v[rapides] += rng.gamma(2.0, 7.0, rapides.sum())
            # effet afficheur, plus marqué pour les véhicules en excès
            v -= effet * (1 + SURPLUS_EFFET_EXCES * (v > limite))
            v = np.clip(np.round(v), 5, 160).astype(int)
            secondes = np.sort(rng.integers(0, 3600, n))
            ts = pd.Timestamp(d) + pd.Timedelta(hours=h) + pd.to_timedelta(secondes, unit="s")
            lignes.append(pd.DataFrame({"horodatage": ts, "radar_id": sid, "vitesse_kmh": v}))
    return pd.concat(lignes, ignore_index=True)


def vx(s: pd.Series, q: float) -> float:
    return float(np.percentile(s, q)) if len(s) else np.nan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="data")
    args = ap.parse_args()
    rng = np.random.default_rng(args.seed)
    os.makedirs(args.out, exist_ok=True)

    jours = [DEBUT + timedelta(days=i) for i in range(NB_JOURS_AVANT + NB_JOURS_APRES)]
    date_activation = DEBUT + timedelta(days=NB_JOURS_AVANT)
    meteo = {d: bool(rng.random() < P_PLUIE) for d in jours}

    # --- sites.csv
    sites_df = pd.DataFrame(SITES, columns=["radar_id", "emplacement", "fabricant", "energie", "statut",
                                            "limite_kmh", "tmja_sens_hyp", "v_libre_hyp", "type"])
    sites_df["donnees_disponibles"] = sites_df.apply(
        lambda r: r["statut"] in ("en service", "fictif") or INCLURE_HS, axis=1)
    sites_df["date_activation_afficheur"] = np.where(sites_df["type"] == "radar", str(date_activation), "")
    sites_df["latitude"] = ""   # à compléter (carte mairie)
    sites_df["longitude"] = ""
    sites_df.to_csv(f"{args.out}/sites.csv", index=False)

    # --- passages individuels
    actifs = [s for s in SITES if s[4] in ("en service", "fictif") or INCLURE_HS]
    passages = pd.concat([simuler_site(s, jours, meteo, rng) for s in actifs], ignore_index=True)
    passages = passages.sort_values(["radar_id", "horodatage"]).reset_index(drop=True)
    passages.to_csv(f"{args.out}/passages_simules.csv.gz", index=False, compression="gzip")

    lim = sites_df.set_index("radar_id")["limite_kmh"]
    passages["limite_kmh"] = passages["radar_id"].map(lim)

    # --- export_radar_15min.csv (format agrégé type export constructeur)
    p = passages.copy()
    p["debut_intervalle"] = p["horodatage"].dt.floor("15min")
    labels = [f"nb_{a}_{b}" if b < 300 else f"nb_{a}_plus" for a, b in zip(CLASSES[:-1], CLASSES[1:])]
    p["classe"] = pd.cut(p["vitesse_kmh"], CLASSES, right=False, labels=labels)
    g = p.groupby(["radar_id", "debut_intervalle"])
    agg = g["vitesse_kmh"].agg(nb_vehicules="size", vitesse_moy="mean", vitesse_max="max")
    agg["vitesse_moy"] = agg["vitesse_moy"].round(1)
    cls = p.pivot_table(index=["radar_id", "debut_intervalle"], columns="classe",
                        values="vitesse_kmh", aggfunc="size", fill_value=0, observed=False)
    export = agg.join(cls).reset_index()
    export.to_csv(f"{args.out}/export_radar_15min.csv", index=False)

    # --- indicateurs_journaliers.csv (indicateurs de la note d'impact)
    passages["date"] = passages["horodatage"].dt.date
    rows = []
    for (rid, d), grp in passages.groupby(["radar_id", "date"]):
        v = grp["vitesse_kmh"]
        L = grp["limite_kmh"].iloc[0]
        rows.append({
            "radar_id": rid, "date": d,
            "phase": "apres" if d >= date_activation else "avant",
            "jour_semaine": JOURS_FR[pd.Timestamp(d).weekday()],
            "pluie": meteo[d],
            "nb_vehicules": len(v),
            "vitesse_moy": round(v.mean(), 2),
            "v30": vx(v, 30), "v50": vx(v, 50), "v85": vx(v, 85),
            "vitesse_max": int(v.max()),
            "taux_depassement": round((v > L).mean(), 4),
            "taux_depassement_important": round((v > L + 10).mean(), 4),
        })
    ind = pd.DataFrame(rows)
    ind.to_csv(f"{args.out}/indicateurs_journaliers.csv", index=False)

    # --- synthèse avant / après
    synth = ind.groupby(["radar_id", "phase"]).agg(
        nb_vehicules_jour=("nb_vehicules", "mean"),
        vitesse_moy=("vitesse_moy", "mean"),
        v85=("v85", "mean"),
        taux_depassement=("taux_depassement", "mean"),
        taux_depassement_important=("taux_depassement_important", "mean"),
    ).round(3).unstack("phase")
    synth.to_csv(f"{args.out}/synthese_avant_apres.csv")

    pd.DataFrame({"date": list(meteo), "pluie": list(meteo.values())}).to_csv(
        f"{args.out}/meteo_simulee.csv", index=False)

    print(f"{len(passages):,} passages simulés sur {len(actifs)} points, "
          f"{jours[0]} -> {jours[-1]} (afficheurs activés le {date_activation})")
    print(synth.to_string())


if __name__ == "__main__":
    main()
