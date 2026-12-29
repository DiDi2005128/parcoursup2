# Décisions techniques — Projet Parcoursup (2023–2025)

## 1. Périmètre et cadre méthodologique
- **Source officielle** : Données ouvertes Parcoursup, MESR (SIES), sessions `2023`, `2024` et `2025`, sous **licence ouverte Etalab 2.0**.
- **Nature de l'analyse** : Strictement **exploratoire et descriptive**. **Zéro modèle prédictif, zéro machine learning (ML)**, aucune inférence causale (rappel explicite *corrélation ≠ causalité* dans le dashboard).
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
- **Ratio agrégé vs médiane des ratios** :
  - `ratio_agrege` = `somme(nb_candidats) / somme(capacite)` sur le périmètre : il pondère chaque formation par sa capacité d'accueil et mesure la tension globale par place offerte (ex. `16.4` sur 2023–2025).
  - `ratio_median` = `médiane(nb_candidats / capacite)` par formation (ex. `11.6` sur 2023–2025) : il reflète la formation « typique » sans être distordu par quelques formations à très forte demande ou très faible capacité (`< 10` places). Les deux sont affichés ensemble pour éviter tout biais d'agrégation.
- **Gestion des cas limites du ratio (`capacite == 0`, `NaN`, `±inf`)** :
  - Toute division par zéro (`capacite == 0`), valeur négative (`< 0`), `NaN` / `<NA>` ou `±inf` produit systématiquement `NaN` (sortie `float64`, zéro `ZeroDivisionError`, zéro `inf`).
  - Lors des agrégations (`agreger_par`, `calculer_ratio_global`), `ratio_agrege` est calculé **uniquement sur les paires valides** `(nb_candidats >= 0, capacite > 0)` afin qu'une ligne sans capacité renseignée ne fausse pas le ratio des autres formations du groupe.
- **Petites capacités (`petite_capacite`)** :
  - Seuil fixé à `SEUIL_PETITE_CAPACITE = 10` places (`0 <= capacite < 10`, valeurs manquantes/négatives à `False`), en cohérence avec `src/loading.py`.
  - Un filtre global dans la barre latérale permet d'exclure ces formations pour tester la robustesse des constats.

## 4. Choix de visualisation et d'interface (`app/dashboard.py`)
- **Refus des données factices** : Suppression de `fake_data()`. Si `data/processed/parcoursup_2023_2025.parquet` est absent, le dashboard affiche un état bloquant explicite avec les commandes exactes de génération.
- **Accessibilité et sobriété éditoriale** : Graphiques Altair sur fond clair (`#F7F8FA` / `#FFFFFF`, bordures `#E5E7EB`) avec palette sobre bleu ardoise / gris acier (`#1E3A5F`, `#94A3B8`, `#CBD5E1`) contrastée et lisible en niveaux de gris, valeurs directes en bout de barre, axes nommés sans troncature (`labelLimit=0`), titres orientés constat chiffré et mention Etalab 2.0 + périmètre/date.
- **Lecture territoriale critique** : Sélecteur permettant d'isoler la France métropolitaine des territoires hors métropole (`DROM-COM` & `Etranger`), accompagné d'une alerte chiffrée sur le faible volume de `Etranger`.
- **Export utilisateur** : Bouton d'export CSV encodé en `utf-8-sig` (ouverture directe des accents sous Excel) sur le périmètre filtré.

## 5. Qualité logicielle et reproductibilité
- Chemins relatifs construits via `pathlib.Path(__file__).resolve().parent.parent`.
- Tests unitaires isolés dans `tests/test_indicators.py` (`pytest` configuré via `pyproject.toml`).
- Respect PEP 8 vérifié avec `ruff`.
