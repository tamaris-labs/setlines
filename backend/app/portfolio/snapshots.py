"""Photos hebdomadaires du portefeuille (lot CM) : curseur temporel de Spot, bilan de mi-mandat.

Une photo par projet et par semaine, datée du lundi. La veille quotidienne la prend une fois
par semaine (rien si elle existe déjà) ; elle n'est jamais modifiée ensuite. À la lecture, la
valeur d'un projet à une date est sa dernière photo à cette date ; un projet sans photo à cette
date n'existait pas encore.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Project, ProjectSnapshot


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def take(session: Session, tenant_id: uuid.UUID | None = None, today: date | None = None) -> int:
    """Photo de la semaine pour chaque projet (d'une organisation, ou de toutes) ; idempotent."""
    week = monday(today or date.today())
    q = select(Project)
    if tenant_id is not None:
        q = q.where(Project.tenant_id == tenant_id)
    done = set(
        session.scalars(select(ProjectSnapshot.project_id).where(ProjectSnapshot.taken_on == week))
    )
    n = 0
    for p in session.scalars(q):
        if p.id in done:
            continue
        session.add(snapshot_of(p, week))
        n += 1
    session.flush()
    return n


def snapshot_of(p: Project, week: date, **override) -> ProjectSnapshot:
    values = {
        "status": p.status.value if hasattr(p.status, "value") else str(p.status),
        "weather": p.weather.value if hasattr(p.weather, "value") else str(p.weather),
        "progress": p.progress or 0,
        "budget_planned": p.budget_planned or 0,
        "budget_committed": p.budget_committed or 0,
        "budget_spent": p.budget_spent or 0,
        "start_date": p.start_date,
        "end_date": p.end_date,
    }
    values.update(override)
    return ProjectSnapshot(tenant_id=p.tenant_id, project_id=p.id, taken_on=week, **values)


def dates(session: Session, tenant_id: uuid.UUID) -> list[date]:
    return list(
        session.scalars(
            select(ProjectSnapshot.taken_on)
            .where(ProjectSnapshot.tenant_id == tenant_id)
            .group_by(ProjectSnapshot.taken_on)
            .order_by(ProjectSnapshot.taken_on)
        )
    )


def at(session: Session, tenant_id: uuid.UUID, when: date) -> dict[uuid.UUID, ProjectSnapshot]:
    """Dernière photo de chaque projet à la date donnée (incluse)."""
    latest = (
        select(ProjectSnapshot.project_id, func.max(ProjectSnapshot.taken_on).label("on"))
        .where(ProjectSnapshot.tenant_id == tenant_id, ProjectSnapshot.taken_on <= when)
        .group_by(ProjectSnapshot.project_id)
        .subquery()
    )
    rows = session.scalars(
        select(ProjectSnapshot).join(
            latest,
            (ProjectSnapshot.project_id == latest.c.project_id)
            & (ProjectSnapshot.taken_on == latest.c.on),
        )
    )
    return {r.project_id: r for r in rows}
