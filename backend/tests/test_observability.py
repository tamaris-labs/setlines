"""Observabilité minimale (0.8.1, Solidité serveur, lot 4d) : identifiant de requête, journal d'une
ligne par requête sans donnée personnelle, erreur 500 en JSON, compteurs d'erreurs lus par l'agent
de la machine (portée « observer ») et par lui seul.

Profils : anonyme, administratrice connectée (cookie), agent sans la portée, agent avec.
"""

import json
import logging
import re
import uuid

import pytest
from fastapi.testclient import TestClient

from app.core import observability
from app.main import app

TOKEN = "o" * 48


class Lines(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines: list[dict] = []

    def emit(self, record):
        self.lines.append(json.loads(record.getMessage()))


@pytest.fixture()
def journal():
    handler = Lines()
    observability.logger.addHandler(handler)
    yield handler.lines
    observability.logger.removeHandler(handler)


def agent_of(anonymous, settings, scopes: str) -> TestClient:
    settings.management_token = TOKEN
    settings.management_scopes = scopes
    anonymous.cookies.clear()
    anonymous.headers["Authorization"] = f"Management {TOKEN}"
    return anonymous


def test_request_id_created_or_taken_from_the_proxy(anonymous):
    made = anonymous.get("/api/auth/personas")
    assert re.fullmatch(r"[0-9a-f]{32}", made.headers["X-Request-ID"])
    taken = anonymous.get("/api/auth/personas", headers={"X-Request-ID": "caddy-42.a:b_c"})
    assert taken.headers["X-Request-ID"] == "caddy-42.a:b_c"
    # Un en-tête douteux (trop long, caractères de contrôle ou d'injection dans le journal) est
    # remplacé, jamais recopié
    for bad in ("x" * 65, 'a"b', "a b", "a\tb", "a\\nb"):
        got = anonymous.get("/api/auth/personas", headers={"X-Request-ID": bad})
        assert got.headers["X-Request-ID"] != bad
        assert re.fullmatch(r"[0-9a-f]{32}", got.headers["X-Request-ID"])


def test_one_line_per_request_without_personal_data(client, journal):
    project = client.get("/api/projects").json()[0]["id"]
    journal.clear()
    response = client.get(f"/api/projects/{project}")
    assert response.status_code == 200
    (line,) = [x for x in journal if x["request_id"] == response.headers["X-Request-ID"]]
    assert line["method"] == "GET"
    assert line["route"] == "/api/projects/{project_id}"
    assert line["status"] == 200 and line["ms"] >= 0
    assert line["tenant"]
    text = json.dumps(line)
    # Ni l'adresse remplie, ni personne, ni adresse IP, ni cookie
    assert project not in text and "@" not in text and "testclient" not in text
    assert set(line) <= {"request_id", "method", "route", "status", "ms", "code", "tenant"}


def test_refusal_line_carries_its_stable_code(client, journal):
    missing = client.get(f"/api/projects/{uuid.uuid4()}")
    assert missing.status_code == 404
    (line,) = [x for x in journal if x["request_id"] == missing.headers["X-Request-ID"]]
    assert line["status"] == 404 and line["code"] == missing.json()["code"]


def test_server_error_answers_json_with_its_request_id(anonymous, journal):
    def boom():
        raise RuntimeError("panne simulée")

    app.add_api_route("/api/essai-panne-observabilite", boom)
    try:
        with TestClient(app, raise_server_exceptions=False) as plain:
            response = plain.get("/api/essai-panne-observabilite")
    finally:
        app.router.routes[:] = [
            r
            for r in app.router.routes
            if getattr(r, "path", "") != "/api/essai-panne-observabilite"
        ]
    assert response.status_code == 500
    body = response.json()
    assert body["code"] == "server_error"
    assert body["request_id"] == response.headers["X-Request-ID"]
    assert "panne simulée" not in response.text  # aucun détail interne rendu
    (line,) = [x for x in journal if x["request_id"] == body["request_id"]]
    assert line["status"] == 500 and line["code"] == "server_error"


def test_errors_counted_and_read_by_the_agent_only(anonymous, as_user, settings):
    admin = as_user("Sophie Garnier")
    assert admin.get(f"/api/projects/{uuid.uuid4()}").status_code == 404
    assert admin.post("/api/projects", json={}).status_code == 422
    # L'administratrice connectée n'y lit rien : route de l'agent, jeton d'instance
    assert admin.get("/api/management/errors").status_code == 401
    admin.cookies.clear()
    assert anonymous.get("/api/management/errors").status_code == 401
    # Agent sans la portée « observer » : introuvable
    assert agent_of(anonymous, settings, "alerter").get("/api/management/errors").status_code == 404
    rows = agent_of(anonymous, settings, "observer").get("/api/management/errors?days=1")
    assert rows.status_code == 200, rows.text
    counts = {(r["status"], r["code"]): r["count"] for r in rows.json()}
    assert counts.get((422, "validation.failed"), 0) >= 1
    assert any(status == 404 and n >= 1 for (status, _), n in counts.items())
    # Des nombres seulement : ni organisation, ni personne
    assert all(set(r) == {"day", "status", "code", "count"} for r in rows.json())
    assert (
        agent_of(anonymous, settings, "observer").get("/api/management/errors?days=31").status_code
        == 422
    )


def test_flush_adds_up_instead_of_overwriting(db):
    observability.count(409, "essai.additif")
    observability.count(409, "essai.additif")
    with db() as session:
        observability.flush(session)
    observability.count(409, "essai.additif")
    with db() as session:
        observability.flush(session)
        assert observability.flush(session) == 0  # rien en attente
        from app.core.models import ErrorTally

        rows = [r for r in session.query(ErrorTally) if r.code == "essai.additif"]
        assert [(r.status, r.count) for r in rows] == [(409, 3)]
