"""Frise Scrum (lot CD) : pas de phases, des livraisons, des épics qui les visent, l'avancement
en points."""

from test_rights import named


def test_a_scrum_project_has_releases_not_phases(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Portail citoyen")["id"]
    plan = julie.get(f"/api/projects/{pid}/plan").json()
    assert not [t for t in plan["tasks"] if t["kind"] == "phase"]
    releases = [t for t in plan["tasks"] if t["kind"] == "milestone"]
    assert {r["name"] for r in releases} >= {"MVP en ligne", "Mise en ligne complète"}
    refused = julie.post(
        f"/api/projects/{pid}/tasks",
        json={"name": "Cadrage", "kind": "phase", "start_date": "2026-11-02"},
    )
    assert refused.status_code == 422 and "Scrum" in refused.json()["detail"]
    sprints = julie.get(f"/api/projects/{pid}/agile").json()["sprints"]
    assert any(s["kind"] == "kickoff" and s["name"] == "Amorçage" for s in sprints)


def test_an_epic_targets_a_release(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Portail citoyen")["id"]
    epics = julie.get(f"/api/projects/{pid}/epics").json()
    assert all(e["release_id"] for e in epics)
    plan = julie.get(f"/api/projects/{pid}/plan").json()
    final = next(t for t in plan["tasks"] if t["name"] == "Mise en ligne complète")
    moved = julie.patch(f"/api/epics/{epics[0]['id']}", json={"release_id": final["id"]})
    assert next(e for e in moved.json() if e["id"] == epics[0]["id"])["release_id"] == final["id"]
    task = julie.post(
        f"/api/projects/{pid}/tasks", json={"name": "Pas un jalon", "start_date": "2026-11-02"}
    ).json()
    not_a_release = next(t for t in task["tasks"] if t["name"] == "Pas un jalon")
    bad = julie.patch(f"/api/epics/{epics[0]['id']}", json={"release_id": not_a_release["id"]})
    assert bad.status_code == 422
    thomas = as_user("Thomas Roux")
    assert thomas.patch(f"/api/epics/{epics[0]['id']}", json={"release_id": None}).status_code in (
        403,
        404,
    )


def test_scrum_progress_comes_from_points(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Portail citoyen")["id"]
    agile = julie.get(f"/api/projects/{pid}/agile").json()
    total = sum(s["points"] or 0 for s in agile["stories"])
    story = next(s for s in agile["stories"] if s["status"] == "todo" and s["points"])
    julie.delete(f"/api/stories/{story['id']}")
    after = julie.get(f"/api/projects/{pid}/agile").json()
    done = sum(s["points"] or 0 for s in after["stories"] if s["status"] == "done")
    rest = total - story["points"]
    assert julie.get(f"/api/projects/{pid}").json()["progress"] == round(100 * done / rest)
