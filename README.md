# Setlines

Gestion de projets et de portefeuille, conçue d'abord pour les collectivités et les petites
équipes : simple par défaut, complète quand on l'active. Ce dépôt contient le **socle**, logiciel
libre sous la Licence publique de l'Union européenne (EUPL 1.2).

*Project and portfolio management for local authorities and small teams, under the EUPL 1.2:
[English version of this file](README.en.md). The interface is available in French and English.*

- Site et démonstration en ligne : <https://setlines.fr>
- Télécharger le kit d'installation signé : <https://setlines.fr/telecharger.html>
- Versions publiées : [Releases](https://github.com/tamaris-labs/setlines/releases)

## Ce que fait Setlines

- **Projets et planning** : fiches projet, Gantt avec liens et chemin critique, Kanban, sprints,
  jalons, charge et affectations, temps passés.
- **Portefeuille** : vue d'ensemble par direction et par thème, météo de chaque projet (calme,
  houle, grosse mer), carte du portefeuille, arbitrage des demandes et scénarios.
- **Budget et achats** : lignes budgétaires, engagements, commandes et factures, au niveau de
  détail choisi pour chaque projet.
- **Gouvernance** : instances et comités, comptes rendus, décisions, risques, conformité.
- **Droits par rôle** : un projet invisible est introuvable ; montants et risques sont masqués
  selon le rôle ; vue réservée aux prestataires.
- **Assistant facultatif** : il agit avec l'identité et les droits de la personne, sans mémoire
  partagée ; le fournisseur se choisit (API compatible OpenAI, modèle hébergé chez soi, ou aucun).
  Sans assistant, tout le reste fonctionne.
- **Données personnelles** : export et effacement par personne, cloisonnement des organisations
  dans la base (PostgreSQL, sécurité au niveau des lignes).

Une **version Pro** ajoute des fonctions pour les
grandes organisations (stockage Microsoft 365 et Google Drive, lien avec le dépôt de code et
Jira, provisionnement SCIM, webhooks, rapports programmés, export PowerPoint…). Elle n'est pas dans ce dépôt : son kit et sa licence sont remis par l'éditeur. Pour l'obtenir ou
l'essayer : [setlines.fr, page Contact](https://setlines.fr/contact.html?objet=commercial).

## Essayer en local

Avec Docker :

```bash
cp .env.example .env
docker compose up --build
```

L'application est servie sur <http://localhost:8080>. Au premier démarrage, l'API applique les
migrations et charge des organisations de démonstration (données fictives) ; la connexion propose
de choisir un profil.

## Installer pour une organisation

Le kit d'installation signé (images, compose, HTTPS, sauvegardes chiffrées, mises à jour) se
télécharge sans compte : voir [`docs/installation.md`](docs/installation.md), puis
[`docs/demarrage.md`](docs/demarrage.md) pour prendre l'outil en main en 30 minutes. Préparer le
serveur : [`docs/preparer-serveur.md`](docs/preparer-serveur.md) ; RGPD :
[`docs/rgpd.md`](docs/rgpd.md) ; dossier pour le RSSI :
[`docs/dossier-securite.md`](docs/dossier-securite.md).

## Développer

Prérequis : Python 3.12, Node 22, PostgreSQL 16 (ou `docker compose up -d db`).

```bash
# API (http://localhost:8000, documentation sur /docs)
cd backend
python -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r requirements-dev.txt && pip install --no-deps -e .
export SETLINE_DATABASE_URL=postgresql+psycopg://setline:setline@localhost:5432/setline
alembic upgrade head
uvicorn app.main:app --reload

# Interface (http://localhost:5173, appels /api relayés vers le port 8000)
cd frontend
npm ci
npm run dev
```

| Dossier | Contenu |
| --- | --- |
| `backend/` | API FastAPI, modèle SQLAlchemy 2, migrations Alembic, jeux de démonstration, tests |
| `frontend/` | Interface React et TypeScript (Vite, Tailwind), composants, planning |
| `deploy/` | Installation de production : compose, HTTPS (Caddy), sauvegarde et restauration, kit |
| `docs/` | Installation, démarrage, manuel par profil, guides, RGPD, sécurité, codes d'erreur |
| `e2e/` | Parcours de démarrage joué dans un navigateur |

Pour proposer une modification : [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Signaler une faille

Pas d'issue publique : écrivez à contact@setlines.fr (voir [`SECURITY.md`](SECURITY.md)).

## Licence et nom

Le socle est distribué sous l'EUPL 1.2 ([`LICENSE`](LICENSE), [`NOTICE`](NOTICE)). Les
contributions sont acceptées selon le contrat de contribution ([`CLA.md`](CLA.md)), qui permet à
l'éditeur de proposer aussi le logiciel sous licence commerciale.

« Setlines » est un nom d'usage, susceptible de changer ; il n'est pas concédé par la licence
du logiciel.
