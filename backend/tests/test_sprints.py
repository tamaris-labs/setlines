"""Agilité (lot L9) par l'API : backlog, sprints, Lull, définitions, rituels, droits."""

from datetime import date, timedelta

from test_rights import named


def agile(client, pid):
    response = client.get(f"/api/projects/{pid}/agile")
    assert response.status_code == 200, response.text
    return response.json()


def portail(client):
    return named(client, "Portail citoyen")["id"]


def story(data, title):
    return next(s for s in data["stories"] if s["title"] == title)


def test_a_scrum_project_lives_in_the_portfolio(as_user):
    julie = as_user("Julie Bernard")
    pid = portail(julie)
    data = agile(julie, pid)
    assert data["method"] == "scrum" and data["can_edit"]
    kinds = [(s["name"], s["kind"], s["status"]) for s in data["sprints"]]
    assert ("Inter-sprint", "lull", "closed") in kinds
    current = next(s for s in data["sprints"] if s["id"] == data["current_sprint_id"])
    assert current["name"] == "Sprint 4" and current["points"] == 19
    assert len(data["definitions"]["dod"]) == 4
    # Le sprint en cours et le Lull apparaissent dans le planning
    plan = julie.get(f"/api/projects/{pid}/plan").json()
    assert {s["kind"] for s in plan["sprints"]} == {"kickoff", "sprint", "lull"}

    metrics = julie.get(f"/api/projects/{pid}/agile/metrics").json()
    assert metrics["velocity"]["average"] == 20.0  # (18 + 21 + 21) / 3, Lull exclu
    assert sorted(metrics["velocity"]["excluded"]) == ["Amorçage", "Inter-sprint"]
    assert metrics["flow_times"]["lead"]["count"] >= 13
    assert metrics["cumulative_flow"][-1]["done"] >= 13
    sprint = julie.get(f"/api/sprints/{current['id']}/metrics").json()
    today = [r for r in sprint["burndown"] if r["remaining"] is not None][-1]
    assert today["remaining"] == 8  # 19 points, 11 finis
    assert sprint["burndown"][0]["ideal"] == 19


def test_agility_follows_project_rights(as_user):
    pid = portail(as_user("Julie Bernard"))
    for who in ("Nadia Haddad", "Marc Lefèvre", "Karim Benali"):
        client = as_user(who)
        assert client.get(f"/api/projects/{pid}/agile").status_code == 404, who
    karim = as_user("Karim Benali")
    m365 = named(karim, "Messagerie et agendas")["id"]
    assert karim.get(f"/api/projects/{m365}/agile").status_code == 403  # prestataire (N27)
    assert karim.get(f"/api/projects/{m365}/plan").json()["sprints"] == []


def test_a_story_is_done_only_when_its_definition_of_done_is_met(as_user):
    julie = as_user("Julie Bernard")
    m365 = named(julie, "Messagerie et agendas")["id"]
    created = julie.post(
        f"/api/projects/{m365}/stories", json={"title": "Former les référents", "points": 3}
    )
    assert created.status_code == 201
    sid = story(created.json(), "Former les référents")["id"]

    thomas = as_user("Thomas Roux")  # contributeur
    assert thomas.patch(f"/api/stories/{sid}", json={"status": "doing"}).status_code == 200
    assert thomas.patch(f"/api/stories/{sid}", json={"title": "Autre"}).status_code == 403
    refused = thomas.patch(f"/api/stories/{sid}", json={"status": "done"})
    assert refused.status_code == 409 and "Pas encore finie" in refused.json()["detail"]
    dod = [c["id"] for c in agile(thomas, m365)["definitions"]["dod"]]
    thomas.patch(f"/api/stories/{sid}", json={"dod_checked": [*dod, "inconnu"]})
    done = thomas.patch(f"/api/stories/{sid}", json={"status": "done"})
    assert done.status_code == 200
    row = story(done.json(), "Former les référents")
    assert row["status"] == "done" and row["done_at"] and "inconnu" not in row["dod_checked"]
    assert thomas.patch(f"/api/stories/{sid}", json={"owner_id": None}).status_code == 200

    nadia = as_user("Nadia Haddad")  # lectrice
    assert nadia.patch(f"/api/stories/{sid}", json={"status": "todo"}).status_code == 403
    assert nadia.post(f"/api/projects/{m365}/stories", json={"title": "Idée"}).status_code == 403


def test_sprint_lifecycle_and_backlog(as_user):
    julie = as_user("Julie Bernard")
    pid = portail(julie)
    data = agile(julie, pid)
    current = data["current_sprint_id"]
    s4 = next(s for s in data["sprints"] if s["id"] == current)
    end = date.fromisoformat(s4["end_date"])
    overlap = julie.post(
        f"/api/projects/{pid}/sprints",
        json={"start_date": str(end), "end_date": str(end + timedelta(days=13))},
    )
    assert overlap.status_code == 409
    nxt = julie.post(
        f"/api/projects/{pid}/sprints",
        json={
            "start_date": str(end + timedelta(days=1)),
            "end_date": str(end + timedelta(days=14)),
        },
    ).json()
    s5 = next(s for s in nxt["sprints"] if s["name"] == "Sprint 5")
    assert julie.patch(f"/api/sprints/{s5['id']}", json={"status": "active"}).status_code == 409

    backlog = [s for s in nxt["stories"] if s["sprint_id"] is None]
    ordered = julie.put(
        f"/api/projects/{pid}/backlog/order", json={"ids": [backlog[-1]["id"], backlog[0]["id"]]}
    ).json()
    first = sorted(
        (s for s in ordered["stories"] if s["sprint_id"] is None), key=lambda s: s["rank"]
    )
    assert first[0]["id"] == backlog[-1]["id"]
    julie.patch(f"/api/stories/{backlog[0]['id']}", json={"sprint_id": s5["id"]})

    closed = julie.patch(f"/api/sprints/{current}", json={"status": "closed"}).json()
    s4 = next(s for s in closed["sprints"] if s["id"] == current)
    assert s4["status"] == "closed" and s4["done_points"] == 11
    back = [s for s in closed["stories"] if s["title"].startswith("Accessibilité RGAA")]
    assert back[0]["sprint_id"] is None  # rendue au backlog
    started = julie.patch(f"/api/sprints/{s5['id']}", json={"status": "active"}).json()
    s5 = next(s for s in started["sprints"] if s["id"] == s5["id"])
    assert s5["status"] == "active" and s5["committed_points"] == backlog[0]["points"]
    assert julie.delete(f"/api/sprints/{s5['id']}").status_code == 409

    lull = julie.post(
        f"/api/projects/{pid}/sprints",
        json={
            "kind": "lull",
            "start_date": str(end + timedelta(days=15)),
            "end_date": str(end + timedelta(days=19)),
            "notes": "Préparer le lot 5",
        },
    ).json()
    assert any(s["kind"] == "lull" and s["notes"] == "Préparer le lot 5" for s in lull["sprints"])


def test_retrospective_and_planning_poker(as_user):
    julie = as_user("Julie Bernard")
    pid = portail(julie)
    data = agile(julie, pid)
    s3 = next(s for s in data["sprints"] if s["name"] == "Sprint 3")
    retro = julie.get(f"/api/sprints/{s3['id']}/retro").json()
    assert {r["column"] for r in retro} == {"keep", "stop", "start"}
    added = julie.post(
        f"/api/sprints/{s3['id']}/retro", json={"column": "start", "text": "Binômes sur le support"}
    ).json()
    item = next(r for r in added if r["text"] == "Binômes sur le support")
    voted = julie.post(f"/api/retro/{item['id']}/vote").json()
    assert next(r for r in voted if r["id"] == item["id"])["votes"] == 1
    unvoted = julie.post(f"/api/retro/{item['id']}/vote").json()
    assert next(r for r in unvoted if r["id"] == item["id"])["votes"] == 0

    target = story(data, "Version anglaise des pages d'accueil")
    assert target["points"] is None and not target["ready"]
    round_ = julie.post(f"/api/stories/{target['id']}/poker").json()
    julie.post(f"/api/poker/{round_['id']}/vote", json={"value": 8})
    assert julie.post(f"/api/poker/{round_['id']}/vote", json={"value": 7}).status_code == 422
    sophie = as_user("Sophie Garnier")
    seen = sophie.get(f"/api/projects/{pid}/poker").json()
    assert seen["status"] == "open" and all(v["value"] is None for v in seen["voters"])
    sophie.post(f"/api/poker/{round_['id']}/vote", json={"value": 5})
    revealed = sophie.post(f"/api/poker/{round_['id']}/reveal").json()
    assert sorted(v["value"] for v in revealed["voters"]) == [5, 8]
    julie = as_user("Julie Bernard")
    accepted = julie.post(f"/api/poker/{round_['id']}/accept", json={"value": 8}).json()
    assert story(accepted, "Version anglaise des pages d'accueil")["points"] == 8
    assert julie.get(f"/api/projects/{pid}/poker").json() is None


def test_story_kind_and_a_block_reported_by_the_team(as_user):
    """E27 : type d'élément du backlog ; E25 : un contributeur signale un blocage, visible sur la
    story, le responsable du projet est prévenu, et la story finie n'est plus bloquée."""
    julie = as_user("Julie Bernard")
    m365 = named(julie, "Messagerie et agendas")
    created = julie.post(
        f"/api/projects/{m365['id']}/stories",
        json={"title": "Corriger la synchronisation des agendas", "points": 2, "kind": "bug"},
    )
    assert created.status_code == 201
    row = story(created.json(), "Corriger la synchronisation des agendas")
    assert row["kind"] == "bug" and row["blocked_reason"] is None
    sid = row["id"]
    assert julie.patch(f"/api/stories/{sid}", json={"kind": "tech"}).json()

    thomas = as_user("Thomas Roux")  # contributeur
    assert thomas.patch(f"/api/stories/{sid}", json={"kind": "story"}).status_code == 403
    blocked = thomas.patch(f"/api/stories/{sid}", json={"blocked_reason": "Licence en attente"})
    assert blocked.status_code == 200
    assert story(blocked.json(), "Corriger la synchronisation des agendas")["blocked_reason"] == (
        "Licence en attente"
    )
    if m365.get("manager") and m365["manager"] != "Thomas Roux":
        manager = as_user(m365["manager"])
        titles = [n["title"] for n in manager.get("/api/notifications").json()["items"]]
        assert any("Story bloquée" in t for t in titles)
    cleared = thomas.patch(f"/api/stories/{sid}", json={"blocked_reason": ""})
    assert (
        story(cleared.json(), "Corriger la synchronisation des agendas")["blocked_reason"] is None
    )


def test_close_a_sprint_into_the_next_and_start_in_order(as_user):
    """P22 (0.1.20) : clore un sprint en reportant ses stories non finies au sprint suivant, ou
    au backlog ; un sprint ne démarre pas avant un sprint planifié plus tôt."""
    julie = as_user("Julie Bernard")
    pid = portail(julie)
    data = agile(julie, pid)
    current = data["current_sprint_id"]
    end = date.fromisoformat(next(s for s in data["sprints"] if s["id"] == current)["end_date"])
    plan = [(1, 14), (15, 28)]
    for a, b in plan:
        julie.post(
            f"/api/projects/{pid}/sprints",
            json={
                "start_date": str(end + timedelta(days=a)),
                "end_date": str(end + timedelta(days=b)),
            },
        )
    sprints = {s["name"]: s for s in agile(julie, pid)["sprints"]}
    s5, s6 = sprints["Sprint 5"], sprints["Sprint 6"]
    left = [s for s in data["stories"] if s["sprint_id"] == current and s["status"] != "done"]
    assert left
    # Un sprint d'un autre projet, ou déjà en cours, ne reçoit rien
    bad = julie.patch(f"/api/sprints/{current}", json={"status": "closed", "carry_to": current})
    assert bad.status_code == 422
    # Contributeur et lectrice ne closent pas
    for name in ("Thomas Roux", "Nadia Haddad"):
        body = {"status": "closed", "carry_to": s5["id"]}
        assert as_user(name).patch(f"/api/sprints/{current}", json=body).status_code in (403, 404)
    julie = as_user("Julie Bernard")
    closed = julie.patch(
        f"/api/sprints/{current}", json={"status": "closed", "carry_to": s5["id"]}
    ).json()
    moved = [s for s in closed["stories"] if s["id"] in {x["id"] for x in left}]
    assert moved and all(s["sprint_id"] == s5["id"] for s in moved)
    journal = julie.get(f"/api/projects/{pid}/activity").json()
    assert any("reportée(s) à Sprint 5" in e["summary"] for e in journal)
    # Dans l'ordre : le 6 attend le 5
    early = julie.patch(f"/api/sprints/{s6['id']}", json={"status": "active"})
    assert early.status_code == 409 and "Sprint 5" in early.json()["detail"]
    assert julie.patch(f"/api/sprints/{s5['id']}", json={"status": "active"}).status_code == 200
