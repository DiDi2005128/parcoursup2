# Journal des anomalies — Projet Parcoursup (2023–2025)

Ce journal recense les anomalies de données, de schéma et d'application identifiées lors de l'audit du dépôt `parcoursup2`, ainsi que les remédiations appliquées ou à surveiller.

## Synthèse

| ID | Domaine | Symptôme | Remédiation retenue | Statut |
| --- | --- | --- | --- | --- |
| ANO-01 | Ratio candidats / capacité | 7 lignes à `capacite == 0` (2023–2025) généreraient division par zéro ou `inf` | Retourner `NaN` et exclure des sommes appariées | Traité (`src/loading.py`, `src/indicators.py`) |
| ANO-02 | Types & manquants | 188 `region`, 3 `departement`, 234 `taux_acces` manquants ; virgules décimales éventuelles | Conversion `,` -> `.`, neutralisation `inf` -> `NaN`, filtre `"Non renseignée"` | Traité (`src/loading.py`, `src/indicators.py`, `app/dashboard.py`) |
| ANO-03 | Petites capacités (`< 10` places) | 1 753 formations (< 10 places sur 42 200) amplifient les ratios extrêmes | Indicateur booléen `petite_capacite` + filtre optionnel | Traité (`src/indicators.py`, `app/dashboard.py`) |
| ANO-04 | Libellés inter-sessions | Noms de régions divergents (2023 vs 2024–2025) et statuts `Privé*` | Mapping `CORRECTIONS_REGIONS` et regroupement `Privé` | Traité (`src/loading.py`) |
| ANO-05 | Schéma `loading.py` vs `dev_xlsx_to_parquet.py` | `departement` (nom vs code), colonnes et indicateurs différents | `src/loading.py` fait foi ; `dashboard.py` recalcule les indicateurs | Traité (`app/dashboard.py`) |
| ANO-06 | Données factices & sous-module | Fallback `fake_data()` en l'absence de Parquet ; gitlink vide `projet1-parcoursup` | `fake_data()` supprimé (état bloquant) ; gitlink à nettoyer | Traité / À valider |
| ANO-07 | Zone « Etranger » | 15 formations (486 places, session 2023 uniquement) produisant un ratio atypique (`45.5`) | Encart critique dynamique + sélecteur métropole / hors métropole | Traité (`app/dashboard.py`) |

---

## Fiches détaillées

### ANO-01 — Capacité nulle ou invalide (`capacite <= 0`)
- **Origine** : Lignes Parcoursup sans capacité ouverte déclarée ou avec capacité nulle (`0`) : **7 lignes** observées sur les 42 200 formations 2023–2025.
- **Risque** : `ZeroDivisionError`, valeurs `inf` / `-inf` bloquant le rendu Altair, ou gonflement du ratio agrégé si les candidats de ces lignes sont divisés par les places d'autres formations.
- **Traitement** : `calculer_ratio_candidats_capacite()` retourne `NaN` si `capacite <= 0` ou `nb_candidats < 0`. `calculer_ratio_global()` et `agreger_par()` ne somment que les paires valides `(nb_candidats >= 0, capacite > 0)`.

### ANO-02 — Valeurs manquantes (`NaN` / `<NA>`) et séparateur décimal `,`
- **Origine** : Exports CSV OpenDataSoft / MESR contenant potentiellement des virgules décimales ou des champs manquants (sur 42 200 lignes 2023–2025 : **188** régions, **3** départements et **234** `taux_acces` manquants).
- **Risque** : Échec de cast numérique, fuite de `pd.NA` vers NumPy / Altair, ou perte silencieuse des lignes sans région lors du filtrage par défaut.
- **Traitement** : Remplacement `,` -> `.` dans `src/loading.py` ; conversion systématique vers `float64` avec neutralisation des `inf` dans `src/indicators.py` ; libellé `"Non renseignée"` conservé dans le filtre régional de `app/dashboard.py`.

### ANO-03 — Formations à petite capacité (`< 10` places)
- **Origine** : Formations sélectives ou spécialisées à très petit effectif (`0 <= capacite < 10`) : **1 753 formations** observées sur 42 200 (2023–2025).
- **Risque** : Effet de levier sur le ratio candidats/place pouvant tromper la lecture si présenté sans mise en garde.
- **Traitement** : Colonne booléenne `petite_capacite` (`SEUIL_PETITE_CAPACITE = 10`), comptage dans les KPIs, encart Limites visible et case à cocher dans la barre latérale du dashboard pour tester la sensibilité sans ces formations.

### ANO-04 — Variations de libellés entre millésimes (2023 vs 2024–2025)
- **Origine** : Changements d'écriture de régions (`"Grand-Est"` vs `"Grand Est"`, `"Centre"` vs `"Centre-Val de Loire"`, `"Réunion"` vs `"La Réunion"`, etc.) et granularité des statuts privés (`"Privé sous contrat..."`, `"Privé hors contrat"`).
- **Risque** : Éclatement d'une même région ou du secteur privé sur plusieurs barres dans les visualisations.
- **Traitement** : Normalisation via `CORRECTIONS_REGIONS` et regroupement `Privé* -> Privé` dans `src/loading.py`.
- **Vérification sur les 3 CSV consolidés (42 200 lignes)** : 21 régions harmonisées (plus 188 valeurs manquantes) et 2 statuts stricts (`Public` : 33 059 ; `Privé` : 9 141).

### ANO-05 — Divergence de schéma entre `src/loading.py` et `scripts/dev_xlsx_to_parquet.py`
- **Origine** : `src/loading.py` renomme `"Département de l’établissement"` en `departement` (nom complet) et ajoute `ratio_pression` / `petite_capacite` après dédoublonnage sur `(session, cod_aff_form)`. `scripts/dev_xlsx_to_parquet.py` renomme `"Code départemental..."` en `departement` et n'ajoute pas les indicateurs calculés.
- **Risque** : Incohérence des colonnes si le Parquet a été généré via le script de dev Excel.
- **Traitement** : Le pipeline officiel est `src/download.py` + `src/loading.py`. Par sécurité, `app/dashboard.py` appelle `preparer_indicateurs()` au chargement pour recalculer `ratio_pression` et `petite_capacite` selon la même règle métier.

### ANO-06 — Suppression de `fake_data()` et présence du gitlink `projet1-parcoursup`
- **Origine** : L'ébauche initiale du dashboard générait des données aléatoires (`fake_data()`) lorsque le Parquet manquait ; par ailleurs, la racine contient une entrée gitlink `projet1-parcoursup` vide.
- **Risque** : Confusion entre données synthétiques et données officielles MESR lors d'une démonstration.
- **Traitement** : `fake_data()` entièrement supprimé ; le dashboard bloque l'affichage avec les instructions exactes de génération du Parquet réel. Nettoyage du gitlink `projet1-parcoursup` à valider sur `main` avec le binôme.

### ANO-07 — Volume très faible et discontinuité temporelle de la zone « Etranger »
- **Origine** : Dans le jeu consolidé 2023–2025, la modalité `region == "Etranger"` ne regroupe que **15 formations** (**486 places** cumulées, dont **1** à `< 10` places), présentes **uniquement en 2023** (absente en 2024 et 2025).
- **Risque** : Son ratio agrégé (`45.5` candidats/place) place « Etranger » en tête du classement régional devant l'Île-de-France (`24.6`), alors que son périmètre est sans commune mesure avec celui d'une région métropolitaine.
- **Traitement** : `app/dashboard.py` affiche une note critique chiffrée dès que « Etranger » figure dans le périmètre et propose un sélecteur de comparaison (`Toutes les zones`, `France métropolitaine uniquement`, `Hors métropole`).
