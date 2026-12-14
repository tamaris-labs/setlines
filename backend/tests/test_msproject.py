"""Import d'un planning MS Project (XML) : lecture, puis import complet par l'API."""

import io
import json
from datetime import date
from pathlib import Path

import pytest

from app.planning.importer import ImportError_, read_table
from app.planning.msproject import read_msproject

FIXTURE = (Path(__file__).parent / "fixtures" / "planning-msproject.xml").read_bytes()


def test_reads_tasks_levels_links_and_resources():
    table = read_table(FIXTURE, "Déploiement du Wi-Fi.xml")
    assert table.sheet == "Déploiement du Wi-Fi"
    rows = {r[2]: r for r in table.rows}
    # Le récapitulatif du projet (niveau 0) et la tâche désactivée sont écartés
    assert "Déploiement du Wi-Fi" not in rows and "Tâche désactivée" not in rows
    assert len(table.rows) == 8 and table.row_numbers == [1, 2, 3, 4, 5, 6, 7, 8]
    releve = rows["Relevé des bâtiments"]
    assert releve[1] == 2 and releve[3] == date(2027, 3, 1) and releve[4] == date(2027, 3, 12)
    assert releve[5] == 10  # 70 h à 7 h par jour (MinutesPerDay = 420)
    assert releve[6] == 100
    assert rows["Études validées"][7] == "oui" and rows["Études validées"][5] == 0
    # Liens : fin-début, début-début avec décalage (LinkLag en dixièmes de minute)
    assert rows["Étude de couverture radio"][8] == "2FS"
    assert rows["Pose des bornes"][8] == "5FS+6"  # 25200 / 10 / 420 = 6 jours
    assert rows["Recette"][8] == "7SS+10"
    assert rows["Pose des bornes"][9] == "Hexa Réseaux" and rows["Recette"][9] == "Thomas Roux"


def test_refusals_are_explained():
    with pytest.raises(ImportError_, match="Enregistrer sous"):
        read_table(b"\xd0\xcf\x11\xe0binaire", "planning.mpp")
    with pytest.raises(ImportError_, match="pas un planning MS Project"):
        read_msproject(b"<?xml version='1.0'?><feed></feed>")
    bomb = b'<?xml version="1.0"?><!DOCTYPE p [<!ENTITY a "aaaa">]><Project>&a;</Project>'
    with pytest.raises(ImportError_, match="DOCTYPE"):
        read_msproject(bomb)
    with pytest.raises(ImportError_, match="illisible"):
        read_msproject(b"<?xml version='1.0'?><Project")
    empty = b'<?xml version="1.0"?><Project xmlns="http://schemas.microsoft.com/project"/>'
    with pytest.raises(ImportError_, match="aucune tâche"):
        read_msproject(empty)


def test_import_an_ms_project_plan(client):
    preview = client.post(
        "/api/import/preview",
        files={"file": ("Déploiement du Wi-Fi.xml", io.BytesIO(FIXTURE))},
    )
    assert preview.status_code == 200, preview.text
    p = preview.json()
    assert p["row_count"] == 8
    # Toutes les colonnes sont reconnues d'emblée
    assert set(p["mapping"]) >= {
        "id",
        "level",
        "name",
        "start",
        "end",
        "duration",
        "progress",
        "milestone",
        "predecessors",
        "owner",
    }
    portfolio = client.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    result = client.post(
        "/api/import",
        files={"file": ("Déploiement du Wi-Fi.xml", io.BytesIO(FIXTURE))},
        data={
            "mapping": json.dumps(p["mapping"]),
            "target": json.dumps(
                {"project": {"name": "Déploiement du Wi-Fi", "portfolio_id": portfolio}}
            ),
        },
    )
    assert result.status_code == 201, result.text
    report = result.json()
    assert report["phases"] == 2 and report["milestones"] == 1 and report["imported"] == 5
    assert report["rejected"] == []
    # Le regroupement de niveau 2 est retiré, sa tâche rejoint la phase (Setlines : phases → tâches)
    assert any("regroupement" in c["note"] for c in report["corrected"])
    plan = client.get(f"/api/projects/{report['project_id']}/plan").json()
    tasks = {t["name"]: t for t in plan["tasks"]}
    assert tasks["Études"]["kind"] == "phase" and tasks["Études validées"]["kind"] == "milestone"
    assert tasks["Recette"]["owner"] == "Thomas Roux"
    assert tasks["Relevé des bâtiments"]["progress"] == 100
    links = {
        (d["predecessor_id"], d["successor_id"]): (d["link_type"], d["lag_days"])
        for d in plan["dependencies"]
    }
    # Début-début +10 j gardé tel quel (0.4.0) : la recette garde ses dates du fichier
    assert links[(tasks["Pose des bornes"]["id"], tasks["Recette"]["id"])] == ("SS", 10)
    assert tasks["Recette"]["start_date"] == "2027-04-19"
    assert not any("converti" in c["note"] for c in report["corrected"])
    # Le jalon garde le jour de fin de sa tâche, comme dans MS Project
    assert tasks["Études validées"]["start_date"] == "2027-03-26"
    assert not any("décalée" in c["note"] for c in report["corrected"])


def _import(client, content: bytes, name: str) -> dict:
    preview = client.post(
        "/api/import/preview", files={"file": (f"{name}.xml", io.BytesIO(content))}
    )
    assert preview.status_code == 200, preview.text
    portfolio = client.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    result = client.post(
        "/api/import",
        files={"file": (f"{name}.xml", io.BytesIO(content))},
        data={
            "mapping": json.dumps(preview.json()["mapping"]),
            "target": json.dumps({"project": {"name": name, "portfolio_id": portfolio}}),
        },
    )
    assert result.status_code == 201, result.text
    return client.get(f"/api/projects/{result.json()['project_id']}/plan").json()


def _shape(plan: dict) -> tuple:
    """Ce qu'un aller-retour doit garder : éléments, dates, avancement, dates réelles, liens."""
    by_id = {t["id"]: t for t in plan["tasks"]}
    items = sorted(
        (
            t["name"],
            t["kind"],
            by_id[t["parent_id"]]["name"] if t["parent_id"] else None,
            t["start_date"],
            t["end_date"],
            t["progress"],
            t["actual_start"],
            t["actual_end"],
            t["owner"],
        )
        for t in plan["tasks"]
    )
    links = sorted(
        (
            by_id[d["predecessor_id"]]["name"],
            by_id[d["successor_id"]]["name"],
            d["link_type"],
            d["lag_days"],
        )
        for d in plan["dependencies"]
    )
    return items, links


def test_export_then_reimport_keeps_the_plan(client):
    """Aller-retour (0.4.0) : import, export, import ; le second planning est le premier."""
    first = _import(client, FIXTURE, "Aller")
    # Une date réelle et un lien fin-fin, pour que l'aller-retour les porte aussi
    tasks = {t["name"]: t for t in first["tasks"]}
    releve, recette = tasks["Relevé des bâtiments"], tasks["Recette"]
    changes = {
        "updates": [{"id": releve["id"], "actual_start": "2027-03-02", "actual_end": "2027-03-12"}],
        "add_dependencies": [
            {
                "predecessor_id": releve["id"],
                "successor_id": recette["id"],
                "link_type": "FF",
                "lag_days": 2,
            }
        ],
        "remove_dependencies": [],
    }
    saved = client.post(f"/api/projects/{first['project_id']}/plan", json=changes)
    assert saved.status_code == 200, saved.text
    first = client.get(f"/api/projects/{first['project_id']}/plan").json()

    exported = client.get(f"/api/projects/{first['project_id']}/plan.xml")
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("application/xml")
    assert "planning-aller-" in exported.headers["content-disposition"]
    content = exported.content
    assert b"<Type>0</Type>" in content and b"<Type>3</Type>" in content  # fin-fin, début-début
    assert b"<ActualStart>2027-03-02T08:00:00</ActualStart>" in content
    assert b"<Exception>" in content  # lundi de Pâques 2027, chômé
    assert b"Cost" not in content and b"Budget" not in content

    second = _import(client, content, "Retour")
    assert _shape(second) == _shape(first)
    entries = client.get(f"/api/projects/{first['project_id']}/activity").json()
    assert entries[0]["summary"] == "Planning exporté pour MS Project"
