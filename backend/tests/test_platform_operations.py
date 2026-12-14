"""Exploitation depuis la console (rc.21.1, lot SD de #172) : sauvegarde, remise à zéro de la
démonstration, contrôle de la plateforme et alertes. La console dépose une demande, le serveur
(deploy/ovh/exploitation.sh) l'applique ; aucun accès à Docker ni au système."""

import json
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from test_console_audit import auditor  # noqa: F401  (fixture)

from app.main import app


def test_operations_are_for_operators_only(as_user, settings, tmp_path):
    settings.platform_admins = "operateur@exemple.fr"
    settings.operations_dir = str(tmp_path)
    for name in ("Sophie Garnier", "Julie Bernard", "Karim Benali", "Thomas Roux"):
        c = as_user(name)
        assert c.get("/api/platform/operations").status_code == 404, name
        assert c.post("/api/platform/operations", json={"action": "controle"}).status_code == 404
    assert TestClient(app).get("/api/platform/operations").status_code in (401, 404)
    assert not (tmp_path / "demande.json").exists()


def test_the_auditor_reads_but_requests_nothing(auditor, settings, tmp_path):  # noqa: F811
    c = auditor("totp")
    settings.operations_dir = str(tmp_path)
    assert c.get("/api/platform/operations").status_code == 200
    assert c.post("/api/platform/operations", json={"action": "sauvegarde"}).status_code == 403
    assert not (tmp_path / "demande.json").exists()


def test_not_managed_without_the_shared_folder(operator, settings):
    settings.operations_dir = ""
    assert operator.get("/api/platform/operations").json()["managed"] is False
    refused = operator.post("/api/platform/operations", json={"action": "sauvegarde"})
    assert refused.status_code == 409


def test_a_backup_request_is_written_then_read_back(operator, settings, tmp_path):
    settings.operations_dir = str(tmp_path)
    out = operator.post("/api/platform/operations", json={"action": "sauvegarde"})
    assert out.status_code == 200, out.text
    assert out.json()["pending"] == "sauvegarde" and out.json()["stuck"] is False
    request = json.loads((tmp_path / "demande.json").read_text("utf-8"))
    assert request["action"] == "sauvegarde" and request["by"] == "Équipe Setlines"
    again = operator.post("/api/platform/operations", json={"action": "controle"})
    assert again.status_code == 409 and "en cours" in again.json()["detail"]
    # Le serveur l'applique et écrit le résultat
    (tmp_path / "demande.json").unlink()
    result = {
        "action": "sauvegarde",
        "ok": True,
        "message": "Sauvegarde faite",
        "details": {"name": "setline-20261103-2300.tar.enc", "size_bytes": 1048576},
        "date": "2026-11-03T22:41:00Z",
        "by": "Équipe Setlines",
    }
    (tmp_path / "resultats.json").write_text(json.dumps({"sauvegarde": result}), "utf-8")
    (tmp_path / "historique.jsonl").write_text(json.dumps(result) + "\nillisible\n", "utf-8")
    view = operator.get("/api/platform/operations").json()
    assert view["pending"] is None
    assert view["results"]["sauvegarde"]["details"]["size_bytes"] == 1048576
    assert [h["action"] for h in view["history"]] == ["sauvegarde"]


def test_a_request_the_server_does_not_take_is_flagged(operator, settings, tmp_path):
    settings.operations_dir = str(tmp_path)
    old = (datetime.now(UTC) - timedelta(minutes=10)).isoformat()
    (tmp_path / "demande.json").write_text(json.dumps({"action": "controle", "at": old}), "utf-8")
    view = operator.get("/api/platform/operations").json()
    assert view["pending"] == "controle" and view["stuck"] is True


def test_resetting_the_demo_needs_a_confirmation(operator, settings, tmp_path):
    settings.operations_dir = str(tmp_path)
    refused = operator.post("/api/platform/operations", json={"action": "remise-demo"})
    assert refused.status_code == 409 and "Confirmez" in refused.json()["detail"]
    assert not (tmp_path / "demande.json").exists()
    ok = operator.post("/api/platform/operations", json={"action": "remise-demo", "confirm": True})
    assert ok.status_code == 200 and ok.json()["pending"] == "remise-demo"


def test_the_control_card_reads_versions_schema_antivirus_and_verification(
    operator, settings, tmp_path
):
    settings.operations_dir = str(tmp_path)
    (tmp_path / "controle.json").write_text(
        json.dumps(
            {
                "date": "2026-11-03T22:40:00Z",
                "instances": [
                    {"name": "demo", "version": "0.1.0-rc.21", "build": "abc", "schema": "0042"},
                    {"name": "essai", "version": "0.1.0-rc.21", "build": "abc", "schema": "0042"},
                ],
                "antivirus": {"voulu": "arret", "etat": {"state": "arret"}},
                "machine_date": "2026-11-03T22:39:00Z",
            }
        ),
        "utf-8",
    )
    (tmp_path / "verification.json").write_text(
        json.dumps(
            {
                "date": "2026-11-03T22:40:00Z",
                "lines": ["ok   disque : 40 % utilisés", "KO   essai : aucune sauvegarde"],
                "problems": ["KO   essai : aucune sauvegarde"],
            }
        ),
        "utf-8",
    )
    control = operator.get("/api/platform/operations").json()["control"]
    assert [i["schema"] for i in control["instances"]] == ["0042", "0042"]
    assert control["antivirus_wanted"] == "arret" and control["antivirus_state"] == "arret"
    assert control["problems"] == ["KO   essai : aucune sauvegarde"]
    (tmp_path / "controle.json").write_text("pas du json", "utf-8")
    assert operator.get("/api/platform/operations").json()["control"]["instances"] == []
