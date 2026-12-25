"""Tableau de bord exploratoire Parcoursup (sessions 2023-2025).

Analyse strictement descriptive de la sélectivité (ratio candidats/place,
taux d'accès officiel MESR, ouverture sociale et disparités territoriales)
à partir des données consolidées dans `data/processed/parcoursup_2023_2025.parquet`.
"""

import math
import sys
from datetime import date
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

# `streamlit run app/dashboard.py` ajoute `app/` au PYTHONPATH, pas la racine.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.indicators import (
    SEUIL_PETITE_CAPACITE,
    agreger_par,
    agreger_par_filiere,
    agreger_par_session,
    agreger_session_filiere,
    calculer_ratio_global,
    preparer_indicateurs,
)

PARQUET_PATH = ROOT / "data" / "processed" / "parcoursup_2023_2025.parquet"
SOURCE_ETALAB = "Parcoursup, MESR (SIES) — licence ouverte Etalab 2.0"
COLONNES_MINIMALES = (
    "session",
    "filiere_agregee",
    "statut",
    "region",
    "formation",
    "nb_candidats",
    "capacite",
    "taux_acces",
    "pct_admis_boursiers",
)


def formater_entier(valeur: float) -> str:
    """Formate un effectif avec séparateur de milliers français."""
    if pd.isna(valeur) or not math.isfinite(valeur):
        return "N/D"
    return f"{round(valeur):,}".replace(",", " ")


def formater_flottant(valeur: float, decimales: int = 1, suffixe: str = "") -> str:
    """Formate une valeur numérique ou retourne `N/D` si elle est manquante."""
    if pd.isna(valeur) or not math.isfinite(valeur):
        return "N/D"
    return f"{valeur:.{decimales}f}{suffixe}"


def construire_mention_source(df: pd.DataFrame, date_ref: date | None = None) -> str:
    """Construit la mention légale Etalab 2.0 avec périmètre actif et date."""
    jour = (date_ref or date.today()).strftime("%d/%m/%Y")
    sessions = sorted(int(s) for s in df["session"].dropna().unique())
    if not sessions:
        perimetre_sessions = "aucune session"
    elif len(sessions) == 1:
        perimetre_sessions = f"session {sessions[0]}"
    else:
        perimetre_sessions = f"sessions {sessions[0]}–{sessions[-1]}"
    nb_lignes = formater_entier(len(df))
    return (
        f"Source : {SOURCE_ETALAB} | Périmètre : {perimetre_sessions} "
        f"({nb_lignes} formations filtrées) | Consulté le {jour}"
    )


@st.cache_data(show_spinner="Chargement des données Parcoursup...")
def charger_donnees() -> pd.DataFrame:
    """Charge le Parquet consolidé et garantit la présence des indicateurs."""
    df = pd.read_parquet(PARQUET_PATH)
    manquantes = [col for col in COLONNES_MINIMALES if col not in df.columns]
    if manquantes:
        liste = ", ".join(manquantes)
        raise ValueError(f"Colonnes attendues absentes du Parquet : {liste}")
    return preparer_indicateurs(df)


def afficher_etat_donnees_absentes() -> None:
    """Affiche un état bloquant explicite si le Parquet réel n'est pas généré."""
    st.error(
        "Jeu de données consolidé introuvable : "
        "`data/processed/parcoursup_2023_2025.parquet`."
    )
    st.info(
        "Aucune donnée factice n'est générée. Exécutez le pipeline officiel "
        "depuis la racine du projet pour produire les données réelles :\n\n"
        "```bash\n"
        "python3 src/download.py\n"
        "python3 src/loading.py\n"
        "```"
    )
    st.caption(f"Source attendue : {SOURCE_ETALAB}")
    st.stop()


def filtrer_donnees(df: pd.DataFrame) -> pd.DataFrame:
    """Applique les filtres globaux de la barre latérale à toutes les vues."""
    st.sidebar.header("Filtres globaux")

    sessions = sorted(int(s) for s in df["session"].dropna().unique())
    filieres = sorted(df["filiere_agregee"].dropna().astype(str).unique())
    regions_serie = df["region"].fillna("Non renseignée").astype(str)
    regions = sorted(regions_serie.unique())
    statuts = sorted(df["statut"].dropna().astype(str).unique())

    sel_sessions = st.sidebar.multiselect("Session", sessions, default=sessions)
    sel_filieres = st.sidebar.multiselect("Filière agrégée", filieres, default=filieres)
    sel_regions = st.sidebar.multiselect("Région", regions, default=regions)
    sel_statuts = st.sidebar.multiselect("Statut", statuts, default=statuts)

    masque = (
        df["session"].isin(sel_sessions)
        & df["filiere_agregee"].astype(str).isin(sel_filieres)
        & regions_serie.isin(sel_regions)
        & df["statut"].astype(str).isin(sel_statuts)
    )

    if "departement" in df.columns:
        departements = sorted(df["departement"].dropna().astype(str).unique())
        sel_depts = st.sidebar.multiselect(
            "Départements (vide = tous)",
            departements,
            default=[],
        )
        if sel_depts:
            masque = masque & df["departement"].astype(str).isin(sel_depts)

    exclure_petites = st.sidebar.checkbox(
        f"Exclure les formations < {SEUIL_PETITE_CAPACITE} places",
        value=False,
        help=(
            "Permet d'évaluer la sensibilité des résultats aux très petites "
            "capacités dont les ratios fluctuent fortement."
        ),
    )
    if exclure_petites:
        masque = masque & (~df["petite_capacite"])

    return df.loc[masque].copy()


def afficher_kpis(df: pd.DataFrame) -> None:
    """Affiche les 4 KPIs de tête en distinguant pression et taux d'accès MESR."""
    nb_formations = len(df)
    nb_petites = int(df["petite_capacite"].sum())
    pct_petites = (100.0 * nb_petites / nb_formations) if nb_formations else 0.0

    ratio_global = calculer_ratio_global(df)
    ratio_median = float(df["ratio_pression"].median(skipna=True))
    taux_acces_median = float(df["taux_acces"].median(skipna=True))
    boursiers_median = float(df["pct_admis_boursiers"].median(skipna=True))
    cap_totale = float(df["capacite"].where(df["capacite"] > 0).sum(skipna=True))

    col1, col2, col3, col4 = st.columns(4)
    col1.metric(
        "Formations analysées",
        formater_entier(nb_formations),
        delta=f"{formater_entier(nb_petites)} < 10 places ({pct_petites:.1f} %)",
        delta_color="off",
        help="Nombre de formations Parcoursup retenues par les filtres actifs.",
    )
    col2.metric(
        "Pression agrégée (cand. / place)",
        formater_flottant(ratio_global, 1),
        delta=f"Médiane par formation : {formater_flottant(ratio_median, 1)}",
        delta_color="off",
        help=(
            "Ratio calculé = somme des candidats / somme des places valides. "
            "Mesure la demande brute par place, distincte du taux d'accès MESR."
        ),
    )
    col3.metric(
        "Taux d'accès MESR (médian)",
        formater_flottant(taux_acces_median, 0, " %"),
        delta="Indicateur officiel MESR",
        delta_color="off",
        help=(
            "Part de candidats ayant reçu une proposition d'admission (publiée par "
            "le MESR, non recalculable depuis les effectifs agrégés)."
        ),
    )
    col4.metric(
        "Boursiers admis (médian)",
        formater_flottant(boursiers_median, 0, " %"),
        delta=f"Capacité cumulée : {formater_entier(cap_totale)} places",
        delta_color="off",
        help="Pourcentage médian de néo-bacheliers boursiers parmi les admis.",
    )


def afficher_encart_limites(df: pd.DataFrame) -> None:
    """Affiche l'encart visible des limites méthodologiques."""
    nb_petites = int(df["petite_capacite"].sum())
    pct_petites = (100.0 * nb_petites / len(df)) if len(df) else 0.0
    nb_cap_nulles = int((df["capacite"] <= 0).fillna(False).sum())

    with st.expander(
        "Limites méthodologiques et précautions de lecture",
        expanded=True,
    ):
        st.markdown(
            f"- **Pression ≠ taux d'accès** : le ratio `nb_candidats / capacite` "
            "mesure la pression brute des candidatures ; le `taux_acces` est "
            "fourni par le MESR et reflète aussi les désistements en liste d'appel.\n"
            f"- **Petites capacités (`< {SEUIL_PETITE_CAPACITE}` places)** : "
            f"**{formater_entier(nb_petites)}** formations ({pct_petites:.1f} % "
            "du périmètre filtré) ont moins de 10 places, ce qui amplifie les "
            f"ratios extrêmes. **{formater_entier(nb_cap_nulles)}** ligne(s) à "
            "capacité nulle donnent `NaN` et sont exclues des ratios agrégés.\n"
            "- **Corrélation ≠ causalité** : cette exploration est strictement "
            "descriptive (aucun modèle prédictif). Un écart Public/Privé ou "
            "régional peut refléter un effet de structure des filières.\n"
            "- **Traçabilité** : les écarts de qualité repérés sont consignés "
            "dans `docs/anomalies.md`."
        )


def construire_graphe_evolution(df_session: pd.DataFrame) -> tuple[str, alt.Chart]:
    """Construit le constat et le graphique d'évolution par session."""
    donnees = df_session.dropna(subset=["ratio_agrege"]).sort_values("session")
    if len(donnees) == 1:
        ligne = donnees.iloc[0]
        titre = (
            f"Session {int(ligne['session'])} : "
            f"{ligne['ratio_agrege']:.1f} candidats par place"
        )
    else:
        debut, fin = donnees.iloc[0], donnees.iloc[-1]
        ecart = fin["ratio_agrege"] - debut["ratio_agrege"]
        signe = "+" if ecart >= 0 else ""
        titre = (
            f"Entre {int(debut['session'])} et {int(fin['session'])}, la pression "
            f"passe de {debut['ratio_agrege']:.1f} à {fin['ratio_agrege']:.1f} "
            f"candidats par place ({signe}{ecart:.1f})"
        )

    ligne_chart = (
        alt.Chart(donnees)
        .mark_line(color="#31688e", strokeWidth=3)
        .encode(
            x=alt.X("session:O", title="Session (année)"),
            y=alt.Y(
                "ratio_agrege:Q",
                title="Pression agrégée (candidats / place)",
                scale=alt.Scale(zero=True),
            ),
        )
    )
    points_chart = (
        alt.Chart(donnees)
        .mark_point(filled=True, size=110)
        .encode(
            x=alt.X("session:O", title="Session (année)"),
            y=alt.Y(
                "ratio_agrege:Q",
                title="Pression agrégée (candidats / place)",
                scale=alt.Scale(zero=True),
            ),
            color=alt.Color(
                "ratio_agrege:Q",
                scale=alt.Scale(scheme="viridis"),
                title="Candidats / place",
            ),
            tooltip=[
                alt.Tooltip("session:O", title="Session (année)"),
                alt.Tooltip("nb_formations:Q", title="Formations", format=","),
                alt.Tooltip(
                    "ratio_agrege:Q",
                    title="Pression agrégée (cand./place)",
                    format=".2f",
                ),
                alt.Tooltip(
                    "ratio_median:Q",
                    title="Pression médiane (cand./place)",
                    format=".2f",
                ),
            ],
        )
    )
    return titre, (ligne_chart + points_chart).properties(height=300)


def construire_graphe_heatmap(df_croise: pd.DataFrame) -> tuple[str, alt.Chart]:
    """Construit la matrice `session x filiere_agregee` avec palette cividis."""
    donnees = df_croise.dropna(subset=["ratio_agrege"]).copy()
    derniere_session = int(donnees["session"].max())
    sous_ensemble = donnees[donnees["session"] == derniere_session]
    top = sous_ensemble.sort_values("ratio_agrege", ascending=False).iloc[0]
    titre = (
        f"En {derniere_session}, la filière {top['filiere_agregee']} atteint "
        f"{top['ratio_agrege']:.1f} candidats par place"
    )

    ordre_filieres = (
        donnees.groupby("filiere_agregee", observed=True)["ratio_agrege"]
        .mean()
        .sort_values(ascending=False)
        .index.tolist()
    )
    milieu = float(
        (donnees["ratio_agrege"].min() + donnees["ratio_agrege"].max()) / 2.0
    )

    base = alt.Chart(donnees).encode(
        x=alt.X("session:O", title="Session (année)"),
        y=alt.Y("filiere_agregee:N", sort=ordre_filieres, title="Filière agrégée"),
    )
    rect = base.mark_rect().encode(
        color=alt.Color(
            "ratio_agrege:Q",
            scale=alt.Scale(scheme="cividis"),
            title="Candidats / place",
        ),
        tooltip=[
            alt.Tooltip("session:O", title="Session (année)"),
            alt.Tooltip("filiere_agregee:N", title="Filière"),
            alt.Tooltip("nb_formations:Q", title="Formations", format=","),
            alt.Tooltip(
                "ratio_agrege:Q",
                title="Pression agrégée (cand./place)",
                format=".2f",
            ),
            alt.Tooltip(
                "taux_acces_median:Q",
                title="Taux d'accès MESR médian (%)",
                format=".1f",
            ),
        ],
    )
    texte = base.mark_text(baseline="middle", fontWeight="bold").encode(
        text=alt.Text("ratio_agrege:Q", format=".1f"),
        color=alt.condition(
            alt.datum.ratio_agrege > milieu,
            alt.value("black"),
            alt.value("white"),
        ),
    )
    return titre, (rect + texte).properties(height=max(260, 36 * len(ordre_filieres)))


def construire_graphe_filieres(df_fil: pd.DataFrame) -> tuple[str, alt.Chart]:
    """Construit le classement des filières par pression agrégée."""
    donnees = df_fil.dropna(subset=["ratio_agrege"]).sort_values(
        "ratio_agrege", ascending=False
    )
    top = donnees.iloc[0]
    titre = (
        f"{top['filiere_agregee']} concentre la pression la plus élevée : "
        f"{top['ratio_agrege']:.1f} candidats par place"
    )
    chart = (
        alt.Chart(donnees)
        .mark_bar()
        .encode(
            x=alt.X(
                "ratio_agrege:Q",
                title="Pression agrégée (candidats / place)",
                scale=alt.Scale(zero=True),
            ),
            y=alt.Y("filiere_agregee:N", sort="-x", title="Filière agrégée"),
            color=alt.Color(
                "ratio_agrege:Q",
                scale=alt.Scale(scheme="viridis"),
                title="Candidats / place",
            ),
            tooltip=[
                alt.Tooltip("filiere_agregee:N", title="Filière"),
                alt.Tooltip("nb_formations:Q", title="Formations", format=","),
                alt.Tooltip(
                    "ratio_agrege:Q",
                    title="Pression agrégée (cand./place)",
                    format=".2f",
                ),
                alt.Tooltip(
                    "taux_acces_median:Q",
                    title="Taux d'accès MESR médian (%)",
                    format=".1f",
                ),
            ],
        )
        .properties(height=max(240, 34 * len(donnees)))
    )
    return titre, chart


def construire_graphe_statut_filiere(df_sf: pd.DataFrame) -> tuple[str, alt.Chart]:
    """Compare Public et Privé à filière égale sans inférence causale."""
    donnees = df_sf.dropna(subset=["ratio_agrege"]).copy()
    if donnees["statut"].nunique() < 2:
        statut_seul = str(donnees["statut"].iloc[0])
        titre = f"Pression par filière — statut {statut_seul} uniquement"
    else:
        stats_statut = donnees.groupby("filiere_agregee", observed=True)[
            "ratio_agrege"
        ].agg(["count", "min", "max"])
        paires = stats_statut[stats_statut["count"] >= 2]
        if paires.empty:
            titre = "Comparaison Public / Privé par filière"
        else:
            ecarts = (paires["max"] - paires["min"]).sort_values(ascending=False)
            fil_ecart = str(ecarts.index[0])
            val_ecart = float(ecarts.iloc[0])
            titre = (
                f"Public vs Privé à filière égale : écart maximal sur "
                f"{fil_ecart} ({val_ecart:.1f} cand./place)"
            )
    ordre_filieres = (
        donnees.groupby("filiere_agregee", observed=True)["ratio_agrege"]
        .mean()
        .sort_values(ascending=False)
        .index.tolist()
    )
    chart = (
        alt.Chart(donnees)
        .mark_bar(stroke="#1f2937", strokeWidth=0.5)
        .encode(
            x=alt.X(
                "ratio_agrege:Q",
                title="Pression agrégée (candidats / place)",
                scale=alt.Scale(zero=True),
            ),
            y=alt.Y("filiere_agregee:N", sort=ordre_filieres, title="Filière agrégée"),
            yOffset=alt.YOffset("statut:N"),
            color=alt.Color(
                "statut:N",
                scale=alt.Scale(scheme="cividis"),
                title="Statut d'établissement",
            ),
            tooltip=[
                alt.Tooltip("filiere_agregee:N", title="Filière"),
                alt.Tooltip("statut:N", title="Statut"),
                alt.Tooltip("nb_formations:Q", title="Formations", format=","),
                alt.Tooltip(
                    "ratio_agrege:Q",
                    title="Pression agrégée (cand./place)",
                    format=".2f",
                ),
                alt.Tooltip(
                    "pct_admis_boursiers_median:Q",
                    title="Boursiers admis médian (%)",
                    format=".1f",
                ),
            ],
        )
        .properties(height=max(280, 44 * donnees["filiere_agregee"].nunique()))
    )
    return titre, chart


def construire_graphe_regions(df_reg: pd.DataFrame) -> tuple[str, alt.Chart]:
    """Classe les régions selon la pression agrégée."""
    donnees = df_reg.dropna(subset=["ratio_agrege"]).sort_values(
        "ratio_agrege", ascending=False
    )
    top = donnees.iloc[0]
    titre = (
        f"{top['region']} enregistre la pression régionale la plus élevée : "
        f"{top['ratio_agrege']:.1f} candidats par place"
    )
    chart = (
        alt.Chart(donnees)
        .mark_bar()
        .encode(
            x=alt.X(
                "ratio_agrege:Q",
                title="Pression agrégée (candidats / place)",
                scale=alt.Scale(zero=True),
            ),
            y=alt.Y("region:N", sort="-x", title="Région"),
            color=alt.Color(
                "ratio_agrege:Q",
                scale=alt.Scale(scheme="viridis"),
                title="Candidats / place",
            ),
            tooltip=[
                alt.Tooltip("region:N", title="Région"),
                alt.Tooltip("nb_formations:Q", title="Formations", format=","),
                alt.Tooltip(
                    "ratio_agrege:Q",
                    title="Pression agrégée (cand./place)",
                    format=".2f",
                ),
                alt.Tooltip(
                    "taux_acces_median:Q",
                    title="Taux d'accès MESR médian (%)",
                    format=".1f",
                ),
            ],
        )
        .properties(height=max(280, 26 * len(donnees)))
    )
    return titre, chart


def construire_graphe_pression_acces(df_fs: pd.DataFrame) -> tuple[str, alt.Chart]:
    """Croise pression, taux d'accès MESR et boursiers admis par filière/statut."""
    donnees = df_fs.dropna(subset=["ratio_agrege", "taux_acces_median"]).copy()
    titre = (
        "Pression candidats/place vs taux d'accès MESR médian : "
        "profil descriptif par filière et statut"
    )
    chart = (
        alt.Chart(donnees)
        .mark_circle(opacity=0.88, stroke="#1f2937", strokeWidth=0.8)
        .encode(
            x=alt.X("ratio_agrege:Q", title="Pression agrégée (candidats / place)"),
            y=alt.Y(
                "taux_acces_median:Q",
                title="Taux d'accès MESR médian (%)",
                scale=alt.Scale(domain=[0, 100]),
            ),
            size=alt.Size(
                "nb_formations:Q",
                title="Nombre de formations",
                scale=alt.Scale(range=[80, 900]),
            ),
            color=alt.Color(
                "pct_admis_boursiers_median:Q",
                scale=alt.Scale(scheme="cividis"),
                title="Boursiers admis médian (%)",
            ),
            tooltip=[
                alt.Tooltip("filiere_agregee:N", title="Filière"),
                alt.Tooltip("statut:N", title="Statut"),
                alt.Tooltip("nb_formations:Q", title="Formations", format=","),
                alt.Tooltip(
                    "ratio_agrege:Q",
                    title="Pression agrégée (cand./place)",
                    format=".2f",
                ),
                alt.Tooltip(
                    "taux_acces_median:Q",
                    title="Taux d'accès MESR médian (%)",
                    format=".1f",
                ),
                alt.Tooltip(
                    "pct_admis_boursiers_median:Q",
                    title="Boursiers admis médian (%)",
                    format=".1f",
                ),
            ],
        )
        .properties(height=360)
    )
    return titre, chart


def afficher_onglet_evolution(df: pd.DataFrame, mention: str) -> None:
    """Rend l'onglet d'évolution temporelle et de croisement session x filière."""
    df_session = agreger_par_session(df)
    if df_session["ratio_agrege"].dropna().empty:
        st.info("Aucun ratio valide à tracer sur les sessions filtrées.")
    else:
        titre_evo, chart_evo = construire_graphe_evolution(df_session)
        st.subheader(titre_evo)
        if len(df_session) == 1:
            st.info(
                "Une seule session sélectionnée : sélectionnez plusieurs "
                "millésimes pour visualiser l'évolution pluriannuelle."
            )
        st.altair_chart(chart_evo, use_container_width=True)
        st.caption(
            f"{mention} | Pression agrégée = somme des candidats / somme des places."
        )

    st.divider()
    df_croise = agreger_session_filiere(df)
    if df_croise["ratio_agrege"].dropna().empty:
        st.info("Aucune combinaison session × filière exploitable.")
    else:
        titre_hm, chart_hm = construire_graphe_heatmap(df_croise)
        st.subheader(titre_hm)
        st.altair_chart(chart_hm, use_container_width=True)
        st.caption(mention)


def afficher_onglet_filieres_statut(df: pd.DataFrame, mention: str) -> None:
    """Rend l'onglet de comparaison par filière et par statut Public/Privé."""
    df_fil = agreger_par_filiere(df)
    if df_fil["ratio_agrege"].dropna().empty:
        st.info("Aucune filière avec ratio valide sur ce périmètre.")
    else:
        titre_fil, chart_fil = construire_graphe_filieres(df_fil)
        st.subheader(titre_fil)
        st.altair_chart(chart_fil, use_container_width=True)
        st.caption(mention)

    st.divider()
    df_statut = agreger_par(df, ["filiere_agregee", "statut"])
    if df_statut["ratio_agrege"].dropna().empty:
        st.info("Aucune comparaison Public / Privé disponible sur ce périmètre.")
    else:
        titre_stat, chart_stat = construire_graphe_statut_filiere(df_statut)
        st.subheader(titre_stat)
        st.altair_chart(chart_stat, use_container_width=True)
        st.caption(
            f"{mention} | Comparaison descriptive à filière égale "
            "(corrélation ≠ causalité)."
        )


def afficher_onglet_territoires(df: pd.DataFrame, mention: str) -> None:
    """Rend l'onglet régional et le croisement pression / taux d'accès / boursiers."""
    df_reg = agreger_par(df, ["region"])
    if df_reg["ratio_agrege"].dropna().empty:
        st.info("Aucune région avec ratio valide sur ce périmètre.")
    else:
        titre_reg, chart_reg = construire_graphe_regions(df_reg)
        st.subheader(titre_reg)
        st.altair_chart(chart_reg, use_container_width=True)
        st.caption(mention)

    st.divider()
    df_fs = agreger_par(df, ["filiere_agregee", "statut"])
    if df_fs.dropna(subset=["ratio_agrege", "taux_acces_median"]).empty:
        st.info("Données insuffisantes pour croiser pression et taux d'accès MESR.")
    else:
        titre_sc, chart_sc = construire_graphe_pression_acces(df_fs)
        st.subheader(titre_sc)
        st.altair_chart(chart_sc, use_container_width=True)
        st.caption(
            f"{mention} | Lecture strictement descriptive : chaque bulle agrège "
            "un couple (filière, statut), sans modèle prédictif ni inférence causale."
        )


def afficher_onglet_detail(df: pd.DataFrame, mention: str) -> None:
    """Rend l'explorateur tabulaire filtrable des formations."""
    col_q, col_petite = st.columns([3, 2])
    requete = col_q.text_input("Rechercher une formation (libellé exact ou partiel)")
    seulement_petites = col_petite.checkbox(
        f"Uniquement les petites capacités (< {SEUIL_PETITE_CAPACITE} places)",
        value=False,
    )

    detail = df.copy()
    if requete:
        detail = detail[
            detail["formation"].astype(str).str.contains(requete, case=False, na=False)
        ]
    if seulement_petites:
        detail = detail[detail["petite_capacite"]]

    detail = detail.assign(ratio_pression=detail["ratio_pression"].round(2))
    colonnes_ordre = [
        col
        for col in (
            "session",
            "filiere_agregee",
            "statut",
            "region",
            "departement",
            "formation",
            "nb_candidats",
            "capacite",
            "ratio_pression",
            "petite_capacite",
            "taux_acces",
            "pct_admis_boursiers",
        )
        if col in detail.columns
    ]
    st.dataframe(detail[colonnes_ordre], use_container_width=True, hide_index=True)
    st.caption(f"{mention} | {formater_entier(len(detail))} ligne(s) affichée(s).")


def ajouter_export_csv(df: pd.DataFrame) -> None:
    """Ajoute le bouton d'export CSV UTF-8 BOM du périmètre filtré."""
    st.sidebar.divider()
    sessions = sorted(int(s) for s in df["session"].dropna().unique())
    suffixe = (
        f"{sessions[0]}_{sessions[-1]}"
        if len(sessions) > 1
        else str(sessions[0])
        if sessions
        else "vide"
    )
    export_df = df.assign(ratio_pression=df["ratio_pression"].round(3))
    st.sidebar.download_button(
        label="Exporter les données filtrées (CSV)",
        data=export_df.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"parcoursup_filtre_{suffixe}.csv",
        mime="text/csv",
    )


def main() -> None:
    """Point d'entrée principal de l'application Streamlit."""
    st.set_page_config(
        page_title="Sélectivité Parcoursup (2023-2025)",
        layout="wide",
    )
    st.title("Où se situe la sélectivité sur Parcoursup ?")

    if not PARQUET_PATH.exists():
        afficher_etat_donnees_absentes()

    try:
        df = charger_donnees()
    except (OSError, ValueError) as exc:
        st.error(f"Impossible de charger le jeu de données Parcoursup : {exc}")
        st.stop()

    df_filtre = filtrer_donnees(df)
    if df_filtre.empty:
        st.warning("Aucune formation ne correspond aux filtres choisis.")
        st.stop()

    mention = construire_mention_source(df_filtre)
    st.caption(mention)

    afficher_kpis(df_filtre)
    afficher_encart_limites(df_filtre)
    ajouter_export_csv(df_filtre)

    tab_evo, tab_fil, tab_ter, tab_det = st.tabs(
        [
            "Évolution 2023–2025",
            "Filières & Public / Privé",
            "Territoires & Ouverture sociale",
            "Détail & Export",
        ]
    )
    with tab_evo:
        afficher_onglet_evolution(df_filtre, mention)
    with tab_fil:
        afficher_onglet_filieres_statut(df_filtre, mention)
    with tab_ter:
        afficher_onglet_territoires(df_filtre, mention)
    with tab_det:
        afficher_onglet_detail(df_filtre, mention)


if __name__ == "__main__":
    main()
