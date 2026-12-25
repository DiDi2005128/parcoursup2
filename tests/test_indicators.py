"""Tests unitaires des indicateurs descriptifs (`src/indicators.py`)."""

import numpy as np
import pandas as pd
import pytest

from src.indicators import (
    SEUIL_PETITE_CAPACITE,
    agreger_par,
    agreger_par_filiere,
    agreger_par_session,
    agreger_session_filiere,
    calculer_ratio_candidats_capacite,
    calculer_ratio_global,
    indiquer_petite_capacite,
    marquer_petites_capacites,
    preparer_indicateurs,
    ratio_candidats_place,
)


def test_ratio_gere_capacite_zero_nan_infinis_et_negatifs() -> None:
    """Division par 0, NaN, infinis et négatifs doivent produire NaN sans erreur."""
    candidats = pd.Series([100, 50, np.nan, 40, np.inf, -np.inf, -5, 10])
    capacite = pd.Series([20, 0, 10, np.nan, 10, 10, 5, np.inf])

    ratio = calculer_ratio_candidats_capacite(candidats, capacite)

    assert ratio.dtype == np.dtype("float64")
    assert ratio.iloc[0] == pytest.approx(5.0)
    assert ratio.iloc[1:].isna().all()
    assert not np.isinf(ratio.dropna()).any()


def test_ratio_accepte_entiers_nullables_pandas() -> None:
    """Les colonnes `Int64` avec `<NA>` produisent un `float64` avec `NaN`."""
    df = pd.DataFrame(
        {
            "nb_candidats": pd.Series([150, pd.NA, 80], dtype="Int64"),
            "capacite": pd.Series([30, 10, pd.NA], dtype="Int64"),
        }
    )

    ratio = ratio_candidats_place(df)

    assert ratio.dtype == np.dtype("float64")
    assert ratio.iloc[0] == pytest.approx(5.0)
    assert pd.isna(ratio.iloc[1])
    assert pd.isna(ratio.iloc[2])


def test_ratio_dataframe_vide_et_colonnes_manquantes() -> None:
    """Un DataFrame vide retourne une série vide ; un schéma incomplet lève."""
    vide = pd.DataFrame({"nb_candidats": pd.Series(dtype="float64"), "capacite": []})
    ratio_vide = ratio_candidats_place(vide)
    assert ratio_vide.empty
    assert ratio_vide.dtype == np.dtype("float64")

    with pytest.raises(ValueError, match="capacite"):
        ratio_candidats_place(pd.DataFrame({"nb_candidats": [10]}))


def test_petite_capacite_seuils_et_cas_limites() -> None:
    """Seules les capacités finies dans `[0, 10[` sont marquées True."""
    capacites = pd.Series(
        [0, 1, 9, 10, 50, np.nan, pd.NA, np.inf, -1],
        dtype="object",
    )

    resultat = indiquer_petite_capacite(capacites)

    assert SEUIL_PETITE_CAPACITE == 10
    assert resultat.dtype == np.dtype("bool")
    assert resultat.tolist() == [
        True,
        True,
        True,
        False,
        False,
        False,
        False,
        False,
        False,
    ]


def test_petite_capacite_seuil_personnalise_et_invalide() -> None:
    """Le seuil paramétrable est validé et respecté."""
    df = pd.DataFrame({"capacite": [4, 5, 6]})
    assert marquer_petites_capacites(df, seuil=5).tolist() == [True, False, False]

    with pytest.raises(ValueError, match="strictement positif"):
        indiquer_petite_capacite(pd.Series([5]), seuil=0)


def test_preparer_indicateurs_ne_mute_pas_entree() -> None:
    """`preparer_indicateurs` retourne une copie sans modifier l'entrée."""
    original = pd.DataFrame({"nb_candidats": [30, 10], "capacite": [5, 0]})
    enrichi = preparer_indicateurs(original)

    assert list(original.columns) == ["nb_candidats", "capacite"]
    assert "ratio_pression" in enrichi.columns
    assert "petite_capacite" in enrichi.columns
    assert enrichi["ratio_pression"].iloc[0] == pytest.approx(6.0)
    assert pd.isna(enrichi["ratio_pression"].iloc[1])
    assert enrichi["petite_capacite"].tolist() == [True, True]


def test_calculer_ratio_global_exclut_paires_invalides() -> None:
    """Les lignes à capacité nulle ou NaN ne faussent pas la pression globale."""
    df = pd.DataFrame(
        {
            "nb_candidats": [100, 300, 999, 50],
            "capacite": [20, 0, np.nan, 30],
        }
    )
    # Seules les lignes (100, 20) et (50, 30) sont appariées -> 150 / 50 = 3.0
    assert calculer_ratio_global(df) == pytest.approx(3.0)

    df_zero = pd.DataFrame({"nb_candidats": [100, 200], "capacite": [0, np.nan]})
    assert np.isnan(calculer_ratio_global(df_zero))
    assert np.isnan(calculer_ratio_global(df.iloc[0:0]))


def test_agreger_par_session_pondere_et_gere_petites_capacites() -> None:
    """Vérifie le ratio pondéré (somme/somme), la médiane et les petites capacités."""
    df = pd.DataFrame(
        {
            "session": [2023, 2023, 2024, 2024],
            "filiere_agregee": ["Licence", "Licence", "BTS", "BTS"],
            "nb_candidats": [100, 900, 40, 100],
            "capacite": [100, 100, 5, 0],
            "taux_acces": [80.0, 40.0, 60.0, np.nan],
            "pct_admis_boursiers": [20.0, 10.0, 30.0, 50.0],
        }
    )

    par_session = agreger_par_session(df)

    assert list(par_session["session"]) == [2023, 2024]
    # 2023 : (100 + 900) / (100 + 100) = 5.0 ; médiane des ratios (1.0, 9.0) = 5.0
    assert par_session.loc[0, "nb_formations"] == 2
    assert par_session.loc[0, "nb_petites_capacites"] == 0
    assert par_session.loc[0, "ratio_agrege"] == pytest.approx(5.0)
    assert par_session.loc[0, "taux_acces_median"] == pytest.approx(60.0)
    assert par_session.loc[0, "pct_admis_boursiers_median"] == pytest.approx(15.0)

    # 2024 : la ligne capacite=0 est exclue du ratio agrégé -> 40 / 5 = 8.0
    assert par_session.loc[1, "nb_formations"] == 2
    assert par_session.loc[1, "nb_petites_capacites"] == 2
    assert par_session.loc[1, "pct_petites_capacites"] == pytest.approx(100.0)
    assert par_session.loc[1, "ratio_agrege"] == pytest.approx(8.0)
    assert par_session.loc[1, "ratio_median"] == pytest.approx(8.0)


def test_agreger_par_filiere_et_croisement_session_filiere() -> None:
    """Vérifie `agreger_par_filiere`, `agreger_session_filiere` et groupe tout nul."""
    df = pd.DataFrame(
        {
            "session": [2023, 2023, 2024, 2024],
            "filiere_agregee": ["Licence", "CPGE", "Licence", "CPGE"],
            "nb_candidats": [100, 100, 100, 120],
            "capacite": [10, 100, 50, 0],
        }
    )

    par_filiere = agreger_par_filiere(df)
    assert set(par_filiere["filiere_agregee"]) == {"CPGE", "Licence"}
    # Licence : (100 + 100) / (10 + 50) = 200 / 60 ; médiane(10.0, 2.0) = 6.0
    licence = par_filiere.loc[par_filiere["filiere_agregee"] == "Licence"].iloc[0]
    assert licence["ratio_agrege"] == pytest.approx(200.0 / 60.0)
    assert licence["ratio_median"] == pytest.approx(6.0)

    croise = agreger_session_filiere(df)
    assert len(croise) == 4
    cpge_2024 = croise.loc[
        (croise["session"] == 2024) & (croise["filiere_agregee"] == "CPGE")
    ].iloc[0]
    assert cpge_2024["nb_formations"] == 1
    assert pd.isna(cpge_2024["ratio_agrege"])
    assert pd.isna(cpge_2024["ratio_median"])


def test_agreger_par_dataframe_vide_et_erreur_groupe() -> None:
    """Une agrégation sur DataFrame vide préserve le schéma ; groupe vide lève."""
    vide = pd.DataFrame(
        columns=["session", "filiere_agregee", "nb_candidats", "capacite"]
    )
    res = agreger_par(vide, ["session", "filiere_agregee"])
    assert res.empty
    assert "ratio_agrege" in res.columns
    assert "taux_acces_median" not in res.columns

    with pytest.raises(ValueError, match="regroupement"):
        agreger_par(vide, [])
