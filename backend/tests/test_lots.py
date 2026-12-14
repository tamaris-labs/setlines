"""Lots du cycle en V (lot CE) : déplacer une tâche, en faire une sous-tâche, par profil."""

from test_rights import named

PROJECT = "Messagerie et agendas"


def plan(c, pid):
    return c.get(f"/api/projects/{pid}/plan").json()


def test_a_task_moves_to_another_lot_and_order(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, PROJECT)["id"]
    p = plan(julie, pid)
    phases = [t for t in p["tasks"] if t["kind"] == "phase"]
    task = next(t for t in p["tasks"] if t["kind"] == "task" and t["parent_id"] == phases[0]["id"])
    target = phases[-1]
    first = next(t for t in p["tasks"] if t["parent_id"] == target["id"])
    moved = julie.post(
        f"/api/tasks/{task['id']}/move", json={"parent_id": target["id"], "before_id": first["id"]}
    )
    assert moved.status_code == 200, moved.text
    kids = sorted(
        (t for t in moved.json()["tasks"] if t["parent_id"] == target["id"]),
        key=lambda t: t["sort_order"],
    )
    assert kids[0]["id"] == task["id"]
    assert (
        as_user("Thomas Roux")
        .post(f"/api/tasks/{task['id']}/move", json={"parent_id": None})
        .status_code
        == 403
    )


def test_a_task_becomes_a_subtask(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, PROJECT)["id"]
    p = plan(julie, pid)
    tasks = [t for t in p["tasks"] if t["kind"] == "task"]
    source, target = tasks[0], tasks[1]
    done = julie.post(f"/api/tasks/{source['id']}/to-subtask", json={"target_id": target["id"]})
    assert done.status_code == 200, done.text
    assert source["id"] not in {t["id"] for t in done.json()["tasks"]}
    items = julie.get(f"/api/projects/{pid}/work-items", params={"task_id": target["id"]}).json()
    assert any(w["title"] == source["name"] for w in items)
    phase = next(t for t in p["tasks"] if t["kind"] == "phase")
    assert (
        julie.post(
            f"/api/tasks/{tasks[2]['id']}/to-subtask", json={"target_id": phase["id"]}
        ).status_code
        == 422
    )
