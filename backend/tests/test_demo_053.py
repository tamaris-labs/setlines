"""Démonstrations de la 0.5.3 : fil d'une demande et conformité à la Commune, conformité et
projet bloqué à la clôture dans l'entreprise (plan de la 0.5.3, lot 5)."""

from test_company_demo import _as, company_demo, flat  # noqa: F401
from test_rights import named

from demo.seed_053 import BLOCKED, NIS2_PROJECT, PORTAL, PORTAL_MISSING


def test_the_commune_is_an_essential_entity_with_three_checklists(client):
    settings = client.get("/api/admin/compliance").json()
    assert settings["nis2_status"] == "essential"
    assert {t["standard"] for t in settings["templates"]} == {"aipd", "homologation", "nis2"}
    assert all(t["mode"] == "warn" for t in settings["templates"])
    assert {x["name"] for x in settings["types"] if x["digital"]} == {
        "Application",
        "Infrastructure",
    }


def test_the_citizen_portal_lacks_its_impact_assessment(client):
    pid = named(client, PORTAL)["id"]
    out = client.get(f"/api/projects/{pid}/compliance").json()
    aipd = next(c for c in out["checklists"] if c["name"].startswith("Analyse d'impact"))
    todo = [p["label"] for p in aipd["points"] if p["state"] == "todo"]
    assert todo == [PORTAL_MISSING]
    assert out["missing_required"] >= 1
    portfolio = client.get("/api/compliance/portfolio").json()
    assert PORTAL in {p["name"] for p in portfolio["projects"] if p["missing"]}


def test_building_works_have_no_impact_assessment(client):
    """0.8.6 : l'AIPD ne vise que les projets numériques ; la démo ne la montre plus sur un
    chantier (« AIPD : 4 points à faire » sur des bâtiments, retour du 06/12)."""
    settings = client.get("/api/admin/compliance").json()
    assert {t["standard"]: t["scope"] for t in settings["templates"]}["aipd"] == "digital"
    pid = named(client, "Toiture du gymnase")["id"]
    out = client.get(f"/api/projects/{pid}/compliance").json()
    assert not any(c["name"].startswith("Analyse d'impact") for c in out["checklists"])


def test_the_building_committee_has_no_compliance_gap(client):
    """0.8.6 : le comité des bâtiments lisait « 7 projets en manque », tous dus à l'AIPD."""
    rows = client.get("/api/committees").json()
    building = next(r for r in rows if r["title"] == "Comité des bâtiments et des travaux")
    assert client.get(f"/api/committees/{building['id']}").json()["compliance"] is None


def test_a_nis2_project_comes_from_the_template(client):
    project = named(client, NIS2_PROJECT)
    assert project["status"] == "draft"
    plan = client.get(f"/api/projects/{project['id']}/plan").json()
    names = {t["name"] for t in plan["tasks"]}
    assert "Enregistrement auprès de l'ANSSI" in names


def test_a_request_thread_mixes_statuses_and_messages(client):
    requests = client.get("/api/requests").json()
    items = requests["items"] if isinstance(requests, dict) else requests
    found = False
    for r in items:
        if r["status"] != "arbitration":
            continue
        thread = client.get(f"/api/threads/request/{r['id']}").json()
        if thread["comments"] and thread["events"]:
            found = True
            break
    assert found


def test_a_company_project_is_blocked_at_closeout(anonymous, company_demo):  # noqa: F811
    c = _as(anonymous, "Nathalie Perrin")
    settings = c.get("/api/admin/compliance").json()
    assert settings["nis2_status"] == "important"
    iso = next(t for t in settings["templates"] if t["standard"] == "iso27001")
    assert iso["mode"] == "block" and iso["gate"] == "closeout"
    project = next(p for p in flat(c.get("/api/projects").json()) if p["name"] == BLOCKED[0])
    done = c.patch(f"/api/projects/{project['id']}", json={"status": "done"})
    assert done.status_code == 409, done.text
