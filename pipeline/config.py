"""
Configuration de la pipeline radars pédagogiques (Corbeil-Essonnes).

C'est le SEUL fichier à modifier quand les vraies données de la mairie arrivent :
chemins, correspondance des colonnes, format des dates, hypothèses de nettoyage.
"""
from datetime import date
from pathlib import Path

# -----------------------------------------------------------------------------
# Chemins
# -----------------------------------------------------------------------------
RACINE = Path(__file__).resolve().parent
DOSSIER_DONNEES = RACINE.parent / "radars_sim" / "data"

FICHIER_EXPORT = DOSSIER_DONNEES / "export_radar_15min.csv"   # export constructeur (CSV ou Excel)
FICHIER_SITES = DOSSIER_DONNEES / "sites.csv"                 # référentiel des radars
FICHIER_METEO = DOSSIER_DONNEES / "meteo_simulee.csv"         # optionnel (date, pluie)
DOSSIER_SORTIE = RACINE / "output"

# "simulee" tant qu'on travaille sur les données d'Arthur, "reelle" ensuite.
# Recopié dans output/metadata.json pour que le dashboard affiche un bandeau.
SOURCE_DONNEES = "simulee"

# -----------------------------------------------------------------------------
# Lecture de l'export : correspondance "nom dans le fichier brut" -> "nom standard"
# Le vrai export Evolis aura sûrement d'autres noms : il suffit de changer la
# partie gauche. Exemple : "Date/Heure": "debut_intervalle".
# -----------------------------------------------------------------------------
MAPPING_COLONNES = {
    "radar_id": "radar_id",
    "debut_intervalle": "debut_intervalle",
    "nb_vehicules": "nb_vehicules",
    "vitesse_moy": "vitesse_moy",
    "vitesse_max": "vitesse_max",
}
SEPARATEUR_ENTREE = ","          # ";" pour un CSV exporté depuis un Excel français
DECIMALE_ENTREE = "."            # "," pour un CSV français
FORMAT_HORODATAGE = None         # ex. "%d/%m/%Y %H:%M" ; None = détection automatique
PAS_MINUTES = 15                 # pas de temps de l'export

# Colonnes de comptage par classe de vitesse, après renommage.
# Format attendu : nb_<borne_inf>_<borne_sup> ou nb_<borne_inf>_plus (classe [inf, sup[).
MOTIF_CLASSES = r"^nb_(\d+)_(\d+|plus)$"
BORNE_SUP_DERNIERE_CLASSE = 100  # km/h : borne haute supposée de la classe "80 et plus"

# -----------------------------------------------------------------------------
# Nettoyage
# -----------------------------------------------------------------------------
VITESSE_MOY_MIN = 5              # km/h : en dessous, la ligne est jugée aberrante
VITESSE_MOY_MAX = 150            # km/h : au-dessus, idem
# Un jour est "non valide" (panne, batterie vide...) si :
SEUIL_VOLUME_JOUR = 0.30         #  - son volume < 30 % du volume médian du radar pour ce type de jour
TROU_MAX_HEURES = 2.0            #  - ou s'il manque plus de 2 h consécutives de données entre 6 h et 22 h
HEURE_DEBUT_CONTROLE, HEURE_FIN_CONTROLE = 6, 22

# -----------------------------------------------------------------------------
# Enrichissement
# -----------------------------------------------------------------------------
MARGE_DEPASSEMENT_IMPORTANT = 10  # km/h : "dépassement important" = vitesse > limite + 10

# Vacances scolaires (Toussaint 2026, zone C) et jours fériés : À VÉRIFIER.
VACANCES_SCOLAIRES = [(date(2026, 10, 17), date(2026, 11, 1))]
JOURS_FERIES = [date(2026, 11, 1), date(2026, 11, 11)]

# Découpage de la journée (heures de début incluses, heures de fin exclues)
PERIODES_JOURNEE = {
    "pointe_matin": (7, 10),
    "pointe_soir": (16, 19),
    "nuit": (22, 6),             # passe minuit
}                                # le reste = "journee"

# -----------------------------------------------------------------------------
# Export
# -----------------------------------------------------------------------------
SEPARATEUR_SORTIE = ","          # mettre ";" si Nathan ouvre les CSV dans un Excel français
DECIMALE_SORTIE = "."
