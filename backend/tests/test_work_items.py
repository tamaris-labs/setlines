"""Espaces par méthode (lot BB) : épics, tâches de story, sous-tâches, limites, méthode fixe."""

from test_rights import flat, named


def story_of(client, pid):
    return client.get(f"/api/projects/{pid}/agile").json()["stories"][0]


def test_pasted_lines_become_tasks_and_subtasks(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Portail citoyen")["id"]
    story = story_of(julie, pid)
    made = julie.post(
        f"/api/projects/{pid}/work-items",
        json={
            "story_id": story["id"],
            "lines": [
                {"title": "Écran de connexion"},
                {"title": "Message d'erreur", "depth": 1},
                {"title": "Échange du jeton"},
            ],
        },
    )
    assert made.status_code == 201, made.text
    items = {w["title"]: w for w in made.json()}
    assert items["Message d'erreur"]["parent_id"] == items["Écran de connexion"]["id"]
    assert items["Échange du jeton"]["parent_id"] is None
    # Tab : « Échange du jeton » devient sous-tâche ; Maj+Tab la remonte
    tab = julie.patch(
        f"/api/work-items/{items['Échange du jeton']['id']}",
        json={"parent_id": items["Écran de connexion"]["id"]},
    )
    assert tab.status_code == 200
    # Pas de second niveau
    deep = julie.patch(
        f"/api/work-items/{items['Écran de connexion']['id']}",
        json={"parent_id": items["Échange du jeton"]["id"]},
    )
    assert deep.status_code == 422
    out = julie.patch(f"/api/work-items/{items['Échange du jeton']['id']}", json={"outdent": True})
    assert next(w for w in out.json() if w["title"] == "Échange du jeton")["parent_id"] is None
    bad = julie.post(
        f"/api/projects/{pid}/work-items",
        json={"story_id": story["id"], "lines": [{"title": "Orpheline", "depth": 1}]},
    )
    assert bad.status_code == 422


def test_a_kanban_card_has_subtasks(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    task = next(
        t for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"
    )
    made = julie.post(
        f"/api/projects/{pid}/work-items",
        json={"task_id": task["id"], "lines": [{"title": "Vérifier les licences"}]},
    )
    assert made.status_code == 201
    listed = julie.get(f"/api/projects/{pid}/work-items", params={"task_id": task["id"]})
    assert [w["title"] for w in listed.json()] == ["Vérifier les licences"]


def test_work_item_routes_by_profile(as_user):
    """Lire suit le projet ; créer et s'affecter : l'équipe ; affecter autrui et supprimer : le
    responsable ; un prestataire n'y a pas accès."""
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    task = next(
        t for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"
    )
    expected = {  # lecture, création
        "Thomas Roux": (200, 201),
        "Karim Benali": (403, 403),
        "Paul Mercier": (404, 404),
        "Julie Bernard": (200, 201),
    }
    for name, (read, write) in expected.items():
        person = as_user(name)
        got = person.get(f"/api/projects/{pid}/work-items")
        assert got.status_code == read, name
        sent = person.post(
            f"/api/projects/{pid}/work-items",
            json={"task_id": task["id"], "lines": [{"title": f"Par {name}"}]},
        )
        assert sent.status_code == write, name
    thomas = as_user("Thomas Roux")
    me = thomas.get("/api/auth/me").json()["user"]["id"]
    julie_id = as_user("Julie Bernard").get("/api/auth/me").json()["user"]["id"]
    thomas = as_user("Thomas Roux")
    item = next(
        w
        for w in thomas.get(f"/api/projects/{pid}/work-items").json()
        if w["title"] == "Par Thomas Roux"
    )
    assert (
        thomas.patch(f"/api/work-items/{item['id']}", json={"assignee_id": me}).status_code == 200
    )
    assert (
        thomas.patch(f"/api/work-items/{item['id']}", json={"assignee_id": julie_id}).status_code
        == 403
    )
    done = thomas.patch(f"/api/work-items/{item['id']}", json={"status": "done"})
    assert next(w for w in done.json() if w["id"] == item["id"])["status"] == "done"
    assert thomas.delete(f"/api/work-items/{item['id']}").status_code == 403
    assert as_user("Julie Bernard").delete(f"/api/work-items/{item['id']}").status_code == 200


def test_epic_routes_by_profile(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Portail citoyen")["id"]
    assert as_user("Thomas Roux").post(
        f"/api/projects/{pid}/epics", json={"name": "Non"}
    ).status_code in (403, 404)
    julie = as_user("Julie Bernard")
    made = julie.post(f"/api/projects/{pid}/epics", json={"name": "Compte citoyen"})
    assert made.status_code == 201, made.text
    epic = made.json()[-1]
    story = story_of(julie, pid)
    linked = julie.patch(f"/api/stories/{story['id']}", json={"epic_id": epic["id"]})
    assert linked.status_code == 200, linked.text
    assert (
        next(s for s in linked.json()["stories"] if s["id"] == story["id"])["epic_id"] == epic["id"]
    )
    assert julie.delete(f"/api/epics/{epic['id']}").status_code == 200


def test_wip_limit_refuses_one_card_too_many(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    cols = [
        {"key": "todo", "label": "À faire", "stage": "todo"},
        {"key": "doing", "label": "En cours", "stage": "doing", "limit": 1},
        {"key": "done", "label": "Terminé", "stage": "done"},
    ]
    saved = julie.put(f"/api/projects/{pid}/board", json={"columns": cols})
    assert saved.json()["board_columns"][1]["limit"] == 1
    doing = [t for t in saved.json()["tasks"] if t["kind"] == "task" and 0 < t["progress"] < 100]
    todo = [t for t in saved.json()["tasks"] if t["kind"] == "task" and t["progress"] == 0]
    if not doing:
        julie.post(
            f"/api/projects/{pid}/plan",
            json={"updates": [{"id": todo.pop()["id"], "board_column": "doing"}]},
        )
    refused = julie.post(
        f"/api/projects/{pid}/plan",
        json={"updates": [{"id": todo[0]["id"], "board_column": "doing"}]},
    )
    assert refused.status_code == 409 and "limite" in refused.json()["detail"]


def test_method_is_fixed_except_for_the_admin(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    assert julie.patch(f"/api/projects/{pid}", json={"method": "kanban"}).status_code == 403
    assert (
        julie.get(f"/api/projects/{pid}/method-change", params={"to": "kanban"}).status_code == 403
    )
    admin = as_user("Sophie Garnier")
    preview = admin.get(f"/api/projects/{pid}/method-change", params={"to": "kanban"})
    assert preview.status_code == 200, preview.text
    assert preview.json()["effects"] and preview.json()["counts"]["tasks"] > 0
    assert admin.patch(f"/api/projects/{pid}", json={"method": "kanban"}).status_code == 200
    assert flat(admin.get("/api/projects").json())


def test_my_subtasks_show_in_my_work(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    task = next(
        t for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"
    )
    thomas = as_user("Thomas Roux")
    made = thomas.post(
        f"/api/projects/{pid}/work-items",
        json={"task_id": task["id"], "lines": [{"title": "Relancer le support"}]},
    ).json()
    me = thomas.get("/api/auth/me").json()["user"]["id"]
    thomas.patch(f"/api/work-items/{made[-1]['id']}", json={"assignee_id": me})
    work = thomas.get("/api/me/work").json()
    mine = next(w for w in work if w["kind"] == "subtask")
    assert mine["title"] == "Relancer le support" and mine["via"] == task["name"]


def test_in_the_v_cycle_the_manager_assigns(as_user):
    thomas = as_user("Thomas Roux")
    thomas_id = thomas.get("/api/auth/me").json()["user"]["id"]
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    task = next(
        t
        for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"]
        if t["kind"] == "task" and t["progress"] < 100
    )
    done = julie.post(
        f"/api/projects/{pid}/plan",
        json={"updates": [{"id": task["id"], "assignee_id": thomas_id}]},
    )
    assert done.status_code == 200, done.text
    row = next(t for t in done.json()["tasks"] if t["id"] == task["id"])
    assert row["assignee_id"] == thomas_id
    assert any(w["id"] == task["id"] for w in as_user("Thomas Roux").get("/api/me/work").json())
    # Thomas ne répartit pas : il ne confie sa tâche qu'à qui a un rôle sur le projet (0.2.1, F2)
    thomas = as_user("Thomas Roux")
    people = {p["name"]: p["id"] for p in thomas.get("/api/directory").json()["people"]}
    refused = thomas.post(
        f"/api/projects/{pid}/plan",
        json={"updates": [{"id": task["id"], "assignee_id": people["Nadia Haddad"]}]},
    )
    assert refused.status_code == 403


def test_descriptions_by_profile(as_user):
    """0.1.14 : la description d'une tâche et l'objectif d'un épic se lisent par qui lit le projet
    et ne s'écrivent que par qui le modifie."""
    julie = as_user("Julie Bernard")
    pid = named(julie, "Portail citoyen")["id"]
    epic = julie.post(f"/api/projects/{pid}/epics", json={"name": "Démarches en ligne"}).json()[-1]
    assert epic["description"] is None
    patched = julie.patch(f"/api/epics/{epic['id']}", json={"description": " Tout en ligne. "})
    assert patched.status_code == 200, patched.text
    assert next(e for e in patched.json() if e["id"] == epic["id"])["description"] == (
        "Tout en ligne."
    )
    task = julie.get(f"/api/projects/{pid}/plan").json()["tasks"][0]
    written = julie.post(
        f"/api/projects/{pid}/plan",
        json={"updates": [{"id": task["id"], "description": "À faire avant la recette."}]},
    )
    assert written.status_code == 200, written.text

    thomas = as_user("Thomas Roux")
    refused = thomas.post(
        f"/api/projects/{pid}/plan",
        json={"updates": [{"id": task["id"], "description": "Non"}]},
    )
    assert refused.status_code in (403, 404)
    assert thomas.patch(f"/api/epics/{epic['id']}", json={"description": "Non"}).status_code in (
        403,
        404,
    )

    julie = as_user("Julie Bernard")
    seen = next(
        t for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["id"] == task["id"]
    )
    assert seen["description"] == "À faire avant la recette."
    cleared = julie.patch(f"/api/epics/{epic['id']}", json={"description": ""}).json()
    assert next(e for e in cleared if e["id"] == epic["id"])["description"] is None
    assert julie.delete(f"/api/epics/{epic['id']}").status_code == 200


def test_tasks_of_the_story_i_carry_show_in_my_work(as_user):
    """D15 (0.1.20) : les tâches d'une story que je porte, que personne n'a prises, sont dans Mon
    travail ; celles prises par un autre n'y sont pas. L'échéance de la story y vient (D1)."""
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    data = julie.post(
        f"/api/projects/{pid}/stories",
        json={"title": "Migrer les agendas partagés", "due_date": "2027-03-01"},
    ).json()
    sid = next(s["id"] for s in data["stories"] if s["title"] == "Migrer les agendas partagés")
    made = julie.post(
        f"/api/projects/{pid}/work-items",
        json={"story_id": sid, "lines": [{"title": "Lister les agendas"}, {"title": "Copier"}]},
    )
    assert made.status_code in (200, 201), made.text
    julie_id = julie.get("/api/auth/me").json()["user"]["id"]
    copier = next(w for w in made.json() if w["title"] == "Copier")
    julie.patch(f"/api/work-items/{copier['id']}", json={"assignee_id": julie_id})

    thomas = as_user("Thomas Roux")
    me = thomas.get("/api/auth/me").json()["user"]["id"]
    assert thomas.patch(f"/api/stories/{sid}", json={"owner_id": me}).status_code == 200
    work = thomas.get("/api/me/work").json()
    titles = {w["title"] for w in work if w["kind"] == "subtask"}
    assert "Lister les agendas" in titles and "Copier" not in titles
    story = next(w for w in work if w["kind"] == "story" and w["id"] == sid)
    assert story["due"] == "2027-03-01"
    # Rejeu du 18/11 : la tâche de la story non planifiée prend l'échéance de la story
    task = next(w for w in work if w["kind"] == "subtask" and w["title"] == "Lister les agendas")
    assert task["due"] == "2027-03-01"


def test_story_tasks_get_a_code_in_the_task_sequence(as_user):
    """Code T- des tâches de story (1.2.1, propriétaire, 17/12) : dans la suite des tâches du
    planning, sans doublon, retrouvé par la recherche sous les droits de la story ; un prestataire
    ne le retrouve pas."""
    julie = as_user("Julie Bernard")
    pid = named(julie, "Portail citoyen")["id"]
    story = story_of(julie, pid)
    made = julie.post(
        f"/api/projects/{pid}/work-items",
        json={"story_id": story["id"], "lines": [{"title": "Recette du parcours"}]},
    ).json()
    code = made[0]["code"]
    assert code and code.startswith("T-"), made
    tasks = julie.get(f"/api/projects/{pid}/plan").json()["tasks"]
    assert code not in {t["code"] for t in tasks}
    listed = julie.get(f"/api/projects/{pid}/work-items", params={"story_id": story["id"]}).json()
    assert code in {w["code"] for w in listed}
    hits = julie.get("/api/codes", params={"q": code}).json()
    assert [(h["kind"], h["title"]) for h in hits] == [("task", "Recette du parcours")]
    assert "agile" in hits[0]["url"]
    assert as_user("Paul Mercier").get("/api/codes", params={"q": code}).json() == []
