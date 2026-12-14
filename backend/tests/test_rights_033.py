"""Droits de la 0.3.3 : OAuth des assistants et politique de l'organisation.

Chaque route (métadonnées, enregistrement, autorisation, consentement, jetons, révocation,
politique, applications, accès donnés) est jouée par profil, avec les refus par politique
(interdit, outils de l'entreprise seulement, outils externes permis), les parades de la norme
(code et renouvellement rejoués, PKCE, adresse de retour, ressource) et le cloisonnement entre
organisations (étude docs/etudes/oauth-assistants.md)."""

import base64
import hashlib
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from conftest import login, needs_pro
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core import auth
from app.core.api_policy import PENDING
from app.main import app
from app.models import (
    AccountType,
    ApiToken,
    Membership,
    OAuthClient,
    OAuthGrant,
    Project,
    Tenant,
    User,
    Visibility,
)

ADMIN = "Sophie Garnier"
MANAGER = "Julie Bernard"
CONTRIBUTOR = "Thomas Roux"
READER = "Nadia Haddad"
PILOT = "Marc Lefèvre"
GUEST = "Paul Mercier"
VENDOR = "Karim Benali"
NAMES = (ADMIN, MANAGER, CONTRIBUTOR, READER, PILOT, GUEST, VENDOR)
CALLBACK = "https://claude.ai/api/mcp/auth_callback"
VERIFIER = "verifier-" + "a" * 50
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=")
CHALLENGE = CHALLENGE.decode()
RESOURCE = "http://localhost:5173/mcp"


@pytest.fixture(autouse=True)
def _rates():
    auth.reset_rates()
    yield
    auth.reset_rates()


@pytest.fixture()
def people(anonymous, db):
    clients = {name: login(TestClient(app), name) for name in NAMES}
    with db() as s:
        s.query(Tenant).update({Tenant.is_demo: False})
        s.commit()
    return clients


def user_id(db, name: str) -> str:
    with db() as s:
        return str(s.scalar(select(User).where(User.name == name)).id)


def bearer(token: str, ip: str | None = None) -> TestClient:
    c = TestClient(app)
    c.headers["Authorization"] = f"Bearer {token}"
    if ip:
        c.headers["X-Real-IP"] = ip
    return c


def policy(people, **body) -> dict:
    r = people[ADMIN].put("/api/admin/api-access", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def authorise(people, db, name: str) -> None:
    """Autorisation de l'administration et charte acceptée (triple activation de la 0.3.2)."""
    until = (auth.org_today() + timedelta(days=30)).isoformat()
    r = people[ADMIN].put(
        f"/api/admin/api-access/members/{user_id(db, name)}", json={"until": until}
    )
    assert r.status_code == 200, r.text
    assert people[name].post("/api/me/api-charter").status_code == 200


def register(client: TestClient | None = None, uris=None) -> dict:
    c = client or TestClient(app)
    r = c.post(
        "/oauth/register", json={"client_name": "Claude", "redirect_uris": uris or [CALLBACK]}
    )
    assert r.status_code == 201, r.text
    return r.json()


def request_of(client_id: str, scope: str = "read", uri: str = CALLBACK) -> dict:
    return {
        "client_id": client_id,
        "redirect_uri": uri,
        "code_challenge": CHALLENGE,
        "state": "etat-123",
        "scope": scope,
        "resource": RESOURCE,
    }


def consent(person: TestClient, client_id: str, scope="read", write=False) -> str:
    r = person.post(
        "/api/oauth/consent", json={**request_of(client_id, scope), "allow": True, "write": write}
    )
    assert r.status_code == 200, r.text
    query = parse_qs(urlsplit(r.json()["redirect"]).query)
    assert query["state"] == ["etat-123"] and query["iss"] == ["http://localhost:5173"]
    return query["code"][0]


def exchange(code: str, client: str, **extra) -> TestClient:
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": client,
        "redirect_uri": CALLBACK,
        "code_verifier": VERIFIER,
        "resource": RESOURCE,
        **extra,
    }
    return TestClient(app).post("/oauth/token", data=form)


def approve(people, name: str, client: dict) -> str:
    """La personne demande l'application, l'administration l'approuve (1.0.4, M4) ; rend
    l'identifiant de l'application vu de l'administration."""
    seen = people[name].get("/api/oauth/consent", params=request_of(client["client_id"])).json()
    assert seen["refusal"] in (None, PENDING), seen
    apps = people[ADMIN].get("/api/admin/api-access").json()["apps"]
    row = next(a for a in apps if a["client_id"] == client["client_id"])
    r = people[ADMIN].put(f"/api/admin/oauth-apps/{row['id']}/approval", json={"approved": True})
    assert r.status_code == 200, r.text
    return row["id"]


def connect(people, db, name=READER, scope="read", write=False) -> tuple[dict, dict]:
    """Organisation en « outils externes permis », personne autorisée, application enregistrée
    et approuvée, consentement, échange : (application, réponse du point de jeton)."""
    policy(people, policy="external")
    authorise(people, db, name)
    client = register()
    approve(people, name, client)
    code = consent(people[name], client["client_id"], scope, write)
    r = exchange(code, client["client_id"])
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    return client, r.json()


# --- Politique de l'organisation ---


def test_policy_and_apps_are_for_administrators_only(people, db):
    zero = "00000000-0000-0000-0000-000000000000"
    calls = [
        ("put", "/api/admin/api-access", {"policy": "external"}),
        ("post", "/api/admin/oauth-apps", {"name": "Copilot", "redirect_uris": [CALLBACK]}),
        ("delete", f"/api/admin/oauth-apps/{zero}", None),
        ("put", f"/api/admin/oauth-apps/{zero}/block", {"blocked": True}),
        ("put", f"/api/admin/oauth-apps/{zero}/approval", {"approved": True}),
        ("delete", f"/api/admin/oauth-grants/{zero}", None),
    ]
    for name in NAMES[1:]:
        for method, path, body in calls:
            response = getattr(people[name], method)(path, **({"json": body} if body else {}))
            assert response.status_code == 403, (name, method, path, response.status_code)
    admin = people[ADMIN]
    assert admin.delete(f"/api/admin/oauth-apps/{zero}").status_code == 404
    assert admin.delete(f"/api/admin/oauth-grants/{zero}").status_code == 404
    assert TestClient(app).put("/api/admin/api-access", json={"policy": "off"}).status_code == 401


def test_forbidden_is_the_default_and_enabled_maps_to_external(people, db):
    d = people[ADMIN].get("/api/admin/api-access").json()
    assert d["policy"] == "off" and d["enabled"] is False
    assert policy(people, enabled=True)["policy"] == "external"
    assert policy(people, enabled=False)["policy"] == "off"
    d = policy(people, policy="internal", read_only=True, max_days=20, networks="10.0.0.0/8")
    assert (d["policy"], d["read_only"], d["max_days"], d["networks"]) == (
        "internal",
        True,
        20,
        "10.0.0.0/8",
    )
    r = people[ADMIN].put("/api/admin/api-access", json={"networks": "pas un réseau"})
    assert r.status_code == 422
    with db() as s:
        assert s.scalar(select(Tenant.api_enabled).where(Tenant.api_policy == "internal"))


def test_forbidden_closes_tokens_and_oauth(people, db):
    client, tokens = connect(people, db)
    assert bearer(tokens["access_token"]).get("/api/v1/me").status_code == 200
    policy(people, policy="off")
    r = bearer(tokens["access_token"]).get("/api/v1/me")
    assert r.status_code == 403 and "activée" in r.json()["detail"]
    # Plus aucune organisation ouverte : métadonnées et enregistrement fermés
    assert TestClient(app).get("/.well-known/oauth-authorization-server").status_code == 404
    assert (
        TestClient(app).post("/oauth/register", json={"redirect_uris": [CALLBACK]}).status_code
        == 403
    )
    refresh = TestClient(app).post(
        "/oauth/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh_token"],
            "client_id": client["client_id"],
        },
    )
    assert refresh.status_code == 400


def test_company_tools_only_refuses_self_registered_apps(people, db):
    policy(people, policy="external")
    authorise(people, db, READER)
    client = register()
    policy(people, policy="internal")
    reader = people[READER]
    seen = reader.get("/api/oauth/consent", params=request_of(client["client_id"])).json()
    assert seen["refusal"] == "Application non autorisée par votre organisation"
    r = reader.post("/api/oauth/consent", json={**request_of(client["client_id"]), "allow": True})
    assert r.status_code == 403
    # Une application déclarée par l'administration passe, avec son secret
    made = people[ADMIN].post(
        "/api/admin/oauth-apps",
        json={"name": "Copilot de l'entreprise", "redirect_uris": [CALLBACK], "confidential": True},
    )
    assert made.status_code == 201, made.text
    declared = made.json()
    assert declared["client_secret"].startswith("sls_")
    assert declared["client_secret"] not in people[ADMIN].get("/api/admin/api-access").text
    seen = reader.get("/api/oauth/consent", params=request_of(declared["client_id"])).json()
    assert seen["refusal"] is None and seen["app"]["kind"] == "declared"
    code = consent(reader, declared["client_id"])
    assert exchange(code, declared["client_id"]).status_code == 401  # secret absent
    code = consent(reader, declared["client_id"])
    r = exchange(code, declared["client_id"], client_secret=declared["client_secret"])
    assert r.status_code == 200, r.text
    assert (
        bearer(r.json()["access_token"])
        .post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        .status_code
        == 200
    )


def test_personal_tokens_follow_the_policy(people, db):
    policy(people, policy="internal")
    authorise(people, db, READER)
    reader = people[READER]
    body = {"name": "Tableur", "scope": "read", "days": 10}
    mine = reader.get("/api/me/api-access").json()
    assert mine["personal_blocked"] and mine["write_allowed"] is False
    assert reader.post("/api/me/api-tokens", json=body).status_code == 403
    # Outil interne sans OAuth : réseaux déclarés, lecture seule, 30 jours au plus
    policy(people, internal_tokens=True)
    assert reader.post("/api/me/api-tokens", json=body).status_code == 403  # pas de réseau
    policy(people, networks="10.0.0.0/8")
    assert reader.post("/api/me/api-tokens", json={**body, "days": 45}).status_code == 422
    assert reader.post("/api/me/api-tokens", json={**body, "scope": "write"}).status_code == 403
    r = reader.post("/api/me/api-tokens", json=body)
    assert r.status_code == 201, r.text
    token = r.json()["token"]
    assert bearer(token, "10.1.2.3").get("/api/v1/me").status_code == 200
    r = bearer(token, "192.0.2.10").get("/api/v1/me")
    assert r.status_code == 403 and "réseau" in r.json()["detail"]


@needs_pro
def test_read_only_and_confidential_projects(people, db):
    client, tokens = connect(people, db, MANAGER, scope="write", write=True)
    access = tokens["access_token"]
    assert tokens["scope"] == "write"
    with db() as s:
        secret = s.scalar(select(Project).where(Project.visibility == Visibility.confidential))
        secret_id = str(secret.id)
    seen = {p["id"] for p in bearer(access).get("/api/v1/projects").json()}
    shown = people[MANAGER].get(f"/api/projects/{secret_id}").status_code == 200
    assert (secret_id in seen) == shown
    policy(people, exclude_confidential=True, read_only=True)
    assert secret_id not in {p["id"] for p in bearer(access).get("/api/v1/projects").json()}
    assert bearer(access).get(f"/api/v1/projects/{secret_id}").status_code == 404
    project = next(iter(seen - {secret_id}))
    r = bearer(access).post(f"/api/v1/projects/{project}/comments", json={"body": "Bonjour"})
    assert r.status_code == 403 and "lecture" in r.json()["detail"]
    # Lecture seule imposée : le consentement ne propose plus l'écriture
    seen = (
        people[MANAGER]
        .get("/api/oauth/consent", params=request_of(client["client_id"], "write"))
        .json()
    )
    assert seen["write_allowed"] is False


def test_network_filter_applies_to_oauth_access(people, db):
    _, tokens = connect(people, db)
    policy(people, networks="10.0.0.0/8, 192.168.1.0/24")
    assert bearer(tokens["access_token"], "192.168.1.20").get("/api/v1/me").status_code == 200
    assert bearer(tokens["access_token"], "203.0.113.5").get("/api/v1/me").status_code == 403


# --- Métadonnées et enregistrement ---


def test_metadata_and_challenge(people, db):
    anonymous = TestClient(app)
    assert anonymous.get("/.well-known/oauth-protected-resource").status_code == 404
    policy(people, policy="external")
    meta = anonymous.get("/.well-known/oauth-protected-resource/mcp").json()
    assert meta["resource"] == RESOURCE and meta["authorization_servers"] == [
        "http://localhost:5173"
    ]
    server = anonymous.get("/.well-known/oauth-authorization-server").json()
    assert server["code_challenge_methods_supported"] == ["S256"]
    assert server["issuer"] == "http://localhost:5173"
    r = anonymous.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert r.status_code == 401
    assert "oauth-protected-resource" in r.headers["www-authenticate"]


def test_registration_checks_redirect_addresses(people, db):
    policy(people, policy="external")
    c = TestClient(app)
    for uris in (
        ["http://evil.example/cb"],
        ["javascript:alert(1)"],
        ["https://claude.ai/cb#frag"],
        ["https://user@claude.ai/cb"],
        [],
        [CALLBACK] * 6,
    ):
        r = c.post("/oauth/register", json={"redirect_uris": uris})
        assert r.status_code == 400, uris
    r = c.post("/oauth/register", json={"redirect_uris": [CALLBACK], "response_types": ["token"]})
    assert r.status_code == 400
    # Nom qui imite l'outil, accents et lettres semblables compris (relecture 1.0.4)
    for name in ("Setlines", "Sétlines", "SetIines", "Set1ines", "S\u0435tlines"):
        r = c.post("/oauth/register", json={"client_name": name, "redirect_uris": [CALLBACK]})
        assert r.status_code == 400, name
    made = register(c, ["http://127.0.0.1:33418/callback", "cursor://anysphere/oauth"])
    assert made["token_endpoint_auth_method"] == "none"
    with db() as s:
        row = s.scalar(select(OAuthClient).where(OAuthClient.client_id == made["client_id"]))
        assert row.owner_tenant_id is None and row.secret_hash is None


def test_registration_is_rate_limited(people, db):
    policy(people, policy="external")
    c = TestClient(app)
    codes = [
        c.post("/oauth/register", json={"redirect_uris": [CALLBACK]}).status_code for _ in range(21)
    ]
    assert codes[:20] == [201] * 20 and codes[20] == 429


def test_demonstration_stays_closed(people, db):
    policy(people, policy="external")
    authorise(people, db, READER)
    client = register()
    with db() as s:
        s.query(Tenant).update({Tenant.is_demo: True})
        s.commit()
    assert TestClient(app).get("/.well-known/oauth-authorization-server").status_code == 404
    assert (
        TestClient(app).post("/oauth/register", json={"redirect_uris": [CALLBACK]}).status_code
        == 403
    )
    seen = people[READER].get("/api/oauth/consent", params=request_of(client["client_id"])).json()
    assert seen["refusal"] == "API fermée dans la démonstration"
    r = people[READER].post(
        "/api/oauth/consent", json={**request_of(client["client_id"]), "allow": True}
    )
    assert r.status_code == 403


def test_server_switch_closes_everything(people, db, settings):
    _, tokens = connect(people, db)
    settings.api_enabled = False
    try:
        assert TestClient(app).get("/.well-known/oauth-protected-resource").status_code == 404
        assert (
            TestClient(app).post("/oauth/register", json={"redirect_uris": [CALLBACK]}).status_code
            == 404
        )
        assert bearer(tokens["access_token"]).get("/api/v1/me").status_code == 404
        assert TestClient(app).post("/mcp", json={}).status_code == 404
    finally:
        settings.api_enabled = True


# --- Autorisation et consentement ---


def test_authorize_never_redirects_to_an_unchecked_address(people, db):
    policy(people, policy="external")
    client = register()
    c = TestClient(app, follow_redirects=False)
    params = {
        **request_of(client["client_id"]),
        "response_type": "code",
        "code_challenge_method": "S256",
    }
    r = c.get("/oauth/authorize", params={**params, "redirect_uri": "https://evil.example/cb"})
    assert r.status_code == 303 and r.headers["location"].endswith("#/autoriser?erreur=application")
    r = c.get("/oauth/authorize", params={**params, "client_id": "slc_inconnu"})
    assert "erreur=application" in r.headers["location"]
    # Erreur sur une adresse vérifiée : renvoyée à l'application, avec l'état et l'émetteur
    r = c.get("/oauth/authorize", params={**params, "code_challenge_method": "plain"})
    assert r.headers["location"].startswith(CALLBACK + "?error=invalid_request")
    assert "state=etat-123" in r.headers["location"]
    r = c.get("/oauth/authorize", params={**params, "scope": "admin"})
    assert "error=invalid_scope" in r.headers["location"]
    r = c.get("/oauth/authorize", params={**params, "resource": "https://ailleurs.example/mcp"})
    assert "error=invalid_target" in r.headers["location"]
    r = c.get("/oauth/authorize", params=params)
    assert r.status_code == 303 and "/#/autoriser?client_id=" in r.headers["location"]


def test_consent_by_profile(people, db):
    policy(people, policy="external")
    client = register()
    for name in (READER, PILOT):
        authorise(people, db, name)
    approve(people, READER, client)  # approuvée pour l'organisation (1.0.4, M4)
    params = request_of(client["client_id"])
    assert TestClient(app).get("/api/oauth/consent", params=params).status_code == 401
    assert (
        TestClient(app).post("/api/oauth/consent", json={**params, "allow": True}).status_code
        == 401
    )
    for name in NAMES:
        seen = people[name].get("/api/oauth/consent", params=params)
        assert seen.status_code == 200, (name, seen.text)
        refusal = seen.json()["refusal"]
        allowed = name in (READER, PILOT)
        assert (refusal is None) == allowed, (name, refusal)
        r = people[name].post("/api/oauth/consent", json={**params, "allow": True})
        assert r.status_code == (200 if allowed else 403), (name, r.status_code)
    # Invités et prestataires : jamais
    assert people[GUEST].get("/api/oauth/consent", params=params).json()["refusal"] == (
        "Réservée aux membres de l'organisation"
    )
    # Refuser renvoie l'application avec access_denied, sans rien créer
    r = people[MANAGER].post("/api/oauth/consent", json={**params, "allow": False})
    assert "error=access_denied" in r.json()["redirect"]
    bad = {**params, "redirect_uri": "https://evil.example/cb"}
    assert people[READER].post("/api/oauth/consent", json={**bad, "allow": True}).status_code == 400


def test_consent_shows_what_matters(people, db):
    policy(people, policy="external")
    authorise(people, db, READER)
    client = register()
    seen = people[READER].get("/api/oauth/consent", params=request_of(client["client_id"])).json()
    assert seen["app"]["redirect_host"] == "claude.ai"
    assert seen["app"]["kind"] == "dynamic" and seen["app"]["users"] == 0
    assert seen["scope"] == "read" and seen["days"] >= 29


# --- Jetons : la norme et ses parades ---


@needs_pro
def test_full_flow_acts_with_the_rights_of_the_person(people, db):
    _, tokens = connect(people, db, READER)
    assert tokens["access_token"].startswith("sto_") and tokens["refresh_token"].startswith("str_")
    assert tokens["expires_in"] == 1800 and tokens["scope"] == "read"
    me = bearer(tokens["access_token"]).get("/api/v1/me").json()
    assert me["name"] == READER and me["scope"] == "read"
    with db() as s:
        row = s.scalar(select(ApiToken).where(ApiToken.kind == "oauth"))
        assert row.token_hash == auth.digest(tokens["access_token"])
        assert tokens["access_token"] not in (row.prefix or "")
    # Ce que l'écran montre, rien de plus
    api_ids = {p["id"] for p in bearer(tokens["access_token"]).get("/api/v1/projects").json()}
    assert api_ids
    for pid in list(api_ids)[:5]:
        assert people[READER].get(f"/api/projects/{pid}").status_code == 200
    # Lecture seule : l'écriture est refusée
    project = next(iter(api_ids))
    r = bearer(tokens["access_token"]).post(
        f"/api/v1/projects/{project}/comments", json={"body": "x"}
    )
    assert r.status_code == 403
    # Un jeton OAuth n'administre jamais
    assert bearer(tokens["access_token"]).get("/api/admin/api-access").status_code == 401


def test_code_is_single_use_and_replay_revokes(people, db):
    policy(people, policy="external")
    authorise(people, db, READER)
    client = register()
    approve(people, READER, client)
    code = consent(people[READER], client["client_id"])
    first = exchange(code, client["client_id"])
    assert first.status_code == 200
    again = exchange(code, client["client_id"])
    assert again.status_code == 400 and again.json()["error"] == "invalid_grant"
    assert bearer(first.json()["access_token"]).get("/api/v1/me").status_code == 401


def test_code_checks_pkce_redirect_client_and_resource(people, db):
    policy(people, policy="external")
    authorise(people, db, READER)
    client = register()
    other = register()
    approve(people, READER, client)
    cases = [
        {"code_verifier": "faux-" + "b" * 50},
        {"redirect_uri": "https://claude.ai/autre"},
        {"client_id": other["client_id"]},
        {"resource": "https://ailleurs.example/mcp"},
    ]
    for extra in cases:
        code = consent(people[READER], client["client_id"])
        r = exchange(code, client["client_id"], **extra)
        assert r.status_code == 400, (extra, r.text)
    r = TestClient(app).post(
        "/oauth/token", data={"grant_type": "password", "client_id": client["client_id"]}
    )
    assert r.status_code == 400 and r.json()["error"] == "unsupported_grant_type"
    r = TestClient(app).post(
        "/oauth/token", data={"grant_type": "authorization_code", "client_id": "slc_x"}
    )
    assert r.status_code == 401


def test_expired_code_is_refused(people, db):
    policy(people, policy="external")
    authorise(people, db, READER)
    client = register()
    approve(people, READER, client)
    code = consent(people[READER], client["client_id"])
    with db() as s:
        from app.models import OAuthCode

        s.query(OAuthCode).update({OAuthCode.expires_at: auth.now() - timedelta(seconds=1)})
        s.commit()
    assert exchange(code, client["client_id"]).status_code == 400


def test_refresh_rotates_and_replay_revokes_everything(people, db):
    client, tokens = connect(people, db)
    form = {"grant_type": "refresh_token", "client_id": client["client_id"]}
    r = TestClient(app).post(
        "/oauth/token", data={**form, "refresh_token": tokens["refresh_token"]}
    )
    assert r.status_code == 200, r.text
    fresh = r.json()
    assert fresh["refresh_token"] != tokens["refresh_token"]
    assert bearer(tokens["access_token"]).get("/api/v1/me").status_code == 401  # ancien accès
    assert bearer(fresh["access_token"]).get("/api/v1/me").status_code == 200
    # Réessai réseau immédiat (réponse perdue) : servi, sans rien couper (0.3.4)
    r = TestClient(app).post(
        "/oauth/token", data={**form, "refresh_token": tokens["refresh_token"]}
    )
    assert r.status_code == 200, r.text
    assert bearer(r.json()["access_token"]).get("/api/v1/me").status_code == 200
    assert bearer(fresh["access_token"]).get("/api/v1/me").status_code == 200
    # Rejeu plus tard : vol probable, l'accès est retiré
    with db() as s:
        s.query(ApiToken).update({ApiToken.rotated_at: auth.now() - timedelta(minutes=5)})
        s.commit()
    r = TestClient(app).post(
        "/oauth/token", data={**form, "refresh_token": tokens["refresh_token"]}
    )
    assert r.status_code == 400
    assert bearer(fresh["access_token"]).get("/api/v1/me").status_code == 401
    with db() as s:
        assert s.scalar(select(OAuthGrant.revoked_at)) is not None


def test_refresh_belongs_to_its_client(people, db):
    _, tokens = connect(people, db)
    other = register()
    r = TestClient(app).post(
        "/oauth/token",
        data={
            "grant_type": "refresh_token",
            "client_id": other["client_id"],
            "refresh_token": tokens["refresh_token"],
        },
    )
    assert r.status_code == 400


def test_revocation_by_the_application(people, db):
    client, tokens = connect(people, db)
    r = TestClient(app).post(
        "/oauth/revoke", data={"token": tokens["refresh_token"], "client_id": client["client_id"]}
    )
    assert r.status_code == 200
    assert bearer(tokens["access_token"]).get("/api/v1/me").status_code == 401
    # Jeton inconnu : 200 aussi, sans rien dire
    r = TestClient(app).post("/oauth/revoke", data={"token": "x", "client_id": client["client_id"]})
    assert r.status_code == 200


def test_access_ends_with_the_authorisation_of_the_person(people, db):
    _, tokens = connect(people, db)
    people[ADMIN].put(f"/api/admin/api-access/members/{user_id(db, READER)}", json={"until": None})
    assert bearer(tokens["access_token"]).get("/api/v1/me").status_code in (401, 403)


# --- Applications et accès, par l'administration et par la personne ---


def test_a_self_registered_app_waits_for_the_administration(people, db):
    """1.0.4 (test d'intrusion 0.8.1, M4) : nom et adresse de retour libres, donc aucune
    personne n'autorise l'application avant que l'administration l'ait approuvée."""
    policy(people, policy="external")
    authorise(people, db, READER)
    client = register()
    seen = people[READER].get("/api/oauth/consent", params=request_of(client["client_id"])).json()
    assert seen["refusal"] == PENDING
    r = people[READER].post(
        "/api/oauth/consent", json={**request_of(client["client_id"]), "allow": True}
    )
    assert r.status_code == 403
    apps = people[ADMIN].get("/api/admin/api-access").json()["apps"]
    row = next(a for a in apps if a["client_id"] == client["client_id"])
    assert row["approval"] == "pending" and row["users"] == 0
    # Seule l'administration approuve
    for name in NAMES[1:]:
        r = people[name].put(f"/api/admin/oauth-apps/{row['id']}/approval", json={"approved": True})
        assert r.status_code == 403, name
    r = people[ADMIN].put(f"/api/admin/oauth-apps/{row['id']}/approval", json={"approved": True})
    assert next(a for a in r.json()["apps"] if a["id"] == row["id"])["approval"] == "approved"
    code = consent(people[READER], client["client_id"])
    tokens = exchange(code, client["client_id"]).json()
    assert bearer(tokens["access_token"]).get("/api/v1/me").status_code == 200
    # Approbation retirée : l'accès tombe et la demande repart de zéro
    r = people[ADMIN].put(f"/api/admin/oauth-apps/{row['id']}/approval", json={"approved": False})
    assert r.status_code == 200
    assert bearer(tokens["access_token"]).get("/api/v1/me").status_code in (401, 403)


def test_a_name_imitating_the_tool_is_refused(people, db):
    policy(people, policy="external")
    r = TestClient(app).post(
        "/oauth/register", json={"client_name": "Set-Lines DSI", "redirect_uris": [CALLBACK]}
    )
    assert r.status_code == 400 and r.json()["error"] == "invalid_client_metadata"


def test_block_an_app_revokes_its_access(people, db):
    client, tokens = connect(people, db)
    d = people[ADMIN].get("/api/admin/api-access").json()
    app_row = next(a for a in d["apps"] if a["client_id"] == client["client_id"])
    assert app_row["users"] == 1 and app_row["kind"] == "dynamic"
    assert people[ADMIN].delete(f"/api/admin/oauth-apps/{app_row['id']}").status_code == 409
    r = people[ADMIN].put(f"/api/admin/oauth-apps/{app_row['id']}/block", json={"blocked": True})
    assert r.status_code == 200
    assert bearer(tokens["access_token"]).get("/api/v1/me").status_code in (401, 403)
    seen = people[READER].get("/api/oauth/consent", params=request_of(client["client_id"])).json()
    assert seen["refusal"] == "Application bloquée par votre organisation"
    r = people[ADMIN].put(f"/api/admin/oauth-apps/{app_row['id']}/block", json={"blocked": False})
    assert (
        r.status_code == 200
        and not next(a for a in r.json()["apps"] if a["id"] == app_row["id"])["blocked"]
    )


def test_the_person_and_the_administration_remove_an_access(people, db):
    _, tokens = connect(people, db)
    mine = people[READER].get("/api/me/api-access").json()
    grant = mine["grants"][0]
    assert grant["active"] and mine["tokens"] == []  # les accès OAuth ne sont pas des jetons copiés
    # Une autre personne ne peut pas le retirer
    for name in (MANAGER, CONTRIBUTOR, PILOT, GUEST, VENDOR):
        assert people[name].delete(f"/api/me/oauth-grants/{grant['id']}").status_code == 404
    r = people[READER].delete(f"/api/me/oauth-grants/{grant['id']}")
    assert r.status_code == 200 and not r.json()["grants"][0]["active"]
    assert bearer(tokens["access_token"]).get("/api/v1/me").status_code == 401
    # L'administration voit l'accès et peut le retirer
    _, tokens = connect(people, db)
    admin = people[ADMIN].get("/api/admin/api-access").json()
    active = [g for g in admin["grants"] if g["active"]]
    assert active and active[0]["user"] == READER
    assert people[ADMIN].delete(f"/api/admin/oauth-grants/{active[0]['id']}").status_code == 200
    assert bearer(tokens["access_token"]).get("/api/v1/me").status_code == 401


def test_declared_app_checks(people, db):
    admin = people[ADMIN]
    policy(people, policy="internal")
    for uris in (["http://intranet.example/cb"], ["javascript:x"]):
        r = admin.post("/api/admin/oauth-apps", json={"name": "Interne", "redirect_uris": uris})
        assert r.status_code == 422
    made = admin.post(
        "/api/admin/oauth-apps",
        json={"name": "LibreChat", "redirect_uris": [CALLBACK], "confidential": False},
    ).json()
    assert made["client_secret"] is None
    app_id = next(a["id"] for a in made["admin"]["apps"] if a["client_id"] == made["client_id"])
    r = admin.put(f"/api/admin/oauth-apps/{app_id}/block", json={"blocked": True})
    assert r.status_code == 409
    assert admin.delete(f"/api/admin/oauth-apps/{app_id}").status_code == 200


# --- Cloisonnement entre organisations ---


def test_oauth_stays_in_its_organisation(people, db):
    """Une personne de deux organisations : l'accès ne vaut que pour celle du consentement ; une
    application déclarée par l'autre y est inconnue ; l'administration de l'une ne voit ni ne
    retire rien de l'autre."""
    _, tokens = connect(people, db, READER)
    with db() as s:
        other = Tenant(name="Autre organisation", api_policy="external", api_enabled=True)
        s.add(other)
        s.flush()
        reader = s.scalar(select(User).where(User.name == READER))
        s.add(
            Membership(
                account_type=AccountType.member,
                tenant_id=other.id,
                user_id=reader.id,
                api_allowed_until=auth.org_today() + timedelta(days=10),
                api_charter_at=auth.now(),
            )
        )
        foreign_app = OAuthClient(
            client_id="slc_autre",
            name="Outil de l'autre",
            redirect_uris=[CALLBACK],
            kind="declared",
            owner_tenant_id=other.id,
        )
        s.add(foreign_app)
        s.flush()
        foreign_grant = OAuthGrant(
            tenant_id=other.id,
            user_id=reader.id,
            client_id=foreign_app.id,
            scope="read",
            expires_at=auth.now() + timedelta(days=3),
        )
        s.add(foreign_grant)
        s.commit()
        foreign_grant_id, foreign_app_id = str(foreign_grant.id), str(foreign_app.id)
    me = bearer(tokens["access_token"]).get("/api/v1/me").json()
    assert me["organisation"] != "Autre organisation"
    seen = people[READER].get("/api/oauth/consent", params=request_of("slc_autre")).json()
    assert seen["refusal"] == "Application inconnue"
    admin = people[ADMIN]
    listing = admin.get("/api/admin/api-access").text
    assert foreign_grant_id not in listing and "Outil de l'autre" not in listing
    assert admin.delete(f"/api/admin/oauth-grants/{foreign_grant_id}").status_code == 404
    assert admin.delete(f"/api/admin/oauth-apps/{foreign_app_id}").status_code == 404
    assert (
        admin.put(
            f"/api/admin/oauth-apps/{foreign_app_id}/block", json={"blocked": True}
        ).status_code
        == 404
    )
    assert people[READER].delete(f"/api/me/oauth-grants/{foreign_grant_id}").status_code == 404


def test_access_follows_the_personal_data_rules(people, db):
    from app.core.privacy import collect, erase

    connect(people, db, READER)
    with db() as s:
        tenant_id = s.scalar(select(Tenant.id).where(Tenant.name != "Autre organisation"))
        data = collect(s, tenant_id)
        assert data["oauth_grant"] and all("code_hash" not in r for r in data.get("oauth_code", []))
        assert all("refresh_hash" not in r for r in data["api_token"])
        reader = s.scalar(select(User).where(User.name == READER))
        erase(s, tenant_id, reader)
        s.commit()
        assert s.scalar(select(OAuthGrant).where(OAuthGrant.user_id == reader.id)) is None


def test_purge_forgets_unused_self_registered_apps(people, db):
    from app.identity.oauth import purge

    connect(people, db)
    unused = register()
    with db() as s:
        s.query(OAuthClient).update({OAuthClient.created_at: auth.now() - timedelta(days=8)})
        s.commit()
        assert purge(s)["oauth_clients"] == 1
        s.commit()
        assert (
            s.scalar(select(OAuthClient).where(OAuthClient.client_id == unused["client_id"]))
            is None
        )
        assert s.scalar(select(OAuthClient)) is not None
