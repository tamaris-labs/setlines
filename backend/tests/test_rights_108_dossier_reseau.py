"""Dossier réseau au nom de chaque personne (1.0.8) : droits par profil et garde-fous.

Double garde : droits Setlines sur le projet d'abord (introuvable pour qui ne le lit pas, même
sans ticket), puis droits Windows de la personne, appliqués par le serveur de fichiers à son
identité déléguée. Ici, un accepteur Kerberos et un partage simulés : l'accès réel est joué par
scripts/essai-samba.sh sur l'annuaire du portable. Règle de la version : un test de refus ne
réussit que sur le refus attendu (statut ET code), jamais sur une autre erreur.
"""

from __future__ import annotations

import base64
from datetime import date, timedelta

import pytest
from conftest import link_login
from test_storage import named

from app.collaboration import network_folder
from app.collaboration.negotiate import Accepted, NegotiateRefused
from app.collaboration.smb import Entry, SmbError
from app.core import kerberos
from app.main import app

REALM = "AD.COMMUNE.FR"
SERVER = "srv.ad.commune.fr"
PATH = rf"\\{SERVER}\projets\M365"
PROJECT = "Messagerie et agendas"
SOPHIE, JULIE, THOMAS = "Sophie Garnier", "Julie Bernard", "Thomas Roux"
NADIA, KARIM, PAUL = "Nadia Haddad", "Karim Benali", "Paul Mercier"
WINDOWS = {SOPHIE: "sgarnier", JULIE: "jbernard", THOMAS: "troux", NADIA: "nhaddad"}


def ticket(login: str) -> dict[str, str]:
    token = base64.b64encode(f"ticket:{login}@{REALM}".encode()).decode()
    return {"Authorization": f"Negotiate {token}"}


class FakeAcceptor:
    """Accepte « ticket:<nom> » ; l'identité déléguée est le nom lui-même."""

    def accept(self, token: bytes) -> Accepted:
        text = token.decode(errors="replace")
        if not text.startswith("ticket:"):
            raise NegotiateRefused("invalid")
        principal = text.removeprefix("ticket:")
        return Accepted(principal, principal)


class FakeTree:
    """Partage simulé : chemins → contenu (None : dossier) ; ACL par sous-dossier de tête."""

    def __init__(self):
        self.files: dict[tuple[str, ...], bytes | None] = {
            ("Plans",): None,
            ("Plans", "plan.pdf"): b"%PDF plan",
            ("RH",): None,
            ("RH", "salaires.xlsx"): b"secret",
            ("note.txt",): b"note",
        }
        # Seule l'administratrice lit RH ; la lectrice Windows n'écrit nulle part
        self.denied_read = {("RH",): {f"{n}@{REALM}" for n in ("jbernard", "troux", "nhaddad")}}
        self.read_only = {f"nhaddad@{REALM}"}
        self.opened: list[str] = []
        self.closed = 0


class FakeShare:
    def __init__(self, tree: FakeTree, location, principal: str):
        self.tree, self.location, self.who = tree, location, principal
        tree.opened.append(principal)

    def _check(self, path):
        for prefix, who in self.tree.denied_read.items():
            if path[: len(prefix)] == prefix and self.who in who:
                raise SmbError(403, "Vous n'avez pas accès à ce dossier")

    def list(self, *sub):
        self._check(sub)
        if sub and self.tree.files.get(sub, b"") is not None:
            raise SmbError(404, "Dossier ou fichier introuvable sur le partage")
        return [
            Entry(p[-1], v is None, len(v or b""), None)
            for p, v in self.tree.files.items()
            if p[:-1] == sub
        ]

    def read(self, *path):
        self._check(path)
        data = self.tree.files.get(path)
        if data is None:
            raise SmbError(404, "Dossier ou fichier introuvable sur le partage")
        return iter([data[:3], data[3:]])

    def write(self, data, *path):
        self._check(path)
        if self.who in self.tree.read_only:
            raise SmbError(403, "Vous n'avez pas accès à ce dossier")
        if path in self.tree.files:
            raise SmbError(409, "Un fichier porte déjà ce nom dans le dossier")
        self.tree.files[path] = data

    def close(self):
        self.tree.closed += 1


@pytest.fixture()
def tree(settings, monkeypatch, tmp_path):
    keytab = tmp_path / "setlines.keytab"
    keytab.write_bytes(b"\x05\x02")
    settings.kerberos_realm = REALM
    settings.smb_servers = SERVER
    settings.kerberos_keytab = str(keytab)
    settings.public_url = "https://setlines.ad.commune.fr"
    monkeypatch.setattr(kerberos, "ready", lambda: True)
    fake = FakeTree()
    app.dependency_overrides[network_folder.acceptor] = lambda: FakeAcceptor()
    app.dependency_overrides[network_folder.opener] = lambda: (
        lambda location, who: FakeShare(fake, location, who)
    )
    return fake


@pytest.fixture()
def ready(tree, as_user):
    """Fonction activée, noms Windows renseignés, chemin relié au projet par Julie."""
    sophie = as_user(SOPHIE)
    assert sophie.put("/api/admin/network-folder", json={"enabled": True}).status_code == 200
    people = sophie.get("/api/admin/people").json()
    for p in people:
        login = WINDOWS.get(p["user"]["name"])
        if login:
            sent = sophie.put(
                f"/api/admin/people/{p['membership_id']}/kerberos-name",
                json={"name": f"{login}@{REALM}"},
            )
            assert sent.status_code == 204, sent.text
    julie = as_user(JULIE)
    pid = named(julie, PROJECT)["id"]
    assert julie.put(f"/api/projects/{pid}/smb", json={"path": PATH}).status_code == 200
    return pid


def code(response) -> str:
    return response.json().get("code", "")


def test_network_routes_by_profile(ready, tree, as_user):
    pid = ready
    upload = {"file": ("depot.txt", b"depot", "text/plain")}
    expected = {
        # sans ticket, avec son ticket : lire, déposer
        JULIE: (401, 200, 201),
        THOMAS: (401, 200, 201),
        # Lectrice : lit, ne dépose pas (droit Setlines, avant toute demande de ticket)
        NADIA: (401, 200, 403),
        # Prestataire : le dossier réseau est réservé aux membres de l'organisation
        KARIM: (403, 403, 403),
        # Autre organisation : introuvable, même avec un ticket
        PAUL: (404, 404, 404),
    }
    for name, (bare, read, drop) in expected.items():
        person = as_user(name)
        login = WINDOWS.get(name, "inconnu")
        response = person.get(f"/api/projects/{pid}/network")
        assert response.status_code == bare, (name, response.text)
        if bare == 401:
            assert response.headers["WWW-Authenticate"] == "Negotiate"
            assert code(response) == "network_folder.negotiate"
        response = person.get(f"/api/projects/{pid}/network", headers=ticket(login))
        assert response.status_code == read, (name, response.text)
        if read == 200:
            assert response.headers["Cache-Control"] == "no-store"
            names = [e["name"] for e in response.json()["entries"]]
            # Dossiers d'abord ; les dépôts des profils précédents s'ajoutent aux fichiers
            assert names[:2] == ["Plans", "RH"] and "note.txt" in names, names
        sent = person.post(
            f"/api/projects/{pid}/network/files", files=upload, headers=ticket(login)
        )
        assert sent.status_code == drop, (name, sent.text)
        assert (
            person.get(
                f"/api/projects/{pid}/network/file?path=note.txt", headers=ticket(login)
            ).status_code
            == read
        ), name
    # Chaque ouverture du partage est refermée
    assert tree.opened and tree.closed == len(tree.opened)


def test_ticket_of_another_person_is_refused(ready, tree, as_user):
    """Thomas connecté, ticket de Julie sur le poste : refusé, sans rien de son dossier."""
    response = as_user(THOMAS).get(f"/api/projects/{ready}/network", headers=ticket("jbernard"))
    assert response.status_code == 403 and code(response) == "network_folder.other_person"
    assert "note.txt" not in response.text and tree.opened == []


def test_windows_refusal_is_not_bypassed(ready, tree, as_user):
    julie = as_user(JULIE)
    response = julie.get(f"/api/projects/{ready}/network?path=RH", headers=ticket("jbernard"))
    assert response.status_code == 403 and code(response) == "network_folder.denied"
    assert "salaires" not in response.text
    file = julie.get(
        f"/api/projects/{ready}/network/file?path=RH/salaires.xlsx", headers=ticket("jbernard")
    )
    assert file.status_code == 403 and code(file) == "network_folder.denied"
    # L'administratrice Windows, elle, y a accès : c'est bien Windows qui décide
    sophie = as_user(SOPHIE).get(
        f"/api/projects/{ready}/network?path=RH", headers=ticket("sgarnier")
    )
    assert sophie.status_code == 200 and sophie.json()["path"] == ["RH"]
    # Lectrice dans Setlines ET dans Windows : refus de Setlines d'abord
    nadia = as_user(NADIA).post(
        f"/api/projects/{ready}/network/files",
        files={"file": ("x.txt", b"x", "text/plain")},
        headers=ticket("nhaddad"),
    )
    assert nadia.status_code == 403 and nadia.json()["code"] != "network_folder.denied"


def test_ntlm_is_refused_without_a_new_challenge(ready, as_user):
    ntlm = base64.b64encode(b"NTLMSSP\x00\x01\x00\x00\x00").decode()
    for header in (f"NTLM {ntlm}", f"Negotiate {ntlm}"):
        response = as_user(JULIE).get(
            f"/api/projects/{ready}/network", headers={"Authorization": header}
        )
        assert response.status_code == 403 and code(response) == "network_folder.ntlm"
        assert "WWW-Authenticate" not in response.headers


def test_bad_ticket_is_refused(ready, as_user):
    bad = {"Authorization": "Negotiate " + base64.b64encode(b"n'importe quoi").decode()}
    response = as_user(JULIE).get(f"/api/projects/{ready}/network", headers=bad)
    assert response.status_code == 403 and code(response) == "network_folder.ticket_refused"


@pytest.mark.parametrize(
    "path", ["..", "../RH", "Plans/../RH", "Plans\\..\\RH", "c:", "a*b", "/".join(["d"] * 21)]
)
def test_path_outside_the_linked_folder_is_refused(ready, tree, as_user, path):
    response = as_user(JULIE).get(
        f"/api/projects/{ready}/network", params={"path": path}, headers=ticket("jbernard")
    )
    attendu = (
        "network_folder.path_too_deep" if path.count("/") >= 20 else "network_folder.name_refused"
    )
    assert response.status_code == 422 and code(response) == attendu
    assert tree.opened == []


def test_undeclared_server_is_refused(ready, tree, as_user):
    julie = as_user(JULIE)
    other = r"\\autre.ad.commune.fr\projets\M365"
    assert julie.put(f"/api/projects/{ready}/smb", json={"path": other}).status_code == 200
    response = julie.get(f"/api/projects/{ready}/network", headers=ticket("jbernard"))
    assert response.status_code == 403 and code(response) == "network_folder.server_undeclared"
    assert tree.opened == []


def test_disabled_or_server_not_ready(tree, as_user, monkeypatch):
    julie = as_user(JULIE)
    pid = named(julie, PROJECT)["id"]
    assert julie.put(f"/api/projects/{pid}/smb", json={"path": PATH}).status_code == 200
    # Organisation : désactivé par défaut, même avec un ticket valable
    off = julie.get(f"/api/projects/{pid}/network", headers=ticket("jbernard"))
    assert off.status_code == 404 and code(off) == "network_folder.off"
    assert julie.get(f"/api/projects/{pid}/storage").json()["network"] is False
    # Serveur non réglé : l'administration ne peut pas l'activer
    monkeypatch.setattr(kerberos, "ready", lambda: False)
    sophie = as_user(SOPHIE)
    refused = sophie.put("/api/admin/network-folder", json={"enabled": True})
    assert refused.status_code == 409 and code(refused) == "network_folder.server_not_ready"
    assert sophie.get("/api/admin/network-folder").json()["server_ready"] is False


def test_download_streams_without_keeping_anything(ready, tree, as_user):
    response = as_user(JULIE).get(
        f"/api/projects/{ready}/network/file",
        params={"path": "Plans/plan.pdf"},
        headers=ticket("jbernard"),
    )
    assert response.status_code == 200 and response.content == b"%PDF plan"
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Content-Disposition"] == "attachment; filename*=UTF-8''plan.pdf"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert tree.closed == len(tree.opened) == 1


def test_upload_never_replaces_a_file(ready, tree, as_user):
    julie = as_user(JULIE)
    for _ in range(2):
        sent = julie.post(
            f"/api/projects/{ready}/network/files",
            files={"file": ("note.txt", b"nouvelle", "text/plain")},
            data={"path": ""},
            headers=ticket("jbernard"),
        )
        assert sent.status_code == 201, sent.text
    assert tree.files[("note.txt",)] == b"note"
    assert tree.files[("note (2).txt",)] == tree.files[("note (3).txt",)] == b"nouvelle"


def test_upload_respects_the_size_cap(ready, tree, as_user, settings):
    settings.attachment_max_mb = 1
    sent = as_user(JULIE).post(
        f"/api/projects/{ready}/network/files",
        files={"file": ("gros.txt", b"x" * (1024 * 1024 + 1), "text/plain")},
        headers=ticket("jbernard"),
    )
    assert sent.status_code == 413, sent.text
    assert ("gros.txt",) not in tree.files


def test_storage_says_when_the_panel_can_open_the_share(ready, as_user):
    assert as_user(JULIE).get(f"/api/projects/{ready}/storage").json()["network"] is True
    assert as_user(NADIA).get(f"/api/projects/{ready}/storage").json()["network"] is True
    vendor = as_user(KARIM).get(f"/api/projects/{ready}/storage")
    assert vendor.status_code == 200 and vendor.json()["network"] is False
    body = {
        "email": "invite-reseau@example.org",
        "name": "Invité réseau",
        "company_name": "Azur Conseil",
        "account_type": "guest",
        "role": "reader",
        "expires_on": (date.today() + timedelta(days=30)).isoformat(),
        "task_ids": [],
    }
    sent = as_user(JULIE).post(f"/api/projects/{ready}/invite", json=body)
    guest = link_login(sent.json()["link"])
    out = guest.get(f"/api/projects/{ready}/storage").json()
    assert out["smb_path"] is None and out["network"] is False
    refused = guest.get(f"/api/projects/{ready}/network", headers=ticket("invite"))
    assert refused.status_code == 403


def test_kerberos_name_is_set_by_the_administration(tree, as_user):
    sophie = as_user(SOPHIE)
    people = {p["user"]["name"]: p["membership_id"] for p in sophie.get("/api/admin/people").json()}
    url = f"/api/admin/people/{people[JULIE]}/kerberos-name"
    for name, attendu in [
        ("jbernard@AUTRE.FR", 422),
        ("jbernard", 422),
        ("j bernard@AD.COMMUNE.FR", 422),
        ("AD\\jbernard@AD.COMMUNE.FR", 422),
        ("jbernard@ad.commune.fr", 204),
    ]:
        assert sophie.put(url, json={"name": name}).status_code == attendu, name
    # Un même nom Windows ne sert qu'à un membre
    taken = sophie.put(
        f"/api/admin/people/{people[THOMAS]}/kerberos-name", json={"name": "JBERNARD@ad.commune.fr"}
    )
    assert taken.status_code == 409 and code(taken) == "network_folder.name_taken"
    # Réservé à l'administration
    for name in (JULIE, THOMAS, NADIA, KARIM, PAUL):
        assert as_user(name).put(url, json={"name": None}).status_code in (403, 404), name
        assert as_user(name).get("/api/admin/network-folder").status_code == 403, name
    # Donnée personnelle : dans l'export de la personne, au nom normalisé (as_user reconnecte
    # le même client : l'administration se reconnecte après la boucle)
    sophie = as_user(SOPHIE)
    export = sophie.get(f"/api/admin/people/{people[JULIE]}/export")
    assert export.status_code == 200 and b"jbernard@AD.COMMUNE.FR" in export.content
    assert sophie.put(url, json={"name": ""}).status_code == 204


def test_assistant_has_no_network_folder_tool():
    from app.ai.tools import TOOLS

    words = ("network", "smb", "samba", "kerberos", "partage")
    assert not [t for t in TOOLS if any(w in t.lower() for w in words)]
