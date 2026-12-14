"""Antivirus des fichiers déposés (lot RE, rc.18) : client clamd sur un faux serveur, réglage
de l'organisation, dépôt refusé si infecté, accepté si sain, inchangé si désactivé, refusé si le
service est injoignable."""

import socket
import struct
import threading

import pytest
from fastapi.testclient import TestClient
from test_files import PDF, project, up
from test_rights import named

from app.main import app
from app.organisation import antivirus

# Fichier de test EICAR, assemblé à l'exécution : la chaîne n'est jamais en clair dans le dépôt
EICAR = "".join(
    [
        "X5O!P%@AP[4\\PZX54(P^)7CC)7}$",
        "EICAR-STANDARD-",
        "ANTIVIRUS-TEST-",
        "FILE!$H+H*",
    ]
).encode()
SIGNATURE = "Win.Test.EICAR_HDB-1"


class FakeClamd:
    """Faux clamd : PING, INSTREAM (repère EICAR), ou réponses imposées."""

    def __init__(self, reply: str | None = None, silent: bool = False):
        self.reply, self.silent = reply, silent
        self.server = socket.socket()
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(8)
        self.port = self.server.getsockname()[1]
        self.scanned: list[bytes] = []
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            with conn:
                try:
                    self._serve(conn)
                except OSError:
                    pass

    def _read(self, conn, n):
        out = b""
        while len(out) < n:
            part = conn.recv(n - len(out))
            if not part:
                raise OSError("fermé")
            out += part
        return out

    def _serve(self, conn):
        command = b""
        while not command.endswith(b"\0"):
            command += self._read(conn, 1)
        if command == b"zPING\0":
            conn.sendall(b"PONG\0")
            return
        data = b""
        while True:
            (size,) = struct.unpack("!L", self._read(conn, 4))
            if size == 0:
                break
            data += self._read(conn, size)
        self.scanned.append(data)
        if self.silent:
            return
        if self.reply is not None:
            conn.sendall(self.reply.encode() + b"\0")
        elif EICAR in data:
            conn.sendall(f"stream: {SIGNATURE} FOUND\0".encode())
        else:
            conn.sendall(b"stream: OK\0")

    def close(self):
        self.server.close()


@pytest.fixture()
def clamd():
    server = FakeClamd()
    yield server
    server.close()


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


# --- Client clamd ---


def test_client_scans_by_instream(clamd):
    assert antivirus.ping("127.0.0.1", clamd.port)
    assert antivirus.scan(b"bonjour", "127.0.0.1", clamd.port).clean
    big = b"a" * (antivirus.CHUNK * 2 + 10)  # plusieurs morceaux
    assert antivirus.scan(big, "127.0.0.1", clamd.port).clean and clamd.scanned[-1] == big
    infected = antivirus.scan(b"debut " + EICAR, "127.0.0.1", clamd.port)
    assert not infected.clean and infected.signature == SIGNATURE


def test_client_parses_and_fails_closed():
    assert antivirus.parse("stream: OK").clean
    assert antivirus.parse("stream: Eicar-Signature FOUND").signature == "Eicar-Signature"
    with pytest.raises(antivirus.ScanError):
        antivirus.parse("INSTREAM size limit exceeded. ERROR")
    port = free_port()
    assert not antivirus.ping("127.0.0.1", port)
    with pytest.raises(antivirus.ScanError):
        antivirus.scan(b"x", "127.0.0.1", port, timeout=1)
    silent = FakeClamd(silent=True)
    try:
        with pytest.raises(antivirus.ScanError):
            antivirus.scan(b"x", "127.0.0.1", silent.port, timeout=1)
    finally:
        silent.close()


# --- Réglage et dépôts ---


@pytest.fixture()
def storage(settings, tmp_path):
    settings.storage_dir = str(tmp_path)
    settings.attachment_max_mb = 1
    settings.links_in_log = True
    return tmp_path


def enable(as_user, settings, port):
    settings.clamav_host, settings.clamav_port, settings.clamav_timeout = "127.0.0.1", port, 2
    admin = as_user("Sophie Garnier")
    got = admin.put("/api/admin/antivirus", json={"enabled": True})
    assert got.status_code == 200, got.text
    assert got.json()["enabled"] and got.json()["available"]
    return admin


def test_setting_off_by_default_and_needs_the_server(as_user, settings):
    admin = as_user("Sophie Garnier")
    view = admin.get("/api/admin/antivirus").json()
    assert view == {"enabled": False, "available": False, "reachable": None}
    refused = admin.put("/api/admin/antivirus", json={"enabled": True})
    assert refused.status_code == 409 and "pas disponible" in refused.json()["detail"]
    assert admin.put("/api/admin/antivirus", json={"enabled": False}).status_code == 200


def test_disabled_keeps_uploads_unchanged(as_user, settings, storage, clamd):
    settings.clamav_host, settings.clamav_port = "127.0.0.1", clamd.port
    julie = as_user("Julie Bernard")
    sent = up(julie, project(julie), name="essai.txt", data=EICAR)
    assert sent.status_code == 201, sent.text
    assert clamd.scanned == [] and not sent.json()["files"][0]["scanned"]


def test_clean_accepted_infected_refused_and_logged(as_user, settings, storage, clamd, db):
    admin = enable(as_user, settings, clamd.port)
    assert admin.get("/api/admin/antivirus").json()["reachable"] is True
    julie = as_user("Julie Bernard")
    pid = project(julie)
    ok = up(julie, pid)
    assert ok.status_code == 201, ok.text
    assert next(f for f in ok.json()["files"] if f["filename"] == "note.pdf")["scanned"]
    bad = up(julie, pid, name="facture.pdf", data=b"%PDF-1.4 " + EICAR)
    assert bad.status_code == 422 and "antivirus" in bad.json()["detail"]
    files = julie.get(f"/api/projects/{pid}/files").json()["files"]
    assert "facture.pdf" not in {f["filename"] for f in files}
    stored = [p for p in storage.rglob("*") if p.is_file()]
    assert all(EICAR not in p.read_bytes() for p in stored)
    # Nouvelle version : analysée de même
    first = next(f for f in files if f["filename"] == "note.pdf")
    files_part = {"file": ("note.pdf", b"%PDF " + EICAR, "application/pdf")}
    again = julie.post(f"/api/attachments/{first['id']}/version", files=files_part)
    assert again.status_code == 422
    # Document d'un fil d'échanges : analysé aussi
    task = next(
        t for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"
    )
    thread = julie.post(
        f"/api/threads/task/{task['id']}/attachments",
        files={"file": ("pj.txt", EICAR, "text/plain")},
    )
    assert thread.status_code == 422, thread.text
    # Journal de l'organisation : une entrée par refus, avec la signature
    from app.models import ActivityLog

    with db() as s:
        entries = s.query(ActivityLog).filter(ActivityLog.action == "antivirus").all()
    assert len(entries) == 3 and all(SIGNATURE in e.summary for e in entries)
    assert {e.author for e in entries} == {"Julie Bernard"}


def test_unreachable_service_refuses_upload(as_user, settings, storage, clamd):
    enable(as_user, settings, clamd.port)
    clamd.close()
    settings.clamav_port = free_port()
    julie = as_user("Julie Bernard")
    sent = up(julie, project(julie))
    assert sent.status_code == 503 and "Réessayez" in sent.json()["detail"]


def test_external_share_upload_is_scanned(as_user, settings, storage, clamd):
    enable(as_user, settings, clamd.port)
    julie = as_user("Julie Bernard")
    pid = project(julie)
    made = julie.post(f"/api/projects/{pid}/folders", json={"name": "Dépôt"}).json()
    folder = next(f["id"] for f in made["folders"] if f["name"] == "Dépôt")
    shared = julie.post(
        f"/api/folders/{folder}/shares",
        json={"email": "chef@titulaire.fr", "name": "Titulaire", "days": 7, "can_upload": True},
    )
    token = shared.json()["link"].split("/partage/")[1]
    ext = TestClient(app)
    code = ext.post(f"/api/public/share/{token}/code").json()["code"]
    assert ext.post(f"/api/public/share/{token}/verify", json={"code": code}).status_code == 200
    bad = ext.post(
        f"/api/public/share/{token}/files", files={"file": ("offre.pdf", EICAR, "application/pdf")}
    )
    assert bad.status_code == 422 and "antivirus" in bad.json()["detail"]
    good = ext.post(
        f"/api/public/share/{token}/files", files={"file": ("offre.pdf", PDF, "application/pdf")}
    )
    assert good.status_code == 201, good.text
    listing = julie.get(f"/api/projects/{pid}/files").json()["files"]
    assert [f["filename"] for f in listing if f["folder_id"] == folder] == ["offre.pdf"]
    accesses = julie.get(f"/api/folders/{folder}/shares").json()[0]["accesses"]
    assert {"refused", "upload"} <= {a["action"] for a in accesses}
    assert named(julie, "Messagerie et agendas")["id"] == pid
