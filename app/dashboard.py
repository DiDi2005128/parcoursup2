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

# Palette institutionnelle sobre : bleu marine ardoise et gris acier.
COULEUR_PRINCIPALE = "#1E3A5F"
COULEUR_SECONDAIRE = "#94A3B8"
PALETTE_ARDOISE = ["#CBD5E1", "#64748B", "#1E3A5F"]
PALETTE_HEATMAP = ["#F1F5F9", "#94A3B8", "#1E3A5F"]
COULEURS_STATUT = {"Public": "#1E3A5F", "Privé": "#94A3B8"}

# Zones géographiques hors France métropolitaine dans les libellés MESR harmonisés.
ZONES_HORS_METROPOLE = frozenset(
    {
        "Etranger",
        "Guadeloupe",
        "Guyane",
        "La Réunion",
        "Martinique",
        "Mayotte",
        "Polynésie française",
        "Saint-Martin",
    }
)


def appliquer_style_sobre() -> None:
    """Applique une charte graphique sobre et éditoriale."""
    st.markdown(
        """
        <style>
            .stApp {
                background-color: #F7F8FA;
                color: #111827;
            }
            [data-testid="stSidebar"] {
                background-color: #FFFFFF;
                border-right: 1px solid #E5E7EB;
            }
            [data-testid="stMetric"] {
                background-color: #FFFFFF;
                border: 1px solid #E5E7EB;
                border-radius: 10px;
                padding: 16px 18px;
            }
            [data-testid="stMetricLabel"] {
                color: #4B5563;
            }
            [data-testid="stMetricValue"] {
                color: #111827;
            }
            [data-testid="stMetricDelta"],
            [data-testid="stMetricDelta"] > div {
                color: #4B5563 !important;
            }
            [data-testid="stMetricDelta"] svg {
                display: none;
            }
            [data-testid="stExpander"] {
                background-color: #FFFFFF;
                border: 1px solid #E5E7EB;
                border-radius: 10px;
            }
            [class*="st-key-chart_card_"] {
                background-color: #FFFFFF;
                border: 1px solid #E5E7EB !important;
                border-radius: 10px !important;
                padding: 18px 22px 14px 22px !important;
                margin-bottom: 12px;
            }
            .stTabs [data-baseweb="tab-list"] {
                gap: 12px;
                border-bottom: 1px solid #E5E7EB;
            }
            .stTabs [data-baseweb="tab"] {
                color: #4B5563;
            }
            .stTabs [aria-selected="true"] {
                color: #111827;
                font-weight: 600;
            }
            .scope-box {
                background-color: #F7F8FA;
                border: 1px solid #E5E7EB;
                border-radius: 8px;
                padding: 10px 12px;
                font-size: 0.85rem;
                color: #4B5563;
                line-height: 1.45;
                margin-top: 8px;
            }
            .scope-box strong {
                color: #111827;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def styliser_graphe(chart: alt.Chart | alt.LayerChart) -> alt.Chart | alt.LayerChart:
    """Applique un thème Altair épuré sans bordure interne superflue."""
    return (
        chart.configure(background="transparent")
        .configure_view(stroke=None, fill="#FFFFFF")
        .configure_axis(
            domainColor="#CBD5E1",
            tickColor="#CBD5E1",
            labelColor="#4B5563",
            titleColor="#111827",
            labelFontSize=12,
            titleFontSize=12,
            titleFontWeight=500,
            labelLimit=0,
            titlePadding=10,
        )
        .configure_legend(
            labelColor="#4B5563",
            titleColor="#111827",
            labelFontSize=12,
            labelLimit=0,
        )
    )


def calculer_echelle_x(serie: pd.Series) -> tuple[float, float]:
    """Calcule une borne supérieure et un pas propre (multiples de 5 ou 10)."""
    val_max = float(serie.max()) if not serie.empty else 0.0
    if not math.isfinite(val_max) or val_max <= 0:
        return 10.0, 5.0
    cible = val_max * 1.14
    if cible <= 5.0:
        return float(math.ceil(cible)), 1.0
    if cible <= 30.0:
        return float(math.ceil(cible / 5.0) * 5), 5.0
    return float(math.ceil(cible / 10.0) * 10), 10.0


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


def _resumer_selection(selection: list[str], total: int, etiquette_tous: str) -> str:
    """Formate l'état d'un filtre multiple (vide = toutes les modalités)."""
    if not selection:
        return f"{etiquette_tous} ({total})"
    return f"{len(selection)} / {total}"


def filtrer_donnees(df: pd.DataFrame) -> pd.DataFrame:
    """Applique les filtres globaux de la barre latérale à toutes les vues."""
    st.sidebar.header("Filtres globaux")

    sessions = sorted(int(s) for s in df["session"].dropna().unique())
    filieres = sorted(df["filiere_agregee"].dropna().astype(str).unique())
    regions_serie = df["region"].fillna("Non renseignée").astype(str)
    regions = sorted(regions_serie.unique())
    statuts = sorted(df["statut"].dropna().astype(str).unique())

    sel_sessions = st.sidebar.multiselect("Session", sessions, default=sessions)
    sel_filieres = st.sidebar.multiselect(
        "Filière agrégée (vide = toutes)",
        filieres,
        default=[],
    )
    sel_regions = st.sidebar.multiselect(
        "Région (vide = toutes)",
        regions,
        default=[],
    )

    masque = df["session"].isin(sel_sessions)
    if sel_filieres:
        masque = masque & df["filiere_agregee"].astype(str).isin(sel_filieres)
    if sel_regions:
        masque = masque & regions_serie.isin(sel_regions)

    sel_depts: list[str] = []
    departements: list[str] = []
    if "departement" in df.columns:
        departements = sorted(df["departement"].dropna().astype(str).unique())
        sel_depts = st.sidebar.multiselect(
            "Départements (vide = tous)",
            departements,
            default=[],
        )
        if sel_depts:
            masque = masque & df["departement"].astype(str).isin(sel_depts)

    sel_statuts = st.sidebar.multiselect("Statut", statuts, default=statuts)
    masque = masque & df["statut"].astype(str).isin(sel_statuts)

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

    df_filtre = df.loc[masque].copy()
    resume_depts = (
        _resumer_selection(sel_depts, len(departements), "tous")
        if departements
        else "N/D"
    )
    nb_filtre_txt = formater_entier(len(df_filtre))
    nb_total_txt = formater_entier(len(df))
    petites_txt = "exclues" if exclure_petites else "incluses"
    st.sidebar.markdown(
        f"""
        <div class="scope-box">
            <strong>Périmètre actif :</strong>
            {nb_filtre_txt} / {nb_total_txt} formations<br>
            Sessions : {len(sel_sessions)} / {len(sessions)} ·
            Statuts : {len(sel_statuts)} / {len(statuts)}<br>
            Filières : {_resumer_selection(sel_filieres, len(filieres), "toutes")}<br>
            Régions : {_resumer_selection(sel_regions, len(regions), "toutes")} ·
            Dép. : {resume_depts}<br>
            Capacités &lt; 10 places : {petites_txt}
        </div>
        """,
        unsafe_allow_html=True,
    )
    return df_filtre


def afficher_kpis(df: pd.DataFrame) -> None:
    """Affiche 4 KPIs neutres distinguant pression et taux d'accès MESR."""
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
        delta=f"Dont {formater_entier(nb_petites)} < 10 places ({pct_petites:.1f} %)",
        delta_color="off",
        delta_arrow="off",
        border=True,
        help="Nombre de formations Parcoursup retenues par les filtres actifs.",
    )
    col2.metric(
        "Pression agrégée (cand. / place)",
        formater_flottant(ratio_global, 1),
        delta=f"Médiane par formation : {formater_flottant(ratio_median, 1)}",
        delta_color="off",
        delta_arrow="off",
        border=True,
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
        delta_arrow="off",
        border=True,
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
        delta_arrow="off",
        border=True,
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


def construire_graphe_evolution(df_session: pd.DataFrame) -> tuple[str, alt.LayerChart]:
    """Construit le constat et la courbe sobre d'évolution par session."""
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
            f"Évolution {int(debut['session'])}–{int(fin['session'])} : "
            f"{debut['ratio_agrege']:.1f} à {fin['ratio_agrege']:.1f} "
            f"cand./place ({signe}{ecart:.1f})"
        )

    borne_y, pas_y = calculer_echelle_x(donnees["ratio_agrege"])
    base = alt.Chart(donnees).encode(
        x=alt.X(
            "session:O",
            title="Session",
            axis=alt.Axis(labelAngle=0, grid=False),
        ),
        y=alt.Y(
            "ratio_agrege:Q",
            title="Candidats par place",
            scale=alt.Scale(zero=True, domain=[0, borne_y]),
            axis=alt.Axis(
                tickCount=6,
                tickMinStep=pas_y,
                grid=True,
                gridColor="#E5E7EB",
                format=".0f",
            ),
        ),
    )
    ligne_chart = base.mark_line(color=COULEUR_PRINCIPALE, strokeWidth=2.5)
    points_chart = base.mark_point(
        filled=True, size=85, color=COULEUR_PRINCIPALE
    ).encode(
        tooltip=[
            alt.Tooltip("session:O", title="Session"),
            alt.Tooltip("nb_formations:Q", title="Formations", format=","),
            alt.Tooltip("ratio_agrege:Q", title="Pression agrégée", format=".2f"),
            alt.Tooltip("ratio_median:Q", title="Pression médiane", format=".2f"),
        ],
    )
    etiquettes = base.mark_text(
        dy=-12,
        fontSize=12,
        fontWeight=500,
        color="#111827",
    ).encode(text=alt.Text("ratio_agrege:Q", format=".1f"))
    couche = (ligne_chart + points_chart + etiquettes).properties(height=280)
    return titre, styliser_graphe(couche)


def construire_graphe_heatmap(df_croise: pd.DataFrame) -> tuple[str, alt.LayerChart]:
    """Construit la matrice `session x filiere_agregee` en nuances ardoise."""
    donnees = df_croise.dropna(subset=["ratio_agrege"]).copy()
    derniere_session = int(donnees["session"].max())
    sous_ensemble = donnees[donnees["session"] == derniere_session]
    top = sous_ensemble.sort_values("ratio_agrege", ascending=False).iloc[0]
    titre = (
        f"Matrice par session et filière : pic à {top['ratio_agrege']:.1f} "
        f"cand./place ({top['filiere_agregee']}, {derniere_session})"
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
        x=alt.X(
            "session:O",
            title="Session",
            axis=alt.Axis(labelAngle=0, grid=False),
        ),
        y=alt.Y(
            "filiere_agregee:N",
            sort=ordre_filieres,
            title=None,
            axis=alt.Axis(labelLimit=0, grid=False),
        ),
    )
    rect = base.mark_rect(stroke="#FFFFFF", strokeWidth=1.5).encode(
        color=alt.Color(
            "ratio_agrege:Q",
            scale=alt.Scale(range=PALETTE_HEATMAP),
            title="Cand. / place",
        ),
        tooltip=[
            alt.Tooltip("session:O", title="Session"),
            alt.Tooltip("filiere_agregee:N", title="Filière"),
            alt.Tooltip("nb_formations:Q", title="Formations", format=","),
            alt.Tooltip("ratio_agrege:Q", title="Pression agrégée", format=".2f"),
            alt.Tooltip(
                "taux_acces_median:Q",
                title="Taux d'accès MESR médian (%)",
                format=".1f",
            ),
        ],
    )
    texte = base.mark_text(baseline="middle", fontWeight=600, fontSize=12).encode(
        text=alt.Text("ratio_agrege:Q", format=".1f"),
        color=alt.condition(
            alt.datum.ratio_agrege > milieu,
            alt.value("#FFFFFF"),
            alt.value("#111827"),
        ),
    )
    graphe = styliser_graphe((rect + texte).properties(height=alt.Step(36)))
    return titre, graphe


def construire_graphe_filieres(df_fil: pd.DataFrame) -> tuple[str, alt.LayerChart]:
    """Construit le classement éditorial des filières par pression agrégée."""
    donnees = df_fil.dropna(subset=["ratio_agrege"]).sort_values(
        "ratio_agrege", ascending=False
    )
    top = donnees.iloc[0]
    titre = (
        f"{top['filiere_agregee']} en tête : "
        f"{top['ratio_agrege']:.1f} candidats par place"
    )
    borne_x, pas_x = calculer_echelle_x(donnees["ratio_agrege"])

    base = alt.Chart(donnees).encode(
        x=alt.X(
            "ratio_agrege:Q",
            title="Candidats par place",
            scale=alt.Scale(zero=True, domain=[0, borne_x]),
            axis=alt.Axis(
                tickCount=6,
                tickMinStep=pas_x,
                grid=False,
                format=".0f",
            ),
        ),
        y=alt.Y(
            "filiere_agregee:N",
            sort="-x",
            title=None,
            scale=alt.Scale(paddingInner=0.45),
            axis=alt.Axis(labelLimit=0, grid=False),
        ),
    )
    barres = base.mark_bar(
        size=24,
        cornerRadiusEnd=4,
        color=COULEUR_PRINCIPALE,
    ).encode(
        tooltip=[
            alt.Tooltip("filiere_agregee:N", title="Filière"),
            alt.Tooltip("nb_formations:Q", title="Formations", format=","),
            alt.Tooltip("ratio_agrege:Q", title="Pression agrégée", format=".2f"),
            alt.Tooltip(
                "taux_acces_median:Q",
                title="Taux d'accès MESR médian (%)",
                format=".1f",
            ),
        ],
    )
    valeurs = base.mark_text(
        align="left",
        baseline="middle",
        dx=6,
        fontSize=12,
        fontWeight=500,
        color="#111827",
    ).encode(text=alt.Text("ratio_agrege:Q", format=".1f"))

    graphe = styliser_graphe((barres + valeurs).properties(height=alt.Step(44)))
    return titre, graphe


def construire_graphe_statut_filiere(df_sf: pd.DataFrame) -> tuple[str, alt.LayerChart]:
    """Compare Public et Privé à filière égale sans inférence causale."""
    donnees = df_sf.dropna(subset=["ratio_agrege"]).copy()
    if donnees["statut"].nunique() < 2:
        statut_seul = str(donnees["statut"].iloc[0])
        titre = f"Pression par filière — statut {statut_seul}"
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
                f"Écart Public / Privé : {val_ecart:.1f} cand./place sur {fil_ecart}"
            )

    ordre_filieres = (
        donnees.groupby("filiere_agregee", observed=True)["ratio_agrege"]
        .mean()
        .sort_values(ascending=False)
        .index.tolist()
    )
    borne_x, pas_x = calculer_echelle_x(donnees["ratio_agrege"])
    domaine = list(COULEURS_STATUT.keys())
    couleurs = list(COULEURS_STATUT.values())

    base = alt.Chart(donnees).encode(
        x=alt.X(
            "ratio_agrege:Q",
            title="Candidats par place",
            scale=alt.Scale(zero=True, domain=[0, borne_x]),
            axis=alt.Axis(
                tickCount=6,
                tickMinStep=pas_x,
                grid=True,
                gridColor="#E5E7EB",
                format=".0f",
            ),
        ),
        y=alt.Y(
            "filiere_agregee:N",
            sort=ordre_filieres,
            title=None,
            scale=alt.Scale(paddingInner=0.35),
            axis=alt.Axis(labelLimit=0, grid=False),
        ),
        yOffset=alt.YOffset("statut:N", scale=alt.Scale(paddingInner=0.22)),
    )
    barres = base.mark_bar(size=14, cornerRadiusEnd=4).encode(
        color=alt.Color(
            "statut:N",
            scale=alt.Scale(domain=domaine, range=couleurs),
            legend=alt.Legend(orient="top", title=None),
        ),
        tooltip=[
            alt.Tooltip("filiere_agregee:N", title="Filière"),
            alt.Tooltip("statut:N", title="Statut"),
            alt.Tooltip("nb_formations:Q", title="Formations", format=","),
            alt.Tooltip("ratio_agrege:Q", title="Pression agrégée", format=".2f"),
            alt.Tooltip(
                "pct_admis_boursiers_median:Q",
                title="Boursiers admis médian (%)",
                format=".1f",
            ),
        ],
    )
    valeurs = base.mark_text(
        align="left",
        baseline="middle",
        dx=6,
        fontSize=11,
        fontWeight=500,
        color="#111827",
    ).encode(text=alt.Text("ratio_agrege:Q", format=".1f"))

    graphe = styliser_graphe(
        (barres + valeurs).properties(height=alt.Step(28, **{"for": "offset"}))
    )
    return titre, graphe


def construire_graphe_regions(df_reg: pd.DataFrame) -> tuple[str, alt.LayerChart]:
    """Classe les régions selon la pression agrégée avec valeurs en bout."""
    donnees = df_reg.dropna(subset=["ratio_agrege"]).sort_values(
        "ratio_agrege", ascending=False
    )
    top = donnees.iloc[0]
    titre = (
        f"{top['region']} en tête du périmètre : "
        f"{top['ratio_agrege']:.1f} candidats par place"
    )
    borne_x, pas_x = calculer_echelle_x(donnees["ratio_agrege"])

    base = alt.Chart(donnees).encode(
        x=alt.X(
            "ratio_agrege:Q",
            title="Candidats par place",
            scale=alt.Scale(zero=True, domain=[0, borne_x]),
            axis=alt.Axis(
                tickCount=6,
                tickMinStep=pas_x,
                grid=False,
                format=".0f",
            ),
        ),
        y=alt.Y(
            "region:N",
            sort="-x",
            title=None,
            scale=alt.Scale(paddingInner=0.4),
            axis=alt.Axis(labelLimit=0, grid=False),
        ),
    )
    barres = base.mark_bar(
        size=18,
        cornerRadiusEnd=4,
        color=COULEUR_PRINCIPALE,
    ).encode(
        tooltip=[
            alt.Tooltip("region:N", title="Région"),
            alt.Tooltip("nb_formations:Q", title="Formations", format=","),
            alt.Tooltip("capacite:Q", title="Places cumulées", format=","),
            alt.Tooltip(
                "nb_petites_capacites:Q",
                title="Formations < 10 places",
                format=",",
            ),
            alt.Tooltip("ratio_agrege:Q", title="Pression agrégée", format=".2f"),
            alt.Tooltip(
                "taux_acces_median:Q",
                title="Taux d'accès MESR médian (%)",
                format=".1f",
            ),
        ],
    )
    valeurs = base.mark_text(
        align="left",
        baseline="middle",
        dx=6,
        fontSize=11,
        fontWeight=500,
        color="#111827",
    ).encode(text=alt.Text("ratio_agrege:Q", format=".1f"))

    graphe = styliser_graphe((barres + valeurs).properties(height=alt.Step(30)))
    return titre, graphe


def construire_graphe_pression_acces(df_fs: pd.DataFrame) -> tuple[str, alt.Chart]:
    """Croise pression, taux d'accès MESR et boursiers admis par filière/statut."""
    donnees = df_fs.dropna(subset=["ratio_agrege", "taux_acces_median"]).copy()
    titre = "Profil descriptif : pression vs taux d'accès MESR médian"
    borne_x, pas_x = calculer_echelle_x(donnees["ratio_agrege"])

    chart = (
        alt.Chart(donnees)
        .mark_circle(opacity=0.88, stroke="#1E293B", strokeWidth=1)
        .encode(
            x=alt.X(
                "ratio_agrege:Q",
                title="Candidats par place",
                scale=alt.Scale(zero=True, domain=[0, borne_x]),
                axis=alt.Axis(
                    tickCount=6,
                    tickMinStep=pas_x,
                    grid=True,
                    gridColor="#E5E7EB",
                    format=".0f",
                ),
            ),
            y=alt.Y(
                "taux_acces_median:Q",
                title="Taux d'accès MESR médian (%)",
                scale=alt.Scale(domain=[0, 100]),
                axis=alt.Axis(
                    tickCount=6,
                    grid=True,
                    gridColor="#E5E7EB",
                    format=".0f",
                ),
            ),
            size=alt.Size(
                "nb_formations:Q",
                title="Formations",
                scale=alt.Scale(range=[80, 900]),
            ),
            color=alt.Color(
                "pct_admis_boursiers_median:Q",
                scale=alt.Scale(range=PALETTE_ARDOISE),
                title="Boursiers admis (%)",
            ),
            tooltip=[
                alt.Tooltip("filiere_agregee:N", title="Filière"),
                alt.Tooltip("statut:N", title="Statut"),
                alt.Tooltip("nb_formations:Q", title="Formations", format=","),
                alt.Tooltip("ratio_agrege:Q", title="Pression agrégée", format=".2f"),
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
    return titre, styliser_graphe(chart)


def filtrer_perimetre_territorial(df: pd.DataFrame, mode: str) -> pd.DataFrame:
    """Filtre la vue territoriale entre toutes zones, métropole ou hors métropole."""
    if mode == "France métropolitaine uniquement":
        masque = df["region"].notna() & (~df["region"].isin(ZONES_HORS_METROPOLE))
        return df.loc[masque].copy()
    if mode == "Hors métropole (DROM-COM & Etranger)":
        return df.loc[df["region"].isin(ZONES_HORS_METROPOLE)].copy()
    return df


def afficher_alerte_etranger(df_zone: pd.DataFrame, df_reg: pd.DataFrame) -> None:
    """Signale le faible volume et la structure atypique de « Etranger »."""
    ligne_etr = df_reg[df_reg["region"] == "Etranger"]
    if ligne_etr.empty:
        return

    info = ligne_etr.iloc[0]
    nb_form = int(info["nb_formations"])
    cap_totale = float(info["capacite"])
    nb_petites = int(info["nb_petites_capacites"])
    ratio_etr = float(info["ratio_agrege"])
    part_pct = (100.0 * nb_form / len(df_zone)) if len(df_zone) else 0.0
    sessions_etr = sorted(
        int(s)
        for s in df_zone.loc[df_zone["region"] == "Etranger", "session"]
        .dropna()
        .unique()
    )
    libelle_sessions = ", ".join(str(s) for s in sessions_etr) or "N/D"

    st.info(
        f"**Lecture critique — « Etranger » ({formater_flottant(ratio_etr, 1)} "
        f"cand./place) :** ce regroupement ne compte que "
        f"**{formater_entier(nb_form)} formations** ({part_pct:.2f} % du périmètre "
        f"affiché, **{formater_entier(cap_totale)} places** au total, dont "
        f"**{formater_entier(nb_petites)}** de moins de 10 places, observées "
        f"uniquement sur la/les session(s) **{libelle_sessions}**). "
        "Ce très faible volume et sa composition spécifique (écoles de "
        "commerce/ingénieurs, IFSI) le rendent non directement comparable aux "
        "régions métropolitaines."
    )


def afficher_onglet_evolution(df: pd.DataFrame, mention: str) -> None:
    """Rend l'onglet d'évolution temporelle et de croisement session x filière."""
    df_session = agreger_par_session(df)
    with st.container(border=True, key="chart_card_evo"):
        if df_session["ratio_agrege"].dropna().empty:
            st.info("Aucun ratio valide à tracer sur les sessions filtrées.")
        else:
            titre_evo, chart_evo = construire_graphe_evolution(df_session)
            st.markdown(f"#### {titre_evo}")
            if len(df_session) == 1:
                st.info(
                    "Une seule session sélectionnée : sélectionnez plusieurs "
                    "millésimes pour visualiser l'évolution pluriannuelle."
                )
            st.altair_chart(chart_evo, width="stretch", theme=None)
            st.caption(
                f"{mention} | Pression agrégée = somme des candidats / "
                "somme des places."
            )

    df_croise = agreger_session_filiere(df)
    with st.container(border=True, key="chart_card_hm"):
        if df_croise["ratio_agrege"].dropna().empty:
            st.info("Aucune combinaison session × filière exploitable.")
        else:
            titre_hm, chart_hm = construire_graphe_heatmap(df_croise)
            st.markdown(f"#### {titre_hm}")
            st.altair_chart(chart_hm, width="stretch", theme=None)
            st.caption(mention)


def afficher_onglet_filieres_statut(df: pd.DataFrame, mention: str) -> None:
    """Rend l'onglet de comparaison par filière et par statut Public/Privé."""
    df_fil = agreger_par_filiere(df)
    with st.container(border=True, key="chart_card_fil"):
        if df_fil["ratio_agrege"].dropna().empty:
            st.info("Aucune filière avec ratio valide sur ce périmètre.")
        else:
            titre_fil, chart_fil = construire_graphe_filieres(df_fil)
            st.markdown(f"#### {titre_fil}")
            st.altair_chart(chart_fil, width="stretch", theme=None)
            st.caption(mention)

    df_statut = agreger_par(df, ["filiere_agregee", "statut"])
    with st.container(border=True, key="chart_card_statut"):
        if df_statut["ratio_agrege"].dropna().empty:
            st.info("Aucune comparaison Public / Privé disponible sur ce périmètre.")
        else:
            titre_stat, chart_stat = construire_graphe_statut_filiere(df_statut)
            st.markdown(f"#### {titre_stat}")
            st.altair_chart(chart_stat, width="stretch", theme=None)
            st.caption(
                f"{mention} | Comparaison descriptive à filière égale "
                "(corrélation ≠ causalité)."
            )


def afficher_onglet_territoires(df: pd.DataFrame, mention: str) -> None:
    """Rend l'onglet régional avec option métropole et lecture critique Etranger."""
    mode_geo = st.radio(
        "Périmètre géographique de comparaison",
        [
            "Toutes les zones (avec Etranger et DROM-COM)",
            "France métropolitaine uniquement",
            "Hors métropole (DROM-COM & Etranger)",
        ],
        horizontal=True,
        help=(
            "Permet d'isoler la France métropolitaine ou les territoires hors "
            "métropole pour comparer des volumes homogènes."
        ),
    )
    df_zone = filtrer_perimetre_territorial(df, mode_geo)
    df_reg = agreger_par(df_zone, ["region"])

    with st.container(border=True, key="chart_card_reg"):
        if df_reg["ratio_agrege"].dropna().empty:
            st.info("Aucune région avec ratio valide sur ce périmètre géographique.")
        else:
            titre_reg, chart_reg = construire_graphe_regions(df_reg)
            st.markdown(f"#### {titre_reg}")
            afficher_alerte_etranger(df_zone, df_reg)
            st.altair_chart(chart_reg, width="stretch", theme=None)
            st.caption(f"{mention} | Vue géographique : {mode_geo}.")

    df_fs = agreger_par(df_zone, ["filiere_agregee", "statut"])
    with st.container(border=True, key="chart_card_sc"):
        if df_fs.dropna(subset=["ratio_agrege", "taux_acces_median"]).empty:
            st.info("Données insuffisantes pour croiser pression et taux d'accès MESR.")
        else:
            titre_sc, chart_sc = construire_graphe_pression_acces(df_fs)
            st.markdown(f"#### {titre_sc}")
            st.altair_chart(chart_sc, width="stretch", theme=None)
            st.caption(
                f"{mention} | Lecture strictement descriptive : chaque bulle agrège "
                "un couple (filière, statut), sans modèle prédictif ni inférence "
                "causale."
            )


def afficher_onglet_detail(df: pd.DataFrame, mention: str) -> None:
    """Rend l'explorateur tabulaire filtrable des formations."""
    with st.container(border=True, key="chart_card_det"):
        col_q, col_petite = st.columns([3, 2])
        requete = col_q.text_input(
            "Rechercher une formation (libellé exact ou partiel)"
        )
        seulement_petites = col_petite.checkbox(
            f"Uniquement les petites capacités (< {SEUIL_PETITE_CAPACITE} places)",
            value=False,
        )

        detail = df.copy()
        if requete:
            detail = detail[
                detail["formation"]
                .astype(str)
                .str.contains(requete, case=False, na=False)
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
        st.dataframe(detail[colonnes_ordre], width="stretch", hide_index=True)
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
    appliquer_style_sobre()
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
