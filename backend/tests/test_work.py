"""Mon travail : tâches (nom ou équipe), stories prises, actions portées ; mêmes droits que
les écrans ; prestataire limité à son entreprise (audit du 28 octobre, UX-002, UX-003)."""

from test_rights import named


def work(client):
    response = client.get("/api/me/work")
    assert response.status_code == 200, response.text
    return response.json()


def test_contributor_sees_team_tasks_and_actions(as_user):
    thomas = as_user("Thomas Roux")
    items = work(thomas)
    kinds = {i["kind"] for i in items}
    assert "task" in kinds and "action" in kinds
    tasks = [i for i in items if i["kind"] == "task"]
    # Le jeu lui affecte une partie des tâches de son équipe (0.1.9), le reste reste à l'équipe
    assert any(i["via"] == "vous" for i in tasks) and any(i["via"] != "vous" for i in tasks)
    assert all(i["progress"] is not None and i["progress"] < 100 for i in tasks)
    # Sur Messagerie et agendas, il contribue ; ailleurs, son équipe a des tâches qu'il lit
    assert any(i["can_update"] for i in tasks)
    assert all(i["can_update"] for i in tasks if i["project"] == "Messagerie et agendas")
    # Tri : en retard d'abord, puis par échéance
    late = [i["late"] for i in items]
    assert late == sorted(late, reverse=True)


def test_task_given_by_name_is_mine(as_user, client):
    m365 = named(client, "Messagerie et agendas")["id"]
    plan = client.get(f"/api/projects/{m365}/plan").json()
    task = next(t for t in plan["tasks"] if t["kind"] == "task" and t["progress"] < 100)
    # Responsable nominatif (saisi à l'import ou à la création) : posé ici directement en base
    import uuid

    from app.core.db import get_session as dep
    from app.main import app
    from app.models import Task

    session = next(app.dependency_overrides[dep]())
    session.get(Task, uuid.UUID(task["id"])).owner = "Nadia Haddad"
    session.commit()
    nadia = as_user("Nadia Haddad")
    mine = [i for i in work(nadia) if i["id"] == task["id"]]
    # Lectrice : la tâche lui est confiée par son nom, mais elle ne peut pas la mettre à jour
    assert mine and mine[0]["via"] == "vous" and not mine[0]["can_update"]


def test_vendor_only_sees_its_company_tasks(as_user):
    karim = as_user("Karim Benali")
    items = work(karim)
    assert items and {i["kind"] for i in items} == {"task"}
    assert {i["project"] for i in items} == {"Messagerie et agendas"}
    assert all(i["via"] == "votre entreprise" for i in items)


def test_hidden_projects_never_appear(as_user):
    for name in ("Nadia Haddad", "Paul Mercier", "Thomas Roux"):
        titles = {i["project"] for i in work(as_user(name))}
        assert "Portail citoyen" not in titles or name == "Thomas Roux", name
        assert "Projet confidentiel" not in titles


def test_first_steps_follow_real_rights(as_user):
    def steps(name):
        return [s["id"] for s in as_user(name).get("/api/onboarding").json()["steps"]]

    thomas = steps("Thomas Roux")
    assert "progress" in thomas and "weather" not in thomas and "meeting" not in thomas
    assert "plan" not in steps("Karim Benali")
    assert {"weather", "meeting"} <= set(steps("Julie Bernard"))
    nadia = steps("Nadia Haddad")
    assert "weather" not in nadia and "progress" not in nadia
