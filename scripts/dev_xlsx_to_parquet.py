
import sys
from pathlib import Path

import pandas as pd

RENAME = {
    "Session": "session",
    "Statut de l’établissement de la filière de formation (public, privé…)": "statut_detail",
    "Établissement": "etablissement",
    "Code départemental de l’établissement": "departement",
    "Région de l’établissement": "region",
    "Filière de formation": "formation",
    "Sélectivité": "selectivite",
    "Filière de formation très agrégée": "filiere_agregee",
    "Capacité de l’établissement par formation": "capacite",
    "Effectif total des candidats pour une formation": "nb_candidats",
    "Taux d’accès": "taux_acces",
    "% d’admis néo bacheliers boursiers": "pct_admis_boursiers",
    "% d’admis dont filles": "pct_admis_femmes",
    "% d’admis néo bacheliers généraux": "pct_admis_bac_general",
    "% d’admis néo bacheliers technologiques": "pct_admis_bac_techno",
    "% d’admis néo bacheliers professionnels": "pct_admis_bac_pro",
}

src = Path(sys.argv[1])
df = pd.read_excel(src, dtype={"Code départemental de l’établissement": str})
df = df[list(RENAME)].rename(columns=RENAME)
df["statut"] = df["statut_detail"].str.startswith("Privé").map({True: "Privé", False: "Public"})
out = Path(__file__).resolve().parent.parent / "data" / "processed" / "parcoursup_2023_2025.parquet"
out.parent.mkdir(parents=True, exist_ok=True)
df.to_parquet(out, index=False)
print(f"{len(df)} lignes -> {out}")
