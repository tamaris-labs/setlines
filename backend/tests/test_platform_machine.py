"""Surveillance de la machine (lot RG, rc.18) : la console lit le relevé écrit par
releve-machine.sh, sans jamais accéder à Docker ni au système."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

#: Relevé réel produit par deploy/ovh/releve-machine.sh (conteneurs simulés)
SAMPLE = json.loads((Path(__file__).parent / "fixtures" / "machine.json").read_text("utf-8"))


def _write(folder: Path, data, minutes_ago: int = 0) -> None:
    if isinstance(data, dict):
        when = datetime.now(UTC) - timedelta(minutes=minutes_ago)
        data = json.dumps({**data, "date": when.strftime("%Y-%m-%dT%H:%M:%SZ")})
    (folder / "machine.json").write_text(data, encoding="utf-8")


def test_machine_is_for_operators_only(as_user, settings, tmp_path):
    settings.platform_admins = "operateur@exemple.fr"
    settings.backup_state_dir = str(tmp_path)
    _write(tmp_path, SAMPLE)
    for name in ("Sophie Garnier", "Julie Bernard", "Karim Benali"):
        assert as_user(name).get("/api/platform/machine").status_code == 404


def test_machine_absent_when_not_installed(operator, settings, tmp_path):
    settings.backup_state_dir = ""
    assert operator.get("/api/platform/machine").json()["status"] == "absent"
    settings.backup_state_dir = str(tmp_path)  # dossier monté, relevé pas encore installé
    out = operator.get("/api/platform/machine").json()
    assert out["status"] == "absent" and out["unreadable"] is False and out["instances"] == []


def test_machine_reads_a_fresh_state(operator, settings, tmp_path):
    settings.backup_state_dir = str(tmp_path)
    _write(tmp_path, SAMPLE)
    out = operator.get("/api/platform/machine").json()
    assert out["status"] == "ok" and out["age_s"] < 60
    assert out["host"]["mem_total"] > 0 and out["host"]["cores"] >= 1
    assert "boot_id" not in out["host"]  # inutile à l'interface
    roles = {i["name"]: i["role"] for i in out["instances"]}
    assert roles == {"frontal": "frontal", "demo": "instance", "essai": "instance"}
    essai = next(i for i in out["instances"] if i["name"] == "essai")
    assert essai["domain"] == "essai.setlines.fr"
    assert {c["service"] for c in essai["containers"]} == {"api", "db", "web"}
    assert {n["id"] for n in out["network"]} == {"dns", "ia", "smtp"}
    kinds = {i["kind"] for i in out["interruptions"]}
    assert {"reboot", "restart", "stopped", "network"} <= kinds
    assert all(i["duration_s"] >= 0 for i in out["interruptions"])


def test_machine_late_when_the_state_is_old(operator, settings, tmp_path):
    settings.backup_state_dir = str(tmp_path)
    _write(tmp_path, SAMPLE, minutes_ago=20)
    out = operator.get("/api/platform/machine").json()
    assert out["status"] == "late" and out["age_s"] >= 20 * 60 - 5
    assert out["instances"]  # le dernier état connu reste affiché


def test_machine_corrupted_file_never_breaks_the_console(operator, settings, tmp_path):
    settings.backup_state_dir = str(tmp_path)
    broken = {**SAMPLE, "instances": [{"name": "essai", "containers": [{"state": 3}]}]}
    for data in ("pas du json", "[]", '{"date": "pas une date"}', "{}", broken):
        _write(tmp_path, data)
        response = operator.get("/api/platform/machine")
        assert response.status_code == 200
        out = response.json()
        assert out["status"] == "absent" and out["unreadable"] is True
