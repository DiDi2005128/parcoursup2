# Sélectivité sur Parcoursup (2023–2025)

Tableau de bord exploratoire et descriptif sur la sélectivité des formations post-bac Parcoursup (sessions 2023, 2024 et 2025), conforme au cahier des charges `CDC-DIA2-UE01-2026`.

- **Source des données** : Parcoursup, MESR (SIES) — licence ouverte **Etalab 2.0**.
- **Approche** : Analyse strictement descriptive et exploratoire (aucun modèle prédictif, aucune inférence causale, aucune donnée factice).

---

## Démarrage rapide (< 10 s si les données Parquet sont déjà prêtes)

Depuis la racine du dépôt :

```bash
# Directement depuis la racine du projet :
.venv/bin/streamlit run app/dashboard.py

# Ou en activant d'abord l'environnement virtuel :
source .venv/bin/activate
streamlit run app/dashboard.py
```

Si `data/processed/parcoursup_2023_2025.parquet` est absent, l'application bloque volontairement l'affichage et indique la procédure de préparation ci-dessous.

---

## Installation complète & préparation des données (première exécution)

```bash
# Création de l'environnement et installation des dépendances
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Téléchargement des CSV bruts 2023-2025 (dans data/raw/, ignoré par Git)
python3 src/download.py

# Nettoyage, dédoublonnage et export Parquet (dans data/processed/)
python3 src/loading.py

# Lancement du dashboard
streamlit run app/dashboard.py
```

---

## Vérifications qualité (`pytest` & `ruff`)

```bash
# Exécuter les tests unitaires des indicateurs
pytest -v

# Vérifier le style PEP 8 et les imports
ruff check .
```

---

## Structure du dépôt

```text
parcoursup2/
├── .streamlit/
│   └── config.toml           # Thème clair institutionnel (#F7F8FA / #FFFFFF / #1E3A5F)
├── app/
│   └── dashboard.py          # Interface Streamlit + graphiques Altair sobres
├── docs/
│   ├── anomalies.md          # Journal des anomalies identifiées (ANO-01..ANO-07)
│   ├── decisions.md          # Décisions méthodologiques et techniques
│   └── questions.md          # Questions de cadrage exploratoires
├── scripts/
│   └── dev_xlsx_to_parquet.py # Utilitaire de conversion XLSX ponctuelle (dev)
├── src/
│   ├── __init__.py
│   ├── download.py           # Téléchargement open data MESR (2023-2025)
│   ├── indicators.py         # Fonctions pures (ratios, petites capacités, agrégations)
│   └── loading.py            # Consolidation et export Parquet
├── tests/
│   └── test_indicators.py    # Tests unitaires (division par 0, NaN, inf, agrégations)
├── pyproject.toml            # Configuration pytest et ruff
├── requirements.txt          # Dépendances Python du projet
└── README.md
```

---

## Indicateurs et précautions de lecture

- **Pression candidats / place (`ratio_pression`)** : ratio `nb_candidats / capacite` (`NaN` si `capacite <= 0`). En agrégation, seules les paires valides `(nb_candidats >= 0, capacite > 0)` sont sommées.
- **Taux d'accès MESR (`taux_acces`)** : indicateur officiel publié par le MESR, non recalculable depuis les effectifs agrégés open data.
- **Petites capacités (`< 10` places)** : signalées via `petite_capacite` et filtrables dans la barre latérale du dashboard.
- **Limites & anomalies** : voir [docs/anomalies.md](docs/anomalies.md) et [docs/decisions.md](docs/decisions.md).
