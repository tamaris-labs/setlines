"""Plan pluriannuel : étages, préprojets, budget par exercice, confiance, période."""

from datetime import date

from test_rights import flat


def plan(client):
    response = client.get("/api/plan")
    assert response.status_code == 200, response.text
    return response.json()


def by_name(view):
    return {p["name"]: p for p in flat(view["projects"])}


def test_default_plan_follows_the_sector(client):
    view = plan(client)
    y = date.today().year
    assert view["plan"]["name"] == f"Plan de mandat {y}-{y + 5}"
    assert view["plan"]["default"] and view["can_configure"]
    client.put("/api/admin/sector", json={"sector": "private"})
    assert plan(client)["plan"]["name"] == f"Plan stratégique {y}-{y + 3}"
    client.put("/api/admin/sector", json={"sector": "public"})


def test_tiers_details_and_preprojects(client):
    view = plan(client)
    rows = by_name(view)
    assert rows["Portail citoyen"]["plan_tier"] == "flagship"
    # Le programme porte la place au plan ; le fil rouge en est un projet (#389)
    assert rows["Autonomie numérique"]["plan_tier"] == "structural"
    assert rows["Toiture du gymnase"]["plan_tier"] is None
    detail = view["details"][rows["Messagerie et agendas"]["id"]]
    assert detail["confidence"] in {"committed", "planned"}
    assert isinstance(detail["budget_by_year"], dict)
    pre = view["preprojects"]
    assert pre and all(p["status"] not in {"accepted", "rejected", "withdrawn"} for p in pre)
    assert any(p["start"] and p["start"] >= "2028-01-01" for p in pre)


def test_setting_the_tier_from_the_project(client, as_user):
    pid = by_name(plan(client))["Toiture du gymnase"]["id"]
    moved = client.patch(f"/api/projects/{pid}", json={"plan_tier": "flagship"})
    assert moved.status_code == 200 and moved.json()["plan_tier"] == "flagship"
    cleared = client.patch(f"/api/projects/{pid}", json={"plan_tier": None})
    assert cleared.json()["plan_tier"] is None
    # Un contributeur ne place pas un projet dans le plan
    thomas = as_user("Thomas Roux")
    m365 = by_name(plan(thomas))["Messagerie et agendas"]["id"]
    assert thomas.patch(f"/api/projects/{m365}", json={"plan_tier": None}).status_code == 403


def test_custom_period_and_validation(client):
    bad = client.put("/api/admin/plan", json={"name": "Plan", "start": "2030-01-01"})
    assert bad.status_code == 422
    back = client.put("/api/admin/plan", json={"start": "2030-01-01", "end": "2029-01-01"})
    assert back.status_code == 422
    ok = client.put(
        "/api/admin/plan",
        json={"name": "Plan de mandat 2026-2032", "start": "2026-03-01", "end": "2032-03-31"},
    )
    assert ok.status_code == 200 and not ok.json()["default"]
    assert plan(client)["plan"]["end"] == "2032-03-31"
    reset = client.put("/api/admin/plan", json={})
    assert reset.json()["default"]


def test_reader_sees_no_amounts_and_no_hidden_project(as_user):
    nadia = as_user("Nadia Haddad")
    view = plan(nadia)
    rows = by_name(view)
    assert "Portail citoyen" not in rows and "Requalification de l'avenue" not in rows
    assert all(d["budget_by_year"] is None for d in view["details"].values())
    assert not view["can_configure"]
