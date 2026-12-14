# Terminal de recherche

Fiche societe (SEC EDGAR), finances XBRL, PIB des pays, marches et liste des entreprises.
Un seul service : FastAPI sert l'API et le front compile (`frontend/dist`).

## En local (PC)

- Windows : decompresse l'archive et double-clique `installer.bat`.
- macOS / Linux : `./start.sh`.
- L'application s'ouvre sur http://127.0.0.1:3000

## En ligne (Render)

Le fichier `Dockerfile` compile le front puis lance l'API. `render.yaml` decrit le service.

Variables d'environnement :

- `SEC_CONTACT_EMAIL` : contact obligatoire pour la SEC.
- `DATA_DIR` : dossier du cache DuckDB (defaut `/tmp/data`).
- `PORT` : port d'ecoute (Render le fournit).

## Telephone

Ouvre l'adresse Render dans Chrome sur le telephone, puis menu `⋮` >
« Installer l'application ». Chrome pose une icone et ouvre le terminal en plein ecran.
