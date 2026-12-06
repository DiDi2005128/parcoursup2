# Journal des décisions — Projet Parcoursup

## 1. Périmètre des donn�## 1. Périmètrretenue## 1. Périmètre des donn�## 1. Périmètrretenue## 1. Périmètre des donn�## 1. Périmètrretenue## 1. Périmètre des donn�## 1. Périmètrretenue## 1. Périmètre des donn�## 1. Péreste## 1. Périmètre des donn�# (ignorés par Git). La table consolidée et nettoyée est exportée en Parquet (`data/processed/parcoursup_2023_2025.parquet`).

## 2. Schéma standardisé (contrat entre collecte et analyse)
Toutes les sessions sont alignées sur les colonnes courtes suivantes :
- `session` (int)
- `filiere_agregee` (st- `filiere_agregee` (st- `filiere_agregee` (st- `filiere_agregee` (st- `filiere_agregee` (st- `filiere_agregee` (st- `filiere_agregee` (st- `filiere_agregee` (st- `filiere_agregee` (st- `filiere_agrege` - `filiere_agregee` (st- `filiere_agregee` (st- `filiere_agregee` (st- `filiere_agregee` (st- `filiere_agregee` (st- `filiere_agregee` (st- `filiere_agregee` omme(ca- `filiere_agregee` (st- `filieé- `filiere_agregee` (st- `filiere_agregeeextrêmes :** Les formations à très faible capacité (< 10 places) sont conservées mais signalées dans l'analyse.
- **Reproductibilité :** Aucun chemin absolu dans le code (`pathlib.Path` relatif à la racine du dépôt) et dépendances figées dans `requirements.txt`.
