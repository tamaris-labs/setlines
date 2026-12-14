"""Trois contrôles de démarrage sur PostgreSQL, joués par la CI (ci-postgresql.yml) et en local
(scripts/tests-locaux.sh postgresql), pour une seule définition (0.8.3, parité de la CI).

    python scripts/verifier_pg.py logins-sans-privilege    # URL du login de l'API en argument
    python scripts/verifier_pg.py refus-superutilisateur   # base en superutilisateur
    python scripts/verifier_pg.py demo-login-api           # base avec le login de l'API

- logins-sans-privilege : le login de l'API n'est ni superutilisateur ni exempté du
  cloisonnement (B-19).
- refus-superutilisateur : hors développement, l'API refuse de démarrer avec un compte qui
  contourne le cloisonnement (B-19).
- demo-login-api : avec le login de l'API, sans privilège, la démonstration démarre, refuse un
  appel anonyme et sert le portefeuille d'une administratrice.
"""

from __future__ import annotations

import sys

# Projets en cours du jeu de démonstration (D-22, #302) : 14 projets et 18 sous-projets, sans la
# fibre et la visioconférence (closes) ni l'hébergement (en préparation)
PROJETS_EN_COURS = 29


def logins_sans_privilege(url: str) -> None:
    from sqlalchemy import create_engine, text

    with create_engine(url).connect() as c:
        row = c.execute(
            text("select rolsuper, rolbypassrls from pg_roles where rolname = session_user")
        ).one()
    assert tuple(row) == (False, False), row
    print("Login de l'API sans privilège")


def refus_superutilisateur() -> None:
    from fastapi.testclient import TestClient

    from app.core.checks import UnsafeInstallation
    from app.main import app

    try:
        with TestClient(app):
            raise SystemExit("démarrage accepté en superutilisateur")
    except UnsafeInstallation as refus:
        assert "setline_api" in str(refus), refus
    print("Démarrage refusé en superutilisateur")


def demo_login_api() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        assert c.get("/api/health").json()["database"] == "ok"
        assert c.get("/api/projects").status_code == 401
        admin = next(
            p for p in c.get("/api/auth/personas").json() if p["user"]["name"] == "Sophie Garnier"
        )
        assert c.post("/api/auth/demo", json={"user_id": admin["user"]["id"]}).status_code == 200
        assert c.get("/api/portfolio/summary").json()["projects"] == PROJETS_EN_COURS
    print("Démonstration démarrée avec le login de l'API")


CONTROLES = {"refus-superutilisateur": refus_superutilisateur, "demo-login-api": demo_login_api}

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "logins-sans-privilege":
        logins_sans_privilege(sys.argv[2])
    elif len(sys.argv) == 2 and sys.argv[1] in CONTROLES:
        CONTROLES[sys.argv[1]]()
    else:
        sys.exit(f"usage : verifier_pg.py logins-sans-privilege <url> | {' | '.join(CONTROLES)}")
