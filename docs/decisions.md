# Décisions techniques — Projet Parcoursup

- Périmètre : sessions 2023, 2024 et 2025 (open data MESR / SIES, licence Etalab 2.0).
- Stockage : CSV bruts dans data/raw/ (ignorés par Git), table propre exportée en parquet dans data/processed/parcoursup_2023_2025.parquet.
- Colonnes standardisées : session, filiere_agregee, statut, region, departement, formation, nb_candidats, capacite, taux_acces, pct_admis_boursiers.
- Méthode : ratio nb_candidats / capacite, signalement des petites capacités (< 10 places), chemins relatifs avec pathlib (jamais de chemin en dur de machine).