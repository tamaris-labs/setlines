"""Sprint Planning (lot CJ) : l'équipe choisit les stories, les découpe en tâches estimées en
heures, et confronte cet engagement à sa capacité (vélocité en points, disponibilité en heures).

Capacité d'une personne sur le sprint : saisie par le responsable, sinon jours ouvrés du sprint,
absences retranchées (0.6.6, décision « Partout » : `core/availability.py`), × 6 h (une journée
de 7 h moins le temps des réunions et de l'imprévu). Charge : heures estimées
des tâches du sprint qui lui sont affectées. Les tâches d'une story sont ses éléments de travail
(`work_item`), sous-tâches comprises.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.agile.sprints import _sprint
from app.agile.team_people import absences_of, working_days
from app.collaboration.notify import access_of
from app.core.auth import Context, Ctx
from app.core.availability import team_capacity
from app.core.holidays import count_working_days
from app.models import (
    AccountType,
    Membership,
    RoleAssignment,
    Scope,
    Sprint,
    Story,
    StoryStatus,
    TeamMember,
    User,
    WorkItem,
)

router = APIRouter(prefix="/api", tags=["agile"])

HOURS_PER_DAY = 6


class PersonLoad(BaseModel):
    user_id: uuid.UUID
    name: str
    capacity: float
    #: Capacité saisie (sinon calculée)
    set: bool
    assigned: float
    tasks: int
    #: Product owner du sprint : listé, mais hors capacité de l'équipe (E28)
    po: bool = False


class PlanningOut(BaseModel):
    sprint_id: uuid.UUID
    days: int
    points: int
    hours: float
    unestimated: int
    unassigned_hours: float
    capacity: float
    people: list[PersonLoad]


class CapacityIn(BaseModel):
    user_id: uuid.UUID
    #: Heures disponibles sur le sprint ; vide : revenir au calcul
    hours: float | None = Field(default=None, ge=0, le=400)


def team_of(ctx: Context, project_id: uuid.UUID) -> list[User]:
    """Les personnes qui contribuent au projet (rôle direct ou par équipe), hors prestataires."""
    session = ctx.session
    ids: set[uuid.UUID] = set()
    rows = session.scalars(
        select(RoleAssignment).where(
            RoleAssignment.tenant_id == ctx.tenant.id,
            RoleAssignment.scope == Scope.project,
            RoleAssignment.scope_id == project_id,
        )
    ).all()
    for r in rows:
        if r.user_id:
            ids.add(r.user_id)
        if r.team_id:
            ids |= set(
                session.scalars(select(TeamMember.user_id).where(TeamMember.team_id == r.team_id))
            )
    people = []
    for uid in ids:
        m = session.scalar(
            select(Membership).where(
                Membership.tenant_id == ctx.tenant.id, Membership.user_id == uid
            )
        )
        if m is None or m.account_type == AccountType.vendor:
            continue
        a = access_of(ctx, uid, project_id)
        if a is not None and a.can_update_progress:
            people.append(session.get(User, uid))
    return sorted((p for p in people if p), key=lambda u: u.name)


def planning_out(ctx: Context, sp: Sprint) -> PlanningOut:
    session = ctx.session
    stories = list(session.scalars(select(Story).where(Story.sprint_id == sp.id)))
    items = list(
        session.scalars(select(WorkItem).where(WorkItem.story_id.in_([s.id for s in stories])))
    )
    days = count_working_days(sp.start_date, sp.end_date)
    saved: dict = sp.capacity or {}
    people = {u.id: u for u in team_of(ctx, sp.project_id)}
    for w in items:  # une personne affectée reste visible même hors de l'équipe déclarée
        if w.assignee_id and w.assignee_id not in people:
            user = session.get(User, w.assignee_id)
            if user:
                people[user.id] = user
    free = team_capacity(
        people,
        absences_of(ctx, set(people), sp.start_date, sp.end_date),
        working_days(sp.start_date, sp.end_date),
    )
    loads = []
    for uid, user in sorted(people.items(), key=lambda kv: kv[1].name):
        mine = [w for w in items if w.assignee_id == uid]
        cap = saved.get(str(uid))
        loads.append(
            PersonLoad(
                user_id=uid,
                name=user.name,
                capacity=float(cap) if cap is not None else free[uid] * HOURS_PER_DAY,
                set=cap is not None,
                assigned=sum(w.estimate_hours or 0 for w in mine),
                tasks=len(mine),
                po=uid == sp.product_owner_id,
            )
        )
    return PlanningOut(
        sprint_id=sp.id,
        days=days,
        points=sum(s.points or 0 for s in stories),
        hours=sum(w.estimate_hours or 0 for w in items),
        unestimated=sum(1 for w in items if w.estimate_hours is None),
        unassigned_hours=sum(w.estimate_hours or 0 for w in items if not w.assignee_id),
        # Le product owner ne porte pas de tâche du sprint : sa capacité n'entre pas dans celle de
        # l'équipe (E28)
        capacity=sum(p.capacity for p in loads if not p.po),
        people=loads,
    )


@router.get("/sprints/{sprint_id}/planning", response_model=PlanningOut)
def read_planning(sprint_id: uuid.UUID, ctx: Ctx) -> PlanningOut:
    sp, _, _ = _sprint(ctx, sprint_id)
    return planning_out(ctx, sp)


@router.put("/sprints/{sprint_id}/capacity", response_model=PlanningOut)
def set_capacity(sprint_id: uuid.UUID, body: CapacityIn, ctx: Ctx) -> PlanningOut:
    """Disponibilité d'une personne sur le sprint (congés, temps partiel) : le responsable."""
    sp, project, _ = _sprint(ctx, sprint_id, "edit")
    if body.user_id not in {u.id for u in team_of(ctx, project.id)}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Personne hors de l'équipe")
    saved = dict(sp.capacity or {})
    if body.hours is None:
        saved.pop(str(body.user_id), None)
    else:
        saved[str(body.user_id)] = body.hours
    sp.capacity = saved
    ctx.session.flush()
    return planning_out(ctx, sp)


class ProductOwnerIn(BaseModel):
    #: Vide : le sprint n'a pas de product owner distinct
    user_id: uuid.UUID | None = None


@router.put("/sprints/{sprint_id}/product-owner", response_model=PlanningOut)
def set_product_owner(sprint_id: uuid.UUID, body: ProductOwnerIn, ctx: Ctx) -> PlanningOut:
    """Product owner du sprint (E28) : une personne de l'équipe, comptée hors capacité. Le
    responsable le nomme ; le sprint suivant le reprend."""
    sp, project, _ = _sprint(ctx, sprint_id, "edit")
    if body.user_id is not None and body.user_id not in {u.id for u in team_of(ctx, project.id)}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Personne hors de l'équipe")
    sp.product_owner_id = body.user_id
    ctx.session.flush()
    return planning_out(ctx, sp)


def open_tasks(ctx: Context, story_id: uuid.UUID) -> int:
    return len(
        ctx.session.scalars(
            select(WorkItem.id).where(
                WorkItem.story_id == story_id, WorkItem.status != StoryStatus.done
            )
        ).all()
    )
