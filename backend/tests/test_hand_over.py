"""0.2.1, F2 : un contributeur prend une tâche libre et confie la sienne à un collègue qui a un rôle
sur le projet ; il ne touche pas à la tâche d'un autre, ni ne la confie à un simple lecteur."""

from test_rights import named

INTRANET = "Création de l'intranet"


def _setup(as_user):
    lea = as_user("Léa Fabre")
    pid = named(lea, INTRANET)["id"]
    people = {
        m["user"]["name"]: m["user"]["id"]
        for m in lea.get(f"/api/projects/{pid}/crew").json()["members"]
        if m["user"]
    }
    return lea, pid, people


def _task(client, pid):
    plan = client.get(f"/api/projects/{pid}/plan").json()
    return next(t for t in plan["tasks"] if t["kind"] == "task")


def _assign(client, pid, task, **change):
    body = {"updates": [{"id": task["id"], "version": task.get("version"), **change}]}
    return client.post(f"/api/projects/{pid}/plan", json=body)


def test_a_contributor_takes_a_free_task_then_hands_it_over(as_user):
    lea, pid, people = _setup(as_user)
    task = _task(lea, pid)
    assert task["assignee_id"] is None
    # Prendre pour un autre une tâche libre : non
    assert _assign(lea, pid, task, assignee_id=people["Yanis Belkacem"]).status_code == 403
    took = _assign(lea, pid, task, assignee_id=people["Léa Fabre"])
    assert took.status_code == 200, took.text
    task = _task(lea, pid)
    assert task["assignee_id"] == people["Léa Fabre"]
    # Confier à une lectrice : non ; à un contributeur du projet : oui
    assert _assign(lea, pid, task, assignee_id=people["Nadia Haddad"]).status_code == 403
    handed = _assign(lea, pid, task, assignee_id=people["Yanis Belkacem"])
    assert handed.status_code == 200, handed.text
    # Ce n'est plus sa tâche : elle ne la reprend pas
    task = _task(lea, pid)
    assert _assign(lea, pid, task, assignee_id=people["Léa Fabre"]).status_code == 403


def test_a_reader_still_assigns_nothing(as_user):
    lea, pid, people = _setup(as_user)
    task = _task(lea, pid)
    nadia = as_user("Nadia Haddad")
    assert _assign(nadia, pid, task, assignee_id=people["Nadia Haddad"]).status_code == 403


def test_a_team_contributor_finds_himself_among_the_colleagues(as_user):
    """Contre-vérification 0.2.1 : le rôle venu de l'équipe compte comme un rôle personnel ; la
    fiche propose donc « Affectée à », et le refus dit la règle."""
    thomas = as_user("Thomas Roux")
    me = thomas.get("/api/auth/me").json()["user"]["id"]
    pid = named(thomas, "Centre de supervision")["id"]
    crew = thomas.get(f"/api/projects/{pid}/crew").json()["members"]
    assert not any(m["user"] and m["user"]["id"] == me for m in crew)  # rôle par l'équipe
    plan = thomas.get(f"/api/projects/{pid}/plan").json()
    colleagues = {p["id"] for p in plan["colleagues"]}
    assert me in colleagues
    free = next(t for t in plan["tasks"] if t["kind"] == "task" and t["assignee_id"] is None)
    aurelie = next(p["id"] for p in plan["colleagues"] if p["name"] == "Aurélie Martin")
    # Une tâche libre se prend pour soi, pas pour un autre : le refus dit la règle
    refused = _assign(thomas, pid, free, assignee_id=aurelie)
    assert refused.status_code == 403 and "tâche libre" in refused.json()["detail"]
    took = _assign(thomas, pid, free, assignee_id=me)
    assert took.status_code == 200, took.text
    # Une lectrice ne reçoit aucune liste
    nadia = as_user("Nadia Haddad")
    intranet = named(nadia, INTRANET)["id"]
    assert nadia.get(f"/api/projects/{intranet}/plan").json()["colleagues"] == []
