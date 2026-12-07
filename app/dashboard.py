
import sys
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

st.set_page_config(page_title="Sélectivité Parcoursup", layout="wide")

PARQUET = ROOT / "data" / "processed" / "parcoursup_2023_2025.parquet"
SOURCE = "Parcoursup, MESR (SIES), licence ouverte Etalab 2.0"


try:
    from src.indicators import (  
        ratio_agrege,
        ratio_candidats_place,
    )
except ImportError:
    
    def ratio_candidats_place(df: pd.DataFrame) -> pd.Series:
        
        return df["nb_candidats"] / df["capacite"].replace(0, np.nan)

    def ratio_agrege(df: pd.DataFrame, par: str) -> pd.DataFrame:
        g = df.groupby(par).agg(c=("nb_candidats", "sum"), p=("capacite", "sum"))
        return (g["c"] / g["p"].replace(0, np.nan)).rename("ratio").reset_index()



@st.cache_data
def load_data() -> tuple[pd.DataFrame, bool]:
    if PARQUET.exists():
        return pd.read_parquet(PARQUET), False
    return fake_data(), True


def fake_data() -> pd.DataFrame:
    
    rng = np.random.default_rng(0)
    filieres = ["Licence", "BUT", "BTS", "CPGE", "École d'ingénieurs", "PASS/LAS"]
    regions = ["Île-de-France", "Occitanie", "Bretagne", "Hauts-de-France", "PACA"]
    rows = []
    for s in (2023, 2024, 2025):
        for i in range(600):
            cap = int(rng.integers(8, 300))
            f = filieres[i % len(filieres)]
            rows.append({
                "session": s,
                "filiere_agregee": f,
                "statut": rng.choice(["Public", "Privé"], p=[0.75, 0.25]),
                "region": regions[i % len(regions)],
                "departement": str(rng.integers(1, 95)).zfill(2),
                "formation": f"{f} - formation {i}",
                "nb_candidats": int(cap * rng.uniform(1, 25) * (1 + 0.05 * (s - 2023))),
                "capacite": cap,
                "taux_acces": float(rng.uniform(10, 95)),
                "pct_admis_boursiers": float(rng.uniform(5, 40)),
            })
    return pd.DataFrame(rows)


df, is_fake = load_data()


st.title("Où est la vraie sélectivité sur Parcoursup ?")
if is_fake:
    st.warning("Données factices : le fichier Parquet de M1 n'est pas encore là.")


st.sidebar.header("Filtres")
sel = {}
for label, col in [("Session", "session"), ("Filière", "filiere_agregee"),
                   ("Région", "region"), ("Public / privé", "statut")]:
    options = sorted(df[col].dropna().unique())
    sel[col] = st.sidebar.multiselect(label, options, default=options)

f = df
for col, values in sel.items():
    f = f[f[col].isin(values)]

if f.empty:
    st.info("Aucune formation ne correspond aux filtres choisis.")
    st.stop()


ratio = ratio_candidats_place(f)
c1, c2, c3, c4 = st.columns(4)
c1.metric("Formations", f"{len(f):,}".replace(",", " "))
c2.metric("Candidats par place (médiane)", f"{ratio.median():.1f}")
c3.metric("Taux d'accès (médiane)", f"{f['taux_acces'].median():.0f} %")
c4.metric("Boursiers parmi les admis (médiane)", f"{f['pct_admis_boursiers'].median():.0f} %")


t1, t2, t3, t4 = st.tabs(["Évolution", "Comparaison", "Détail", "Limites"])

with t1:
    evo = ratio_agrege(f, "session")
    first, last = evo.iloc[0], evo.iloc[-1]
    if len(evo) == 1:
        st.subheader(f"Session {int(first['session'])} : {first['ratio']:.1f} candidats par place")
        st.info("Une seule session chargée : l'évolution apparaîtra avec 2023, 2024 et 2025.")
    else:
        st.subheader(
            f"Le ratio candidats/place passe de {first['ratio']:.1f} "
            f"({int(first['session'])}) à {last['ratio']:.1f} ({int(last['session'])})"
        )
    chart = alt.Chart(evo).mark_line(point=True).encode(
        x=alt.X("session:O", title="Session"),
        y=alt.Y("ratio:Q", title="Candidats par place", scale=alt.Scale(zero=True)),
        color=alt.value("#31688e"),
    )
    st.altair_chart(chart, use_container_width=True)
    st.caption(f"Source : {SOURCE}. Ratio = somme des candidats / somme des places.")

with t2:
    comp = ratio_agrege(f, "filiere_agregee").sort_values("ratio", ascending=False)
    st.subheader(f"{comp.iloc[0]['filiere_agregee']} : {comp.iloc[0]['ratio']:.1f} "
                 "candidats par place, le ratio le plus élevé")
    chart = alt.Chart(comp).mark_bar().encode(
        y=alt.Y("filiere_agregee:N", sort="-x", title="Filière"),
        x=alt.X("ratio:Q", title="Candidats par place", scale=alt.Scale(zero=True)),
        color=alt.Color("ratio:Q", scale=alt.Scale(scheme="viridis"), legend=None),
    )
    st.altair_chart(chart, use_container_width=True)
    st.caption(f"Source : {SOURCE}.")

with t3:
    q = st.text_input("Rechercher une formation")
    detail = f.assign(candidats_par_place=ratio.round(1))
    if q:
        detail = detail[detail["formation"].str.contains(q, case=False, na=False)]
    st.dataframe(detail, use_container_width=True, hide_index=True)

with t4:
    st.subheader("Ce que ces données ne disent pas")
    st.markdown(
        "- Le taux d'accès est fourni par le MESR : il n'est pas recalculable "
        "à partir de l'open data.\n"
        "- Les formations de moins de 10 places sont signalées : leurs ratios "
        "sont extrêmes.\n"
        "- Une corrélation n'est pas une explication : la filière peut jouer "
        "sur la sélectivité comme sur le statut public/privé.\n"
        "- TODO : compléter avec le journal des anomalies de M2."
    )


st.sidebar.download_button(
    "Exporter CSV",
    f.to_csv(index=False).encode("utf-8"),
    file_name="parcoursup_filtre.csv",
    mime="text/csv",
)
