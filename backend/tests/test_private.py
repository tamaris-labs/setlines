"""Fonctions du privé (lot PB, rc.20) : entités, projet client (CA et marge), temps facturable,
devise, modèles de projet privés. Les montants suivent les mêmes droits que le budget."""

from datetime import timedelta

from test_rights import flat, named
from test_timesheet import last_weekday, org_today


def test_sector_currency_and_entity_label(client):
    assert client.get("/api/meta").json()["unit_label"] == "Direction"
    assert client.get("/api/auth/me").json()["currency"] == "EUR"
    out = client.put("/api/admin/sector", json={"sector": "private", "currency": "CHF"})
    assert out.status_code == 200 and out.json()["currency"] == "CHF"
    meta = client.get("/api/meta").json()
    assert meta["unit_label"] == "Entité" and meta["currency"] == "CHF"
    me = client.get("/api/auth/me").json()
    assert me["sector"] == "private" and me["currency"] == "CHF"
    bad = client.put("/api/admin/sector", json={"sector": "private", "currency": "XYZ"})
    assert bad.status_code == 422


def test_entities_are_org_units_with_a_kind(client):
    made = client.post(
        "/api/admin/setup/org_units", json={"name": "Filiale Sud", "kind": "subsidiary"}
    )
    assert made.status_code in (200, 201), made.text
    unit = next(
        u for u in client.get("/api/admin/setup").json()["org_units"] if u["name"] == "Filiale Sud"
    )
    assert unit["kind"] == "subsidiary"
    child = client.post(
        "/api/admin/setup/org_units",
        json={"name": "BU Énergie", "kind": "business_unit", "parent_id": unit["id"]},
    )
    assert child.status_code in (200, 201), child.text
    refused = client.post("/api/admin/setup/org_units", json={"name": "X", "kind": "secte"})
    assert refused.status_code == 422


def test_client_project_amounts_follow_budget_rights(client, as_user):
    pid = named(client, "Messagerie et agendas")["id"]
    body = {
        "client_name": "  Client industriel  ",
        "contract_ref": "CT-2027-014",
        "revenue_planned": 180000,
        "revenue_actual": 60000,
        "margin_planned": 36000,
        "margin_actual": -4000,
    }
    done = client.patch(f"/api/projects/{pid}", json=body)
    assert done.status_code == 200, done.text
    got = done.json()
    assert got["client_name"] == "Client industriel" and got["margin_actual"] == -4000
    summary = client.get("/api/portfolio/summary").json()
    assert summary["client_projects"] == 1 and summary["revenue_planned"] == 180000
    # Lecture sans montants : client visible, montants vides, totaux vides
    nadia = as_user("Nadia Haddad")
    seen = next(p for p in flat(nadia.get("/api/projects").json()) if p["id"] == pid)
    assert seen["client_name"] == "Client industriel" and seen["revenue_planned"] is None
    assert nadia.get("/api/portfolio/summary").json()["revenue_planned"] is None
    # Prestataire : aucun montant, et pas de modification
    karim = as_user("Karim Benali")
    assert karim.get(f"/api/projects/{pid}").json()["margin_planned"] is None
    assert karim.patch(f"/api/projects/{pid}", json={"revenue_actual": 1}).status_code == 403


def test_billable_time_defaults_on_a_client_project_and_exports(client):
    pid = named(client, "Messagerie et agendas")["id"]
    client.patch(f"/api/projects/{pid}", json={"client_name": "Client industriel"})
    plan = client.get(f"/api/projects/{pid}/plan").json()
    task = next(t for t in plan["tasks"] if t["kind"] == "task")
    today = last_weekday().isoformat()  # un jour ouvré : le week-end se refuse (0.5.1)
    logged = client.put("/api/time", json={"task_id": task["id"], "day": today, "half_days": 1})
    assert logged.status_code == 200, logged.text
    assert logged.json()["client_project"] is True and logged.json()["mine"][-1]["billable"]
    off = {"task_id": task["id"], "day": today, "half_days": 1, "billable": False}
    assert client.put("/api/time", json=off).json()["mine"][-1]["billable"] is False
    client.put("/api/time", json={**off, "billable": True})
    assert client.get(f"/api/projects/{pid}/time").json()["billable_days"] == 0.5
    csv = client.get(f"/api/projects/{pid}/time.csv", params={"billable": "true"})
    assert csv.status_code == 200 and "text/csv" in csv.headers["content-type"]
    lines = csv.text.lstrip("﻿").strip().splitlines()
    assert lines[0].startswith("Date;Personne;Tâche") and len(lines) == 2 and ";oui;" in lines[1]
    # En anglais, en-têtes, oui/non et décimales suivent la langue (1.0.6, constat 1.0.3)
    english = client.get(
        f"/api/projects/{pid}/time.csv",
        params={"billable": "true"},
        headers={"X-Setline-Lang": "en"},
    )
    rows = english.text.lstrip("\ufeff").strip().splitlines()
    # Type du temps (1.1.8) en dernière colonne : les colonnes d'avant gardent leur position
    assert rows[0] == "Date;Person;Task;Days;Billable;Comment;Type"
    assert rows[1].split(";")[3:] == ["0.5", "yes", "", "normal"]
    assert 'filename="billable-time.csv"' in english.headers["content-disposition"]


def test_time_export_gives_the_kind_of_a_weekend_intervention(client):
    """Colonne « Type » (1.1.8) : un samedi saisi en astreinte se lit « astreinte » (« on-call » en
    anglais) dans la dernière colonne, après le commentaire."""
    pid = named(client, "Messagerie et agendas")["id"]
    plan = client.get(f"/api/projects/{pid}/plan").json()
    task = next(t for t in plan["tasks"] if t["kind"] == "task")
    today = org_today()
    saturday = today - timedelta(days=(today.weekday() - 5) % 7 or 7)
    entry = {"task_id": task["id"], "day": saturday.isoformat(), "half_days": 1}
    logged = client.put("/api/time", json={**entry, "kind": "on_call", "comment": "bascule"})
    assert logged.status_code == 200, logged.text
    for lang, label in (("fr", "astreinte"), ("en", "on-call")):
        csv = client.get(f"/api/projects/{pid}/time.csv", headers={"X-Setline-Lang": lang})
        rows = [r.split(";") for r in csv.text.lstrip("\ufeff").strip().splitlines()]
        assert len(rows[0]) == 7 and rows[0][5] in ("Commentaire", "Comment")
        line = next(r for r in rows[1:] if r[0] == saturday.isoformat())
        assert line[5:] == ["bascule", label]


def test_private_templates_come_first_in_the_private_sector(client):
    public = [t["id"] for t in client.get("/api/templates").json()]
    assert "travaux" in public and "projet-client" not in public
    client.put("/api/admin/sector", json={"sector": "private"})
    private = [t["id"] for t in client.get("/api/templates").json()]
    assert private[:4] == ["projet-client", "chantier", "r-et-d", "transformation"]
    assert "travaux" not in private
