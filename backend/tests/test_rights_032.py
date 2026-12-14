"""Droits des routes de la 0.3.2 : jetons d'accès personnels, triple activation, API `/api/v1` et
serveur MCP. Chaque route est jouée par profil, avec le refus d'un jeton sans droit et le
cloisonnement entre organisations."""

import json
from datetime import timedelta

import pytest
from conftest import login, needs_pro
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core import auth
from app.main import app
from app.models import ApiToken, ApiUsage, Membership, Tenant, User

ADMIN = "Sophie Garnier"
MANAGER = "Julie Bernard"
CONTRIBUTOR = "Thomas Roux"
READER = "Nadia Haddad"
PILOT = "Marc Lefèvre"
GUEST = "Paul Mercier"  # invité (AMO)
VENDOR = "Karim Benali"  # prestataire
NAMES = (ADMIN, MANAGER, CONTRIBUTOR, READER, PILOT, GUEST, VENDOR)


@pytest.fixture(autouse=True)
def _rates():
    auth.reset_rates()
    yield
    auth.reset_rates()


@pytest.fixture()
def people(anonymous, db):
    """Un client par profil, ouverts avant que l'organisation devienne « réelle » (l'API ne
    s'ouvre jamais dans une organisation de démonstration)."""
    clients = {name: login(TestClient(app), name) for name in NAMES}
    with db() as s:
        s.query(Tenant).update({Tenant.is_demo: False})
        s.commit()
    return clients


def user_id(db, name: str) -> str:
    with db() as s:
        return str(s.scalar(select(User.id).where(User.name == name)))


def bearer(token: str) -> TestClient:
    c = TestClient(app)
    c.headers["Authorization"] = f"Bearer {token}"
    return c


def open_for(people, db, name: str, scope: str = "read") -> str:
    """Les trois clés pour `name`, puis un jeton : rendu en clair."""
    admin = people[ADMIN]
    until = (auth.org_today() + timedelta(days=30)).isoformat()
    assert admin.put("/api/admin/api-access", json={"enabled": True}).status_code == 200
    r = admin.put(f"/api/admin/api-access/members/{user_id(db, name)}", json={"until": until})
    assert r.status_code == 200, r.text
    person = people[name]
    assert person.post("/api/me/api-charter").status_code == 200
    r = person.post("/api/me/api-tokens", json={"name": "Assistant", "scope": scope, "days": 7})
    assert r.status_code == 201, r.text
    return r.json()["token"]


def test_api_administration_is_for_administrators_only(people, db):
    zero = "00000000-0000-0000-0000-000000000000"
    calls = [
        ("get", "/api/admin/api-access", None),
        ("put", "/api/admin/api-access", {"enabled": True}),
        ("put", f"/api/admin/api-access/members/{user_id(db, READER)}", {"until": None}),
        ("delete", f"/api/admin/api-tokens/{zero}", None),
    ]
    for name in NAMES[1:]:
        for method, path, body in calls:
            response = getattr(people[name], method)(path, **({"json": body} if body else {}))
            assert response.status_code == 403, (name, method, path, response.status_code)
    admin = people[ADMIN]
    assert admin.get("/api/admin/api-access").status_code == 200
    assert admin.delete(f"/api/admin/api-tokens/{zero}").status_code == 404


def test_three_keys_are_needed_before_a_token(people, db):
    admin, reader = people[ADMIN], people[READER]
    body = {"name": "Assistant", "scope": "read", "days": 7}
    # Rien d'activé : refus, avec la raison
    assert reader.post("/api/me/api-tokens", json=body).status_code == 403
    assert "activée" in reader.get("/api/me/api-access").json()["blocked"]
    admin.put("/api/admin/api-access", json={"enabled": True})
    assert reader.post("/api/me/api-tokens", json=body).status_code == 403
    until = (auth.org_today() + timedelta(days=10)).isoformat()
    admin.put(f"/api/admin/api-access/members/{user_id(db, READER)}", json={"until": until})
    assert "Charte" in reader.post("/api/me/api-tokens", json=body).json()["detail"]
    reader.post("/api/me/api-charter")
    created = reader.post("/api/me/api-tokens", json=body)
    assert created.status_code == 201
    token = created.json()["token"]
    assert token.startswith("stl_")
    # Montré une fois : jamais relu ensuite, ni par la personne ni par l'administration
    assert token not in reader.get("/api/me/api-access").text
    assert token not in admin.get("/api/admin/api-access").text
    with db() as s:
        row = s.scalar(select(ApiToken))
        assert row.token_hash == auth.digest(token) and token not in row.prefix
    me = bearer(token).get("/api/v1/me")
    assert me.status_code == 200 and me.json()["name"] == READER


def test_guests_and_vendors_are_never_authorised(people, db):
    admin = people[ADMIN]
    admin.put("/api/admin/api-access", json={"enabled": True})
    until = (auth.org_today() + timedelta(days=10)).isoformat()
    for name in (GUEST, VENDOR):
        r = admin.put(f"/api/admin/api-access/members/{user_id(db, name)}", json={"until": until})
        assert r.status_code == 422, name
        assert people[name].post("/api/me/api-charter").status_code == 403, name
        r = people[name].post("/api/me/api-tokens", json={"name": "x" * 3, "days": 7})
        assert r.status_code == 403, name
    # Même autorisé en base par un autre chemin, un jeton d'invité ne vaut pas
    token = open_for(people, db, READER)
    with db() as s:
        from app.models import AccountType

        m = s.scalar(
            select(Membership).join(User, User.id == Membership.user_id).where(User.name == READER)
        )
        m.account_type = AccountType.guest
        s.commit()
    assert bearer(token).get("/api/v1/me").status_code == 403


def test_authorisation_is_bounded_to_one_year(people, db):
    admin = people[ADMIN]
    far = (auth.org_today() + timedelta(days=400)).isoformat()
    past = (auth.org_today() - timedelta(days=1)).isoformat()
    for until in (far, past):
        r = admin.put(f"/api/admin/api-access/members/{user_id(db, READER)}", json={"until": until})
        assert r.status_code == 422


def test_a_token_is_not_a_session(people, db):
    """Un jeton n'ouvre que l'API publique : ni les routes de l'écran, ni l'administration, ni
    la création d'un autre jeton."""
    token = open_for(people, db, ADMIN, "write")
    c = bearer(token)
    assert c.get("/api/projects").status_code == 401
    assert c.get("/api/admin/api-access").status_code == 401
    assert c.post("/api/me/api-tokens", json={"name": "abc", "days": 7}).status_code == 401
    # Sans jeton, ou jeton inventé : 401, sans dire pourquoi
    assert TestClient(app).get("/api/v1/me").status_code == 401
    assert bearer("stl_inconnu").get("/api/v1/me").status_code == 401
    # Un cookie de session ne vaut pas jeton
    assert people[ADMIN].get("/api/v1/me").status_code == 401


def test_each_key_withdrawn_stops_the_token(people, db):
    admin = people[ADMIN]
    token = open_for(people, db, READER)
    c = bearer(token)
    assert c.get("/api/v1/me").status_code == 200
    # L'organisation coupe : refus, le jeton reste listé
    admin.put("/api/admin/api-access", json={"enabled": False})
    assert c.get("/api/v1/me").status_code == 403
    admin.put("/api/admin/api-access", json={"enabled": True})
    assert c.get("/api/v1/me").status_code == 200
    # L'administrateur retire l'autorisation : jetons révoqués
    admin.put(f"/api/admin/api-access/members/{user_id(db, READER)}", json={"until": None})
    assert c.get("/api/v1/me").status_code == 401
    assert all(not t["active"] for t in people[READER].get("/api/me/api-access").json()["tokens"])


def test_expired_and_revoked_tokens_are_refused(people, db):
    token = open_for(people, db, READER)
    with db() as s:
        s.scalar(select(ApiToken)).expires_at = auth.now() - timedelta(minutes=1)
        s.commit()
    assert bearer(token).get("/api/v1/me").status_code == 401
    other = open_for(people, db, PILOT)
    pid = next(
        t["id"] for t in people[PILOT].get("/api/me/api-access").json()["tokens"] if t["active"]
    )
    # Une autre personne ne révoque pas le jeton d'autrui : introuvable
    assert people[READER].delete(f"/api/me/api-tokens/{pid}").status_code == 404
    assert bearer(other).get("/api/v1/me").status_code == 200
    assert people[PILOT].delete(f"/api/me/api-tokens/{pid}").status_code == 200
    assert bearer(other).get("/api/v1/me").status_code == 401


def test_the_administration_sees_and_revokes_every_token(people, db):
    token = open_for(people, db, MANAGER)
    bearer(token).get("/api/v1/me")
    view = people[ADMIN].get("/api/admin/api-access").json()
    row = next(t for t in view["tokens"] if t["user"] == MANAGER)
    assert row["active"] and row["last_used_at"]
    assert any(u["path"] == "/api/v1/me" and u["user"] == MANAGER for u in view["usage"])
    assert people[ADMIN].delete(f"/api/admin/api-tokens/{row['id']}").status_code == 200
    assert bearer(token).get("/api/v1/me").status_code == 401


def test_every_use_is_logged_refusals_included(people, db):
    token = open_for(people, db, READER)
    c = bearer(token)
    c.get("/api/v1/me")
    people[ADMIN].put("/api/admin/api-access", json={"enabled": False})
    c.get("/api/v1/me")
    with db() as s:
        rows = list(s.scalars(select(ApiUsage).order_by(ApiUsage.at)))
    assert [r.refused for r in rows] == [None, "API non activée par l'organisation"]
    assert all(r.channel == "api" and r.method == "GET" for r in rows)
    mine = people[READER].get("/api/me/api-access").json()["usage"]
    assert len(mine) == 2


def test_rate_limit_answers_429(people, db, monkeypatch):
    monkeypatch.setattr(auth, "TOKEN_RATE", (2, 60.0))
    c = bearer(open_for(people, db, READER))
    assert c.get("/api/v1/me").status_code == 200
    assert c.get("/api/v1/me").status_code == 200
    third = c.get("/api/v1/me")
    assert third.status_code == 429 and int(third.headers["Retry-After"]) >= 1


def test_the_demonstration_never_opens_the_api(people, db):
    token = open_for(people, db, READER)
    with db() as s:
        s.query(Tenant).update({Tenant.is_demo: True})
        s.commit()
    assert people[ADMIN].put("/api/admin/api-access", json={"enabled": True}).status_code == 409
    assert bearer(token).get("/api/v1/me").status_code == 403
    assert people[ADMIN].get("/api/admin/api-access").json()["available"] is False


def test_tokens_stay_in_their_organisation(people, db):
    """Jeton d'une autre organisation : invisible et introuvable pour cette administration, et
    le jeton n'agit que dans la sienne (contexte cloisonné)."""
    token = open_for(people, db, READER)
    with db() as s:
        other = Tenant(name="Autre organisation", api_enabled=True)
        s.add(other)
        s.flush()
        reader = s.scalar(select(User).where(User.name == READER))
        foreign = ApiToken(
            tenant_id=other.id,
            user_id=reader.id,
            name="ailleurs",
            token_hash=auth.digest("stl_ailleurs"),
            prefix="stl_ai",
            scope="read",
            expires_at=auth.now() + timedelta(days=3),
        )
        s.add(foreign)
        s.commit()
        foreign_id = str(foreign.id)
    admin = people[ADMIN]
    assert foreign_id not in admin.get("/api/admin/api-access").text
    assert admin.delete(f"/api/admin/api-tokens/{foreign_id}").status_code == 404
    assert people[READER].delete(f"/api/me/api-tokens/{foreign_id}").status_code == 404
    # Sans appartenance à l'autre organisation, ce jeton ne vaut rien
    assert bearer("stl_ailleurs").get("/api/v1/me").status_code == 403
    me = bearer(token).get("/api/v1/me").json()
    assert me["organisation"] != "Autre organisation"


def test_tokens_follow_the_personal_data_rules(people, db):
    """Export : jetons et journal de la personne, sans l'empreinte ; effacement : tout part."""
    from app.core.privacy import collect, erase

    token = open_for(people, db, READER)
    bearer(token).get("/api/v1/me")
    with db() as s:
        tenant = s.scalar(select(Tenant).where(Tenant.name != "Autre organisation"))
        data = collect(s, tenant.id)
        assert data["api_token"] and all("token_hash" not in r for r in data["api_token"])
        assert data["api_usage"]
        reader = s.scalar(select(User).where(User.name == READER))
        erase(s, tenant.id, reader)
        s.commit()
        assert s.scalar(select(ApiToken).where(ApiToken.user_id == reader.id)) is None
        assert s.scalar(select(ApiUsage).where(ApiUsage.user_id == reader.id)) is None


# --- API v1 (PR 2) : lecture dans le socle, écriture Pro, mêmes droits que l'écran ---


def _ids(client) -> dict:
    from test_rights import flat

    return {p["name"]: p["id"] for p in flat(client.get("/api/projects").json())}


def test_v1_lists_exactly_what_the_screen_shows(people, db):
    """Pour chaque profil membre : les projets de l'API sont ceux de l'écran (hors lignes
    masquées), et les montants n'y sont que si l'écran les montre."""
    from test_rights import flat

    for name in (ADMIN, MANAGER, CONTRIBUTOR, READER, PILOT):
        screen = [p for p in flat(people[name].get("/api/projects").json()) if not p["masked"]]
        api = bearer(open_for(people, db, name)).get("/api/v1/projects").json()
        assert {p["id"] for p in api} == {p["id"] for p in screen}, name
        amounts = {p["id"]: p["budget_planned"] for p in screen}
        for p in api:
            assert p["budget_planned"] == amounts[p["id"]], (name, p["name"])


def test_v1_hides_what_the_person_cannot_read(people, db):
    admin_ids = _ids(people[ADMIN])
    reader_ids = set(_ids(people[READER]).values())
    hidden = next(pid for pid in admin_ids.values() if pid not in reader_ids)
    c = bearer(open_for(people, db, READER))
    for suffix in ("", "/milestones", "/risks", "/weather", "/actions", "/decisions"):
        r = c.get(f"/api/v1/projects/{hidden}{suffix}")
        assert r.status_code in (403, 404), (suffix, r.status_code)
        assert r.status_code == 404 or suffix in ("/actions", "/decisions"), suffix
    # Le portefeuille d'un lecteur ne montre pas de montant
    assert c.get("/api/v1/portfolio").json()["budget_planned"] is None


def test_v1_risks_follow_the_role(people, db):
    """Les risques suivent l'écran : ce que la fiche montre, l'API le montre, pas plus."""
    for name in (ADMIN, READER):
        ids = _ids(people[name])
        c = bearer(open_for(people, db, name))
        for pid in list(ids.values())[:6]:
            screen = people[name].get(f"/api/projects/{pid}")
            api = c.get(f"/api/v1/projects/{pid}/risks")
            if screen.status_code != 200:
                assert api.status_code in (403, 404)
                continue
            assert {r["id"] for r in api.json()} == {r["id"] for r in screen.json()["risks"]}


@needs_pro
def test_v1_writes_need_a_write_token_and_the_rights(people, db):
    pid = _ids(people[MANAGER])["Portail citoyen"]
    body = {"text": "Relancer le prestataire"}
    read_only = bearer(open_for(people, db, MANAGER, "read"))
    assert read_only.post(f"/api/v1/projects/{pid}/actions", json=body).status_code == 403
    assert read_only.post(f"/api/v1/projects/{pid}/comments", json={"body": "x"}).status_code == 403
    writer = bearer(open_for(people, db, MANAGER, "write"))
    created = writer.post(f"/api/v1/projects/{pid}/actions", json=body)
    assert created.status_code == 201, created.text
    assert created.json()["text"] == body["text"]
    actions = people[MANAGER].get(f"/api/projects/{pid}/actions").json()
    assert any(a["id"] == created.json()["id"] for a in actions)
    comment = writer.post(f"/api/v1/projects/{pid}/comments", json={"body": "Point fait"})
    assert comment.status_code == 201
    request = writer.post(
        "/api/v1/requests", json={"title": "Nouveau portail", "need": "Un besoin bien décrit"}
    )
    assert request.status_code == 201 and request.json()["number"] >= 1
    # Un lecteur avec un jeton d'écriture n'a pas plus de droits qu'à l'écran
    reader = bearer(open_for(people, db, READER, "write"))
    open_pid = next(iter(_ids(people[READER]).values()))
    assert reader.post(f"/api/v1/projects/{open_pid}/actions", json=body).status_code == 403
    readable = set(_ids(people[READER]).values())
    hidden = next(i for i in _ids(people[ADMIN]).values() if i not in readable)
    assert reader.post(f"/api/v1/projects/{hidden}/comments", json={"body": "x"}).status_code in (
        403,
        404,
    )


def test_v1_every_route_refuses_without_a_valid_token(people, db):
    """Chaque route de la v1 répond 401 sans jeton et avec un jeton révoqué."""
    from app.core.extensions import REGISTRY, pro_present
    from app.publicapi.v1 import router

    # Lecture au socle ; écriture (actions, commentaires, demandes) avec la version Pro (0.6.0)
    routers = [router, *(r for r in REGISTRY.routers if getattr(r, "prefix", "") == "/api/v1")]
    routes = [
        (m.lower(), r.path)
        for each in routers
        for r in each.routes
        if r.include_in_schema
        for m in r.methods
    ]
    assert len(routes) >= (13 if pro_present() else 10)
    zero = "00000000-0000-0000-0000-000000000000"
    token = open_for(people, db, ADMIN, "write")
    tid = people[ADMIN].get("/api/me/api-access").json()["tokens"][0]["id"]
    people[ADMIN].delete(f"/api/me/api-tokens/{tid}")
    for method, path in routes:
        url = path.replace("{project_id}", zero)
        for c in (TestClient(app), bearer(token)):
            r = getattr(c, method)(url, **({"json": {}} if method == "post" else {}))
            assert r.status_code == 401, (method, path, r.status_code)


def test_v1_reference_is_served_without_outside_resources(anonymous):
    spec = anonymous.get("/api/v1/openapi.json").json()
    assert all(p.startswith("/api/v1/") for p in spec["paths"])
    names = set(spec["components"]["schemas"])
    assert {"PublicProject", "PublicProjectDetail", "PublicAction", "WhoAmI"} <= names
    page = anonymous.get("/api/v1/docs")
    assert page.status_code == 200
    assert "http://" not in page.text and "https://" not in page.text


# --- Serveur MCP (PR 3) : façade de la v1, mêmes droits, écriture Pro ---


def rpc(c: TestClient, method: str, params: dict | None = None, rid: int = 1):
    body = {"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}}
    return c.post("/mcp", json=body)


def call(c: TestClient, name: str, **arguments):
    r = rpc(c, "tools/call", {"name": name, "arguments": arguments})
    assert r.status_code == 200, r.text
    return r.json()["result"]


@needs_pro
def test_mcp_handshake_and_tools(people, db):
    c = bearer(open_for(people, db, READER))
    init = rpc(c, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
    assert init.status_code == 200
    result = init.json()["result"]
    assert result["protocolVersion"] == "2025-06-18" and "tools" in result["capabilities"]
    assert (
        c.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code
        == 202
    )
    names = {t["name"] for t in rpc(c, "tools/list").json()["result"]["tools"]}
    # Jeton en lecture : aucun outil d'écriture proposé
    assert "portfolio" in names and not names & {"propose_changes", "submit_request"}
    writer = bearer(open_for(people, db, MANAGER, "write"))
    names = {t["name"] for t in rpc(writer, "tools/list").json()["result"]["tools"]}
    assert {"propose_changes", "submit_request"} <= names
    assert rpc(c, "nope").json()["error"]["code"] == -32601
    assert TestClient(app).get("/mcp").status_code in (401, 405)


def test_mcp_tools_see_what_the_screen_shows(people, db):
    from test_rights import flat

    for name in (ADMIN, READER, PILOT):
        screen = {
            p["id"] for p in flat(people[name].get("/api/projects").json()) if not p["masked"]
        }
        c = bearer(open_for(people, db, name))
        out = call(c, "portfolio", limit=60, sort="name")
        assert out["isError"] is False
        names = {
            p["name"] for p in flat(people[name].get("/api/projects").json()) if p["id"] in screen
        }
        rows = json.loads(out["content"][0]["text"])["rows"]
        assert {r[0] for r in rows} == names, name
    # Un projet invisible : introuvable, même par son nom
    reader = bearer(open_for(people, db, READER))
    readable = set(_ids(people[READER]).values())
    hidden = next(n for n, i in _ids(people[ADMIN]).items() if i not in readable)
    out = call(reader, "project", project=hidden)
    assert out["isError"] is True
    assert out["content"][0]["text"].startswith(("Aucun projet visible", "Plusieurs projets")), out


@needs_pro
def test_mcp_writes_need_a_write_token_and_the_rights(people, db):
    reader = bearer(open_for(people, db, READER, "read"))
    change = [{"kind": "action_create", "args": {"project": "Portail citoyen", "text": "Relancer"}}]
    out = call(reader, "propose_changes", changes=change, apply=True)
    assert out["isError"] is True
    writer = bearer(open_for(people, db, MANAGER, "write"))
    out = call(writer, "propose_changes", changes=change, apply=True)
    assert out["isError"] is False, out
    assert json.loads(out["content"][0]["text"])["applied"] is True
    # Les outils sont tracés, avec leur nom
    with db() as s:
        tools = [u.tool for u in s.scalars(select(ApiUsage).where(ApiUsage.channel == "mcp"))]
        no = select(ApiUsage).where(ApiUsage.channel == "mcp", ApiUsage.refused.is_not(None))
        refused = [u.tool for u in s.scalars(no)]
    assert "propose_changes" in tools
    assert "propose_changes" in refused  # le refus garde le nom de l'outil


def test_mcp_refuses_a_foreign_origin_and_a_missing_token(people, db):
    assert (
        TestClient(app).post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code
        == 401
    )
    c = bearer(open_for(people, db, READER))
    c.headers["Origin"] = "https://malveillant.example"
    assert rpc(c, "ping").status_code == 403
