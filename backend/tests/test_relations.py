"""Liens entre objets (E32) et leurs adresses (E33)."""


def _flat(projects):
    out = []
    for p in projects:
        out.append(p)
        out.extend(_flat(p.get("children", [])))
    return out


def _project(c, name):
    return next(p for p in _flat(c.get("/api/projects").json()) if p["name"] == name)


def _tasks(c, pid):
    return [t for t in c.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"]


def test_link_a_task_a_risk_and_a_decision_seen_from_both_sides(client):
    pid = _project(client, "Messagerie et agendas")["id"]
    task = _tasks(client, pid)[0]
    risk = client.get(f"/api/projects/{pid}").json()["risks"][0]
    made = client.post(
        "/api/relations",
        json={"kind": "task", "id": task["id"], "to_kind": "risk", "to_id": risk["id"]},
    )
    assert made.status_code == 201, made.text
    out = made.json()
    assert out["can_link"] and out["url"] == f"#/projets/{pid}/planning?tache={task['id']}"
    assert [(r["kind"], r["id"]) for r in out["links"]] == [("risk", risk["id"])]
    assert out["links"][0]["url"].endswith(f"onglet=gouvernance&risque={risk['id']}")
    # Vu depuis le risque : la tâche
    back = client.get(f"/api/relations/risk/{risk['id']}").json()
    assert [(r["kind"], r["id"]) for r in back["links"]] == [("task", task["id"])]
    # Pas de doublon, dans un sens ou dans l'autre ; pas de lien vers soi-même
    again = {"kind": "risk", "id": risk["id"], "to_kind": "task", "to_id": task["id"]}
    assert len(client.post("/api/relations", json=again).json()["links"]) == 1
    self_link = {"kind": "task", "id": task["id"], "to_kind": "task", "to_id": task["id"]}
    assert client.post("/api/relations", json=self_link).status_code == 422
    # Une décision du projet, puis le retrait du lien
    decisions = client.get(f"/api/projects/{pid}/decisions").json()
    if decisions:
        body = {
            "kind": "decision",
            "id": decisions[0]["id"],
            "to_kind": "task",
            "to_id": task["id"],
        }
        assert client.post("/api/relations", json=body).status_code == 201
        assert len(client.get(f"/api/relations/task/{task['id']}").json()["links"]) == 2
    link_id = back["links"][0]["link_id"]
    assert client.delete(f"/api/relations/{link_id}").status_code == 204
    assert client.get(f"/api/relations/risk/{risk['id']}").json()["links"] == []


def test_search_finds_what_the_person_reads(client):
    found = client.get("/api/relations/search", params={"q": "Pilote"}).json()
    assert any(r["kind"] == "task" and r["title"] == "Pilote" for r in found)
    assert client.get("/api/relations/search", params={"q": "P"}).json() == []
