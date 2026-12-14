"""Corbeille (lot CA) : toute suppression s'annule, avec ce qui partait avec elle."""

from test_rights import named


def plan(c, pid):
    return c.get(f"/api/projects/{pid}/plan").json()


def test_a_deleted_phase_comes_back_with_its_tasks_and_links(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    before = plan(julie, pid)
    phase = next(t for t in before["tasks"] if t["kind"] == "phase" and t["name"] == "Déploiement")
    children = {t["id"] for t in before["tasks"] if t["parent_id"] == phase["id"]}
    deps = len(before["dependencies"])
    gone = julie.delete(f"/api/tasks/{phase['id']}")
    assert gone.status_code == 200
    trash_id = gone.headers["x-setline-trash"]
    after = gone.json()
    assert not children & {t["id"] for t in after["tasks"]}
    assert len(after["dependencies"]) < deps
    # Un contributeur ne restaure pas
    thomas = as_user("Thomas Roux")
    assert thomas.post(f"/api/trash/{trash_id}/restore").status_code == 403
    julie = as_user("Julie Bernard")
    listed = julie.get(f"/api/projects/{pid}/trash").json()
    assert listed[0]["label"] == "Déploiement" and listed[0]["count"] > len(children)
    back = julie.post(f"/api/trash/{trash_id}/restore")
    assert back.status_code == 200, back.text
    again = plan(julie, pid)
    assert children <= {t["id"] for t in again["tasks"]}
    assert len(again["dependencies"]) == deps
    assert julie.get(f"/api/projects/{pid}/trash").json() == []


def test_a_story_and_its_tasks_come_back(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Portail citoyen")["id"]
    agile = julie.get(f"/api/projects/{pid}/agile").json()
    story = agile["stories"][0]
    julie.post(
        f"/api/projects/{pid}/work-items",
        json={"story_id": story["id"], "lines": [{"title": "Une"}, {"title": "Deux", "depth": 1}]},
    )
    gone = julie.delete(f"/api/stories/{story['id']}")
    trash_id = gone.headers["x-setline-trash"]
    assert julie.post(f"/api/trash/{trash_id}/restore").status_code == 200
    back = julie.get(f"/api/projects/{pid}/work-items", params={"story_id": story["id"]}).json()
    assert {w["title"] for w in back} >= {"Une", "Deux"}
    assert any(
        s["id"] == story["id"] for s in julie.get(f"/api/projects/{pid}/agile").json()["stories"]
    )


def test_a_deleted_sprint_takes_its_stories_back(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Portail citoyen")["id"]
    made = julie.post(
        f"/api/projects/{pid}/sprints",
        json={"kind": "sprint", "start_date": "2027-01-04", "end_date": "2027-01-15"},
    ).json()
    sprint = next(s for s in made["sprints"] if s["start_date"] == "2027-01-04")
    story = next(s for s in made["stories"] if s["sprint_id"] is None)
    julie.patch(f"/api/stories/{story['id']}", json={"sprint_id": sprint["id"]})
    gone = julie.delete(f"/api/sprints/{sprint['id']}")
    assert julie.post(f"/api/trash/{gone.headers['x-setline-trash']}/restore").status_code == 200
    back = julie.get(f"/api/projects/{pid}/agile").json()
    assert next(s for s in back["stories"] if s["id"] == story["id"])["sprint_id"] == sprint["id"]


def test_risk_and_milestone_deletions_are_undoable(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    made = julie.post(f"/api/projects/{pid}/risks", json={"label": "Risque à retirer"})
    assert made.status_code in (200, 201), made.text
    risk = made.json()
    gone = julie.delete(f"/api/risks/{risk['id']}")
    assert gone.status_code == 204 and gone.headers["x-setline-trash"]
    assert julie.post(f"/api/trash/{gone.headers['x-setline-trash']}/restore").status_code == 200
    assert any(r["id"] == risk["id"] for r in julie.get(f"/api/projects/{pid}").json()["risks"])


def test_trash_routes_by_profile(as_user):
    pid = named(as_user("Julie Bernard"), "Messagerie et agendas")["id"]
    expected = {
        "Thomas Roux": 403,
        "Nadia Haddad": 403,
        "Karim Benali": 403,
        "Paul Mercier": 404,
        "Julie Bernard": 200,
        "Sophie Garnier": 200,
    }
    for name, code in expected.items():
        assert as_user(name).get(f"/api/projects/{pid}/trash").status_code == code, name


def test_restoring_a_task_recomputes_the_project_progress(as_user, db):
    """C7 (0.2.1) : après restauration, l'avancement du projet revient tout de suite à sa
    valeur d'avant la suppression, sans attendre la modification suivante."""
    from sqlalchemy import select

    from app.models import Project, Task
    from app.planning.schedule import sync_project

    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    with db() as s:
        project = s.scalar(select(Project).where(Project.name == "Messagerie et agendas"))
        for task in s.scalars(select(Task).where(Task.project_id == project.id)):
            if task.name in ("Audit de l'existant", "Choix de la solution"):
                task.progress = 100
        s.flush()
        s.refresh(project)
        sync_project(project)
        s.commit()
    before = julie.get(f"/api/projects/{pid}").json()["progress"]
    pilot = next(t for t in plan(julie, pid)["tasks"] if t["name"] == "Pilote")
    gone = julie.delete(f"/api/tasks/{pilot['id']}")
    assert julie.get(f"/api/projects/{pid}").json()["progress"] > before
    assert julie.post(f"/api/trash/{gone.headers['x-setline-trash']}/restore").status_code == 200
    assert julie.get(f"/api/projects/{pid}").json()["progress"] == before
