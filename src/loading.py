"""Chargement, nettoyage et consolidation des données Parcoursup (2023-2025).

Lit les 3 CSV bruts dans `data/raw/`, standardise les 10 colonnes utiles,
ajoute les indicateurs de sélectivité (`ratio_pression` et `petite_capacite`)
et sauvegarde le tout dans `data/processed/parcoursup_2023_2025.parquet`.
"""

from pathlib import Path

import pandas as pd

# Chemins relatifs depuis la racine du dépôt (pour que ça marche sur les PC du binôme)
ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
OUTPUT_PATH = PROCESSED_DIR / "parcoursup_2023_2025.parquet"

SESSIONS = [2023, 2024, 2025]

# Mapping entre les noms exacts des colonnes dans les CSV du ministère (identiques
# sur 2023, 2024 et 2025) et notre schéma standardisé de 10 colonnes.
# NB : les en-têtes officiels utilisent l'apostrophe courbe `’` et `…`.
COLONNES_MAPPING = {
    "Session": "session",
    "Filière de formation très agrégée": "filiere_agregee",
    "Statut de l’établissement de la filière de formation (public, privé…)": "statut",
    "Région de l’établissement": "region",
    "Département de l’établissement": "departement",
    "Filière de formation": "formation",
    "Effectif total des candidats pour une formation": "nb_candidats",
    "Capacité de l’établissement par formation": "capacite",
    "Taux d’accès": "taux_acces",
    "% d’admis néo bacheliers boursiers": "pct_admis_boursiers",
}

# Certaines régions changent légèrement d'écriture entre 2023 et 2024-2025
# (ex. "Grand Est" vs "Grand-Est", "Centre-Val de Loire" vs "Centre").
# On les harmonise pour que les regroupements par région soient justes.
CORRECTIONS_REGIONS = {
    "Centre": "Centre-Val de Loire",
    "Grand-Est": "Grand Est",
    "Nouvelle Aquitaine": "Nouvelle-Aquitaine",
    "Pays-de-la-Loire": "Pays de la Loire",
    "Réunion": "La Réunion",
    "Provence Alpes Côte d'Azur": "Provence-Alpes-Côte d'Azur",
}


def charger_session(session: int) -> pd.DataFrame:
    """Charge un CSV annuel avec le bon séparateur (`;`) et l'encodage UTF-8 BOM."""
    fichier = RAW_DIR / f"parcoursup_{session}.csv"

    # `utf-8-sig` enlève automatiquement le caractère invisible BOM en début de fichier
    df = pd.read_csv(fichier, sep=";", encoding="utf-8-sig", low_memory=False)

    # On garde aussi `cod_aff_form` le temps de vérifier les doublons (retiré ensuite)
    colonnes_a_garder = list(COLONNES_MAPPING.keys()) + ["cod_aff_form"]
    df = df[colonnes_a_garder].rename(columns=COLONNES_MAPPING)
    return df


def nettoyer_donnees(dfs: list[pd.DataFrame]) -> pd.DataFrame:
    """Concatène les sessions, nettoie les types/modalités et calcule les indicateurs."""
    # 1. Empilement des 3 millésimes dans une seule table
    df = pd.concat(dfs, ignore_index=True)

    # 2. Suppression des éventuels doublons sur la clé (session + cod_aff_form)
    # On vérifie avant d'enlever `cod_aff_form`, sinon deux lycées différents avec
    # la même formation et les mêmes effectifs pourraient passer pour des doublons.
    nb_avant = len(df)
    df = df.drop_duplicates(subset=["session", "cod_aff_form"]).copy()
    nb_doublons = nb_avant - len(df)
    df = df.drop(columns=["cod_aff_form"])
    print(f"\nDoublons supprimés : {nb_doublons}")

    # 3. Nettoyage des colonnes texte (suppression des espaces en trop)
    for col in ("filiere_agregee", "statut", "region", "departement", "formation"):
        df[col] = df[col].astype("string").str.strip()

    # Dans les CSV bruts, le privé a plusieurs sous-catégories ("Privé sous contrat...",
    # "Privé hors contrat", etc.) : on simplifie tout en "Public" vs "Privé".
    df.loc[df["statut"].str.startswith("Privé", na=False), "statut"] = "Privé"

    # Harmonisation des noms de régions entre 2023 et 2024-2025
    df["region"] = df["region"].replace(CORRECTIONS_REGIONS)

    # 4. Conversion propre des colonnes numériques
    df["session"] = pd.to_numeric(df["session"], errors="coerce").astype("int64")
    for col in ("nb_candidats", "capacite", "taux_acces", "pct_admis_boursiers"):
        if not pd.api.types.is_numeric_dtype(df[col]):
            df[col] = df[col].astype("string").str.replace(",", ".", regex=False)
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["nb_candidats"] = df["nb_candidats"].astype("Int64")
    df["capacite"] = df["capacite"].astype("Int64")
    df["taux_acces"] = df["taux_acces"].astype("float64")
    df["pct_admis_boursiers"] = df["pct_admis_boursiers"].astype("float64")

    # 5. Colonnes calculées pour le dashboard
    # Ratio de pression = candidats / capacité (NaN si capacité vaut 0 pour éviter inf)
    capacites_valides = df["capacite"].astype("float64").where(df["capacite"] > 0)
    df["ratio_pression"] = df["nb_candidats"].astype("float64") / capacites_valides

    # Booléen pour repérer les petites formations (< 10 places), plus sensibles aux écarts
    df["petite_capacite"] = (df["capacite"] < 10).fillna(False).astype(bool)

    return df.reset_index(drop=True)


def afficher_resume(df: pd.DataFrame) -> None:
    """Affiche un bilan rapide en console (volumes, manquants et aperçu)."""
    print(f"Table finale : {len(df):,} lignes x {df.shape[1]} colonnes")

    print("\n--- Lignes par session ---")
    print(df["session"].value_counts().sort_index().to_string())

    print("\n--- Répartition Public / Privé ---")
    print(df["statut"].value_counts(dropna=False).to_string())

    print("\n--- Valeurs manquantes ---")
    manquants = df.isna().sum()
    manquants = manquants[manquants > 0]
    if manquants.empty:
        print("Aucune valeur manquante.")
    else:
        print(manquants.to_string())

    print(f"\nFormations à petite capacité (< 10 places) : {df['petite_capacite'].sum():,}")
    print("\n--- Aperçu des 5 premières lignes ---")
    print(df.head(5).to_string())


def main() -> None:
    """Charge les 3 sessions, nettoie les données et exporte le fichier Parquet."""
    dfs = []
    for session in SESSIONS:
        df_session = charger_session(session)
        print(f"[{session}] {len(df_session):,} lignes chargées")
        dfs.append(df_session)

    df_final = nettoyer_donnees(dfs)
    afficher_resume(df_final)

    # Création du dossier `data/processed/` si besoin puis export en Parquet
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    df_final.to_parquet(OUTPUT_PATH, index=False)
    taille_mo = OUTPUT_PATH.stat().st_size / 1e6
    print(f"\nExport terminé : {OUTPUT_PATH.relative_to(ROOT)} ({taille_mo:.2f} Mo)")


if __name__ == "__main__":
    main()
