"""Téléchargement des jeux de données Parcoursup (sessions 2023 à 2025).

Source : portail open data du MESR / SIES (licence ouverte Etalab 2.0).
Les fichiers bruts sont enregistrés dans `data/raw/` au format CSV.
"""

import argparse
import sys
from pathlib import Path

import requests

# On part du dossier du script (src/) pour remonter à la racine du projet :
# comme ça le script marche peu importe d'où on le lance dans le terminal.
ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"

# URL de base de l'API OpenDataSoft (v2.1) du ministère (MESR).
BASE_URL = (
    "https://data.enseignementsup-recherche.gouv.fr/api/explore/v2.1/catalog/datasets"
)

# Correspondance entre chaque session et son identifiant ("slug") sur le portail :
# - la dernière session publiée (2025) porte le slug générique `fr-esr-parcoursup`
# - les millésimes précédents passent en archive avec le suffixe `_<année>`.
DATASETS = {
    2023: "fr-esr-parcoursup_2023",
    2024: "fr-esr-parcoursup_2024",
    2025: "fr-esr-parcoursup",
}


def build_export_url(dataset_id: str) -> str:
    """Construit l'URL d'export CSV avec les libellés lisibles des colonnes."""
    # `use_labels=true` demande à l'API d'utiliser les noms de colonnes explicites
    # (comme "Session", "Capacité de l'établissement par formation", etc.) plutôt que les codes internes.
    return f"{BASE_URL}/{dataset_id}/exports/csv?use_labels=true"


def download_session(session: int, dataset_id: str, force: bool = False) -> Path:
    """Télécharge le CSV d'une session Parcoursup dans `data/raw/`.

    Si le fichier existe déjà et n'est pas vide, on évite de le retélécharger
    sauf si `force=True`.
    """
    # Crée `data/raw/` automatiquement s'il n'existe pas encore
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    dest = RAW_DIR / f"parcoursup_{session}.csv"

    if dest.exists() and dest.stat().st_size > 0 and not force:
        taille_mo = dest.stat().st_size / 1e6
        print(f"[{session}] Déjà présent : {dest.name} ({taille_mo:.1f} Mo)")
        return dest

    url = build_export_url(dataset_id)
    # On écrit d'abord dans un fichier temporaire `.part` puis on le renomme à la fin :
    # si la connexion coupe en plein milieu, on ne garde pas un CSV incomplet.
    tmp_dest = dest.with_suffix(".csv.part")

    print(f"[{session}] Téléchargement depuis `{dataset_id}`...")
    try:
        # `stream=True` lit le fichier par morceaux (1 Mo) sans tout charger en RAM
        with requests.get(url, stream=True, timeout=120) as response:
            response.raise_for_status()
            with tmp_dest.open("wb") as f:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        f.write(chunk)
        tmp_dest.replace(dest)
    except Exception:
        # Nettoyage du fichier partiel en cas d'erreur réseau ou HTTP
        if tmp_dest.exists():
            tmp_dest.unlink()
        raise

    taille_mo = dest.stat().st_size / 1e6
    print(f"[{session}] Téléchargement terminé : {dest.name} ({taille_mo:.1f} Mo)")
    return dest


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Télécharge les CSV Parcoursup 2023, 2024 et 2025 dans data/raw/."
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Retélécharge les fichiers même s'ils existent déjà en local.",
    )
    args = parser.parse_args()

    erreurs = []
    for session, dataset_id in DATASETS.items():
        try:
            download_session(session, dataset_id, force=args.force)
        except (requests.RequestException, OSError) as exc:
            print(f"[{session}] Échec du téléchargement : {exc}", file=sys.stderr)
            erreurs.append(session)

    if erreurs:
        raise SystemExit(
            f"Erreur : impossible de télécharger la/les session(s) {erreurs}."
        )


if __name__ == "__main__":
    main()
