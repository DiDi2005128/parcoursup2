# Décisions techniques — Projet Parcoursup (2023–2025)

## 1. Périmètre et cadre méthodologique
- **Source officielle** : Données ouvertes Parcoursup, MESR (SIES), sessions `2023`, `2024` et `2025`, sous **licence ouverte Etalab 2.0**.
- **Nature de l'analyse** : Strictement **exploratoire et descriptive**. Aucun modèle prédictif, aucune inférence causale (rappel explicite *corrélation ≠ causalité* dans le dashboard).
- **Respect des données** : Aucune donnée brute lourde ni aucun fichier `.parquet` versionné dans Git (`data/` ignoré via `.gitignore`). Aucun chemin absolu ni secret dans le code.

## 2. Architecture et séparation des responsabilités
- `src/download.py` : Téléchargement en streaming des CSV annuels depuis l'API OpenDataSoft du MESR vers `data/raw/`.
- `src/loading.py` : Standardisation sur 10 colonnes de référence, dédoublonnage sur `(session, cod_aff_form)`, harmonisation des régions et du statut (`Public` / `Privé`), export vers `data/processed/parcoursup_2023_2025.parquet`.
- `src/indicators.py` : **Source unique de vérité** des calculs descriptifs (fonctions pures, typées, testées sous `pytest`).
- `app/dashboard.py` : Interface Streamlit + graphiques Altair uniquement dédiée au filtrage, à la mise en forme et à la restitution.

## 3. Règles de calcul des indicateurs (`src/indicators.py`)
- **Distinction pression vs taux d'accès** :
  - `ratio_pression` = `nb_candidats / capacite` (mesure la demande brute par place offerte).
  - `taux_acces` = indicateur officiel fourni directement par le MESR (non recalculable depuis l'open data faute de rang du dernier appelé et des désistements).
- **Gestion des cas limites du ratio** :
  - `capacite == 0`, valeurs négatives (`< 0`), `NaN` / `<NA>` ou `±inf` produisent systématiquement `NaN` (sortie `float64`, zéro `ZeroDivisionError`, zéro `inf`).
  - Lors des agrégations (`agreger_par`, `calculer_ratio_global`), `ratio_agrege = somme(nb_candidats) / somme(capacite)` est calculé **uniquement sur les paires valides** `(nb_candidats >= 0, capacite > 0)` afin qu'une ligne sans capacité renseignée ne fausse pas le ratio des autres formations du groupe.
- **Petites capacités (`petite_capacite`)** :
  - Seuil fixé à `SEUIL_PETITE_CAPACITE = 10` places (`0 <= capacite < 10`, valeurs manquantes/négatives à `False`), en cohérence avec `src/loading.py`.
  - Un filtre global dans la barre latérale permet d'exclure ces formations pour tester la robustesse des constats.

## 4. Choix de visualisation et d'interface (`app/dashboard.py`)
- **Refus des données factices** : Suppression de `fake_data()`. Si `data/processed/parcoursup_2023_2025.parquet` est absent, le dashboard affiche un état bloquant explicite avec les commandes exactes de génération.
- **Accessibilité et lisibilité** : Graphiques Altair utilisant les palettes `viridis` et `cividis` (adaptées aux déficiences de vision des couleurs), axes systématiquement nommés avec unités, titres orientés constat chiffré et mention Etalab 2.0 + périmètre/date.
- **Export utilisateur** : Bouton d'export CSV encodé en `utf-8-sig` (ouverture directe des accents sous Excel) sur le périmètre filtré.

## 5. Qualité logicielle et reproductibilité
- Chemins relatifs construits via `pathlib.Path(__file__).resolve().parent.parent`.
- Tests unitaires isolés dans `tests/test_indicators.py` (`pytest` configuré via `pyproject.toml`).
- Respect PEP 8 vérifié avec `ruff`.
