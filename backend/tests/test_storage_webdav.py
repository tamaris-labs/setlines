"""Stockage de l'entreprise, sources du socle ajoutées en 1.0.7 : ownCloud et serveur WebDAV.

ownCloud Server 10 : même OAuth et même `fileid` que Nextcloud, mais pas de recherche WebDAV ;
le dossier se retrouve par `meta-path-for-user`. Serveur WebDAV : pas d'OAuth, chaque personne
entre son identifiant et un mot de passe d'application, vérifiés puis chiffrés ; un dossier se
désigne par son chemin sous l'adresse déclarée. Faux serveurs, aucun serveur réel.
"""

from __future__ import annotations

import base64
import ipaddress
import logging
from datetime import UTC, datetime
from email.utils import format_datetime
from urllib.parse import quote, unquote

import httpx
import pytest
from sqlalchemy import select
from test_storage import BASE, JULIE, PROJECT, THOMAS, FakeNextcloud, connect, named

NAS = "https://nas.exemple.fr"
DAV = NAS + "/dav/Projets"
PASSWORDS = {
    "julie": "mdp-app-julie",
    "thomas": "mdp-app-thomas",
    "nadia": "mdp-app-nadia",
    "karim": "mdp-app-karim",
    "paul": "mdp-app-paul",
    "sophie": "mdp-app-sophie",
}
PROFILES = {
    "Sophie Garnier": "sophie",  # administration
    "Julie Bernard": "julie",  # cheffe de projet
    "Thomas Roux": "thomas",  # contributeur
    "Nadia Haddad": "nadia",  # lecture
    "Karim Benali": "karim",  # prestataire
    "Paul Mercier": "paul",  # hors du projet
}


class FakeOwnCloud(FakeNextcloud):
    """ownCloud Server 10 : pas de SEARCH ; `/remote.php/dav/meta/<fileid>` donne le chemin."""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = unquote(request.url.path)
        if request.method == "SEARCH":
            self.calls.append((request.method, path))
            return httpx.Response(501)
        if path.startswith("/remote.php/dav/meta/"):
            self.calls.append((request.method, path))
            auth = request.headers.get("authorization", "").removeprefix("Bearer ")
            user = self.tokens.get(auth)
            if user is None:
                return httpx.Response(401)
            fid = int(path.rsplit("/", 1)[-1])
            rel = self.path_of(user, fid) if fid in self.nodes else None
            if rel is None:
                return httpx.Response(404)
            kind = "<d:collection/>" if self.nodes[fid][2] else ""
            return self.multistatus(
                [
                    f"<d:response><d:href>{quote(path)}</d:href><d:propstat><d:prop>"
                    f"<oc:meta-path-for-user>/{rel}</oc:meta-path-for-user>"
                    f"<d:resourcetype>{kind}</d:resourcetype>"
                    "</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
                ]
            )
        return super().__call__(request)


class FakeWebdav:
    """Serveur WebDAV commun (NAS) : un seul arbre sous /dav/Projets, mot de passe par compte,
    ni identifiant de fichier ni droits annoncés."""

    def __init__(self):
        self.tree = {"/dav/Projets/": None, "/dav/Projets/M365/": None}  # chemin -> contenu
        self.calls = []
        self.denied = set()  # chemins refusés à Thomas

    def user(self, request):
        header = request.headers.get("authorization", "")
        if not header.startswith("Basic "):
            return None
        name, _, password = base64.b64decode(header[6:]).decode().partition(":")
        return name if PASSWORDS.get(name) == password else None

    def props(self, path):
        folder = path.endswith("/")
        kind = "<d:resourcetype><d:collection/></d:resourcetype>" if folder else "<d:resourcetype/>"
        size = len(self.tree[path] or b"")
        when = format_datetime(datetime(2026, 12, 1, 9, 0, tzinfo=UTC), usegmt=True)
        return (
            f"<d:response><d:href>{quote(path)}</d:href><d:propstat><d:prop>{kind}"
            f"<d:getcontentlength>{size}</d:getcontentlength>"
            f"<d:getlastmodified>{when}</d:getlastmodified>"
            "</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
        )

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = unquote(request.url.path)
        self.calls.append((request.method, path, request.headers.get("authorization", "")))
        user = self.user(request)
        if user is None:
            return httpx.Response(401)
        if user == "thomas" and any(path.startswith(d) for d in self.denied):
            return httpx.Response(403)
        if request.method == "PROPFIND":
            key = path if path in self.tree else path + "/"
            if key not in self.tree:
                return httpx.Response(404)
            parts = [self.props(key)]
            if request.headers.get("depth") == "1" and key.endswith("/"):
                parts += [
                    self.props(p)
                    for p in self.tree
                    if p != key and p.startswith(key) and "/" not in p[len(key) :].rstrip("/")
                ]
            body = '<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">' + "".join(parts)
            return httpx.Response(207, content=(body + "</d:multistatus>").encode())
        parent = path.rstrip("/").rsplit("/", 1)[0] + "/"
        if parent not in self.tree:
            return httpx.Response(409)
        if path in self.tree or path + "/" in self.tree:
            return httpx.Response(412 if request.method == "PUT" else 405)
        if request.method == "MKCOL":
            self.tree[path if path.endswith("/") else path + "/"] = None
        else:
            self.tree[path] = request.content
        return httpx.Response(201)


def _patch(monkeypatch, settings, fake):
    from app.collaboration import nextcloud
    from app.core import outbound

    settings.secret_key = "cle-de-test"
    monkeypatch.setattr(nextcloud, "TRANSPORT", httpx.MockTransport(fake))
    monkeypatch.setattr(
        outbound, "_addresses", lambda host: [ipaddress.ip_address("93.184.215.14")]
    )
    return fake


@pytest.fixture()
def owncloud(monkeypatch, settings):
    return _patch(monkeypatch, settings, FakeOwnCloud())


@pytest.fixture()
def nas(monkeypatch, settings):
    return _patch(monkeypatch, settings, FakeWebdav())


def enable(as_user, body):
    out = as_user("Sophie Garnier").put("/api/admin/documents", json=body)
    assert out.status_code == 200, out.text
    return out.json()


# --- ownCloud ---


def test_owncloud_is_reached_through_meta_path(as_user, owncloud):
    out = enable(
        as_user,
        {
            "kind": "owncloud",
            "base_url": BASE,
            "client_id": "setlines",
            "client_secret": "secret-nextcloud",
            "enabled": True,
        },
    )
    assert "owncloud" in out["kinds"] and out["label"] == "ownCloud"
    julie = as_user(JULIE)
    pid = named(julie, PROJECT)["id"]
    back, _ = connect(julie, "julie", pid)
    assert back.headers["location"].endswith("stockage=relie")
    linked = julie.post(f"/api/projects/{pid}/storage/link", json={"url": f"{BASE}/f/100"})
    assert linked.status_code == 200, linked.text
    listed = julie.get(f"/api/projects/{pid}/storage").json()
    assert listed["state"] == "ok" and listed["folder"]["name"] == "M365"
    assert listed["link"]["url"] == f"{BASE}/f/100"
    sent = julie.post(
        f"/api/projects/{pid}/storage/files", files={"file": ("cr.txt", b"cr", "text/plain")}
    )
    assert sent.status_code == 201, sent.text
    assert [c for c in owncloud.calls if c[0] == "SEARCH"] == []
    # Thomas voit le même dossier, monté ailleurs chez lui
    thomas = as_user(THOMAS)
    connect(thomas, "thomas")
    out = thomas.get(f"/api/projects/{pid}/storage").json()
    assert out["state"] == "ok" and "cr.txt" in [e["name"] for e in out["entries"]]
    assert any("Partagé M365" in c[1] for c in owncloud.calls if "/files/thomas/" in c[1])


def test_owncloud_folder_one_cannot_see(as_user, owncloud):
    enable(
        as_user,
        {
            "kind": "owncloud",
            "base_url": BASE,
            "client_id": "setlines",
            "client_secret": "secret-nextcloud",
            "enabled": True,
        },
    )
    julie = as_user(JULIE)
    pid = named(julie, PROJECT)["id"]
    connect(julie, "julie", pid)
    owncloud.nodes[7] = ["RH", None, True, b""]
    out = julie.post(f"/api/projects/{pid}/storage/link", json={"url": f"{BASE}/f/7"})
    assert out.status_code == 404


# --- Serveur WebDAV ---


def webdav(as_user):
    return enable(as_user, {"kind": "webdav", "base_url": DAV + "/", "enabled": True})


def test_webdav_needs_https_and_no_client(as_user, nas):
    sophie = as_user("Sophie Garnier")
    plain = sophie.put(
        "/api/admin/documents",
        json={"kind": "webdav", "base_url": "http://nas.exemple.fr/dav", "enabled": True},
    )
    assert plain.status_code == 422
    out = webdav(as_user)
    assert out["enabled"] and out["kind"] == "webdav" and not out["has_secret"]
    # Nextcloud garde son client OAuth obligatoire
    missing = sophie.put(
        "/api/admin/documents", json={"kind": "nextcloud", "base_url": BASE, "enabled": False}
    )
    assert missing.status_code == 422


def test_webdav_password_is_checked_kept_encrypted_and_never_returned(as_user, nas, db, caplog):
    from app.models import DocumentAccount

    webdav(as_user)
    julie = as_user(JULIE)
    mine = julie.get("/api/me/documents").json()
    assert mine["password"] is True and mine["connected"] is False
    # La page de connexion OAuth n'existe pas : retour vers Mes sessions
    start = julie.get("/api/documents/connect", follow_redirects=False)
    assert start.headers["location"].endswith("/mes-sessions?stockage=motdepasse")
    wrong = julie.put("/api/me/documents", json={"account_name": "julie", "password": "faux"})
    assert wrong.status_code == 409
    with caplog.at_level(logging.DEBUG):
        out = julie.put(
            "/api/me/documents", json={"account_name": "julie", "password": PASSWORDS["julie"]}
        )
    assert out.status_code == 200, out.text
    assert out.json()["connected"] and out.json()["account_name"] == "julie"
    assert PASSWORDS["julie"] not in out.text
    assert PASSWORDS["julie"] not in caplog.text
    assert PASSWORDS["julie"] not in julie.get("/api/me/documents").text
    with db() as session:
        account = session.scalar(select(DocumentAccount))
        assert PASSWORDS["julie"] not in (account.access_token_enc or "")
        encoded = base64.b64encode(f"julie:{PASSWORDS['julie']}".encode()).decode()
        assert encoded not in (account.access_token_enc or "")
        assert account.refresh_token_enc is None


def test_password_route_only_for_a_webdav_source(as_user, nas):
    julie = as_user(JULIE)
    body = {"account_name": "julie", "password": PASSWORDS["julie"]}
    assert julie.put("/api/me/documents", json=body).status_code == 409  # aucune source
    enable(
        as_user,
        {
            "kind": "nextcloud",
            "base_url": BASE,
            "client_id": "setlines",
            "client_secret": "secret-nextcloud",
            "enabled": True,
        },
    )
    assert julie.put("/api/me/documents", json=body).status_code == 409  # OAuth


def linked_webdav(as_user, nas):
    webdav(as_user)
    julie = as_user(JULIE)
    julie.put("/api/me/documents", json={"account_name": "julie", "password": PASSWORDS["julie"]})
    pid = named(julie, PROJECT)["id"]
    out = julie.post(f"/api/projects/{pid}/storage/link", json={"url": f"{DAV}/M365/"})
    assert out.status_code == 200, out.text
    return julie, pid


def test_webdav_each_person_reads_and_writes_with_her_own_password(as_user, nas):
    julie, pid = linked_webdav(as_user, nas)
    out = julie.get(f"/api/projects/{pid}/storage").json()
    assert out["state"] == "ok" and out["folder"]["name"] == "M365" and out["can_upload"]
    assert out["link"]["url"] == f"{DAV}/M365/"
    sent = julie.post(
        f"/api/projects/{pid}/storage/files", files={"file": ("cr.txt", b"cr", "text/plain")}
    )
    assert sent.status_code == 201, sent.text
    assert nas.tree["/dav/Projets/M365/cr.txt"] == b"cr"
    assert sent.json()["entries"][0]["url"] == f"{DAV}/M365/cr.txt"
    sub = julie.post(f"/api/projects/{pid}/storage/folders", json={"name": "Recette"}).json()
    inner = next(e for e in sub["entries"] if e["folder"])["ref"]
    deeper = julie.get(f"/api/projects/{pid}/storage", params={"item": inner}).json()
    assert deeper["folder"]["name"] == "Recette"
    # Chaque appel porte le mot de passe de Julie, jamais un autre
    julie_auth = "Basic " + base64.b64encode(f"julie:{PASSWORDS['julie']}".encode()).decode()
    assert {c[2] for c in nas.calls} == {julie_auth}
    # Thomas sans compte : « à relier », jamais la liste de Julie
    thomas = as_user(THOMAS)
    out = thomas.get(f"/api/projects/{pid}/storage").json()
    assert out["state"] == "connect" and out["entries"] == []
    thomas.put(
        "/api/me/documents", json={"account_name": "thomas", "password": PASSWORDS["thomas"]}
    )
    nas.denied.add("/dav/Projets/M365/")
    assert thomas.get(f"/api/projects/{pid}/storage").json()["state"] == "denied"


@pytest.mark.parametrize(
    "url",
    [
        "https://autre.exemple.fr/dav/Projets/M365/",
        "https://nas.exemple.fr/dav/Autre/",
        "https://nas.exemple.fr/dav/ProjetsX/",
        "https://julie:mdp@nas.exemple.fr/dav/Projets/M365/",
        "https://nas.exemple.fr/dav/Projets/../Secret/",
        "https://nas.exemple.fr/dav/Projets/%2E%2E/Secret/",
        "javascript:alert(1)",
    ],
)
def test_webdav_pasted_links_stay_under_the_declared_address(as_user, nas, url):
    julie, pid = linked_webdav(as_user, nas)
    out = julie.post(f"/api/projects/{pid}/storage/link", json={"url": url})
    assert out.status_code == 422, url


def test_webdav_items_outside_the_project_folder_are_refused(as_user, nas):
    julie, pid = linked_webdav(as_user, nas)
    for item in ("/", "/../", "/M365/../", "M365/"):
        out = julie.get(f"/api/projects/{pid}/storage", params={"item": item}).json()
        assert out["state"] in ("missing", "denied") and out["entries"] == [], item


def test_webdav_password_refused_later_unlinks_and_departure_erases(as_user, nas, db):
    from app.core.doc_accounts import disconnect_all
    from app.models import DocumentAccount

    julie, pid = linked_webdav(as_user, nas)
    PASSWORDS["julie"] = "change"
    try:
        assert julie.get(f"/api/projects/{pid}/storage").json()["state"] == "connect"
        with db() as session:
            assert session.scalar(select(DocumentAccount)) is None
    finally:
        PASSWORDS["julie"] = "mdp-app-julie"
    julie.put("/api/me/documents", json={"account_name": "julie", "password": PASSWORDS["julie"]})
    with db() as session:
        account = session.scalar(select(DocumentAccount))
        assert disconnect_all(session, account.tenant_id, account.user_id) == 1
        session.commit()
        assert session.scalar(select(DocumentAccount)) is None


def test_webdav_refs_never_leave_the_declared_address():
    from app.collaboration.nextcloud import SourceError, path_href, path_ref

    assert path_ref(DAV, "/dav/Projets/A b/") == "/A b/"
    assert path_ref(DAV, "/dav/Projets/A/f.txt") == "/A/f.txt"
    assert path_href(DAV, "/A b/") == "/dav/Projets/A%20b/"
    for bad in ("/dav/Autre/", "/dav/Projets/../x/", "/dav/ProjetsX/"):
        with pytest.raises(ValueError):
            path_ref(DAV, bad)
    for bad in ("A/", "/../", "/a/../b/", "/a\\b/", "/a\x00/"):
        with pytest.raises(SourceError):
            path_href(DAV, bad)


def test_webdav_password_by_profile(as_user, nas, db):
    """Chaque profil relie son propre compte, et seulement le sien ; la double garde du projet
    reste celle de Nextcloud (test_rights)."""
    from app.models import DocumentAccount, User

    webdav(as_user)
    for name, account in PROFILES.items():
        person = as_user(name)
        wrong = {"account_name": account, "password": "faux"}
        assert person.put("/api/me/documents", json=wrong).status_code == 409, name
        mine = {"account_name": account, "password": PASSWORDS[account]}
        out = person.put("/api/me/documents", json=mine)
        assert out.status_code == 200 and out.json()["account_name"] == account, name
        assert person.get("/api/me/documents").json()["account_name"] == account, name
    with db() as session:
        rows = session.execute(
            select(User.name, DocumentAccount.account_name).join(
                User, User.id == DocumentAccount.user_id
            )
        ).all()
        assert dict(rows) == PROFILES
    # Délier ne retire que son propre compte
    assert as_user("Thomas Roux").delete("/api/me/documents").json()["connected"] is False
    assert as_user("Julie Bernard").get("/api/me/documents").json()["connected"] is True


def test_password_attempts_are_limited(as_user, nas):
    """Cinq essais par quart d'heure et par personne, puis 429 sans appeler le serveur."""
    webdav(as_user)
    julie = as_user(JULIE)
    wrong = {"account_name": "julie", "password": "faux"}
    for _ in range(5):
        assert julie.put("/api/me/documents", json=wrong).status_code == 409
    assert julie.put("/api/me/documents", json=wrong).status_code == 429
    body = {"account_name": "julie", "password": PASSWORDS["julie"]}
    assert julie.put("/api/me/documents", json=body).status_code == 429
    thomas = as_user("Thomas Roux")
    body = {"account_name": "thomas", "password": PASSWORDS["thomas"]}
    assert thomas.put("/api/me/documents", json=body).status_code == 200
