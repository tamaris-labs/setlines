"""Fil du travail (espace continu, étape 1) : liens déclarés, calculés, absences, droits."""

from test_rights import named


def m365_task(client, name=None):
    m365 = named(client, "Messagerie et agendas")["id"]
    plan = client.get(f"/api/projects/{m365}/plan").json()
    tasks = [t for t in plan["tasks"] if t["kind"] == "task"]
    return m365, next(t for t in tasks if name is None or t["name"] == name)


def thread(c, task_id):
    response = c.get(f"/api/tasks/{task_id}/thread")
    assert response.status_code == 200, response.text
    return response.json()


def test_thread_shows_what_exists_and_says_what_does_not(as_user):
    julie = as_user("Julie Bernard")
    _, task = m365_task(julie)
    t = thread(julie, task["id"])
    kinds = [n["kind"] for n in t["nodes"]]
    assert "project" in kinds and kinds.count("task") == 1
    here = next(n for n in t["nodes"] if n["relation"] == "here")
    assert here["id"] == task["id"]
    # Projet par phases : pas de story, et le fil ne signale pas leur absence (F17)
    assert not any("story" in a for a in t["absent"])
    computed = [n for n in t["nodes"] if n["relation"] == "computed"]
    assert all(n["kind"] == "milestone" for n in computed)


def test_story_linked_to_a_task_appears_in_its_thread(as_user):
    julie = as_user("Julie Bernard")
    portal = named(julie, "Portail citoyen")["id"]
    # Un projet Scrum n'a plus de phases (lot CD), mais une tâche datée reste possible
    made = julie.post(
        f"/api/projects/{portal}/tasks", json={"name": "Hébergement", "start_date": "2026-11-02"}
    )
    assert made.status_code == 201, made.text
    agile = julie.get(f"/api/projects/{portal}/agile").json()
    task_id = next(t["id"] for t in agile["tasks"] if t["name"] == "Hébergement")
    story = agile["stories"][0]
    linked = julie.patch(f"/api/stories/{story['id']}", json={"task_id": task_id})
    assert linked.status_code == 200, linked.text
    out = next(s for s in linked.json()["stories"] if s["id"] == story["id"])
    assert out["task_id"] == task_id and out["task"]
    t = thread(julie, task_id)
    assert any(n["kind"] == "story" and n["id"] == story["id"] for n in t["nodes"])
    # Une tâche d'un autre projet est refusée
    _, other = m365_task(julie)
    wrong = julie.patch(f"/api/stories/{story['id']}", json={"task_id": other["id"]})
    assert wrong.status_code == 422


def test_action_becomes_a_task_once(as_user):
    julie = as_user("Julie Bernard")
    m365, _ = m365_task(julie)
    action = next(a for a in julie.get(f"/api/projects/{m365}/actions").json() if not a["done"])
    made = julie.post(f"/api/actions/{action['id']}/task")
    assert made.status_code == 201, made.text
    task_id = made.json()["task_id"]
    plan = julie.get(f"/api/projects/{m365}/plan").json()
    assert any(t["id"] == task_id and t["name"] == action["text"][:200] for t in plan["tasks"])
    assert julie.post(f"/api/actions/{action['id']}/task").status_code == 409
    t = thread(julie, task_id)
    assert any(n["kind"] == "action" and n["id"] == action["id"] for n in t["nodes"])


def test_thread_rights_by_profile(as_user, client):
    _, task = m365_task(client, "Généralisation")  # confiée à Hexa Réseaux
    _, internal = m365_task(client, "Audit de l'existant")  # interne
    # Contributeur : lit le fil, mais ne transforme pas une action en tâche
    thomas = as_user("Thomas Roux")
    assert thread(thomas, task["id"])["nodes"]
    m365 = named(thomas, "Messagerie et agendas")["id"]
    action = thomas.get(f"/api/projects/{m365}/actions").json()[0]
    assert thomas.post(f"/api/actions/{action['id']}/task").status_code == 403
    # Prestataire : sa tâche, sans demande, décision, story ni action
    karim = as_user("Karim Benali")
    t = thread(karim, task["id"])
    assert {n["kind"] for n in t["nodes"]} <= {"project", "phase", "task", "milestone"}
    # Une tâche qui ne lui est pas confiée : introuvable
    assert karim.get(f"/api/tasks/{internal['id']}/thread").status_code == 404
