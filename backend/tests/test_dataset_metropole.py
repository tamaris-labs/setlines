"""Jeu d'exemple « Métropole » (0.2.5) : chargé dans une organisation vide, retiré, rechargé."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.db import Base, enforce_sqlite_foreign_keys
from app.models import (
    Attachment,
    Benefit,
    BudgetLine,
    Comment,
    Membership,
    OrgUnit,
    Project,
    ProjectKind,
    Request,
    RequestStatus,
    Risk,
    Task,
    Tenant,
    User,
    Weather,
    WeatherReport,
)
from app.organisation import sample_data

DOMAIN = "essaimetropole.exemple.invalid"


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    enforce_sqlite_foreign_keys(engine)
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as s:
        yield s
    engine.dispose()


def _count(session, model, tenant):
    return session.scalar(
        select(func.count()).select_from(model).where(model.tenant_id == tenant.id)
    )


def test_metropole_loads_clears_and_reloads(session, tmp_path, monkeypatch):
    monkeypatch.setattr("demo.seed_metropole._storage_root", lambda: tmp_path)
    tenant = Tenant(name="Essai Metropole")
    session.add(tenant)
    session.commit()
    assert sample_data.is_empty(session, tenant)

    sample_data.load(session, tenant, "metropole")
    session.commit()
    assert tenant.sample_dataset == "metropole" and tenant.sector == "public"

    projects = list(session.scalars(select(Project).where(Project.tenant_id == tenant.id)))
    assert len(projects) == 32
    assert sum(p.kind == ProjectKind.program for p in projects) == 5
    assert sum(p.kind == ProjectKind.subproject for p in projects) == 15
    assert {p.weather for p in projects} == {Weather.calm, Weather.swell, Weather.rough}
    for p in projects:
        assert p.start_date <= p.end_date, p.name
        assert float(p.budget_planned) >= 0
    # Budgets en investissement et fonctionnement, planning, risques, jalons protégés
    assert _count(session, BudgetLine, tenant) > 40
    # Gains financiers (0.5.0, lot 7) : le retour sur investissement n'est plus vide
    gains = session.scalars(select(Benefit).where(Benefit.tenant_id == tenant.id)).all()
    assert sum(1 for b in gains if b.annual_value) >= 2
    assert _count(session, Risk, tenant) >= 25
    # Une description développée par projet, des sources citées par lien, des documents
    for p in projects:
        assert p.objective and len(p.objective) > 250, p.name
    texts = [p.objective for p in projects]
    texts += [
        c.body for c in session.scalars(select(Comment).where(Comment.tenant_id == tenant.id))
    ]
    texts += [
        w.comment or ""
        for w in session.scalars(select(WeatherReport).where(WeatherReport.tenant_id == tenant.id))
    ]
    assert sum("https://" in text for text in texts) >= 10
    assert any("dsi13.org" in text for text in texts)
    attachments = session.scalars(select(Attachment).where(Attachment.tenant_id == tenant.id)).all()
    assert len(attachments) >= 3
    for a in attachments:
        data = (tmp_path / a.storage_key).read_bytes()
        assert data.startswith(b"%PDF") and len(data) == a.size
    protected = session.scalars(
        select(Task).where(Task.tenant_id == tenant.id, Task.due_date.is_not(None))
    ).all()
    assert any(task.due_date < task.start_date for task in protected)  # au moins un menacé
    # Structure : direction générale, DSI, cinq pôles
    assert _count(session, OrgUnit, tenant) == 7
    # Demandes des communes à arbitrer
    requests = session.scalars(select(Request).where(Request.tenant_id == tenant.id)).all()
    assert sum(r.status == RequestStatus.arbitration for r in requests) == 4
    assert all(r.scores for r in requests if r.status == RequestStatus.arbitration)

    # Toutes les personnes du jeu sont sur le domaine fictif
    people = session.scalars(
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.tenant_id == tenant.id)
    ).all()
    assert len(people) == 22
    assert all(u.email.endswith(f"@{DOMAIN}") for u in people)

    # Retiré entièrement
    sample_data.clear(session, tenant)
    session.commit()
    assert tenant.sample_dataset is None
    for model in (Project, Risk, Request, OrgUnit, BudgetLine, Membership, Attachment, Comment):
        assert _count(session, model, tenant) == 0, model.__name__
    assert not session.scalars(select(User).where(User.email.endswith(DOMAIN))).all()

    # Et rechargé
    assert sample_data.is_empty(session, tenant)
    sample_data.load(session, tenant, "metropole")
    session.commit()
    assert _count(session, Project, tenant) == 32


def test_metropole_shows_typed_links_and_actual_dates(session, tmp_path, monkeypatch):
    """0.4.0 (plan § 8) : un projet avec un lien DD et un lien FF, sa référence figée et ses dates
    réelles ; les liens respectent les dates du jeu (le calcul ne déplace aucune barre)."""
    from app.models import Dependency
    from app.planning.schedule import propagate

    monkeypatch.setattr("demo.seed_metropole._storage_root", lambda: tmp_path)
    tenant = Tenant(name="Essai Metropole")
    session.add(tenant)
    session.commit()
    sample_data.load(session, tenant, "metropole")
    links = list(session.scalars(select(Dependency).where(Dependency.tenant_id == tenant.id)))
    assert sorted(d.link_type for d in links) == ["FF", "SS"]
    project = session.get(Project, session.get(Task, links[0].successor_id).project_id)
    assert project.reference and project.reference["tasks"]
    tasks = list(session.scalars(select(Task).where(Task.project_id == project.id)))
    assert any(t.actual_start for t in tasks)
    before = {t.id: (t.start_date, t.end_date) for t in tasks}
    propagate(tasks, links)
    assert {t.id: (t.start_date, t.end_date) for t in tasks} == before


def test_metropole_shows_the_load_by_person(session, tmp_path, monkeypatch):
    """0.4.2 (plan § 4, lot 6) : deux personnes affectées sur plusieurs projets, une tâche partagée
    à 50 % entre deux personnes, un temps partiel sur quatre jours et une absence."""
    from app.models import Absence, TaskAssignment

    monkeypatch.setattr("demo.seed_metropole._storage_root", lambda: tmp_path)
    tenant = Tenant(name="Essai Metropole")
    session.add(tenant)
    session.commit()
    sample_data.load(session, tenant, "metropole")
    people = {u.name: u for u in session.scalars(select(User))}
    rows = list(
        session.scalars(select(TaskAssignment).where(TaskAssignment.tenant_id == tenant.id))
    )

    def projects_of(name):
        tasks = [session.get(Task, r.task_id) for r in rows if r.user_id == people[name].id]
        return {t.project_id for t in tasks}

    assert len(projects_of("Céline Marquet")) == 2
    assert len(projects_of("Rachid Haddad")) == 3
    halves = {}
    for r in rows:
        if r.allocation_pct == 50:
            halves.setdefault(r.task_id, set()).add(r.user_id)
    assert {people["Aurélie Tessier"].id, people["Pauline Gimenez"].id} in halves.values()
    part = session.scalar(
        select(Membership).where(
            Membership.tenant_id == tenant.id, Membership.user_id == people["Pauline Gimenez"].id
        )
    )
    assert (part.work_pct, part.work_days) == (80, "1234")
    assert session.scalar(select(Absence).where(Absence.user_id == people["Aurélie Tessier"].id))
