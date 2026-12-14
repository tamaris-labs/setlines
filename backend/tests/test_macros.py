"""Refus des fichiers à macros au dépôt (0.2.6, S3) : détection par le contenu, réglage de
l'organisation désactivé par défaut, refus consigné au journal."""

import io
import zipfile

import pytest
from test_files import PDF, project, up

from app.organisation.macros import OLE_MAGIC, reason_of


def zipped(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, content in entries.items():
            z.writestr(name, content)
    return buffer.getvalue()


PLAIN_DOCX = zipped(
    {
        "[Content_Types].xml": b'<Types><Override ContentType="application/vnd.openxmlformats-'
        b'officedocument.wordprocessingml.document.main+xml"/></Types>',
        "word/document.xml": b"<w:document>VBA et Macros dans le texte</w:document>",
    }
)
MACRO_DOCX = zipped(
    {
        "[Content_Types].xml": b"<Types/>",
        "word/document.xml": b"<w:document/>",
        "word/vbaProject.bin": b"\x00",
    }
)
MACRO_ODT = zipped({"mimetype": b"application/vnd.oasis.opendocument.text", "Basic/x.xml": b""})
OLE_WITH_VBA = OLE_MAGIC + b"\x00" * 100 + "_VBA_PROJECT\0".encode("utf-16-le") + b"\x00" * 50
OLE_PLAIN = (
    OLE_MAGIC + b"\x00" * 100 + "WordDocument\0".encode("utf-16-le") + "VBA ".encode("utf-16-le")
)


def test_detection_by_content():
    assert reason_of("lettre.docx", PLAIN_DOCX) is None
    assert reason_of("lettre.docx", MACRO_DOCX) == "projet de macros VBA"
    enabled = zipped({"[Content_Types].xml": b"application/vnd.ms-word.document.macroEnabled"})
    assert reason_of("lettre.docx", enabled) == "document Office à macros"
    assert reason_of("note.odt", MACRO_ODT) == "macros OpenDocument"
    assert reason_of("ancien.doc", OLE_WITH_VBA) == "macros VBA"
    assert reason_of("ancien.doc", OLE_PLAIN) is None
    assert reason_of("lot.zip", zipped({"budget.xlsm": b"x"})).startswith("fichier à macros")
    assert reason_of("lot.zip", zipped({"dossier/lettre.docx": MACRO_DOCX})) is not None
    assert reason_of("lot.zip", zipped({"note.txt": b"x"})) is None
    assert reason_of("note.pdf", PDF) is None
    assert reason_of("faux.docx", b"PK pas une archive") is None


@pytest.fixture()
def storage(settings, tmp_path):
    settings.storage_dir = str(tmp_path)
    settings.attachment_max_mb = 1
    return tmp_path


def test_off_by_default_then_refused_and_logged(as_user, storage, db):
    julie = as_user("Julie Bernard")
    pid = project(julie)
    assert up(julie, pid, name="avec-macros.docx", data=MACRO_DOCX).status_code == 201
    admin = as_user("Sophie Garnier")
    assert admin.get("/api/admin/security").json()["macro_files_refused"] is False
    on = admin.put("/api/admin/security/macro-files", json={"enabled": True})
    assert on.status_code == 200
    assert admin.get("/api/admin/security").json()["macro_files_refused"] is True
    julie = as_user("Julie Bernard")
    refused = up(julie, pid, name="encore.docx", data=MACRO_DOCX)
    assert refused.status_code == 422 and "macros" in refused.json()["detail"]
    assert up(julie, pid, name="propre.docx", data=PLAIN_DOCX).status_code == 201
    # Document d'un fil d'échanges : contrôlé aussi
    task = next(
        t for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"
    )
    thread = julie.post(
        f"/api/threads/task/{task['id']}/attachments",
        files={"file": ("pj.odt", MACRO_ODT, "application/octet-stream")},
    )
    assert thread.status_code == 422, thread.text
    from app.models import ActivityLog

    with db() as s:
        entries = s.query(ActivityLog).filter(ActivityLog.action == "macros").all()
        logged = s.query(ActivityLog).filter(ActivityLog.action == "settings").all()
    assert len(entries) == 2 and {e.author for e in entries} == {"Julie Bernard"}
    assert any("macros" in e.summary for e in logged)
    admin = as_user("Sophie Garnier")
    off = admin.put("/api/admin/security/macro-files", json={"enabled": False})
    assert off.status_code == 200
    julie = as_user("Julie Bernard")
    assert up(julie, pid, name="de-nouveau.docx", data=MACRO_DOCX).status_code == 201
