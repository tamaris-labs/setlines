"""Modèles de projets et création (lot L4, parcours P2)."""

from datetime import date, timedelta

import pytest

from app.models import TaskKind
from app.planning.builder import add_business_days, sub_business_days
from app.planning.templates import BY_ID, TEMPLATES, generate

START, END = date(2027, 1, 4), date(2027, 6, 30)


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda t: t.id)
def test_every_template_fits_the_dates(template):
    items = generate(template, START, END)
    dated = [i for i in items if i.kind != TaskKind.phase]
    assert min(i.start for i in dated) == START
    assert max(i.end or i.start for i in dated) == END
    tasks = [i for i in items if i.kind == TaskKind.task]
    assert all(t.start <= t.end for t in tasks)
    # Les tâches s'enchaînent sans trou ni chevauchement
    for a, b in zip(tasks, tasks[1:], strict=False):
        assert b.start == a.end + timedelta(days=1)


def test_v_model_has_phases_and_milestones():
    items = generate(BY_ID["cycle-v"], START, END)
    assert [i.name for i in items if i.kind == TaskKind.phase] == [
        "Cadrage",
        "Conception",
        "Réalisation",
        "Recette et mise en service",
    ]
    final = [i for i in items if i.kind == TaskKind.milestone][-1]
    assert final.name == "Mise en service" and final.start == END


def test_scrum_cuts_two_week_sprints():
    """D4 (0.1.20) : une tâche couvre le développement ; les sprints sont de vrais sprints."""
    from app.planning.templates import SPRINTS_TASK, sprint_windows

    items = generate(BY_ID["scrum"], START, END)
    assert not [i for i in items if i.name.startswith("Sprint ") and i.kind == TaskKind.task]
    dev = next(i for i in items if i.name == SPRINTS_TASK)
    sprints = sprint_windows(dev.start, dev.end)
    lengths = [(b - a).days + 1 for _, a, b in sprints]
    assert len(sprints) >= 10 and all(12 <= n <= 16 for n in lengths)
    assert sprints[0][1] == dev.start and sprints[-1][2] == dev.end
    following = zip(sprints, sprints[1:], strict=False)
    assert all(a[2] + timedelta(days=1) == b[1] for a, b in following)


def test_a_scrum_project_starts_with_planned_sprints(as_user):
    """D4 : un projet créé du modèle Scrum a ses sprints planifiés, pas de fausses tâches."""
    marc = as_user("Marc Lefèvre")
    options = marc.get("/api/projects/new/options").json()
    created = marc.post(
        "/api/projects",
        json={
            "name": "Application mobile citoyenne",
            "template_id": "scrum",
            "start_date": "2027-01-04",
            "portfolio_id": options["portfolios"][0]["id"],
        },
    )
    assert created.status_code == 201, created.text
    pid = created.json()["id"]
    sprints = marc.get(f"/api/projects/{pid}/agile").json()["sprints"]
    assert len(sprints) >= 3 and all(s["status"] == "planned" for s in sprints)
    tasks = marc.get(f"/api/projects/{pid}/plan").json()["tasks"]
    assert not [t for t in tasks if t["kind"] == "task" and t["name"].startswith("Sprint ")]


def test_kanban_is_milestones_only():
    items = generate(BY_ID["kanban"], START, END)
    assert {i.kind for i in items} == {TaskKind.milestone}


def test_public_works_has_contractual_milestones_and_vendor_tasks():
    items = generate(BY_ID["travaux"], START, END)
    contractual = [
        i.name for i in items if i.milestone_kind and i.milestone_kind.value != "internal"
    ]
    assert contractual == ["Notification des marchés", "Réception des travaux"]
    assert any(i.vendor for i in items)


def test_too_short_is_refused():
    with pytest.raises(ValueError, match="trop courte"):
        generate(BY_ID["cycle-v"], START, START + timedelta(days=3))


def test_business_days():
    friday = date(2027, 1, 8)
    assert add_business_days(friday, 2) == date(2027, 1, 11)  # vendredi + lundi
    assert add_business_days(date(2027, 1, 9), 1) == date(2027, 1, 11)  # samedi → lundi
    assert sub_business_days(date(2027, 1, 11), 2) == friday


# --- API ---


def options(client):
    return client.get("/api/projects/new/options").json()


def test_create_from_template_in_one_call(client):
    opts = options(client)
    assert {t["id"] for t in opts["templates"]} >= {"cycle-v", "scrum", "kanban", "travaux"}
    portfolio = opts["portfolios"][0]["id"]
    team = opts["teams"][0]["id"]
    response = client.post(
        "/api/projects",
        json={
            "name": "Nouvelle médiathèque",
            "template_id": "travaux",
            "start_date": "2027-03-01",
            "end_date": "2028-02-29",
            "portfolio_id": portfolio,
            "team_id": team,
        },
    )
    assert response.status_code == 201, response.text
    project = response.json()
    assert project["has_plan"] and project["end_date"] == "2028-02-29"
    assert project["manager"] == "Sophie Garnier"
    assert [m["name"] for m in project["milestones"]][-1] == "Réception des travaux"
    assert project["rank"] == 23  # après les 22 projets de la démo
    crew = client.get(f"/api/projects/{project['id']}/crew").json()
    here = [m for m in crew["members"] if m["source"] == "Ce projet"]
    assert {m["role"] for m in here} == {"manager", "contributor"}
    # Un seul « Responsable » (C26) : le rôle donné à une autre personne remplace le nom affiché
    people = client.get("/api/directory").json()["people"]
    julie = next(p for p in people if p["name"] == "Julie Bernard")
    added = client.post(
        f"/api/projects/{project['id']}/crew", json={"user_id": julie["id"], "role": "manager"}
    )
    assert added.status_code == 201, added.text
    assert client.get(f"/api/projects/{project['id']}").json()["manager"] == "Julie Bernard"


def test_kanban_project_is_followed_globally(client):
    portfolio = options(client)["portfolios"][0]["id"]
    project = client.post(
        "/api/projects",
        json={
            "name": "Flux des demandes",
            "template_id": "kanban",
            "start_date": "2027-01-04",
            "portfolio_id": portfolio,
        },
    ).json()
    assert not project["has_plan"] and project["method"] == "kanban"
    assert project["end_date"] == "2027-07-04"  # 26 semaines par défaut


def test_who_can_create(as_user):
    # Un seul client de test : chaque as_user change la session courante
    marc = as_user("Marc Lefèvre")  # pilote des services techniques
    portfolios = marc.get("/api/projects/new/options").json()["portfolios"]
    assert {p["name"] for p in portfolios} == {"Patrimoine bâti", "Espace public"}
    pf = portfolios[0]["id"]
    julie = as_user("Julie Bernard")  # responsable de projets, pas d'un portefeuille
    opts = julie.get("/api/projects/new/options").json()
    assert opts["portfolios"] == []
    body = {"name": "Hors champ", "template_id": "simple", "start_date": "2027-01-04"}
    assert julie.post("/api/projects", json={**body, "portfolio_id": pf}).status_code == 403
    # Un projet qui a déjà son planning ne devient pas programme : ses sous-projets seuls feraient
    # sa synthèse (audit 0.1.9, B1)
    assert "Messagerie et agendas" not in {p["name"] for p in opts["parents"]}
    # Même règle pour un projet de premier niveau qui a son planning, sous sa responsable
    aurelie = as_user("Aurélie Martin")
    wifi = next(
        p
        for p in aurelie.get("/api/projects").json()
        if p["name"] == "Wi-Fi des bâtiments communaux"
    )
    refused = aurelie.post("/api/projects", json={**body, "name": "Lot", "parent_id": wifi["id"]})
    assert refused.status_code == 422 and "demande" in refused.json()["detail"]
    # Sous un projet encore vide, le sous-projet se crée
    marc = as_user("Marc Lefèvre")
    empty = {**body, "name": "Cadre vide", "template_id": "kanban", "portfolio_id": pf}
    top = marc.post("/api/projects", json=empty).json()
    assert top["id"] in {p["id"] for p in marc.get("/api/projects/new/options").json()["parents"]}
    lot = {**body, "name": "Lot messagerie", "parent_id": top["id"]}
    sub = marc.post("/api/projects", json=lot)
    assert sub.status_code == 201 and sub.json()["kind"] == "subproject"
    assert sub.json()["breadcrumb"][-1]["name"] == "Cadre vide"


def test_apply_template_to_an_empty_project(client):
    projects = {p["name"]: p for p in client.get("/api/projects").json()}
    pid = projects["Plan mercredi"]["id"]  # suivi en global, jalons seuls
    plan = client.post(f"/api/projects/{pid}/template", json={"template_id": "simple"})
    assert plan.status_code == 200 and plan.json()["has_plan"]
    names = [t["name"] for t in plan.json()["tasks"] if t["kind"] == "milestone"]
    assert names.count("Lancement") == 1  # le jalon existant n'est pas recréé
    # Le modèle se place après les jalons existants, sans s'intercaler
    order = [t["name"] for t in sorted(plan.json()["tasks"], key=lambda t: t["sort_order"])]
    assert order.index("Préparer") > order.index("Bilan")
    again = client.post(f"/api/projects/{pid}/template", json={"template_id": "simple"})
    assert again.status_code == 409


def test_template_adds_no_milestone_on_the_day_of_an_existing_one(client):
    """N40 (0.1.17) : un jalon du modèle qui tombe le jour d'un jalon du projet n'est pas ajouté."""
    projects = {p["name"]: p for p in client.get("/api/projects").json()}
    pid = projects["Plan mercredi"]["id"]
    before = [t for t in client.get(f"/api/projects/{pid}/plan").json()["tasks"]]
    days = {t["start_date"] for t in before if t["kind"] == "milestone"}
    plan = client.post(f"/api/projects/{pid}/template", json={"template_id": "cycle-v"}).json()
    added = [
        t
        for t in plan["tasks"]
        if t["kind"] == "milestone" and t["id"] not in {b["id"] for b in before}
    ]
    assert added and not [t for t in added if t["start_date"] in days]
