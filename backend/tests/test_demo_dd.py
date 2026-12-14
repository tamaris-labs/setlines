"""Jeu de démonstration de la rc.7 (lot DD) : icônes partout, second projet Scrum."""

import re
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from test_rights import named

import demo.seed as seed_module
from app.core.db import Base, enforce_sqlite_foreign_keys
from app.models import (
    LoadProfile,
    Location,
    MilestoneKind,
    OrgUnit,
    Project,
    Request,
    Sprint,
    SprintStatus,
    Story,
    Task,
    TaskKind,
    Tenant,
    Theme,
)
from demo.seed import INTRANET, demo_tenant, seed_demo

ICON_MODELS = (Project, Theme, OrgUnit, Location)
ICONS_TS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "icons.ts"


def missing_icons(session, tenant_id):
    return {
        model.__name__: sorted(
            r.name
            for r in session.scalars(
                select(model).where(model.tenant_id == tenant_id, model.icon.is_(None))
            )
        )
        for model in ICON_MODELS
    }


def blank():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    enforce_sqlite_foreign_keys(engine)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


# --- Icônes ---


def test_every_seeded_object_that_can_carry_an_icon_has_one(db):
    with db() as session:
        tenant = demo_tenant(session)
        assert missing_icons(session, tenant.id) == {m.__name__: [] for m in ICON_MODELS}


@pytest.mark.lit_le_front
@pytest.mark.skipif(not ICONS_TS.exists(), reason="interface absente de cette copie")
def test_seeded_icons_exist_in_the_interface_icon_set():
    from demo.seed_team import PROJECT_ICONS as TEAM_PROJECTS
    from demo.seed_team import UNIT_ICONS as TEAM_UNITS

    known = set(re.findall(r"\['([a-z0-9-]+)', Icon", ICONS_TS.read_text()))
    used = {
        *seed_module.PROJECT_ICONS.values(),
        *seed_module.THEME_ICONS.values(),
        *seed_module.UNIT_ICONS.values(),
        *(site[4] for site in seed_module.SITES),
        *TEAM_PROJECTS.values(),
        *TEAM_UNITS.values(),
    }
    assert known and used <= known, used - known


def test_icons_reach_a_demo_in_place_without_replacing_a_chosen_one(db):
    with db() as session:
        tenant = demo_tenant(session)
        # Démonstration déjà en place, d'avant les icônes ; une icône choisie par un visiteur
        for model in ICON_MODELS:
            for row in session.scalars(select(model).where(model.tenant_id == tenant.id)):
                row.icon = None
        chosen = session.scalar(select(Project).where(Project.name == "Pistes cyclables"))
        chosen.icon = "star"
        session.commit()
        seed_demo(session)
        assert missing_icons(session, tenant.id) == {m.__name__: [] for m in ICON_MODELS}
        assert session.get(Project, chosen.id).icon == "star"
        # Idempotente : rien ne bouge au redémarrage suivant
        before = {p.id: p.icon for p in session.scalars(select(Project))}
        seed_demo(session)
        assert {p.id: p.icon for p in session.scalars(select(Project))} == before


def test_the_team_demo_has_its_icons_too():
    from demo.seed_team import NAME, seed_team_demo, seed_team_icons

    factory = blank()
    with factory() as session:
        tenant = seed_team_demo(session)
        session.commit()
        assert missing_icons(session, tenant.id) == {m.__name__: [] for m in ICON_MODELS}
        # Démonstration en place sans icônes : le redémarrage les lui donne
        for p in session.scalars(select(Project).where(Project.tenant_id == tenant.id)):
            p.icon = None
        session.commit()
        seed_team_icons(session, NAME)
        assert missing_icons(session, tenant.id)["Project"] == []


# --- Second projet Scrum : l'intranet ---


def test_the_intranet_is_a_second_scrum_project_without_a_contractual_end(db):
    with db() as session:
        tenant = demo_tenant(session)
        project = session.scalar(select(Project).where(Project.name == INTRANET))
        assert project.tenant_id == tenant.id and project.method.value == "scrum"
        assert project.icon and project.end_date and project.manager == "Julie Bernard"
        assert session.get(seed_module.Portfolio, project.portfolio_id).name.startswith("Numérique")
        milestones = session.scalars(
            select(Task).where(Task.project_id == project.id, Task.kind == TaskKind.milestone)
        ).all()
        # Aucune date protégée : la fin est indicative
        assert milestones and all(m.milestone_kind == MilestoneKind.internal for m in milestones)
        assert all(m.due_date is None for m in milestones)
        sprints = session.scalars(
            select(Sprint).where(Sprint.project_id == project.id, Sprint.kind == "sprint")
        ).all()
        states = sorted(s.status.value for s in sprints)
        assert states == ["active", "closed", "planned", "planned"]
        closed = next(s for s in sprints if s.status == SprintStatus.closed)
        assert closed.done_points and closed.committed_points >= closed.done_points
        stories = session.scalars(select(Story).where(Story.project_id == project.id)).all()
        assert 18 <= len(stories) <= 25 and all(s.epic_id for s in stories)
        for planned in (s for s in sprints if s.status == SprintStatus.planned):
            assert planned.start_date > date.today()
            assert any(s.sprint_id == planned.id for s in stories)
        assert session.scalars(
            select(LoadProfile).where(LoadProfile.project_id == project.id)
        ).all()
        origin = session.scalar(select(Request).where(Request.project_id == project.id))
        assert origin is not None and origin.status.value == "accepted"


def test_a_demo_in_place_receives_the_intranet_once(monkeypatch):
    factory = blank()
    with factory() as session:
        with monkeypatch.context() as m:
            m.setattr(seed_module, "seed_intranet", lambda *_: None)
            seed_demo(session)
        assert session.scalar(select(Project).where(Project.name == INTRANET)) is None
        count = len(session.scalars(select(Project)).all())
        seed_demo(session)
        seed_demo(session)
        assert len(session.scalars(select(Project).where(Project.name == INTRANET)).all()) == 1
        assert len(session.scalars(select(Project)).all()) == count + 1
        assert len(session.scalars(select(Tenant).where(Tenant.is_demo)).all()) == 1


def upcoming(client, pid):
    data = client.get(f"/api/projects/{pid}/agile").json()
    return data, [s for s in data["sprints"] if s["status"] == "planned"]


def test_the_manager_reschedules_edits_and_adds_upcoming_sprints(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, INTRANET)["id"]
    data, planned = upcoming(julie, pid)
    assert data["can_edit"] and len(planned) == 2
    last = max(planned, key=lambda s: s["end_date"])
    # Décaler le dernier sprint à venir d'une semaine, changer son nom et son objectif
    start = date.fromisoformat(last["start_date"]) + timedelta(days=7)
    end = date.fromisoformat(last["end_date"]) + timedelta(days=7)
    body = {
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "name": "Sprint 4 · documents",
        "goal": "Classement des documents",
    }
    r = julie.patch(f"/api/sprints/{last['id']}", json=body)
    assert r.status_code == 200, r.text
    moved = next(s for s in r.json()["sprints"] if s["id"] == last["id"])
    assert (moved["start_date"], moved["name"], moved["goal"]) == (
        start.isoformat(),
        "Sprint 4 · documents",
        "Classement des documents",
    )
    # Un chevauchement est refusé et nommé
    first = min(planned, key=lambda s: s["start_date"])
    clash = julie.patch(
        f"/api/sprints/{first['id']}", json={"end_date": (start + timedelta(days=1)).isoformat()}
    )
    assert clash.status_code == 409
    # Une story du backlog rejoint un sprint à venir
    story = next(s for s in data["stories"] if s["sprint_id"] is None)
    r = julie.patch(f"/api/stories/{story['id']}", json={"sprint_id": first["id"]})
    assert r.status_code == 200, r.text
    # Il reste de la place pour planifier un sprint de plus, à la suite
    r = julie.post(
        f"/api/projects/{pid}/sprints",
        json={
            "kind": "sprint",
            "start_date": (end + timedelta(days=1)).isoformat(),
            "end_date": (end + timedelta(days=14)).isoformat(),
            "goal": "Accès mobile",
        },
    )
    assert r.status_code == 201, r.text
    assert len([s for s in r.json()["sprints"] if s["status"] == "planned"]) == 3


def test_a_contributor_works_in_the_sprint_but_does_not_replan_it(as_user):
    lea = as_user("Léa Fabre")
    pid = named(lea, INTRANET)["id"]
    data, planned = upcoming(lea, pid)
    assert not data["can_edit"] and data["can_contribute"]
    r = lea.patch(f"/api/sprints/{planned[0]['id']}", json={"goal": "Autre objectif"})
    assert r.status_code == 403


@pytest.mark.parametrize("name", ["Sophie Garnier", "Julie Bernard", "Yanis Belkacem"])
def test_the_intranet_is_visible_to_its_team_and_the_direction(as_user, name):
    person = as_user(name)
    assert named(person, INTRANET)["method"] == "scrum"


@pytest.mark.parametrize(
    "name",
    [
        "Thomas Roux",
        "Marc Lefèvre",
        # Nadia Haddad, qui l'a demandé, le lit (audit 0.1.10) : voir test_demo_0110.py
        "Karim Benali",
        "Paul Mercier",
        "Antoine Pagès",
    ],
)
def test_the_intranet_is_not_found_by_others(db, as_user, name):
    with db() as session:
        project = session.scalar(select(Project).where(Project.name == INTRANET))
        sprint = session.scalars(
            select(Sprint).where(
                Sprint.project_id == project.id, Sprint.status == SprintStatus.planned
            )
        ).first()
    person = as_user(name)
    listed = {p["name"] for p in person.get("/api/projects").json()}
    assert INTRANET not in listed
    assert person.get(f"/api/projects/{project.id}").status_code == 404
    assert person.get(f"/api/projects/{project.id}/agile").status_code == 404
    r = person.patch(f"/api/sprints/{sprint.id}", json={"goal": "Intrusion"})
    assert r.status_code == 404
