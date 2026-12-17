# Setlines

*[Version française](README.md)*

Project and portfolio management, designed first for local authorities and small teams: simple by
default, complete when you switch it on. This repository holds the **core**, free software under
the European Union Public Licence (EUPL 1.2).

The interface is available in French and English. The reference documentation is in French; the
entry documents (this file, [installation](docs/installation.en.md), [getting
started](docs/demarrage.en.md), [contributing](CONTRIBUTING.en.md) and [security](SECURITY.en.md))
also exist in English.

- Website and online demo: <https://setlines.fr>
- Download the signed installation kit: <https://setlines.fr/telecharger.html>
- Published versions: [Releases](https://github.com/tamaris-labs/setlines/releases)

## What Setlines does

- **Projects and planning**: project sheets, Gantt chart with links and critical path, Kanban,
  sprints, milestones, workload and assignments, time spent.
- **Portfolio**: overview by department and by theme, weather of each project stated as the
  state of the sea (calm, swell, rough), portfolio map, prioritisation of requests and scenarios.
- **Budget and procurement**: budget lines, commitments, orders and invoices, at the level of
  detail chosen for each project.
- **Governance**: committees and steering bodies, minutes, decisions, risks, compliance.
- **Rights by role**: a project you cannot see does not exist for you; amounts and risks are
  hidden according to the role; a restricted view for contractors.
- **Optional assistant**: it acts with the identity and rights of the person, with no shared
  memory; the provider is your choice (OpenAI-compatible API, self-hosted model, or none).
  Without the assistant, everything else works.
- **Personal data**: export and erasure per person, organisations isolated inside the database
  (PostgreSQL, row-level security).

A **Pro version** adds features for large
organisations (Microsoft 365 and Google Drive storage, link with the code repository and Jira,
SCIM provisioning, webhooks, scheduled reports, PowerPoint export...). It is not in this
repository: its kit and licence are provided by the publisher. To get it or try it:
[setlines.fr, Contact page](https://setlines.fr/en/contact.html?objet=commercial).

## Try it locally

With Docker:

```bash
cp .env.example .env
docker compose up --build
```

The application is served at <http://localhost:8080>. On first start, the API applies the
migrations and loads demonstration organisations (fictitious data); the sign-in page lets you
pick a profile.

## Install it for an organisation

The signed installation kit (images, compose file, HTTPS, encrypted backups, updates) can be
downloaded without an account: see [`docs/installation.en.md`](docs/installation.en.md), then
[`docs/demarrage.en.md`](docs/demarrage.en.md) to get going with the tool in 30 minutes. In
French only for now: preparing the server ([`docs/preparer-serveur.md`](docs/preparer-serveur.md)),
GDPR ([`docs/rgpd.md`](docs/rgpd.md)) and the file for the security officer
([`docs/dossier-securite.md`](docs/dossier-securite.md)).

The operating scripts of `deploy/` have English names since 1.1.4 (`restore-instance.sh`,
`copy-backups.sh`, `clamav/start.sh`, `kit/sign-kit.sh`); the former French names remain as
relays until 1.1.6 at least. Each script answers `--help`, in English.

## Develop

Prerequisites: Python 3.12, Node 22, PostgreSQL 16 (or `docker compose up -d db`).

```bash
# API (http://localhost:8000, documentation at /docs)
cd backend
python -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r requirements-dev.txt && pip install --no-deps -e .
export SETLINE_DATABASE_URL=postgresql+psycopg://setline:setline@localhost:5432/setline
alembic upgrade head
uvicorn app.main:app --reload

# Interface (http://localhost:5173, /api calls forwarded to port 8000)
cd frontend
npm ci
npm run dev
```

| Folder | Content |
| --- | --- |
| `backend/` | FastAPI API, SQLAlchemy 2 model, Alembic migrations, demonstration data, tests |
| `frontend/` | React and TypeScript interface (Vite, Tailwind), components, planning |
| `deploy/` | Production installation: compose, HTTPS (Caddy), backup and restore, kit |
| `docs/` | Installation, getting started, manual by profile, guides, GDPR, security, error codes |
| `e2e/` | Getting-started journey played in a browser |

To propose a change: [`CONTRIBUTING.en.md`](CONTRIBUTING.en.md).

## Report a vulnerability

No public issue: write to contact@setlines.fr (see [`SECURITY.en.md`](SECURITY.en.md)).

## Licence and name

The core is distributed under the EUPL 1.2 ([`LICENSE`](LICENSE), [`NOTICE`](NOTICE)).
Contributions are accepted under the contributor agreement ([`CLA.md`](CLA.md)), which allows
the publisher to also offer the software under a commercial licence.

"Setlines" is a working name, which may change; it is not granted by the software licence.
