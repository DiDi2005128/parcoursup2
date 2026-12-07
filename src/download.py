"""Téléchargement des fichiers CSV Parcoursup (2023, 2024 et 2025).

Données ouvertes du ministère (MESR / SIES, licence ouverte Etalab 2.0).
"""

from pathlib import Path

import requests

# Chemin relatif vers la racine du projet : ça fonctionne depuis n'importe quel dossier
ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"

# Liens directs d'export CSV de l'API OpenDataSoft du ministère.
# Petite subtilité du portail : la dernière session publiée (2025) s'appelle
# simplement `fr-esr-parcoursup`, alors que les archives ont `_2023` et `_2024`.
# Le paramètre `use_labels=true` permet d'avoir les vrais noms de colonnes en français.
URLS = {
    2023: "https://data.enseignementsup-recherche.gouv.fr/api/explore/v2.1/catalog/datasets/fr-esr-parcoursup_2023/exports/csv?use_labels=true",
    2024: "https://data.enseignementsup-recherche.gouv.fr/api/explore/v2.1/catalog/datasets/fr-esr-parcoursup_2024/exports/csv?use_labels=true",
    2025: "https://data.enseignementsup-recherche.gouv.fr/api/explore/v2.1/catalog/datasets/fr-esr-parcoursup/exports/csv?use_labels=true",
}


def download_session(session: int, url: str, force: bool = False) -> Path:
    """Télécharge le CSV d'une session Parcoursup dans `data/raw/`."""
    # On crée le dossier `data/raw/` s'il n'existe pas encore
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    dest = RAW_DIR / f"parcoursup_{session}.csv"

    # Si le fichier est déjà là et non vide, on évite de le retélécharger pour rien
    if dest.exists() and dest.stat().st_size > 0 and not force:
        taille_mo = dest.stat().st_size / 1e6
        print(f"[{session}] Déjà présent : {dest.name} ({taille_mo:.1f} Mo)")
        return dest

    print(f"[{session}] Téléchargement en cours...")
    # `stream=True` télécharge le fichier par blocs de 1 Mo sans saturer la mémoire
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with dest.open("wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)

    taille_mo = dest.stat().st_size / 1e6
    print(f"[{session}] Terminé : {dest.name} ({taille_mo:.1f} Mo)")
    return dest


def main() -> None:
    """Télécharge les trois millésimes (2023, 2024, 2025) un par un."""
    for session, url in URLS.items():
        try:
            download_session(session, url)
        except (requests.RequestException, OSError) as exc:
            print(f"[{session}] Erreur de téléchargement : {exc}")


if __name__ == "__main__":
    main()
