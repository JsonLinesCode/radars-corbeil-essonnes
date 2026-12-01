"""Tests de la pipeline.  Lancer depuis pipeline/ :  pytest -q"""
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

import config
from radars_pipeline import indicateurs, lecture, nettoyage
from run_pipeline import executer

CLASSES = [("nb_0_20", 0, 20), ("nb_20_30", 20, 30), ("nb_30_40", 30, 40), ("nb_40_50", 40, 50),
           ("nb_50_60", 50, 60), ("nb_60_70", 60, 70), ("nb_70_80", 70, 80), ("nb_80_plus", 80, None)]
LO, HI = indicateurs.bornes(CLASSES, 100)


def copie_config(**surcharges):
    cfg = SimpleNamespace(**{k: getattr(config, k) for k in dir(config) if k.isupper()})
    for k, v in surcharges.items():
        setattr(cfg, k, v)
    return cfg


def comptes_depuis_vitesses(v):
    return np.histogram(v, bins=[0, 20, 30, 40, 50, 60, 70, 80, 300])[0]


# --- lecture -------------------------------------------------------------------
def test_detection_classes_triees():
    cols = ["radar_id", "nb_80_plus", "nb_0_20", "nb_20_30", "nb_30_40", "nb_40_50",
            "nb_50_60", "nb_60_70", "nb_70_80"]
    assert lecture.detecter_classes(cols, config.MOTIF_CLASSES) == CLASSES


def test_detection_classes_non_contigues():
    with pytest.raises(ValueError, match="contiguës"):
        lecture.detecter_classes(["nb_0_20", "nb_30_40"], config.MOTIF_CLASSES)


# --- estimations depuis les classes ---------------------------------------------
@pytest.mark.parametrize("moyenne", [34, 45, 50])
def test_v85_proche_de_la_vraie_valeur(moyenne):
    rng = np.random.default_rng(0)
    v = np.round(rng.normal(moyenne, 0.14 * moyenne, 5000))
    estime = indicateurs.quantile_classes(comptes_depuis_vitesses(v), LO, HI, 0.85)[0]
    assert abs(estime - np.percentile(v, 85)) < 1.0


def test_part_au_dessus_cas_limites():
    tout_au_dessus = np.array([[0, 0, 0, 0, 10, 0, 0, 0]])   # tous entre 50 et 59
    rien = np.array([[0, 10, 0, 0, 0, 0, 0, 0]])              # tous entre 20 et 29
    assert indicateurs.part_au_dessus(tout_au_dessus, LO, HI, 40)[0] == pytest.approx(1)
    assert indicateurs.part_au_dessus(rien, LO, HI, 40)[0] == pytest.approx(0)


def test_aucun_vehicule_donne_nan():
    assert np.isnan(indicateurs.quantile_classes(np.zeros((1, 8)), LO, HI, 0.85)[0])


# --- nettoyage -----------------------------------------------------------------
def _mini_export():
    t = pd.date_range("2026-09-07", periods=3 * 96, freq="15min")
    df = pd.DataFrame({"radar_id": "R01", "debut_intervalle": t, "vitesse_moy": 35.0, "vitesse_max": 40})
    for c, *_ in CLASSES:
        df[c] = 0
    df["nb_30_40"] = 5
    df["nb_vehicules"] = 5
    return df


def test_completion_des_intervalles_absents():
    df = _mini_export().drop(index=[10, 11, 12])
    out = nettoyage.completer_grille(df, CLASSES, config, nettoyage.Journal())
    assert len(out) == 3 * 96
    trous = out[~out["present_dans_export"]]
    assert len(trous) == 3 and (trous["nb_vehicules"] == 0).all()


def test_doublons_et_total_incoherent():
    df = _mini_export()
    df = pd.concat([df, df.iloc[[0]]])
    df.loc[df.index[5], "nb_vehicules"] = 999
    out = nettoyage.nettoyer(df, CLASSES, config, nettoyage.Journal())
    assert len(out) == 3 * 96
    assert (out["nb_vehicules"] == 5).all()


def test_jour_de_panne_et_trou_en_journee():
    df = _mini_export()
    jour2 = df["debut_intervalle"].dt.day == 8
    trou_j3 = (df["debut_intervalle"].dt.day == 9) & df["debut_intervalle"].dt.hour.between(10, 13)
    df = df[~jour2 & ~trou_j3]
    grille = nettoyage.completer_grille(df, CLASSES, config, nettoyage.Journal())
    q = nettoyage.qualite_jours(grille, config).set_index("date")
    assert q["jour_valide"].tolist() == [True, False, False]
    assert "aucune donnée" in q["motif_invalidite"].iloc[1]
    assert "trou" in q["motif_invalidite"].iloc[2]


# --- bout en bout sur les données simulées ---------------------------------------
@pytest.fixture(scope="module")
def tables(tmp_path_factory):
    return executer(config, dossier_sortie=tmp_path_factory.mktemp("out"), verbeux=False)


def test_tables_produites(tables):
    attendues = {"mesures_15min", "indicateurs_jour", "synthese_avant_apres", "effet_corrige_temoin",
                 "effet_dans_le_temps", "profil_horaire", "distribution_vitesses", "qualite_donnees", "etat_parc"}
    assert attendues == set(tables)
    assert all(len(t) > 0 for t in tables.values())


def test_coherence_avec_les_vitesses_exactes(tables):
    """Les données simulées contiennent les vraies vitesses : on vérifie nos estimations."""
    ref = pd.read_csv(config.DOSSIER_DONNEES / "indicateurs_journaliers.csv", parse_dates=["date"])
    m = ref.merge(tables["indicateurs_jour"], on=["radar_id", "date"], suffixes=("_ref", ""))
    assert len(m) == len(ref)
    assert (m["nb_vehicules"] == m["nb_vehicules_ref"]).all()
    assert (m["vitesse_moy"] - m["vitesse_moy_ref"]).abs().max() < 0.05
    assert (m["v85"] - m["v85_ref"]).abs().mean() < 0.7
    assert (m["taux_depassement_pct"] - 100 * m["taux_depassement"]).abs().mean() < 2


def test_effet_corrige_negatif_sur_tous_les_radars(tables):
    e = tables["effet_corrige_temoin"]
    v = e[e["indicateur"] == "vitesse_moy"]
    assert set(v["radar_id"]) == {"R01", "R02", "R03", "R04"}
    assert (v["ic95_haut"] < 0).all()


def test_etat_parc_contient_les_radars_hs(tables):
    p = tables["etat_parc"].set_index("radar_id")
    assert not p.loc["R05", "donnees_disponibles"]
    assert p.loc["R01", "nb_jours_valides"] == 56


def test_export_au_format_different(tmp_path):
    """Simule un export 'mairie' : autres noms de colonnes, ';', un jour de panne, des doublons."""
    brut = pd.read_csv(config.FICHIER_EXPORT)
    brut = brut[~((brut["radar_id"] == "R02") & brut["debut_intervalle"].str.startswith("2026-10-05"))]
    brut = pd.concat([brut, brut.head(20)])
    brut = brut.rename(columns={"radar_id": "Appareil", "debut_intervalle": "Date heure", "nb_vehicules": "Total"})
    brut["Date heure"] = pd.to_datetime(brut["Date heure"]).dt.strftime("%d/%m/%Y %H:%M")
    chemin = tmp_path / "export_mairie.csv"
    brut.to_csv(chemin, sep=";", index=False)

    cfg = copie_config(
        MAPPING_COLONNES={"Appareil": "radar_id", "Date heure": "debut_intervalle", "Total": "nb_vehicules",
                          "vitesse_moy": "vitesse_moy", "vitesse_max": "vitesse_max"},
        SEPARATEUR_ENTREE=";", FORMAT_HORODATAGE="%d/%m/%Y %H:%M")
    t = executer(cfg, fichier_export=chemin, dossier_sortie=tmp_path / "out", verbeux=False)
    q = t["qualite_donnees"].set_index(["radar_id", "date"])
    assert not q.loc[("R02", pd.Timestamp("2026-10-05")), "jour_valide"]
    assert q["jour_valide"].sum() == len(q) - 1
