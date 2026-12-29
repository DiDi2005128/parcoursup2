"""Fonctions pures de calcul d'indicateurs descriptifs Parcoursup.

Ce module isole la logique métier (ratios, détection des petites capacités et
agrégations) afin de la partager sans duplication entre le pipeline et le
tableau de bord, tout en garantissant des calculs testables et sans effets de bord.
"""

from collections.abc import Sequence

import numpy as np
import pandas as pd

# En deçà de 10 places, un faible effectif fait fortement fluctuer le ratio
# candidats/place ; on les signale pour éviter toute sur-interprétation.
SEUIL_PETITE_CAPACITE: int = 10


def _valider_colonnes(df: pd.DataFrame, requises: Sequence[str]) -> None:
    """Vérifie la présence des colonnes attendues avant tout calcul."""
    manquantes = [col for col in requises if col not in df.columns]
    if manquantes:
        liste = ", ".join(manquantes)
        raise ValueError(f"Colonnes manquantes dans le DataFrame : {liste}")


def _en_flottant_fini(serie: pd.Series) -> pd.Series:
    """Convertit une série en float64 et neutralise les infinis en NaN."""
    # `pd.to_numeric` + `astype("float64")` convertit les entiers nullables (`Int64`,
    # `<NA>`) vers des `NaN` flottants compatibles avec NumPy et Altair.
    flottants = pd.to_numeric(serie, errors="coerce").astype("float64")
    return flottants.replace([np.inf, -np.inf], np.nan)


def calculer_ratio_candidats_capacite(
    nb_candidats: pd.Series,
    capacite: pd.Series,
) -> pd.Series:
    """Calcule le ratio brut `nb_candidats / capacite` avec gestion sûre des bornes.

    Retourne `NaN` dès que la capacité est nulle (`0`), négative, manquante ou
    infinie, ou que l'effectif de candidats est négatif, manquant ou infini.
    """
    if nb_candidats.empty and capacite.empty:
        return pd.Series(
            dtype="float64",
            index=nb_candidats.index,
            name="ratio_pression",
        )

    candidats_valides = _en_flottant_fini(nb_candidats)
    capacites_valides = _en_flottant_fini(capacite)

    # Un effectif ou une capacité négative traduit une anomalie de saisie ;
    # une capacité nulle interdit la division.
    candidats_valides = candidats_valides.where(candidats_valides >= 0)
    capacites_valides = capacites_valides.where(capacites_valides > 0)

    ratio = candidats_valides / capacites_valides
    ratio = ratio.replace([np.inf, -np.inf], np.nan).astype("float64")
    ratio.name = "ratio_pression"
    return ratio


def ratio_candidats_place(df: pd.DataFrame) -> pd.Series:
    """Calcule le ratio `nb_candidats / capacite` à partir d'un DataFrame."""
    _valider_colonnes(df, ("nb_candidats", "capacite"))
    return calculer_ratio_candidats_capacite(df["nb_candidats"], df["capacite"])


def indiquer_petite_capacite(
    capacite: pd.Series,
    seuil: int = SEUIL_PETITE_CAPACITE,
) -> pd.Series:
    """Retourne un booléen indiquant les formations à faible capacité (< seuil).

    Les valeurs manquantes, infinies ou négatives retournent `False` afin de
    produire un masque booléen strict utilisable sans erreur d'indexation.
    """
    if seuil <= 0:
        raise ValueError("Le seuil de petite capacité doit être strictement positif.")

    if capacite.empty:
        return pd.Series(dtype=bool, index=capacite.index, name="petite_capacite")

    capacites_valides = _en_flottant_fini(capacite)
    # On borne à `>= 0` pour rester cohérent avec `src/loading.py` sur `0` place
    # tout en ignorant d'éventuelles anomalies négatives ou manquantes.
    masque = (capacites_valides >= 0) & (capacites_valides < seuil)
    resultat = masque.fillna(False).astype(bool)
    resultat.name = "petite_capacite"
    return resultat


def marquer_petites_capacites(
    df: pd.DataFrame,
    seuil: int = SEUIL_PETITE_CAPACITE,
) -> pd.Series:
    """Indique les formations de moins de `seuil` places depuis un DataFrame."""
    _valider_colonnes(df, ("capacite",))
    return indiquer_petite_capacite(df["capacite"], seuil=seuil)


def preparer_indicateurs(
    df: pd.DataFrame,
    seuil_petite_capacite: int = SEUIL_PETITE_CAPACITE,
) -> pd.DataFrame:
    """Retourne une copie enrichie avec `ratio_pression` et `petite_capacite`.

    Recalcule systématiquement les deux indicateurs depuis les colonnes sources
    pour garantir la même sémantique quelle que soit l'origine du Parquet.
    """
    _valider_colonnes(df, ("nb_candidats", "capacite"))
    copie = df.copy()
    copie["ratio_pression"] = ratio_candidats_place(copie)
    copie["petite_capacite"] = marquer_petites_capacites(
        copie, seuil=seuil_petite_capacite
    )
    return copie


def _paires_valides(
    candidats: pd.Series,
    capacite: pd.Series,
) -> tuple[pd.Series, pd.Series]:
    """Ne retient que les paires `(candidats >= 0, capacite > 0)` finies."""
    paire_valide = (candidats >= 0) & (capacite > 0)
    return candidats.where(paire_valide), capacite.where(paire_valide)


def calculer_ratio_global(df: pd.DataFrame) -> float:
    """Calcule la pression globale pondérée (somme candidats / somme places).

    Retourne `NaN` si aucune paire valide `(nb_candidats >= 0, capacite > 0)`
    n'est disponible dans le DataFrame.
    """
    _valider_colonnes(df, ("nb_candidats", "capacite"))
    if df.empty:
        return float("nan")

    candidats = _en_flottant_fini(df["nb_candidats"])
    capacite = _en_flottant_fini(df["capacite"])
    candidats_apparies, capacite_appariee = _paires_valides(candidats, capacite)

    total_candidats = float(candidats_apparies.sum(skipna=True))
    total_capacite = float(capacite_appariee.sum(skipna=True))
    if total_capacite <= 0 or not np.isfinite(total_capacite):
        return float("nan")

    ratio = total_candidats / total_capacite
    return ratio if np.isfinite(ratio) else float("nan")


def _normaliser_colonnes_groupe(colonnes_groupe: str | Sequence[str]) -> list[str]:
    """Normalise l'argument de regroupement en liste non vide de noms de colonnes."""
    if isinstance(colonnes_groupe, str):
        cols = [colonnes_groupe]
    else:
        cols = list(colonnes_groupe)
    if not cols:
        raise ValueError("Au moins une colonne de regroupement est requise.")
    return cols


def _construire_table_vide(
    cols_groupe: list[str],
    avec_taux_acces: bool,
    avec_boursiers: bool,
) -> pd.DataFrame:
    """Construit un DataFrame d'agrégation vide au schéma exact."""
    colonnes = [
        *cols_groupe,
        "nb_formations",
        "nb_petites_capacites",
        "pct_petites_capacites",
        "nb_candidats",
        "capacite",
        "ratio_agrege",
        "ratio_median",
    ]
    if avec_taux_acces:
        colonnes.append("taux_acces_median")
    if avec_boursiers:
        colonnes.append("pct_admis_boursiers_median")
    return pd.DataFrame(columns=colonnes)


def agreger_par(
    df: pd.DataFrame,
    colonnes_groupe: str | Sequence[str],
    *,
    seuil_petite_capacite: int = SEUIL_PETITE_CAPACITE,
) -> pd.DataFrame:
    """Agrège les effectifs, ratios pondérés et médianes selon `colonnes_groupe`.

    Le `ratio_agrege` (somme des candidats / somme des places) est calculé
    uniquement sur les lignes à couple `(nb_candidats >= 0, capacite > 0)` valide,
    afin qu'une formation à capacité nulle ou manquante ne fausse pas la pression
    des autres formations du même groupe.
    """
    cols_groupe = _normaliser_colonnes_groupe(colonnes_groupe)
    _valider_colonnes(df, (*cols_groupe, "nb_candidats", "capacite"))

    avec_taux_acces = "taux_acces" in df.columns
    avec_boursiers = "pct_admis_boursiers" in df.columns

    if df.empty:
        return _construire_table_vide(cols_groupe, avec_taux_acces, avec_boursiers)

    travail = df[cols_groupe].copy()
    candidats = _en_flottant_fini(df["nb_candidats"])
    capacite = _en_flottant_fini(df["capacite"])
    travail["ratio_pression"] = calculer_ratio_candidats_capacite(candidats, capacite)
    travail["petite_capacite"] = indiquer_petite_capacite(
        capacite, seuil=seuil_petite_capacite
    )

    # On apparie numérateur et dénominateur valides avant de sommer pour éviter
    # de diviser des candidats d'une ligne sans capacité par la capacité d'une autre.
    candidats_apparies, capacite_appariee = _paires_valides(candidats, capacite)
    travail["candidats_apparies"] = candidats_apparies
    travail["capacite_appariee"] = capacite_appariee

    if avec_taux_acces:
        travail["taux_acces"] = _en_flottant_fini(df["taux_acces"])
    if avec_boursiers:
        travail["pct_admis_boursiers"] = _en_flottant_fini(df["pct_admis_boursiers"])

    # `dropna=True` évite de créer un groupe artificiel `NaN` dans les graphiques.
    groupes = travail.groupby(cols_groupe, dropna=True, observed=True, sort=True)

    agregations: dict[str, tuple[str, str]] = {
        "nb_formations": ("petite_capacite", "size"),
        "nb_petites_capacites": ("petite_capacite", "sum"),
        "nb_candidats": ("candidats_apparies", "sum"),
        "capacite": ("capacite_appariee", "sum"),
        "ratio_median": ("ratio_pression", "median"),
    }
    if avec_taux_acces:
        agregations["taux_acces_median"] = ("taux_acces", "median")
    if avec_boursiers:
        agregations["pct_admis_boursiers_median"] = ("pct_admis_boursiers", "median")

    resultat = groupes.agg(**agregations).reset_index()
    resultat["nb_formations"] = resultat["nb_formations"].astype("int64")
    resultat["nb_petites_capacites"] = resultat["nb_petites_capacites"].astype("int64")
    resultat["pct_petites_capacites"] = (
        100.0 * resultat["nb_petites_capacites"] / resultat["nb_formations"]
    ).astype("float64")
    resultat["ratio_agrege"] = calculer_ratio_candidats_capacite(
        resultat["nb_candidats"],
        resultat["capacite"],
    )

    ordre = [
        *cols_groupe,
        "nb_formations",
        "nb_petites_capacites",
        "pct_petites_capacites",
        "nb_candidats",
        "capacite",
        "ratio_agrege",
        "ratio_median",
    ]
    if avec_taux_acces:
        ordre.append("taux_acces_median")
    if avec_boursiers:
        ordre.append("pct_admis_boursiers_median")
    return resultat[ordre]


def agreger_par_session(df: pd.DataFrame) -> pd.DataFrame:
    """Agrège les indicateurs descriptifs par millésime (`session`)."""
    return agreger_par(df, ["session"])


def agreger_par_filiere(df: pd.DataFrame) -> pd.DataFrame:
    """Agrège les indicateurs descriptifs par `filiere_agregee`."""
    return agreger_par(df, ["filiere_agregee"])


def agreger_session_filiere(df: pd.DataFrame) -> pd.DataFrame:
    """Agrège les indicateurs descriptifs par croisement `session x filiere_agregee`."""
    return agreger_par(df, ["session", "filiere_agregee"])
