"""Métriques d'un sprint et d'un projet agile (burndown, burnup, vélocité, flux), lecture seule.

Droits : ceux de la lecture du projet.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from fastapi import APIRouter
from sqlalchemy import select

from app.agile.agile import (
    Flow,
    Item,
    SprintFacts,
    burndown,
    burnup,
    cumulative_flow,
    flow_times,
    velocity,
)
from app.agile.sprints import _project, _rows, _sprint
from app.core.auth import Ctx
from app.models import Story, StoryStatus, WorkItem

router = APIRouter(prefix="/api", tags=["agilité"])


def _day(moment: datetime | None) -> date | None:
    return moment.date() if moment else None


@router.get("/sprints/{sprint_id}/metrics")
def sprint_metrics(sprint_id: uuid.UUID, ctx: Ctx) -> dict:
    sp, project, _ = _sprint(ctx, sprint_id)
    stories = list(ctx.session.scalars(select(Story).where(Story.sprint_id == sp.id)))
    items = [
        Item(s.points or 0, _day(s.done_at) if s.status == StoryStatus.done else None)
        for s in stories
    ]
    today = min(ctx.today, sp.end_date)
    # Heures restantes des tâches (lot CJ) : estimation des tâches pas finies, jour par jour
    tasks = ctx.session.scalars(
        select(WorkItem).where(WorkItem.story_id.in_([s.id for s in stories]))
    ).all()
    hours = [
        Item(w.estimate_hours or 0, _day(w.done_at) if w.status == StoryStatus.done else None)
        for w in tasks
    ]
    return {
        "sprint": sp.name,
        "burndown_hours": burndown(hours, sp.start_date, sp.end_date, today)
        if any(w.estimate_hours for w in tasks)
        else [],
        "burndown": burndown(items, sp.start_date, sp.end_date, today),
        "burnup": burnup(items, sp.start_date, sp.end_date, today),
    }


@router.get("/projects/{project_id}/agile/metrics")
def project_metrics(project_id: uuid.UUID, ctx: Ctx) -> dict:
    project, _ = _project(ctx, project_id)
    sprints, stories = _rows(ctx, project)
    facts = [
        SprintFacts(sp.name, sp.kind.value, sp.status.value, sp.committed_points, sp.done_points)
        for sp in sprints
    ]
    flows = [
        Flow(s.created_at.date(), [(e.at.date(), e.status.value) for e in s.events])
        for s in stories
    ]
    start = min((f.created for f in flows), default=ctx.today)
    start = max(start, ctx.today.replace(day=1) if (ctx.today - start).days > 90 else start)
    return {
        "velocity": velocity(facts),
        "cumulative_flow": cumulative_flow(flows, start, ctx.today) if flows else [],
        "flow_times": flow_times(
            [(s.created_at.date(), _day(s.started_at), _day(s.done_at)) for s in stories]
        ),
    }
