"""Chargement, nettoyage et consolidation des données Parcoursup (2023-2025).

Lit les 3 CSV bruts depuis `data/raw/`, harmonise les noms de colonnes et
les modalités (`statut`, `region`), calcule les indicateurs de sélectivité
(`ratio_pression`, `petite_capacite`) et exporte la table finale en Parquet
dans `data/processed/parcoursup_2023_2025.parquet`.
"""

from pathlib import Path

import numpy as np
import pandas as pd

# Chemins relatifs depuis la racine du dépôt (évite tout chemin en dur)
ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
OUTPUT_PATH = PROCESSED_DIR / "parcoursup_2023_2025.parquet"

SESSIONS = (2023, 2024, 2025)

# Correspondance entre les colonnes exactes des CSV MESR (identiques sur 2023-2025)
# et notre schéma standardisé de 10 colonnes.
# Attention aux caractères spéciaux dans les en-têtes officiels : apostrophe
# typographique `’` et points de suspension `…`.
COLONNES_SOURCE = {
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

# Clé métier conservée temporairement pour repérer d'éventuels vrais doublons
# avant de projeter le DataFrame sur les 10 colonnes finales.
CLE_METIER_RAW = "cod_aff_form"

# Entre 2023 et 2024-2025, certaines régions changent légèrement d'orthographe
# dans les fichiers officiels (tirets ou article "La"). On les unifie ici
# pour éviter que des régions soient coupées en deux sur les graphiques.
HARMONISATION_REGIONS = {
    "Centre": "Centre-Val de Loire",
    "Grand-Est": "Grand Est",
    "Nouvelle Aquitaine": "Nouvelle-Aquitaine",
    "Pays-de-la-Loire": "Pays de la Loire",
    "Réunion": "La Réunion",
    "Provence Alpes Côte d'Azur": "Provence-Alpes-Côte d'Azur",
}

ORDRE_COLONNES = [
    "session",
    "filiere_agregee",
    "statut",
    "region",
    "departement",
    "formation",
    "nb_candidats",
    "capacite",
    "taux_acces",
    "pct_admis_boursiers",
    "ratio_pression",
    "petite_capacite",
]


def charger_csv_session(session: int) -> pd.DataFrame:
    """Charge le CSV d'une session donnée en gérant le séparateur `;` et le BOM UTF-8."""
    chemin = RAW_DIR / f"parcoursup_{session}.csv"
    if not chemin.exists():
        raise FileNotFoundError(
            f"Fichier introuvable : {chemin}. Lance d'abord `python src/download.py`."
        )

    # `utf-8-sig` supprime automatiquement le BOM (\ufeff) présent en début de fichier
    df = pd.read_csv(chemin, sep=";", encoding="utf-8-sig", low_memory=False)

    # Vérifie que toutes les colonnes attendues existent bien dans ce millésime
    attendues = list(COLONNES_SOURCE.keys()) + [CLE_METIER_RAW]
    manquantes = [col for col in attendues if col not in df.columns]
    if manquantes:
        raise ValueError(
            f"Colonnes manquantes dans {chemin.name} : {manquantes}"
        )

    # On garde temporairement `cod_aff_form` pour la déduplication métier
    df = df[attendues].rename(columns=COLONNES_SOURCE)
    return df


def normaliser_statut(serie: pd.Series) -> pd.Series:
    """Regroupe les statuts d'établissement en deux catégories : `Public` ou `Privé`."""
    # Dans les fichiers bruts, le privé se décline en plusieurs libellés
    # ("Privé sous contrat d'association", "Privé enseignement supérieur", "Privé hors contrat").
    propre = serie.astype("string").str.strip()
    resultat = pd.Series(pd.NA, index=serie.index, dtype="string")
    resultat[propre.str.lower().eq("public").fillna(False)] = "Public"
    resultat[propre.str.lower().str.startswith("privé", na=False)] = "Privé"
    return resultat


def convertir_numerique(serie: pd.Series) -> pd.Series:
    """Convertit une colonne en numérique (gère aussi les éventuelles virgules décimales)."""
    if pd.api.types.is_numeric_dtype(serie):
        return pd.to_numeric(serie, errors="coerce")
    nettoyee = serie.astype("string").str.strip().str.replace(",", ".", regex=False)
    return pd.to_numeric(nettoyee, errors="coerce")


def nettoyer_et_consolider(dfs: list[pd.DataFrame]) -> tuple[pd.DataFrame, int]:
    """Assemble les millésimes, nettoie les types, supprime les doublons et calcule les ratios."""
    df = pd.concat(dfs, ignore_index=True)

    # 1. Suppression des doublons éventuels sur la clé métier (session + code formation)
    # On le fait avant de retirer `cod_aff_form` pour ne pas confondre deux
    # établissements différents qui auraient le même intitulé de formation et les mêmes chiffres.
    nb_avant = len(df)
    df = df.drop_duplicates(subset=["session", CLE_METIER_RAW]).copy()
    nb_doublons = nb_avant - len(df)
    df = df.drop(columns=[CLE_METIER_RAW])

    # 2. Nettoyage des colonnes texte et harmonisation des modalités
    for col in ("filiere_agregee", "region", "departement", "formation"):
        df[col] = df[col].astype("string").str.strip()

    df["statut"] = normaliser_statut(df["statut"])
    df["region"] = df["region"].replace(HARMONISATION_REGIONS)

    # 3. Nettoyage et typage des colonnes numériques
    df["session"] = convertir_numerique(df["session"]).astype("int64")
    df["nb_candidats"] = convertir_numerique(df["nb_candidats"]).astype("Int64")
    df["capacite"] = convertir_numerique(df["capacite"]).astype("Int64")
    df["taux_acces"] = convertir_numerique(df["taux_acces"]).astype("float64")
    df["pct_admis_boursiers"] = convertir_numerique(
        df["pct_admis_boursiers"]
    ).astype("float64")

    # 4. Colonnes calculées pour l'analyse de la sélectivité
    # On évite la division par zéro quand `capacite == 0` (ou manquante) -> NaN
    capacite_valide = df["capacite"].where(df["capacite"] > 0)
    df["ratio_pression"] = (
        df["nb_candidats"].astype("float64") / capacite_valide.astype("float64")
    )
    # Remplace d'éventuels +/-inf par NaN par sécurité
    df["ratio_pression"] = df["ratio_pression"].replace([np.inf, -np.inf], np.nan)

    # Indicateur booléen pour repérer les formations à très petite capacité (< 10 places),
    # où les pourcentages et ratios varient fortement d'une année sur l'autre.
    df["petite_capacite"] = df["capacite"].lt(10).fillna(False).astype(bool)

    # Remet les colonnes dans l'ordre du schéma standardisé
    df = df[ORDRE_COLONNES].reset_index(drop=True)
    return df, nb_doublons


def afficher_resume(df: pd.DataFrame, nb_doublons: int) -> None:
    """Affiche un bilan lisible dans le terminal pour contrôler la qualité de la table."""
    print("\n=== Résumé de la consolidation Parcoursup (2023-2025) ===")
    print(f"Total de lignes : {len(df):,} | Colonnes : {df.shape[1]}")
    print(f"Doublons supprimés (clé session + cod_aff_form) : {nb_doublons}")

    print("\n--- Lignes par session ---")
    print(df["session"].value_counts().sort_index().to_string())

    print("\n--- Répartition par statut ---")
    print(df["statut"].value_counts(dropna=False).to_string())

    print("\n--- Valeurs manquantes par colonne ---")
    manquants = df.isna().sum()
    pct = (df.isna().mean() * 100).round(2)
    bilan_na = pd.DataFrame({"nb_manquants": manquants, "pct": pct})
    print(bilan_na[bilan_na["nb_manquants"] > 0].to_string())
    if (manquants == 0).all():
        print("Aucune valeur manquante.")

    nb_cap_zero = int((df["capacite"] == 0).sum())
    nb_petites = int(df["petite_capacite"].sum())
    print(
        f"\nCapacités nulles (ratio_pression = NaN) : {nb_cap_zero} | "
        f"Petites capacités (< 10 places) : {nb_petites:,}"
    )

    print("\n--- Types des colonnes ---")
    print(df.dtypes.to_string())

    print("\n--- Aperçu (5 premières lignes) ---")
    print(df.head(5).to_string())


def main() -> None:
    dfs = []
    for session in SESSIONS:
        df_session = charger_csv_session(session)
        print(f"[{session}] Chargé : {len(df_session):,} lignes")
        dfs.append(df_session)

    df_final, nb_doublons = nettoyer_et_consolider(dfs)
    afficher_resume(df_final, nb_doublons)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    df_final.to_parquet(OUTPUT_PATH, index=False)
    taille_mo = OUTPUT_PATH.stat().st_size / 1e6
    print(f"\nExport Parquet réussi : {OUTPUT_PATH.relative_to(ROOT)} ({taille_mo:.2f} Mo)")


if __name__ == "__main__":
    main()
