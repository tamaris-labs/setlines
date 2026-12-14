"""Réversibilité et données personnelles : export complet, export et effacement d'une personne."""

import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.main import app


@pytest.fixture()
def storage(settings, tmp_path):
    settings.storage_dir = str(tmp_path)
    return tmp_path


def archive(response) -> zipfile.ZipFile:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/zip"
    assert "attachment" in response.headers["content-disposition"]
    return zipfile.ZipFile(io.BytesIO(response.content))


def flat(projects):
    out = []
    for p in projects:
        out += [p, *flat(p["children"])]
    return out


def walk(value):
    """Toutes les clés d'un JSON, à toute profondeur."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from walk(v)
    elif isinstance(value, list):
        for v in value:
            yield from walk(v)


def test_full_export_of_an_organisation(client, storage):
    m365 = next(
        p["id"]
        for p in flat(client.get("/api/projects").json())
        if p["name"].startswith("Messagerie et")
    )
    client.post(
        f"/api/threads/project/{m365}/attachments",
        files={"file": ("Note de cadrage.pdf", b"%PDF-1.4 cadrage", "application/pdf")},
    )
    response = client.get("/api/admin/export")
    assert "setlines-commune-de-demonstration-" in response.headers["content-disposition"]
    z = archive(response)
    names = z.namelist()
    assert {"LISEZMOI.txt", "donnees.json", "setline.xlsx"} <= set(names)
    data = json.loads(z.read("donnees.json"))
    assert data["format"] == "setline-export" and data["organisation"]["name"]
    tables = data["tables"]
    assert len(tables["project"]) == len(flat(client.get("/api/projects").json()))
    assert tables["task"] and tables["budget_line"] and tables["comment"] and tables["meeting"]
    assert tables["meeting_note"]  # tables rattachées sans tenant_id, par leur parent
    # Jamais de secret
    keys = set(walk(tables))
    assert not [k for k in keys if k.endswith("_enc") or k.endswith("_hash")]
    assert "login_token" not in tables and "user_session" not in tables
    # Le document déposé, avec son nom
    doc = [n for n in names if n.startswith("documents/")]
    assert len(doc) == 1 and doc[0].endswith("Note de cadrage.pdf")
    assert z.read(doc[0]) == b"%PDF-1.4 cadrage"
    # Le classeur se lit dans un tableur
    wb = load_workbook(io.BytesIO(z.read("setline.xlsx")), read_only=True)
    assert {"Sommaire", "Projets", "Tâches et jalons", "Budget"} <= set(wb.sheetnames)
    header = next(wb["Risques"].iter_rows(values_only=True))
    assert "projet (nom)" in header


def test_export_contains_only_the_organisation(client, settings, storage, operator):
    created = operator.post(
        "/api/platform/tenants",
        json={"name": "Autre commune", "admin_email": "dsi@autre.fr", "admin_name": "Ali Kader"},
    ).json()
    data = json.loads(archive(client.get("/api/admin/export")).read("donnees.json"))
    assert "dsi@autre.fr" not in {u["email"] for u in data["tables"]["app_user"]}
    assert all(m["tenant_id"] == data["organisation"]["id"] for m in data["tables"]["membership"])
    # L'opérateur exporte l'autre organisation pour la lui remettre
    other = archive(operator.get(f"/api/platform/tenants/{created['tenant']['id']}/export"))
    users = json.loads(other.read("donnees.json"))["tables"]["app_user"]
    assert [u["email"] for u in users] == ["dsi@autre.fr"]
    # … et l'organisation le lit dans son journal (audit RSSI du 12 novembre)
    import uuid

    from sqlalchemy import select

    from app.core.db import get_session
    from app.models import ActivityLog

    session = next(app.dependency_overrides[get_session]())
    logged = session.scalars(
        select(ActivityLog).where(ActivityLog.tenant_id == uuid.UUID(created["tenant"]["id"]))
    ).all()
    assert any("par l'opérateur de la plateforme" in e.summary for e in logged)


def test_everyone_downloads_their_own_data(as_user):
    thomas = as_user("Thomas Roux")
    out = thomas.get("/api/me/export")
    assert out.status_code == 200 and "json" in out.headers["content-type"]
    data = out.json()
    assert (data["format"], data["version"]) == ("setline-personal-data", 2)
    assert data["person"]["name"] == "Thomas Roux"
    found = data["data"]
    assert found["membership"] and found["team_member"]
    # Mentionné dans un échange de la démonstration
    assert any("Thomas Roux" in (c.get("body") or "") for c in found.get("comment", []))
    assert found["sessions"] and found["login_event"]
    # Rien sur une autre personne prise au hasard
    assert all("Karim Benali" not in json.dumps(r) for r in found.get("team_member", []))


def test_erasure_replaces_the_name_everywhere(as_user, db):
    from app.core.privacy import ERASED, collect

    phone = TestClient(app)
    people = {p["user"]["name"]: p["user"]["id"] for p in phone.get("/api/auth/personas").json()}
    phone.post("/api/auth/demo", json={"user_id": people["Thomas Roux"]})
    with db() as s:  # une trace imbriquée : le nom dans le « avant » d'un changement
        from sqlalchemy import select as sel

        from app.models import ActivityLog, Tenant

        t = s.scalars(sel(Tenant)).first()
        s.add(
            ActivityLog(
                tenant_id=t.id,
                action="task.update",
                summary="Responsable changé",
                before={"owner": "Thomas Roux", "suivi": {"par": ["Thomas Roux"]}},
                after={"owner": "Julie Bernard"},
                author="Julie Bernard",
            )
        )
        s.commit()
    sophie = as_user("Sophie Garnier")
    thomas = next(
        p for p in sophie.get("/api/admin/people").json() if p["user"]["name"] == "Thomas Roux"
    )
    url = f"/api/admin/people/{thomas['membership_id']}"
    exported = sophie.get(f"{url}/export")
    assert exported.status_code == 200 and exported.json()["person"]["name"] == "Thomas Roux"
    assert sophie.post(f"{url}/erase", json={"confirm_name": "Thomas"}).status_code == 422
    out = sophie.post(f"{url}/erase", json={"confirm_name": "Thomas Roux"})
    assert out.status_code == 200 and out.json()["rows_changed"] > 0
    assert phone.get("/api/projects").status_code == 401
    assert "Thomas Roux" not in {p["user"]["name"] for p in sophie.get("/api/admin/people").json()}
    with db() as s:
        from sqlalchemy import select

        from app.models import LoginEvent, Tenant, User

        tenant = s.scalars(select(Tenant)).first()
        data = collect(s, tenant.id)
        data.pop("login_event")  # conservé pour la sécurité, vérifié plus bas
        dump = json.dumps(data, ensure_ascii=False)
        assert "Thomas Roux" not in dump and people["Thomas Roux"] not in dump
        assert ERASED in dump
        assert s.scalar(select(User).where(User.name == "Thomas Roux")) is None
        # Le journal des connexions est conservé pour la sécurité, jusqu'à sa purge
        assert s.scalar(select(LoginEvent).where(LoginEvent.name == "Thomas Roux")) is not None


def test_erasure_guards(as_user):
    sophie = as_user("Sophie Garnier")
    people = sophie.get("/api/admin/people").json()
    me = next(p for p in people if p["user"]["name"] == "Sophie Garnier")
    out = sophie.post(
        f"/api/admin/people/{me['membership_id']}/erase", json={"confirm_name": "Sophie Garnier"}
    )
    assert out.status_code == 409


def test_register_of_retention(client):
    rows = client.get("/api/admin/privacy").json()
    assert any("Un an" in r["duration"] for r in rows)
    assert any("assistants IA" in r["data"] for r in rows)
