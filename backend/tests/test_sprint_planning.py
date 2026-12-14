"""Sprint Planning (lot CJ) : tâches estimées, capacité en heures, story finie si ses tâches le
sont, burndown en heures."""

from test_rights import named


def setup(julie):
    pid = named(julie, "Portail citoyen")["id"]
    agile = julie.get(f"/api/projects/{pid}/agile").json()
    sprint = next(s for s in agile["sprints"] if s["id"] == agile["current_sprint_id"])
    story = next(
        s for s in agile["stories"] if s["sprint_id"] == sprint["id"] and s["status"] != "done"
    )
    return pid, sprint, story


def test_tasks_carry_hours_and_load_people(as_user):
    julie = as_user("Julie Bernard")
    me = julie.get("/api/auth/me").json()["user"]["id"]
    pid, sprint, story = setup(julie)
    items = julie.post(
        f"/api/projects/{pid}/work-items",
        json={"story_id": story["id"], "lines": [{"title": "Maquette"}, {"title": "Tests"}]},
    ).json()
    item = next(w for w in items if w["title"] == "Maquette")
    julie.patch(f"/api/work-items/{item['id']}", json={"estimate_hours": 6, "assignee_id": me})
    plan = julie.get(f"/api/sprints/{sprint['id']}/planning").json()
    mine = next(p for p in plan["people"] if p["user_id"] == me)
    assert mine["assigned"] >= 6 and mine["capacity"] == plan["days"] * 6
    assert plan["unestimated"] >= 1
    # Congés : le responsable réduit la capacité
    set_ = julie.put(f"/api/sprints/{sprint['id']}/capacity", json={"user_id": me, "hours": 12})
    assert next(p for p in set_.json()["people"] if p["user_id"] == me)["capacity"] == 12
    # Les tâches du sprint, d'un coup, pour le tableau
    board = julie.get(f"/api/projects/{pid}/work-items", params={"sprint_id": sprint["id"]})
    assert {w["id"] for w in items} <= {w["id"] for w in board.json()}


def test_a_story_is_done_only_when_its_tasks_are(as_user):
    julie = as_user("Julie Bernard")
    pid, sprint, story = setup(julie)
    agile = julie.get(f"/api/projects/{pid}/agile").json()
    dod = [c["id"] for c in agile["definitions"]["dod"]]
    julie.patch(f"/api/stories/{story['id']}", json={"dod_checked": dod})
    made = julie.post(
        f"/api/projects/{pid}/work-items",
        json={"story_id": story["id"], "lines": [{"title": "Dernière"}]},
    ).json()
    refused = julie.patch(f"/api/stories/{story['id']}", json={"status": "done"})
    assert refused.status_code == 409 and "tâche" in refused.json()["detail"]
    for w in julie.get(f"/api/projects/{pid}/work-items", params={"story_id": story["id"]}).json():
        julie.patch(f"/api/work-items/{w['id']}", json={"status": "done"})
    assert made
    assert julie.patch(f"/api/stories/{story['id']}", json={"status": "done"}).status_code == 200
    metrics = julie.get(f"/api/sprints/{sprint['id']}/metrics").json()
    assert "burndown_hours" in metrics


def test_sprint_planning_routes_by_profile(as_user):
    julie = as_user("Julie Bernard")
    pid, sprint, _ = setup(julie)
    me = julie.get("/api/auth/me").json()["user"]["id"]
    expected = {  # lecture, capacité
        "Léa Fabre": (200, 403),
        "Nadia Haddad": (404, 404),
        "Karim Benali": (404, 404),
        "Julie Bernard": (200, 200),
    }
    for name, (read, write) in expected.items():
        person = as_user(name)
        assert person.get(f"/api/sprints/{sprint['id']}/planning").status_code == read, name
        sent = person.put(
            f"/api/sprints/{sprint['id']}/capacity", json={"user_id": me, "hours": 20}
        )
        assert sent.status_code == write, name
