"""Antivirus du serveur réglable depuis la console (rc.20, #159) : la console écrit une demande,
le serveur (deploy/ovh/antivirus.sh) l'applique et écrit l'état ; aucun accès à Docker."""

import json
from pathlib import Path

from sqlalchemy import select
from test_platform_machine import SAMPLE, _write

from app.models import LoginEvent, Tenant


def _state(folder: Path, **data) -> None:
    (folder / "etat.json").write_text(json.dumps(data), encoding="utf-8")


def test_not_managed_by_default(operator, settings):
    settings.antivirus_dir = ""
    out = operator.get("/api/platform/antivirus").json()
    assert out["managed"] is False and out["state"] == "inconnu"
    refused = operator.post("/api/platform/antivirus", json={"action": "marche"})
    assert refused.status_code == 409 and "console" in refused.json()["detail"]


def test_start_writes_a_request_for_the_server(operator, settings, tmp_path):
    settings.antivirus_dir = str(tmp_path)
    _state(tmp_path, state="arret", date="2026-11-03T14:00:00Z")
    out = operator.post("/api/platform/antivirus", json={"action": "marche"})
    assert out.status_code == 200, out.text
    assert out.json()["pending"] == "marche" and out.json()["state"] == "arret"
    request = json.loads((tmp_path / "demande.json").read_text("utf-8"))
    assert request["action"] == "marche" and request["by"] == "Équipe Setlines"
    # Une seule demande à la fois
    again = operator.post("/api/platform/antivirus", json={"action": "arret"})
    assert again.status_code == 409 and "en cours" in again.json()["detail"]
    history = operator.get("/api/platform/antivirus").json()["history"]
    assert [e["action"] for e in history] == ["marche"]


def test_available_to_organisations_only_when_running(as_user, settings, tmp_path):
    settings.clamav_host, settings.antivirus_dir = "clamav", str(tmp_path)
    admin = as_user("Sophie Garnier")
    _state(tmp_path, state="arret")
    assert admin.get("/api/admin/antivirus").json()["available"] is False
    refused = admin.put("/api/admin/antivirus", json={"enabled": True})
    assert refused.status_code == 409 and "pas disponible" in refused.json()["detail"]
    _state(tmp_path, state="demarrage")
    assert admin.get("/api/admin/antivirus").json()["available"] is False
    (tmp_path / "etat.json").write_text("pas du json", encoding="utf-8")
    assert admin.get("/api/admin/antivirus").json()["available"] is False
    settings.clamav_port = 1  # injoignable : seul compte l'état « marche »
    _state(tmp_path, state="marche", signatures_chargees="28173", signatures_volume="28173")
    assert admin.get("/api/admin/antivirus").json()["available"] is True


def test_stop_needs_confirmation_when_an_organisation_uses_it(operator, settings, tmp_path, db):
    settings.antivirus_dir = str(tmp_path)
    _state(tmp_path, state="marche", signatures_chargees="28173", signatures_volume="28172")
    with db() as s:
        tenant = s.scalar(select(Tenant).where(Tenant.name.not_like("Setlines%")))
        tenant.file_scan, tenant_id = True, tenant.id
        s.commit()
    view = operator.get("/api/platform/antivirus").json()
    assert view["organisations_enabled"] == 1 and view["up_to_date"] is False
    refused = operator.post("/api/platform/antivirus", json={"action": "arret"})
    assert refused.status_code == 409 and "Confirmez" in refused.json()["detail"]
    assert not (tmp_path / "demande.json").exists()
    done = operator.post("/api/platform/antivirus", json={"action": "arret", "confirm": True})
    assert done.status_code == 200 and done.json()["pending"] == "arret"
    with db() as s:
        logged = s.scalars(
            select(LoginEvent).where(
                LoginEvent.tenant_id == tenant_id, LoginEvent.kind == "platform"
            )
        ).all()
    assert any("Antivirus du serveur arrêté" in (e.detail or "") for e in logged)


def test_low_memory_warns_before_starting(operator, settings, tmp_path):
    folder = tmp_path / "antivirus"
    folder.mkdir()
    settings.antivirus_dir, settings.backup_state_dir = str(folder), str(tmp_path)
    _state(folder, state="arret")
    low = json.loads(json.dumps(SAMPLE))
    low["host"]["mem_available"] = 900 * 1024 * 1024
    _write(tmp_path, low)
    view = operator.get("/api/platform/antivirus").json()
    assert view["low_memory"] is True and view["mem_available"] == 900 * 1024 * 1024
    refused = operator.post("/api/platform/antivirus", json={"action": "marche"})
    assert refused.status_code == 409 and "Mémoire" in refused.json()["detail"]
    ok = operator.post("/api/platform/antivirus", json={"action": "marche", "confirm": True})
    assert ok.status_code == 200


def test_unreadable_state_never_breaks_the_console(operator, settings, tmp_path):
    settings.antivirus_dir = str(tmp_path)
    for text in ("pas du json", "[]", '{"state": "volé", "date": "pas une date"}'):
        (tmp_path / "etat.json").write_text(text, encoding="utf-8")
        out = operator.get("/api/platform/antivirus")
        assert out.status_code == 200 and out.json()["state"] == "inconnu"
