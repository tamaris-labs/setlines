"""Unité de travail (B-16, rc.26) : une transaction par requête, validée avant la réponse."""

import re
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.auth import DbSession
from app.core.db import UnitOfWork, get_session, unit_of_work
from app.models import Tenant

BACKEND = Path(__file__).resolve().parent.parent
APP = BACKEND / "app"
MARK = "# commit volontaire"

#: `commit()` restants par module, non marqués « commit volontaire ». Le compte ne peut que
#: baisser : retirer un `commit()` (la requête valide seule) oblige à baisser le chiffre ici,
#: en ajouter un fait échouer la CI. Un commit voulu (tentative comptée, écriture rendue durable
#: avant un envoi) porte le commentaire « # commit volontaire : <raison> ».
BASELINE = {
    "app/identity/account.py": 13,
    "app/governance/agenda.py": 1,
    "app/pro/ai/actions.py": 3,
    "app/ai/agent.py": 1,
    "app/ai/routes.py": 5,
    "app/organisation/antivirus.py": 2,
    "app/arbitrage/arbitrage.py": 2,
    "app/core/auth.py": 1,
    "app/collaboration/channels.py": 1,
    "app/core/exports.py": 3,
    "app/collaboration/files.py": 2,
    "app/collaboration/inbound.py": 1,
    "app/governance/instances.py": 15,
    "app/identity/invitations.py": 1,
    "app/collaboration/mailbox.py": 5,
    "app/identity/management.py": 11,
    "app/collaboration/notify.py": 4,
    "app/platform/platform.py": 15,
    "app/core/privacy.py": 3,
    "app/identity/second_factor.py": 6,
    "app/identity/security.py": 4,
    "app/organisation/setup.py": 4,
    "app/identity/sso.py": 6,
    "app/projects/trash.py": 2,
}

#: Modules hors requête HTTP : amorçage, données d'exemple, veille de fond (démos : `demo/`)
OUTSIDE = {
    "app/core/db.py",
    "app/organisation/sample_data.py",
    "app/collaboration/watch.py",
}


def _counts() -> dict[str, int]:
    counts: dict[str, int] = {}
    for path in sorted(APP.rglob("*.py")):
        # Chemin depuis backend/ : `scripts/deplacer.py` le suit quand un module change de domaine
        name = path.relative_to(BACKEND).as_posix()
        if name in OUTSIDE:
            continue
        n = 0
        for line in path.read_text(encoding="utf-8").splitlines():
            code = line.split("#", 1)[0]
            if re.search(r"\.commit\(\)", code) and MARK not in line:
                n += 1
        if n:
            counts[name] = n
    return counts


def test_no_new_commit_in_routers():
    counts = _counts()
    added = {k: (v, BASELINE.get(k, 0)) for k, v in counts.items() if v > BASELINE.get(k, 0)}
    assert not added, (
        "commit() ajouté dans une route (module : (actuel, permis)) : laisser la requête valider "
        f"seule, ou marquer « {MARK} : <raison> » : {added}"
    )
    # Socle seul (0.6.0) : les modules de la version Pro sont absents de l'image
    present = {k for k in BASELINE if (BACKEND / k).exists()}
    lowered = {
        k: (counts.get(k, 0), v)
        for k, v in BASELINE.items()
        if k in present and counts.get(k, 0) < v
    }
    assert not lowered, f"commit() retirés : baisser BASELINE dans ce test : {lowered}"


def _app(factory):
    router = APIRouter()

    @router.post("/ok")
    def ok(session: DbSession):
        session.add(Tenant(name="ok"))
        return {"ok": True}

    @router.post("/refused")
    def refused(session: DbSession):
        session.add(Tenant(name="refused"))
        session.flush()
        raise HTTPException(409, "Conflit")

    @router.post("/boom")
    def boom(session: DbSession):
        session.add(Tenant(name="boom"))
        session.flush()
        raise RuntimeError("panne")

    @router.post("/duplicate")
    def duplicate(session: DbSession):
        # Écriture refusée par la base seulement à la validation : la réponse le dit
        tenant = session.scalar(select(Tenant).where(Tenant.name == "ok"))
        session.add(Tenant(id=tenant.id, name="copie"))
        return {"ok": True}

    def override(request: Request = None):
        with factory() as session:
            yield from unit_of_work(request, session)

    application = FastAPI()
    application.add_middleware(UnitOfWork)
    application.include_router(router)
    application.dependency_overrides[get_session] = override
    return application


def _names(factory) -> set[str]:
    with factory() as session:
        return set(session.scalars(select(Tenant.name)))


def test_write_is_committed_once_without_commit_in_route(db):
    c = TestClient(_app(db))
    assert c.post("/ok").status_code == 200
    assert "ok" in _names(db)


def test_error_response_writes_nothing(db):
    c = TestClient(_app(db), raise_server_exceptions=False)
    assert c.post("/refused").status_code == 409
    assert c.post("/boom").status_code == 500
    names = _names(db)
    assert "refused" not in names and "boom" not in names


def test_failed_commit_answers_500(db):
    c = TestClient(_app(db), raise_server_exceptions=False)
    c.post("/ok")
    response = c.post("/duplicate")
    assert response.status_code == 500
    assert "rien n'a été écrit" in response.json()["detail"]
    assert "copie" not in _names(db)


def test_api_route_without_commit_persists(client):
    """Bout en bout : une route de l'application, la requête suivante voit l'écriture."""
    project = client.get("/api/projects").json()[0]
    url = f"/api/projects/{project['id']}"
    assert client.patch(url, json={"client_name": "Commune de Test"}).status_code == 200
    assert client.get(url).json()["client_name"] == "Commune de Test"
    # Refus (dates incohérentes) : rien d'écrit, pas même le champ valide de la même requête
    refused = client.patch(
        url,
        json={"client_name": "Autre", "start_date": "2026-05-01", "end_date": "2026-04-01"},
    )
    assert refused.status_code == 422
    assert client.get(url).json()["client_name"] == "Commune de Test"
