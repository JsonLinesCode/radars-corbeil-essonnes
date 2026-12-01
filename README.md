# Observatoire des vitesses — Corbeil-Essonnes (ENV 5001)

Projet **ENV 5001** (*Initiation à la RSE & Redirection Écologique du Numérique* — Télécom SudParis) en partenariat avec la **Ville de Corbeil-Essonnes** (Direction Transition Écologique).

> ⚠️ **Avertissement :** Tant que `SOURCE_DONNEES = "simulee"` dans `pipeline/config.py`, les jeux de données et le prototype `index.html` reposent sur des **données simulées** pour le développement en attendant l'extraction réelle des radars Evolis Vision.

## Structure du dépôt

```text
.
├── index.html                  # Prototype de dashboard statique (compatible GitHub Pages)
├── pipeline/                   # Pipeline Python de nettoyage, enrichissement et calcul d'indicateurs
│   ├── config.py               # Seul fichier à adapter lors de l'arrivée des vraies données
│   ├── run_pipeline.py         # Point d'entrée CLI
│   ├── radars_pipeline/        # Modules (lecture, nettoyage, enrichissement, indicateurs, export)
│   ├── tests/                  # Suite de tests unitaires (pytest)
│   ├── output/                 # Tables CSV générées + metadata.json + rapport_qualite.md
│   └── exemple_nathan/         # Notebook et graphiques de référence
├── radars_sim/                 # Générateur de données simulées (scénario avant/après + témoin)
├── docs/
│   └── ACV_Radars_Corbeil_Essonnes.pdf  # Analyse du cycle de vie (Software & Hardware)
└── requirements.txt
```

## Visualiser le dashboard

* **En local :** ouvrir directement [`index.html`](index.html) dans un navigateur (aucun serveur ni requête externe requis).
* **En ligne :** activer **GitHub Pages** sur la branche `main` (dossier `/ (root)`).

## Lancer la pipeline & les tests

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cd pipeline
python run_pipeline.py
python -m pytest -q
```

Pour exécuter la pipeline sur un export réel :

```bash
python run_pipeline.py --export chemin/vers/export_evolis.xlsx --out output_reel
```

## Équipe (Sujet MSA #3 — Groupe #2)

* **Josselin Robert** — Chef de projet (Lead)
* **Stéphane Zink** — Co-chef de projet (Co-lead) & Référent Terrain
* **Clémentine Perron-Coffin** — Référente Livrables & Qualité
* **Arthur Perrin** — Référent Données & Trafic
* **Antoine Ramel** — Référent Data Engineering
* **Hugo Szlaski** — Référent Éco-conception & RSE
* **Nathan Youkoudjouo** — Référent Prototypage & UI
