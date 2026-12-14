"""Calendrier ouvré du planning (0.3.1, P15) et modèles de planning de l'organisation (A3, P8)."""

import uuid
from datetime import date, timedelta

import pytest

from app.core.holidays import (
    ALSACE_MOSELLE,
    WorkCalendar,
    easter,
    holidays_of,
    work_calendar,
)
from app.models import Dependency, Task, TaskKind
from app.planning.schedule import propagate

METRO = WorkCalendar()
ALSACE = WorkCalendar(region=ALSACE_MOSELLE)


def test_alsace_moselle_adds_good_friday_and_boxing_day():
    year = 2027
    assert easter(year) - timedelta(days=2) == date(2027, 3, 26)
    extra = holidays_of(year, ALSACE_MOSELLE) - holidays_of(year)
    assert extra == {date(2027, 3, 26), date(2027, 12, 26)}
    assert METRO.is_working(date(2027, 3, 26))
    assert not ALSACE.is_working(date(2027, 3, 26))
    # 26 décembre 2025 : un vendredi
    assert METRO.is_working(date(2025, 12, 26)) and not ALSACE.is_working(date(2025, 12, 26))


def test_a_task_of_working_days_skips_weekends_holidays_and_days_off():
    # 5 jours ouvrés à partir du lundi 26 avril 2027 : lundi 26 à vendredi 30
    assert METRO.last_day(date(2027, 4, 26), 5) == date(2027, 4, 30)
    # Le 1er mai (samedi) ne change rien ; le lundi 3 mai suit
    assert METRO.last_day(date(2027, 4, 28), 4) == date(2027, 5, 3)
    # Semaine de l'Ascension (jeudi 6 mai 2027) : 5 jours ouvrés finissent le lundi suivant
    assert METRO.last_day(date(2027, 5, 3), 5) == date(2027, 5, 10)
    # Un pont réglé par l'organisation (vendredi 7 mai) repousse encore d'un jour
    bridge = WorkCalendar(days_off=frozenset({date(2027, 5, 7)}))
    assert bridge.last_day(date(2027, 5, 3), 5) == date(2027, 5, 11)
    # Départ un samedi : la tâche démarre le lundi
    assert METRO.last_day(date(2027, 5, 8), 1) == date(2027, 5, 10)


def test_counting_and_going_back_agree_with_going_forward():
    start, end = date(2027, 3, 22), date(2027, 4, 9)
    assert METRO.count(start, end) == 15 - 1  # 15 jours de semaine, moins le lundi de Pâques
    assert ALSACE.count(start, end) == METRO.count(start, end) - 1
    for days in (1, 3, 8, 21):
        last = ALSACE.last_day(start, days)
        assert ALSACE.count(start, last) == days
        assert ALSACE.first_day(last, days) == ALSACE.next_working(start)
    assert METRO.count(date(2027, 5, 2), date(2027, 5, 1)) == 0
    assert METRO.working_length(date(2027, 5, 1), date(2027, 5, 2)) == 1  # un jour au moins


def test_work_calendar_reads_the_tenant_settings():
    class Settings:
        work_region = "alsace-moselle"
        work_days_off = ["2027-05-07", "pas une date"]

    calendar = work_calendar(Settings())
    assert calendar.region == ALSACE_MOSELLE and calendar.days_off == {date(2027, 5, 7)}
    assert work_calendar(object()) == WorkCalendar()
    assert work_calendar(type("T", (), {"work_region": "ailleurs"})()).region == "metropole"


def _task(name, start, end, kind=TaskKind.task):
    return Task(id=uuid.uuid4(), name=name, kind=kind, start_date=start, end_date=end)


def test_propagation_lands_successors_on_working_days_and_keeps_their_length():
    a = _task("A", date(2027, 5, 3), date(2027, 5, 5))  # lundi au mercredi
    b = _task("B", date(2027, 5, 4), date(2027, 5, 5))  # deux jours, trop tôt
    link = Dependency(predecessor_id=a.id, successor_id=b.id, lag_days=0)
    propagate([a, b], [link], METRO)
    # B démarre le jeudi 6 (Ascension, férié) : donc le vendredi 7, et finit le lundi 10
    assert (b.start_date, b.end_date) == (date(2027, 5, 7), date(2027, 5, 10))
    # Sans calendrier : l'ancien comportement, en jours calendaires
    a2 = _task("A", date(2027, 5, 3), date(2027, 5, 5))
    b2 = _task("B", date(2027, 5, 4), date(2027, 5, 5))
    propagate([a2, b2], [Dependency(predecessor_id=a2.id, successor_id=b2.id, lag_days=0)])
    assert (b2.start_date, b2.end_date) == (date(2027, 5, 6), date(2027, 5, 7))


def test_a_successor_after_a_friday_starts_on_monday():
    a = _task("A", date(2027, 4, 26), date(2027, 4, 30))
    b = _task("B", date(2027, 4, 26), date(2027, 4, 27))
    propagate([a, b], [Dependency(predecessor_id=a.id, successor_id=b.id, lag_days=0)], METRO)
    assert (b.start_date, b.end_date) == (date(2027, 5, 3), date(2027, 5, 4))


# --- Réglage et effet sur l'API ---


def test_the_organisation_sets_its_calendar(client):
    base = client.get("/api/work-calendar").json()
    assert base["region"] == "metropole" and base["days_off"] == []
    year = date.today().year + 1
    monday = (easter(year) + timedelta(days=1)).isoformat()
    friday = (easter(year) - timedelta(days=2)).isoformat()
    assert monday in base["holidays"] and friday not in base["holidays"]
    body = {"region": "alsace-moselle", "days_off": ["2027-05-07", "2027-05-07", "2027-08-16"]}
    saved = client.put("/api/admin/work-calendar", json=body).json()
    assert saved["region"] == "alsace-moselle"
    assert saved["days_off"] == ["2027-05-07", "2027-08-16"]
    assert friday in saved["holidays"]
    assert client.put("/api/admin/work-calendar", json={"region": "mars"}).status_code == 422
    days = [(date(2027, 1, 1) + timedelta(days=i)).isoformat() for i in range(121)]
    too_many = {"days_off": days}
    assert client.put("/api/admin/work-calendar", json=too_many).status_code == 422


def _created(client, template_id="simple", name="Halle couverte"):
    pf = client.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    body = {
        "name": name,
        "template_id": template_id,
        "start_date": "2027-01-04",
        "portfolio_id": pf,
    }
    r = client.post("/api/projects", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_a_generated_plan_only_has_working_days(client):
    client.put("/api/admin/work-calendar", json={"region": "alsace-moselle", "days_off": []})
    project = _created(client, "cycle-v")
    plan = client.get(f"/api/projects/{project['id']}/plan").json()
    calendar = WorkCalendar(region=ALSACE_MOSELLE)
    tasks = [t for t in plan["tasks"] if t["kind"] == "task"]
    assert tasks
    for t in tasks:
        assert calendar.is_working(date.fromisoformat(t["start_date"])), t["name"]
        assert calendar.is_working(date.fromisoformat(t["end_date"])), t["name"]


def test_a_new_task_lasts_five_working_days(client):
    project = _created(client)
    r = client.post(
        f"/api/projects/{project['id']}/tasks",
        json={"name": "Visite", "kind": "task", "start_date": "2027-04-28"},
    )
    assert r.status_code == 201, r.text
    task = next(t for t in r.json()["tasks"] if t["name"] == "Visite")
    assert task["end_date"] == "2027-05-04"  # 1er mai samedi : mercredi 28 au mardi 4


# --- Modèles de planning de l'organisation ---


def test_a_project_becomes_a_template_and_starts_another(client):
    project = next(p for p in client.get("/api/projects").json() if p["name"] == "Cuisine centrale")
    pid = project["id"]
    saved = client.post(
        f"/api/projects/{pid}/plan-template",
        json={"name": "Cuisine type", "description": "Diagnostic, travaux, réception"},
    )
    assert saved.status_code == 201, saved.text
    model = saved.json()
    assert model["tasks"] == 5 and model["milestones"] == 3 and model["can_delete"] is True
    # Le même nom ne se prend pas deux fois
    again = client.post(f"/api/projects/{pid}/plan-template", json={"name": "cuisine TYPE"})
    assert again.status_code == 409
    assert [m["name"] for m in client.get("/api/plan-templates").json()] == ["Cuisine type"]
    # Il se propose avec les modèles standard, à la création
    offered = client.get("/api/templates").json()
    mine = next(t for t in offered if t["id"] == f"org:{model['id']}")
    assert mine["name"] == "Cuisine type" and mine["detailed"] is True
    assert any(o["phase"] and o["steps"] for o in mine["outline"])
    assert f"org:{model['id']}" in [
        t["id"] for t in client.get("/api/projects/new/options").json()["templates"]
    ]
    # Le projet créé reprend noms, types et liens, sur des jours ouvrés
    created = _created(client, f"org:{model['id']}", name="Cuisine du collège")
    plan = client.get(f"/api/projects/{created['id']}/plan").json()
    source = client.get(f"/api/projects/{pid}/plan").json()
    names = lambda p, kind: sorted(t["name"] for t in p["tasks"] if t["kind"] == kind)  # noqa: E731
    for kind in ("phase", "task", "milestone"):
        assert names(plan, kind) == names(source, kind)
    assert len(plan["dependencies"]) == len(source["dependencies"])
    for t in plan["tasks"]:
        if t["kind"] == "task":
            assert METRO.is_working(date.fromisoformat(t["start_date"])), t["name"]
    # Le modèle ne garde ni personne, ni montant, ni avancement
    row = client.get("/api/plan-templates").json()[0]
    assert set(row) == {
        "id", "name", "description", "method", "weeks", "tasks", "milestones",
        "author", "created_at", "can_delete",
    }  # fmt: skip
    # Suppression : les projets créés ne changent pas
    assert client.delete(f"/api/plan-templates/{model['id']}").status_code == 204
    assert client.get("/api/plan-templates").json() == []
    assert client.get(f"/api/projects/{created['id']}/plan").json()["tasks"]
    unknown = _created_with(client, f"org:{model['id']}")
    assert unknown.status_code == 422


def _created_with(client, template_id):
    pf = client.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    body = {"name": "Autre", "template_id": template_id, "start_date": "2027-01-04"}
    return client.post("/api/projects", json={**body, "portfolio_id": pf})


def test_a_project_without_plan_cannot_be_saved_as_a_template(client):
    kanban = _created(client, "kanban", name="Flux continu")
    r = client.post(f"/api/projects/{kanban['id']}/plan-template", json={"name": "Vide"})
    assert r.status_code == 422


@pytest.mark.parametrize(
    "template_id", ["cycle-v", "scrum", "kanban", "simple", "travaux", "chantier", "r-et-d"]
)
def test_standard_templates_are_translated(client, template_id):
    en = {"X-Setline-Lang": "en"}
    fr = {t["id"]: t for t in client.get("/api/templates").json()}
    english = {t["id"]: t for t in client.get("/api/templates", headers=en).json()}
    if template_id not in fr:
        pytest.skip("modèle d'un autre secteur")
    if template_id not in ("scrum", "kanban"):  # noms de méthode, les mêmes dans les deux langues
        assert english[template_id]["name"] != fr[template_id]["name"]
    assert english[template_id]["description"] != fr[template_id]["description"]
    for phase in english[template_id]["outline"]:
        # Aucune lettre accentuée française ne reste dans l'aperçu anglais
        assert not any(ch in "éèêàùçô" for ch in phase["phase"].lower()), phase
        assert not any(ch in "éèêàùçô" for step in phase["steps"] for ch in step.lower()), phase


def test_a_plan_generated_in_english_has_english_names(client):
    pf = client.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    body = {"name": "Hall", "template_id": "cycle-v", "start_date": "2027-01-04"}
    body["portfolio_id"] = pf
    created = client.post("/api/projects", json=body, headers={"X-Setline-Lang": "en"}).json()
    plan = client.get(f"/api/projects/{created['id']}/plan").json()
    names = {t["name"] for t in plan["tasks"]}
    assert {"Scoping", "Design", "Needs statement", "Entry into service"} <= names
    assert "Cadrage" not in names
