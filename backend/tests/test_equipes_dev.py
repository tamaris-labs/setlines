"""Équipes de développement (0.3.1, PR C) : sprints (reste reporté, rétrospective, product owner),
lien avec le dépôt de code (lecture seule, jeton au coffre, appels contrôlés) et comptes de
formation."""

import json
import uuid
from datetime import date, timedelta

import httpx
import pytest
from conftest import link_login, login, needs_pro
from sqlalchemy import select
from test_rights import flat, named

from app.core import outbound
from app.models import CodeRepo, Task, Tenant, User

# Lien avec le dépôt de code : version Pro (0.6.0) ; sans elle, ce fichier est sauté
codelink = pytest.importorskip("app.pro.codelink")

# --- Sprints (E28) ---


def agile(client, pid):
    return client.get(f"/api/projects/{pid}/agile").json()


def two_planned_sprints(julie):
    pid = named(julie, "Portail citoyen")["id"]
    data = agile(julie, pid)
    current = data["current_sprint_id"]
    end = date.fromisoformat(next(s for s in data["sprints"] if s["id"] == current)["end_date"])
    for a, b in ((1, 14), (15, 28)):
        julie.post(
            f"/api/projects/{pid}/sprints",
            json={
                "start_date": str(end + timedelta(days=a)),
                "end_date": str(end + timedelta(days=b)),
            },
        )
    return pid, current, {s["name"]: s for s in agile(julie, pid)["sprints"]}


def test_closing_a_sprint_records_what_was_carried_and_the_retrospective(as_user):
    julie = as_user("Julie Bernard")
    pid, current, sprints = two_planned_sprints(julie)
    s5 = sprints["Sprint 5"]
    left = [
        s
        for s in agile(julie, pid)["stories"]
        if s["sprint_id"] == current and s["status"] != "done"
    ]
    assert left
    # Ce qui a marché, ce qui est à améliorer, les actions décidées (colonne « action »)
    for column, text in (
        ("keep", "Les démonstrations du vendredi"),
        ("stop", "Les réunions sans ordre du jour"),
        ("action", "Fixer la daily à 9 h 15"),
    ):
        rows = julie.post(f"/api/sprints/{current}/retro", json={"column": column, "text": text})
        assert rows.status_code == 200, rows.text
    assert {r["column"] for r in rows.json()} >= {"keep", "stop", "action"}
    assert (
        julie.post(f"/api/sprints/{current}/retro", json={"column": "autre", "text": "xx"})
    ).status_code == 422
    closed = julie.patch(
        f"/api/sprints/{current}",
        json={"status": "closed", "carry_to": s5["id"], "retro_summary": "Sprint utile."},
    ).json()
    sp = next(s for s in closed["sprints"] if s["id"] == current)
    assert sp["carried_count"] == len(left) and sp["carried_to_id"] == s5["id"]
    assert sp["retro_summary"] == "Sprint utile."
    # La conclusion se corrige encore après la clôture ; le reste, lui, ne bouge plus
    again = julie.patch(f"/api/sprints/{current}", json={"retro_summary": "Sprint très utile."})
    assert next(s for s in again.json()["sprints"] if s["id"] == current)["retro_summary"].endswith(
        "très utile."
    )
    # Un lecteur sans accès au projet n'écrit rien : ni point de rétrospective, ni conclusion
    nadia = as_user("Nadia Haddad")
    body = {"column": "start", "text": "Binômer"}
    assert nadia.post(f"/api/sprints/{current}/retro", json=body).status_code in (403, 404)
    patch = nadia.patch(f"/api/sprints/{current}", json={"retro_summary": "Non"})
    assert patch.status_code in (403, 404)


def test_closing_without_a_target_returns_the_rest_to_the_backlog(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Portail citoyen")["id"]
    data = agile(julie, pid)
    current = data["current_sprint_id"]
    closed = julie.patch(f"/api/sprints/{current}", json={"status": "closed"}).json()
    sp = next(s for s in closed["sprints"] if s["id"] == current)
    assert sp["carried_count"] and sp["carried_to_id"] is None


def test_the_product_owner_is_outside_the_team_capacity(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Portail citoyen")["id"]
    data = agile(julie, pid)
    sprint = data["current_sprint_id"]
    me = julie.get("/api/auth/me").json()["user"]["id"]
    before = julie.get(f"/api/sprints/{sprint}/planning").json()
    mine = next(p for p in before["people"] if p["user_id"] == me)
    assert not mine["po"]
    after = julie.put(f"/api/sprints/{sprint}/product-owner", json={"user_id": me}).json()
    assert next(p for p in after["people"] if p["user_id"] == me)["po"]
    assert after["capacity"] == before["capacity"] - mine["capacity"]
    # Il reste listé (ses tâches restent visibles) et le sprint suivant le reprend
    assert any(p["user_id"] == me for p in after["people"])
    end = date.fromisoformat(next(s for s in data["sprints"] if s["id"] == sprint)["end_date"])
    created = julie.post(
        f"/api/projects/{pid}/sprints",
        json={
            "start_date": str(end + timedelta(days=1)),
            "end_date": str(end + timedelta(days=14)),
        },
    ).json()
    assert next(s for s in created["sprints"] if s["name"] == "Sprint 5")["product_owner_id"] == me
    # Une personne hors de l'équipe ne peut pas l'être ; le retrait rend la capacité
    stranger = julie.get("/api/directory").json()["people"]
    outsider = next(
        p["id"] for p in stranger if p["id"] not in {x["user_id"] for x in after["people"]}
    )
    assert (
        julie.put(f"/api/sprints/{sprint}/product-owner", json={"user_id": outsider}).status_code
        == 422
    )
    cleared = julie.put(f"/api/sprints/{sprint}/product-owner", json={"user_id": None}).json()
    assert cleared["capacity"] == before["capacity"]


# --- Lien avec le dépôt de code (E26) ---

# Valeur de test assemblée à l’exécution : aucune chaîne qui ressemble à un jeton dans le dépôt
TOKEN = "-".join(["jeton", "de", "test", "factice", "0123456789"])


def test_references_and_repository_addresses():
    assert codelink.refs_in("Corrige SL-1A2B3C4D et sl-ffffffff, pas SL-12345 ni XSL-1A2B3C4D") == {
        "1a2b3c4d",
        "ffffffff",
    }
    # 1.2.0 : le code de la tâche, le même qu'à l'écran
    assert codelink.codes_in("Corrige T-45 et t-7 (T-12) ; pas ST-3, T-45-2, T-4.5 ni T-0") == {
        45,
        7,
        12,
    }
    assert codelink.parse_repo("github", "https://github.com/acme/portail.git") == (
        "https://api.github.com",
        "acme/portail",
    )
    assert codelink.parse_repo("gitlab", "https://gitlab.exemple.fr/equipe/sous/portail") == (
        "https://gitlab.exemple.fr/api/v4",
        "equipe/sous/portail",
    )
    assert codelink.parse_repo("gitea", "https://git.exemple.fr/acme/portail")[0].endswith(
        "/api/v1"
    )
    for bad in (
        "ftp://github.com/a/b",
        "https://user:pass@github.com/a/b",
        "https://github.com/a/b?token=x",
        "https://github.com/seul",
        "https://github.com/a/b/c",
    ):
        with pytest.raises(codelink.BadRepo):
            codelink.parse_repo("github", bad)
    urls = codelink.endpoints("gitlab", "https://g.fr/api/v4", "grp/proj")
    assert "/projects/grp%2Fproj/repository/commits" in urls["commit"]


def test_providers_are_read_into_one_shape():
    github = codelink.normalize(
        "github",
        "merge_request",
        [
            {
                "number": 7,
                "title": "SL-AAAAAAAA : agendas",
                "state": "closed",
                "merged_at": "2026-11-20T10:00:00Z",
                "html_url": "https://github.com/a/b/pull/7",
            }
        ],
        "https://github.com/a/b",
    )
    assert github[0].state == "merged" and github[0].external_id == "#7"
    # Un ticket GitHub qui est une demande de fusion n'est pas compté deux fois
    assert (
        codelink.normalize(
            "github", "issue", [{"number": 1, "title": "x", "pull_request": {}}], "u"
        )
        == []
    )
    gitlab = codelink.normalize(
        "gitlab",
        "commit",
        [
            {
                "id": "a" * 40,
                "title": "SL-BBBBBBBB",
                "message": "SL-BBBBBBBB\n\ndétail",
                "web_url": "javascript:alert(1)",
                "created_at": "2026-11-20T10:00:00Z",
            }
        ],
        "https://gitlab.fr/g/p",
    )
    assert gitlab[0].url == f"https://gitlab.fr/g/p/commit/{'a' * 40}"  # adresse douteuse écartée
    gitea = codelink.normalize(
        "gitea", "issue", [{"number": 3, "title": "t", "state": "open"}], "https://git.fr/a/b"
    )
    assert gitea[0].state == "open" and gitea[0].url.endswith("/issues/3")
    assert codelink.normalize("github", "commit", {"message": "not a list"}, "u") == []


def test_outbound_fetch_pins_the_checked_address(monkeypatch, settings):
    """« DNS rebinding » : une seule résolution, la connexion part vers l'adresse contrôlée."""
    resolved = []

    def addresses(host):
        resolved.append(host)
        # Première (et seule) résolution : adresse publique ; une seconde serait privée
        import ipaddress

        return [ipaddress.ip_address("93.184.216.34" if len(resolved) == 1 else "10.0.0.5")]

    monkeypatch.setattr(outbound, "_addresses", addresses)
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.host, request.headers["host"], dict(request.headers)))
        return httpx.Response(200, json=[])

    got = outbound.fetch(
        settings,
        "https://git.exemple.fr/api/v1/repos/a/b/commits",
        headers={"Authorization": "token x"},
        transport=httpx.MockTransport(handler),
    )
    assert got.status == 200 and resolved == ["git.exemple.fr"]
    assert seen[0][0] == "93.184.216.34" and seen[0][1] == "git.exemple.fr"


def test_outbound_fetch_refuses_private_addresses_unless_allowed(monkeypatch, settings):
    import ipaddress

    monkeypatch.setattr(outbound, "_addresses", lambda host: [ipaddress.ip_address("10.1.2.3")])
    ok = httpx.MockTransport(lambda request: httpx.Response(200, json=[]))
    with pytest.raises(outbound.Forbidden):
        outbound.fetch(settings, "https://git.interne/x", transport=ok)  # non déclaré « interne »
    assert (
        outbound.fetch(settings, "http://git.interne/x", allow_private=True, transport=ok).status
        == 200
    )
    settings.outbound_allow_private = False  # serveur partagé : le réglage du dépôt n'y peut rien
    with pytest.raises(outbound.Forbidden):
        outbound.fetch(settings, "http://git.interne/x", allow_private=True, transport=ok)
    monkeypatch.setattr(
        outbound, "_addresses", lambda host: [ipaddress.ip_address("169.254.169.254")]
    )
    settings.outbound_allow_private = True
    with pytest.raises(outbound.Forbidden):
        outbound.fetch(settings, "http://metadata.interne/x", allow_private=True, transport=ok)


def test_outbound_fetch_bounds_size_and_ignores_redirects(monkeypatch, settings):
    import ipaddress

    monkeypatch.setattr(
        outbound, "_addresses", lambda host: [ipaddress.ip_address("93.184.216.34")]
    )
    big = httpx.MockTransport(lambda request: httpx.Response(200, content=b"x" * 5000))
    with pytest.raises(outbound.Forbidden):
        outbound.fetch(settings, "https://git.fr/x", max_bytes=1000, transport=big)
    redirect = httpx.MockTransport(
        lambda request: httpx.Response(302, headers={"Location": "http://10.0.0.1/"})
    )
    assert outbound.fetch(settings, "https://git.fr/x", transport=redirect).status == 302


@pytest.fixture()
def julie_client(anonymous):
    """Julie Bernard (responsable du Portail citoyen) dans son propre client : à ouvrir avant
    `real_org`, car une organisation réelle n'a plus de profils de démonstration à choisir."""
    from fastapi.testclient import TestClient

    from app.main import app

    return login(TestClient(app), "Julie Bernard")


@pytest.fixture()
def real_org(db):
    """L'organisation de démonstration devient une organisation réelle (les réglages du lien avec
    le dépôt ne se changent pas dans la démonstration partagée)."""
    with db() as s:
        s.query(Tenant).update({Tenant.is_demo: False})
        s.commit()


@pytest.fixture()
def repository(monkeypatch, settings):
    """Un dépôt GitLab fictif : aucun appel réseau, les adresses se résolvent en public."""
    import ipaddress

    settings.secret_key = "cle-de-test"
    monkeypatch.setattr(
        outbound, "_addresses", lambda host: [ipaddress.ip_address("93.184.216.34")]
    )
    state = {"calls": [], "fail": None}

    def fake_fetch(settings, url, **kw):
        state["calls"].append((url, kw.get("headers"), kw.get("allow_private")))
        if state["fail"]:
            raise state["fail"]
        body: list = []
        if "/repository/commits" in url:
            body = [
                {
                    "id": "c" * 40,
                    "title": "Agendas : correction SL-%s",
                    "message": "Agendas : correction SL-%s",
                    "created_at": "2026-11-20T10:00:00Z",
                },
                {"id": "d" * 40, "title": "Sans lien", "message": "Sans lien"},
            ]
        elif "/merge_requests" in url:
            body = [
                {
                    "iid": 4,
                    "title": "Refonte %t",
                    "state": "merged",
                    "web_url": "https://gitlab.exemple.fr/g/p/-/merge_requests/4",
                }
            ]
        return outbound.Fetched(200, json.dumps(body).encode(), {})

    state["fetch"] = fake_fetch
    monkeypatch.setattr(codelink, "fetch", lambda *a, **k: state["fetch"](*a, **k))
    return state


def first_task(db, project_id):
    with db() as s:
        return s.scalars(select(Task).where(Task.project_id == uuid.UUID(project_id))).first().id


@needs_pro
def test_a_project_reads_commits_and_merge_requests_that_cite_its_tasks(
    client, julie_client, db, real_org, repository, settings
):
    admin = client
    assert admin.get("/api/admin/code-link").json()["enabled"] is False  # coupé par défaut
    julie = julie_client
    pid = named(julie, "Portail citoyen")["id"]
    assert julie.get(f"/api/projects/{pid}/code").json()["enabled"] is False
    assert julie.put(f"/api/projects/{pid}/code", json={"repo_id": None}).status_code == 409

    admin = client
    assert admin.put("/api/admin/code-link", json={"enabled": True}).json()["enabled"] is True
    added = admin.post(
        "/api/admin/code-repos",
        json={"kind": "gitlab", "url": "https://gitlab.exemple.fr/g/p", "token": TOKEN},
    )
    assert added.status_code == 201, added.text
    repo = added.json()["repos"][0]
    assert repo["has_token"] is True and TOKEN not in json.dumps(repo) and "token_enc" not in repo
    with db() as s:
        row = s.get(CodeRepo, uuid.UUID(repo["id"]))
        assert row.token_enc and TOKEN not in row.token_enc  # chiffré au coffre

    julie = julie_client
    out = julie.put(f"/api/projects/{pid}/code", json={"repo_id": repo["id"]}).json()
    assert out["repo"]["id"] == repo["id"] and out["refs"] == []
    task_id = first_task(db, pid)
    short = str(task_id).replace("-", "")[:8].upper()
    with db() as s:
        code = s.get(Task, task_id).code
    assert code and code.startswith("T-")
    # Les réponses du fournisseur citent la tâche par sa référence
    original = repository["fetch"]

    def with_ref(settings, url, **kw):
        got = original(settings, url, **kw)
        body = got.body.replace(b"%s", short.encode()).replace(b"%t", code.encode())
        return outbound.Fetched(got.status, body, {})

    repository["fetch"] = with_ref
    synced = julie.post(f"/api/projects/{pid}/code/sync")
    assert synced.status_code == 200, synced.text
    refs = synced.json()["refs"]
    assert {r["kind"] for r in refs} == {"commit", "merge_request"}
    # Le commit cite l'ancienne référence SL-, la demande de fusion le code : les deux comptent
    assert all(r["task_ref"] == code and r["task_id"] == str(task_id) for r in refs)
    assert next(r for r in refs if r["kind"] == "merge_request")["state"] == "merged"
    # Le jeton part dans l’en-tête de la requête, nulle part ailleurs
    assert repository["calls"][0][1] == {"PRIVATE-TOKEN": TOKEN}
    assert repository["calls"][0][2] is False
    # Rien ne se duplique à l'actualisation suivante, et la tâche montre ses références
    assert len(julie.post(f"/api/projects/{pid}/code/sync").json()["refs"]) == 2
    on_task = julie.get(f"/api/tasks/{task_id}/code").json()
    assert on_task["task_ref"] == code and len(on_task["refs"]) == 2
    # Aucune réponse ne laisse passer le jeton
    for path in ("/api/admin/code-link", f"/api/projects/{pid}/code", f"/api/tasks/{task_id}/code"):
        assert TOKEN not in client.get(path).text


@needs_pro
def test_a_failure_never_shows_the_token(client, db, real_org, repository, settings):
    admin = client
    admin.put("/api/admin/code-link", json={"enabled": True})
    repo = admin.post(
        "/api/admin/code-repos",
        json={"kind": "gitea", "url": "https://git.exemple.fr/a/b", "token": TOKEN},
    ).json()["repos"][0]
    repository["fail"] = httpx.ConnectError(f"échec avec {TOKEN}")
    tested = admin.post(f"/api/admin/code-repos/{repo['id']}/test").json()
    assert tested["ok"] is False and TOKEN not in tested["message"]
    listed = admin.get("/api/admin/code-link").json()
    assert TOKEN not in json.dumps(listed) and "ConnectError" in listed["repos"][0]["last_error"]
    repository["fail"] = None
    # Jeton refusé : message fixe
    repository["fetch"] = lambda s, url, **kw: outbound.Fetched(401, b'{"message":"bad token"}', {})
    assert admin.post(f"/api/admin/code-repos/{repo['id']}/test").json()["message"] == (
        "Jeton refusé par le dépôt"
    )


@needs_pro
def test_private_addresses_need_an_explicit_setting(client, real_org, monkeypatch, settings):
    import ipaddress

    settings.secret_key = "cle-de-test"
    monkeypatch.setattr(outbound, "_addresses", lambda host: [ipaddress.ip_address("192.168.1.20")])
    client.put("/api/admin/code-link", json={"enabled": True})
    body = {"kind": "gitea", "url": "http://gitea.interne/a/b"}
    refused = client.post("/api/admin/code-repos", json=body)
    assert refused.status_code == 422 and "réseau interne" in refused.json()["detail"]
    accepted = client.post("/api/admin/code-repos", json={**body, "allow_private": True})
    assert accepted.status_code == 201
    metadata = ipaddress.ip_address("169.254.169.254")
    monkeypatch.setattr(outbound, "_addresses", lambda host: [metadata])
    assert (
        client.post(
            "/api/admin/code-repos",
            json={"kind": "github", "url": "https://github.com/a/b", "allow_private": True},
        ).status_code
        == 422
    )


@needs_pro
def test_the_token_needs_the_secret_key(client, real_org, monkeypatch, settings):
    import ipaddress

    settings.secret_key = ""
    monkeypatch.setattr(
        outbound, "_addresses", lambda host: [ipaddress.ip_address("93.184.216.34")]
    )
    no_key = client.post(
        "/api/admin/code-repos",
        json={"kind": "github", "url": "https://github.com/a/b", "token": TOKEN},
    )
    assert no_key.status_code == 422 and TOKEN not in no_key.text


@needs_pro
def test_the_demonstration_organisation_is_not_reconfigured(client):
    assert client.put("/api/admin/code-link", json={"enabled": True}).status_code == 409


# --- Formation (E39) ---


def test_a_training_session_creates_resets_and_erases_accounts(client, db, real_org, settings):
    created = client.post(
        "/api/admin/training",
        json={
            "session_name": "Prise en main 12",
            "groups": [{"role": "contributor", "count": 3}, {"role": "reader", "count": 2}],
            "project_id": named(client, "Portail citoyen")["id"],
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert len(body["sessions"][0]["accounts"]) == 5 and len(body["links"]) == 5
    assert all(a["email"].endswith("@formation.invalid") for a in body["sessions"][0]["accounts"])
    assert len({a["email"] for a in body["sessions"][0]["accounts"]}) == 5
    assert client.get("/api/admin/training").json()["links"] == []  # les liens ne se relisent pas
    first = body["links"][0]
    trainee = link_login(first["link"])
    assert trainee.get("/api/auth/me").status_code == 200
    # Réinitialisation : les sessions ouvertes sont fermées, un nouveau lien est remis
    reset = client.post(f"/api/admin/training/accounts/{first['account_id']}/reset")
    assert reset.status_code == 200 and len(reset.json()["links"]) == 1
    assert trainee.get("/api/auth/me").status_code == 401
    assert link_login(reset.json()["links"][0]["link"]).get("/api/auth/me").status_code == 200
    # Effacement d'un compte : la personne disparaît de l'organisation et de la base
    gone = client.delete(f"/api/admin/training/accounts/{first['account_id']}")
    assert gone.status_code == 200 and len(gone.json()["sessions"][0]["accounts"]) == 4
    with db() as s:
        assert s.scalar(select(User).where(User.name == first["name"])) is None
    # Fin de session : tous les comptes sont effacés
    ended = client.post("/api/admin/training/close", json={"session_name": "Prise en main 12"})
    assert ended.status_code == 200 and ended.json()["sessions"] == []
    with db() as s:
        assert s.scalars(select(User).where(User.email.like("%@formation.invalid"))).all() == []
    assert (
        client.post("/api/admin/training/close", json={"session_name": "Prise en main 12"})
    ).status_code == 404


def test_training_profiles_can_be_limited_to_a_project(client, db, real_org):
    pid = named(client, "Portail citoyen")["id"]
    created = client.post(
        "/api/admin/training",
        json={
            "session_name": "Atelier projet",
            "groups": [{"role": "manager", "count": 1}],
            "project_id": pid,
        },
    ).json()
    trainee = link_login(created["links"][0]["link"])
    names = {p["name"] for p in flat(trainee.get("/api/projects").json())}
    assert "Portail citoyen" in names and "Éclairage public LED" not in names
    unknown = client.post(
        "/api/admin/training",
        json={
            "session_name": "Autre",
            "groups": [{"role": "reader", "count": 1}],
            "project_id": "00000000-0000-0000-0000-000000000000",
        },
    )
    assert unknown.status_code == 404


def test_training_respects_the_member_quota(client, db, real_org):
    with db() as s:
        s.query(Tenant).update({Tenant.max_members: 1})
        s.commit()
    full = client.post(
        "/api/admin/training",
        json={"session_name": "Trop", "groups": [{"role": "reader", "count": 5}]},
    )
    assert full.status_code == 409


def test_a_writing_trainee_needs_a_training_project(client, real_org):
    """Vérification 0.3.1 : un stagiaire qui écrit ne vaut que sur un projet d'entraînement,
    jamais sur toute l'organisation ; des lecteurs seuls s'en passent."""
    for role in ("contributor", "manager"):
        refused = client.post(
            "/api/admin/training",
            json={"session_name": "Sans projet", "groups": [{"role": role, "count": 1}]},
        )
        assert refused.status_code == 422, role
    readers = client.post(
        "/api/admin/training",
        json={"session_name": "Lecteurs", "groups": [{"role": "reader", "count": 1}]},
    )
    assert readers.status_code == 201


@pytest.mark.parametrize(
    "ip", ["100.100.100.200", "100.64.0.1", "64:ff9b::a9fe:a9fe", "::ffff:169.254.169.254"]
)
def test_outbound_refuses_non_global_addresses(monkeypatch, settings, ip):
    """Revue de sécurité 0.3.1 : ni publique ni du réseau interne (CGNAT, NAT64, adresse mappée
    vers les métadonnées) : refusée, même avec le réseau interne permis."""
    import ipaddress

    monkeypatch.setattr(outbound, "_addresses", lambda host: [ipaddress.ip_address(ip)])
    ok = httpx.MockTransport(lambda request: httpx.Response(200, json=[]))
    settings.outbound_allow_private = True
    with pytest.raises(outbound.Forbidden):
        outbound.fetch(settings, "https://git.exemple.fr/x", allow_private=True, transport=ok)


def test_outbound_refuses_an_invalid_port(settings):
    with pytest.raises(outbound.Forbidden):
        outbound.check(settings, "https://git.exemple.fr:99999/a/b")
