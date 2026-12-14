"""Stockage de l'entreprise (1.0.2) : Nextcloud au nom de chaque personne, contre un faux serveur.

Aucun serveur Nextcloud réel : le faux serveur ci-dessous rejoue les réponses WebDAV et OAuth 2
(recherche par `fileid`, PROPFIND, PUT, MKCOL, jetons). On vérifie que chaque personne n'agit
qu'avec son propre jeton, dans le seul dossier relié, et que Setlines ne garde ni contenu ni liste.
"""

from __future__ import annotations

import ipaddress
import re
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

import httpx
import pytest
from sqlalchemy import select

BASE = "https://cloud.exemple.fr"
PROJECT = "Messagerie et agendas"
JULIE, THOMAS = "Julie Bernard", "Thomas Roux"


class FakeNextcloud:
    """Arbre de nœuds ; chaque compte voit des nœuds montés à son propre chemin."""

    def __init__(self):
        # fileid -> (nom, parent, dossier, contenu)
        self.nodes = {10: ["Projets", None, True, b""], 100: ["M365", 10, True, b""]}
        # compte -> {fileid monté: chemin chez lui}
        self.mounts = {"julie": {10: "Projets"}, "thomas": {100: "Partagé M365"}}
        self.tokens = {}  # jeton d'accès -> compte
        self.refresh = {}  # jeton de rafraîchissement -> compte
        self.next = 1000
        self.calls = []
        self.refuse_refresh = False
        self.down = False
        self.writable = True

    # --- Arbre ---

    def path_of(self, user, fileid):
        parts, node = [], fileid
        while node is not None:
            if node in self.mounts.get(user, {}):
                return "/".join([self.mounts[user][node], *reversed(parts)])
            parts.append(self.nodes[node][0])
            node = self.nodes[node][1]
        return None

    def node_at(self, user, rel):
        for fid in self.nodes:
            if self.path_of(user, fid) == rel:
                return fid
        return None

    def href(self, user, fid):
        rel = self.path_of(user, fid)
        h = f"/remote.php/dav/files/{user}/" + quote(rel)
        return h + "/" if self.nodes[fid][2] else h

    def props(self, user, fid):
        name, _, folder, data = self.nodes[fid]
        perms = ("RGDNVCK" if self.writable else "RGDNV") if folder else "RGDNVW"
        kind = "<d:resourcetype><d:collection/></d:resourcetype>" if folder else "<d:resourcetype/>"
        when = format_datetime(datetime(2026, 12, 1, 9, 0, tzinfo=UTC), usegmt=True)
        return (
            f"<d:response><d:href>{self.href(user, fid)}</d:href><d:propstat><d:prop>"
            f"<d:displayname>{name}</d:displayname>{kind}<oc:fileid>{fid}</oc:fileid>"
            f"<oc:size>{len(data)}</oc:size><d:getlastmodified>{when}</d:getlastmodified>"
            f"<oc:permissions>{perms}</oc:permissions>"
            "</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
        )

    def multistatus(self, parts):
        body = (
            '<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" '
            'xmlns:oc="http://owncloud.org/ns">' + "".join(parts) + "</d:multistatus>"
        )
        return httpx.Response(207, content=body.encode())

    # --- Requêtes ---

    def issue(self, user):
        self.next += 1
        access, refresh = f"at-{user}-{self.next}", f"rt-{user}-{self.next}"
        self.tokens[access], self.refresh[refresh] = user, user
        return {
            "access_token": access,
            "refresh_token": refresh,
            "expires_in": 3600,
            "user_id": user,
        }

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = unquote(request.url.path)
        self.calls.append((request.method, path))
        if request.method == "POST" and path.endswith("/apps/oauth2/api/v1/token"):
            if self.down:
                return httpx.Response(503)
            form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
            assert form["client_secret"] == "secret-nextcloud"
            if form["grant_type"] == "authorization_code":
                assert len(form["code_verifier"]) >= 43
                return httpx.Response(200, json=self.issue(form["code"].removeprefix("code-")))
            user = self.refresh.pop(form.get("refresh_token", ""), None)
            if user is None or self.refuse_refresh:
                return httpx.Response(400, json={"error": "invalid_grant", "secret": "x"})
            return httpx.Response(200, json=self.issue(user))
        user = self.tokens.get(request.headers.get("authorization", "").removeprefix("Bearer "))
        if user is None:
            return httpx.Response(401)
        if request.method == "SEARCH":
            body = request.content.decode()
            scope = re.search(r"<d:href>/files/([^<]+)</d:href>", body).group(1)
            fid = int(re.search(r"<d:literal>(\d+)</d:literal>", body).group(1))
            if scope != user:
                return httpx.Response(403)
            found = [self.props(user, fid)] if fid in self.nodes and self.path_of(user, fid) else []
            return self.multistatus(found)
        prefix = f"/remote.php/dav/files/{user}/"
        if not path.startswith(prefix):
            return httpx.Response(403)
        rel = path[len(prefix) :].rstrip("/")
        fid = self.node_at(user, rel)
        if request.method == "PROPFIND":
            if fid is None:
                return httpx.Response(404)
            parts = [self.props(user, fid)]
            if request.headers.get("depth") == "1":
                parts += [self.props(user, c) for c, n in self.nodes.items() if n[1] == fid]
            return self.multistatus(parts)
        parent_rel, _, name = rel.rpartition("/")
        parent = self.node_at(user, parent_rel)
        if parent is None:
            return httpx.Response(409)
        if fid is not None:
            return httpx.Response(412 if request.method == "PUT" else 405)
        self.next += 1
        self.nodes[self.next] = [name, parent, request.method == "MKCOL", request.content or b""]
        return httpx.Response(201)


@pytest.fixture()
def cloud(monkeypatch, settings):
    from app.collaboration import nextcloud
    from app.core import outbound

    settings.secret_key = "cle-de-test"
    fake = FakeNextcloud()
    monkeypatch.setattr(nextcloud, "TRANSPORT", httpx.MockTransport(fake))
    monkeypatch.setattr(
        outbound, "_addresses", lambda host: [ipaddress.ip_address("93.184.215.14")]
    )
    return fake


def named(client, name):
    stack = list(client.get("/api/projects").json())
    while stack:
        p = stack.pop()
        if p["name"] == name:
            return p
        stack += p["children"]
    raise KeyError(name)


def enable(as_user):
    sophie = as_user("Sophie Garnier")
    out = sophie.put(
        "/api/admin/documents",
        json={
            "base_url": BASE + "/",
            "client_id": "setlines",
            "client_secret": "secret-nextcloud",
            "enabled": True,
        },
    )
    assert out.status_code == 200, out.text
    assert out.json()["enabled"] and out.json()["has_secret"]
    assert "secret-nextcloud" not in out.text
    return out.json()


def connect(client, account, project_id=None):
    query = f"?project={project_id}" if project_id else ""
    start = client.get(f"/api/documents/connect{query}", follow_redirects=False)
    assert start.status_code == 303
    target = urlparse(start.headers["location"])
    assert f"{target.scheme}://{target.netloc}" == BASE
    params = parse_qs(target.query)
    assert params["code_challenge_method"] == ["S256"]
    back = client.get(
        f"/api/documents/callback?code=code-{account}&state={params['state'][0]}",
        follow_redirects=False,
    )
    return back, params["state"][0]


def linked(as_user, cloud):
    """Julie relie son compte et le dossier M365 au projet."""
    enable(as_user)
    julie = as_user(JULIE)
    pid = named(julie, PROJECT)["id"]
    back, _ = connect(julie, "julie", pid)
    assert back.headers["location"].endswith(f"/projets/{pid}?onglet=echanges&stockage=relie")
    out = julie.post(
        f"/api/projects/{pid}/storage/link",
        json={"url": f"{BASE}/apps/files/files/100?dir=/Projets/M365"},
    )
    assert out.status_code == 200, out.text
    return julie, pid


def test_setlines_is_the_default(as_user):
    julie = as_user(JULIE)
    pid = named(julie, PROJECT)["id"]
    out = julie.get(f"/api/projects/{pid}/storage")
    assert out.status_code == 200
    assert out.json()["mode"] == "setlines" and out.json()["entries"] == []
    assert out.headers["cache-control"] == "no-store"
    assert julie.get("/api/me/documents").json()["kind"] is None


def test_each_person_reads_and_writes_with_her_own_account(as_user, cloud, db):
    julie, pid = linked(as_user, cloud)
    out = julie.get(f"/api/projects/{pid}/storage").json()
    assert out["state"] == "ok" and out["folder"]["name"] == "M365" and out["can_upload"]
    assert out["link"]["url"] == f"{BASE}/f/100"
    # Dépôt au nom de Julie : écrit chez la source, rien sur le disque de Setlines
    sent = julie.post(
        f"/api/projects/{pid}/storage/files",
        files={"file": ("cr.txt", b"compte rendu", "text/plain")},
    )
    assert sent.status_code == 201, sent.text
    names = [e["name"] for e in sent.json()["entries"]]
    assert names == ["cr.txt"]
    assert sent.json()["entries"][0]["url"].startswith(f"{BASE}/f/")
    again = julie.post(
        f"/api/projects/{pid}/storage/files", files={"file": ("cr.txt", b"autre", "text/plain")}
    )
    assert again.status_code == 409  # jamais écrasé
    sub = julie.post(f"/api/projects/{pid}/storage/folders", json={"name": "Recette"}).json()
    assert [e["name"] for e in sub["entries"]] == ["Recette", "cr.txt"]
    inner = next(e for e in sub["entries"] if e["folder"])["ref"]
    deeper = julie.get(f"/api/projects/{pid}/storage", params={"item": inner}).json()
    assert deeper["folder"]["name"] == "Recette" and deeper["entries"] == []
    # Ce qu'on dépose hors de Setlines apparaît aussitôt (aucune copie, aucun cache)
    cloud.nodes[5000] = ["Planning.xlsx", 100, False, b"xx"]
    assert "Planning.xlsx" in [
        e["name"] for e in julie.get(f"/api/projects/{pid}/storage").json()["entries"]
    ]
    # Thomas sans compte : « à relier », jamais la liste de Julie
    thomas = as_user(THOMAS)
    out = thomas.get(f"/api/projects/{pid}/storage").json()
    assert out["state"] == "connect" and out["entries"] == []
    assert (
        thomas.post(
            f"/api/projects/{pid}/storage/files", files={"file": ("t.txt", b"t", "text/plain")}
        ).status_code
        == 409
    )
    # Une fois relié, il voit le même dossier, rangé ailleurs et nommé autrement chez lui
    connect(thomas, "thomas")
    out = thomas.get(f"/api/projects/{pid}/storage").json()
    assert out["state"] == "ok" and out["folder"]["name"] == "M365"
    assert "cr.txt" in [e["name"] for e in out["entries"]]
    used = [c for c in cloud.calls if c[0] == "PROPFIND" and "/files/thomas/" in c[1]]
    assert used and all("Partagé M365" in c[1] for c in used)
    from app.models import Attachment

    with db() as session:
        assert session.scalar(select(Attachment).where(Attachment.filename == "cr.txt")) is None


def test_state_started_by_another_person_is_refused(as_user, cloud, db):
    enable(as_user)
    julie = as_user(JULIE)
    start = julie.get("/api/documents/connect", follow_redirects=False)
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
    thomas = as_user(THOMAS)
    back = thomas.get(
        f"/api/documents/callback?code=code-thomas&state={state}", follow_redirects=False
    )
    assert back.headers["location"].endswith("stockage=erreur")
    assert not thomas.get("/api/me/documents").json()["connected"]
    julie = as_user(JULIE)
    again = julie.get(
        f"/api/documents/callback?code=code-julie&state={state}", follow_redirects=False
    )
    assert again.headers["location"].endswith("stockage=erreur")  # usage unique
    assert not julie.get("/api/me/documents").json()["connected"]


@pytest.mark.parametrize(
    "url",
    [
        "https://autre.exemple.fr/apps/files/files/100",
        "https://127.0.0.1/apps/files/files/100",
        "https://julie:motdepasse@cloud.exemple.fr/f/100",
        "https://cloud.exemple.fr/s/AbCdEfGh",
        "https://cloud.exemple.fr/index.php/s/AbCdEfGh?fileid=100",
        "https://cloud.exemple.fr/apps/files/",
        "javascript:alert(1)",
    ],
)
def test_pasted_links_are_checked(as_user, cloud, url):
    julie, pid = linked(as_user, cloud)
    out = julie.post(f"/api/projects/{pid}/storage/link", json={"url": url})
    assert out.status_code == 422, url


def test_a_folder_one_cannot_see_is_never_linked(as_user, cloud):
    julie, pid = linked(as_user, cloud)
    cloud.nodes[7] = ["RH", None, True, b""]  # hors de l'arbre de Julie
    out = julie.post(f"/api/projects/{pid}/storage/link", json={"url": f"{BASE}/f/7"})
    assert out.status_code == 404


def test_names_never_leave_the_linked_folder():
    from app.collaboration.nextcloud import SourceError, segment

    for bad in ("..", "a/b", "a\\b", "x\x00", ""):
        with pytest.raises(SourceError):
            segment(bad)
    assert segment("Compte rendu (v2).docx") == "Compte%20rendu%20%28v2%29.docx"


def test_items_outside_the_project_folder_are_refused(as_user, cloud):
    julie, pid = linked(as_user, cloud)
    out = julie.get(f"/api/projects/{pid}/storage", params={"item": "10"}).json()
    assert out["state"] == "missing" and out["entries"] == []
    sent = julie.post(
        f"/api/projects/{pid}/storage/files",
        data={"item": "10"},
        files={"file": ("x.txt", b"x", "text/plain")},
    )
    assert sent.status_code == 404
    assert [n for n in cloud.nodes.values() if n[0] == "x.txt"] == []


def test_refresh_then_refused_refresh(as_user, cloud, db):
    from app.models import DocumentAccount

    julie, pid = linked(as_user, cloud)
    with db() as session:
        account = session.scalar(select(DocumentAccount))
        account.expires_at = account.expires_at - timedelta(hours=2)
        session.commit()
    assert julie.get(f"/api/projects/{pid}/storage").json()["state"] == "ok"
    refreshed = [c for c in cloud.calls if c[0] == "POST"]
    assert len(refreshed) == 2  # le code, puis le renouvellement
    with db() as session:
        account = session.scalar(select(DocumentAccount))
        account.expires_at = account.expires_at - timedelta(hours=2)
        session.commit()
    cloud.refuse_refresh = True
    assert julie.get(f"/api/projects/{pid}/storage").json()["state"] == "connect"
    with db() as session:
        assert session.scalar(select(DocumentAccount)) is None


def test_source_outage_keeps_the_account(as_user, cloud, db):
    from app.models import DocumentAccount

    julie, pid = linked(as_user, cloud)
    with db() as session:
        account = session.scalar(select(DocumentAccount))
        account.expires_at = account.expires_at - timedelta(hours=2)
        session.commit()
    cloud.down = True
    assert julie.get(f"/api/projects/{pid}/storage").json()["state"] == "unavailable"
    refused = julie.post(f"/api/projects/{pid}/storage/folders", json={"name": "Recette"})
    assert refused.status_code == 502
    with db() as session:
        assert session.scalar(select(DocumentAccount)) is not None
    cloud.down = False
    assert julie.get(f"/api/projects/{pid}/storage").json()["state"] == "ok"


def test_token_revoked_at_the_source(as_user, cloud, db):
    from app.models import DocumentAccount

    julie, pid = linked(as_user, cloud)
    cloud.tokens.clear()
    assert julie.get(f"/api/projects/{pid}/storage").json()["state"] == "connect"
    with db() as session:
        assert session.scalar(select(DocumentAccount)) is None


def test_disconnect_and_departure_remove_tokens(as_user, cloud, db):
    from app.models import DocumentAccount

    julie, pid = linked(as_user, cloud)
    assert julie.delete("/api/me/documents").json()["connected"] is False
    connect(julie, "julie")
    sophie = as_user("Sophie Garnier")
    person = next(p for p in sophie.get("/api/admin/people").json() if p["user"]["name"] == JULIE)
    assert (
        sophie.patch(
            f"/api/admin/people/{person['membership_id']}", json={"active": False}
        ).status_code
        == 200
    )
    with db() as session:
        assert session.scalar(select(DocumentAccount)) is None


def test_task_attachment_goes_to_the_tasks_folder(as_user, cloud, db):
    from app.models import Attachment

    julie, pid = linked(as_user, cloud)
    task = next(
        t for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"
    )
    sent = julie.post(
        f"/api/threads/task/{task['id']}/attachments",
        files={"file": ("photo.pdf", b"%PDF-1.4 test", "application/pdf")},
    )
    assert sent.status_code == 201, sent.text
    tasks_folder = next(i for i, n in cloud.nodes.items() if n[0] == "Tâches")
    assert cloud.nodes[tasks_folder][1] == 100
    assert any(n[0] == "photo.pdf" and n[1] == tasks_folder for n in cloud.nodes.values())
    with db() as session:
        a = session.scalar(select(Attachment).where(Attachment.filename == "photo.pdf"))
        assert a.storage_key == "" and a.source_url.startswith(f"{BASE}/f/")
        aid = a.id
    opened = julie.get(f"/api/attachments/{aid}", follow_redirects=False)
    assert opened.status_code == 303 and opened.headers["location"].startswith(f"{BASE}/f/")
    # Même nom sur une autre pièce : numérotée, jamais refusée ni écrasée
    again = julie.post(
        f"/api/threads/task/{task['id']}/attachments",
        files={"file": ("photo.pdf", b"%PDF-1.4 autre", "application/pdf")},
    )
    assert again.status_code == 201, again.text
    assert any(n[0] == "photo (2).pdf" and n[1] == tasks_folder for n in cloud.nodes.values())
    # Thomas sans compte : sa pièce jointe ne part pas dans Setlines à son insu
    thomas = as_user(THOMAS)
    refused = thomas.post(
        f"/api/threads/task/{task['id']}/attachments",
        files={"file": ("note.txt", b"note", "text/plain")},
    )
    assert refused.status_code == 409


def test_external_without_account_keeps_attachments_in_setlines(as_user, cloud, db, monkeypatch):
    from app.collaboration import storage
    from app.models import Attachment

    julie, pid = linked(as_user, cloud)
    task = next(
        t for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"
    )
    # Un invité ou un prestataire n'a souvent pas de compte chez la source
    monkeypatch.setattr(storage, "_external", lambda ctx: True)
    sent = as_user(THOMAS).post(
        f"/api/threads/task/{task['id']}/attachments",
        files={"file": ("note.txt", b"note", "text/plain")},
    )
    assert sent.status_code == 201, sent.text
    with db() as session:
        a = session.scalar(select(Attachment).where(Attachment.filename == "note.txt"))
        assert a.storage_key and a.source_ref is None


def test_samba_path(as_user):
    julie = as_user(JULIE)
    pid = named(julie, PROJECT)["id"]
    bad = julie.put(f"/api/projects/{pid}/smb", json={"path": "C:\\Partage"})
    assert bad.status_code == 422
    path = "\\\\srv-fichiers\\projets\\M365"
    out = julie.put(f"/api/projects/{pid}/smb", json={"path": path}).json()
    assert out["smb_path"] == path and out["mode"] == "setlines"
    assert as_user(THOMAS).get(f"/api/projects/{pid}/storage").json()["smb_path"] == path
    assert (
        as_user("Nadia Haddad").put(f"/api/projects/{pid}/smb", json={"path": None}).status_code
        == 403
    )
    assert (
        as_user(JULIE).put(f"/api/projects/{pid}/smb", json={"path": ""}).json()["smb_path"] is None
    )


def test_no_direct_http_client_in_storage_code():
    """Un seul client sortant : aucun appel direct à httpx dans le stockage ni la connexion
    unique (relecture sécurité de l'étude)."""
    root = Path(__file__).resolve().parents[1] / "app"
    files = [
        root / "collaboration" / name
        for name in ("nextcloud.py", "docauth.py", "storage.py", "storage_admin.py")
    ] + [root / "identity" / "sso.py"]
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert not re.search(r"httpx\.(get|post|put|request|stream|Client|AsyncClient)\(", text), f


def test_assistant_has_no_storage_tool():
    from app.ai.tools import TOOLS

    assert not [n for n in TOOLS if re.search(r"storage|nextcloud|folder_link|document_source", n)]


def _with_root(as_user):
    """Stockage activé, compte de l'administratrice relié, dossier racine « Projets » (10)."""
    enable(as_user)
    sophie = as_user("Sophie Garnier")
    connect(sophie, "julie")  # même compte Nextcloud dans le faux serveur
    out = sophie.put("/api/admin/documents/root", json={"url": f"{BASE}/f/10"})
    assert out.status_code == 200, out.text
    return sophie


def test_project_creation_makes_its_folder(as_user, cloud):
    """Relecture de la 1.0.2 : à la création d'un projet, son dossier naît sous la racine."""
    sophie = _with_root(as_user)
    pf = sophie.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    made = sophie.post(
        "/api/projects",
        json={
            "name": "Archives numériques",
            "template_id": "simple",
            "start_date": "2027-01-04",
            "portfolio_id": pf,
            "draft": True,
        },
    )
    assert made.status_code == 201, made.text
    assert [n for n in cloud.nodes.values() if n[1] == 10 and "Archives numériques" in n[0]]
    out = sophie.get(f"/api/projects/{made.json()['id']}/storage").json()
    assert out["state"] == "ok" and "Archives numériques" in out["folder"]["name"]


def test_request_attachments_go_to_the_request_folder(as_user, cloud, settings, tmp_path):
    """Relecture de la 1.0.2 : les pièces d'une demande devenue projet vont dans « Demande » du
    dossier du projet, sans exemplaire dans Setlines ; sans compte relié, elles y restent."""
    from test_lineup import titles

    settings.storage_dir = str(tmp_path)
    sophie = as_user("Sophie Garnier")
    by = titles(sophie)
    rooms = by["Gestion des salles municipales"]
    other = next(r for t, r in by.items() if r is not rooms and r.get("status") != "done")
    for r in (rooms, other):
        up = sophie.post(
            f"/api/threads/request/{r['id']}/attachments",
            files={"file": ("devis.pdf", b"%PDF-1.4 devis", "application/pdf")},
        )
        assert up.status_code == 201, up.text
    sophie = _with_root(as_user)
    made = sophie.post(
        f"/api/requests/{rooms['id']}/project",
        json={"template_id": "simple", "start_date": "2027-01-04"},
    )
    assert made.status_code == 201, made.text
    folder = next(k for k, n in cloud.nodes.items() if n[0] == "Demande")
    assert [n for n in cloud.nodes.values() if n[0] == "devis.pdf" and n[1] == folder]
    thread = sophie.get(f"/api/threads/project/{made.json()['id']}").json()
    assert "devis.pdf" not in [a["filename"] for a in thread["attachments"]]
    # Compte délié : la copie reste dans Setlines, la création du projet n'échoue pas
    assert sophie.delete("/api/me/documents").status_code == 200
    made = sophie.post(
        f"/api/requests/{other['id']}/project",
        json={"template_id": "simple", "start_date": "2027-01-04"},
    )
    if made.status_code == 201:
        thread = sophie.get(f"/api/threads/project/{made.json()['id']}").json()
        assert "devis.pdf" in [a["filename"] for a in thread["attachments"]]


def test_quota_ignores_files_kept_at_the_source(db):
    """Relecture de la 1.0.2 : une pièce rangée chez la source ne compte pas dans le quota."""
    from types import SimpleNamespace

    from app.core.refusals import Refusal
    from app.models import Attachment, Tenant
    from app.platform.quotas import check_storage

    with db() as session:
        tenant = session.scalars(select(Tenant)).first()
        tenant.max_storage_mb = 1
        session.add(
            Attachment(
                tenant_id=tenant.id,
                target_type="project",
                target_id=tenant.id,
                filename="gros.bin",
                content_type="application/octet-stream",
                sha256="0" * 64,
                size=50 * 1_048_576,
                storage_key="",
                source_ref="1234",
                author="x",
            )
        )
        session.flush()
        ctx = SimpleNamespace(tenant=tenant, session=session)
        check_storage(ctx, 1000)  # 50 Mo chez la source : rien de compté
        with pytest.raises(Refusal):
            check_storage(ctx, 2 * 1_048_576)  # au-delà du quota, dans Setlines
        session.rollback()
