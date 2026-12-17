"""Feuille de temps validée (0.4.3, lot 2), sur les projets qui le demandent.

- Option du projet (`Project.time_validation`), coupée par défaut : sans elle, la saisie reste
  celle d'avant (aucune semaine à envoyer, rien de verrouillé).
- La personne envoie sa semaine (« Envoyer ma semaine ») : une ligne `TimesheetWeek` par projet
  à temps validés où elle a saisi du temps. Envoyée, la semaine ne change plus ; le responsable
  du projet la valide (verrouillée pour de bon) ou la renvoie avec un motif (de nouveau
  modifiable). Le verrou tient pour l'écran, l'API et l'assistant : tous passent par `log_time`,
  qui refuse un temps d'une semaine verrouillée.
- Préremplissage : la semaine se remplit depuis les affectations de la 0.4.2 (100 % → la
  journée, 25 à 74 % → la demi-journée), sans toucher une case déjà saisie ni un jour d'absence.

Droits : chacun n'envoie que ses temps ; valide ou renvoie qui peut modifier le projet
(responsable, pilote, administration, `Access.can_edit`) ; un projet invisible est introuvable.
Les temps d'autrui ne se lisent ici que pour les semaines à valider de ses projets.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.auth import Ctx, SettingsDep
from app.models import (
    Absence,
    Membership,
    Project,
    Task,
    TaskAssignment,
    TimeEntry,
    TimesheetWeek,
    User,
)

router = APIRouter(prefix="/api", tags=["temps passés"])

#: Semaine qui ne se modifie plus : envoyée (en attente) ou validée
LOCKED = ("submitted", "approved")
#: Semaine validée par la personne qui l'a saisie : signalée, jamais interdite (question 5)
SELF_APPROVED = "validée par la personne elle-même"
STATUS_LABEL = {
    "draft": "à envoyer",
    "submitted": "envoyée",
    "approved": "validée",
    "returned": "renvoyée",
}


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def week_of(session, project_id: uuid.UUID, user_id: uuid.UUID, week: date) -> TimesheetWeek | None:
    return session.scalar(
        select(TimesheetWeek).where(
            TimesheetWeek.project_id == project_id,
            TimesheetWeek.user_id == user_id,
            TimesheetWeek.week == week,
        )
    )


def is_locked(session, project: Project, user_id: uuid.UUID, day: date) -> bool:
    """Le temps de cette personne ce jour-là sur ce projet est-il verrouillé ?"""
    if not project.time_validation:
        return False
    state = week_of(session, project.id, user_id, monday(day))
    return state is not None and state.status in LOCKED


def refuse_if_locked(session, project: Project, user_id: uuid.UUID, day: date) -> None:
    if is_locked(session, project, user_id, day):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Semaine envoyée ou validée : ce temps ne se modifie plus. Demandez au responsable "
            "du projet de vous la renvoyer",
        )


def states_for(session, user_id: uuid.UUID, week: date) -> dict[uuid.UUID, TimesheetWeek]:
    """États de la semaine de la personne, par projet."""
    return {
        s.project_id: s
        for s in session.scalars(
            select(TimesheetWeek).where(
                TimesheetWeek.user_id == user_id, TimesheetWeek.week == week
            )
        )
    }


# --- Préremplissage depuis les affectations (0.4.2) ---


def planned_half_days(pct: int) -> int:
    """Demi-journées par jour ouvré pour une affectation : la journée dès 75 %, la demi-journée
    de 25 à 74 %, rien en dessous (le préremplissage ne saisit pas un quart de journée)."""
    return 2 if pct >= 75 else 1 if pct >= 25 else 0


def planned_cells(
    session, user_id: uuid.UUID, tasks: list[Task], days: list[date]
) -> dict[uuid.UUID, dict[str, int]]:
    """Ce que les affectations prévoient, par tâche et par jour, hors jours d'absence."""
    if not tasks:
        return {}
    by_task = {
        a.task_id: a.allocation_pct
        for a in session.scalars(
            select(TaskAssignment).where(
                TaskAssignment.user_id == user_id,
                TaskAssignment.task_id.in_([t.id for t in tasks]),
            )
        )
    }
    away: set[date] = set()
    for a in session.scalars(
        select(Absence).where(
            Absence.user_id == user_id,
            Absence.start_date <= days[-1],
            Absence.end_date >= days[0],
        )
    ):
        if not a.half_day:
            away |= {d for d in days if a.start_date <= d <= a.end_date}
    out: dict[uuid.UUID, dict[str, int]] = {}
    for task in tasks:
        half = planned_half_days(by_task.get(task.id, 0))
        if not half:
            continue
        cells = {
            d.isoformat(): half
            for d in days
            if task.start_date <= d <= task.end_date and d not in away and d.weekday() < 5
        }
        if cells:
            out[task.id] = cells
    return out


# --- Envoyer ma semaine ---


class WeekIn(BaseModel):
    #: Un jour de la semaine (ramené au lundi)
    start: date


class SubmitOut(BaseModel):
    #: Projets dont la semaine vient d'être envoyée
    sent: list[str]
    #: Jours ouvrés passés de la semaine sans leur journée complète (0.5.0, lot 7) : averti, la
    #: semaine part quand même
    missing: list[date] = []


@router.post("/me/time/submit", response_model=SubmitOut)
def submit_week(body: WeekIn, ctx: Ctx) -> SubmitOut:
    """Envoyer sa semaine aux responsables des projets à temps validés où l'on a saisi du temps."""
    week = monday(body.start)
    if week > ctx.today:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Semaine à venir")
    entries = ctx.session.scalars(
        select(TimeEntry).where(
            TimeEntry.tenant_id == ctx.tenant.id,
            TimeEntry.user_id == ctx.user.id,
            TimeEntry.day >= week,
            TimeEntry.day <= week + timedelta(days=6),
        )
    ).all()
    states = states_for(ctx.session, ctx.user.id, week)
    sent: list[str] = []
    for project_id in sorted({e.project_id for e in entries}, key=str):
        project = ctx.session.get(Project, project_id)
        # Des temps saisis suffisent : une personne affectée hors de l'équipe (0.5.0, lot 7) ne
        # lit pas le projet mais envoie la semaine de sa tâche
        if project is None or not project.time_validation:
            continue
        state = states.get(project_id)
        if state is not None and state.status in LOCKED:
            continue
        if state is None:
            state = TimesheetWeek(
                tenant_id=ctx.tenant.id,
                project_id=project_id,
                user_id=ctx.user.id,
                person_name=ctx.user.name,
                week=week,
            )
            ctx.session.add(state)
        state.status, state.reason = "submitted", None
        state.submitted_at = datetime.now(UTC)
        state.decided_by = state.decided_at = None
        sent.append(project.name)
    if not sent:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Rien à envoyer : aucun temps cette semaine sur un projet à temps validés, ou "
            "semaine déjà envoyée",
        )
    ctx.session.flush()
    return SubmitOut(sent=sent, missing=missing_days(entries, week, ctx.today))


def missing_days(entries, week: date, today: date) -> list[date]:
    """Jours ouvrés de la semaine, avant aujourd'hui, sans deux demi-journées saisies (pur) ;
    même règle que le bandeau de « Ma semaine » (aujourd'hui n'est pas encore fini)."""
    filled: dict[date, int] = {}
    for e in entries:
        filled[e.day] = filled.get(e.day, 0) + e.half_days
    days_ = [week + timedelta(days=i) for i in range(5)]
    return [d for d in days_ if d < today and filled.get(d, 0) < 2]


class PrefillOut(BaseModel):
    #: Demi-journées saisies par le préremplissage
    filled: int


@router.post("/me/time/prefill", response_model=PrefillOut)
def prefill_week(body: WeekIn, ctx: Ctx) -> PrefillOut:
    """Remplir les cases vides de la semaine depuis ses affectations, jusqu'à aujourd'hui.

    Une case déjà saisie, un jour complet, une semaine verrouillée ou un jour d'absence ne
    changent pas ; chaque temps passe par les mêmes règles que la saisie à la main."""
    from app.resources.timesheet import TimeIn, log_time, my_week

    week = my_week(ctx, monday(body.start))
    # Un jour non travaillé se saisit avec un type (1.1.8) : jamais prérempli
    days = [d for d in week.days if d <= ctx.today and d not in week.off_days]
    tasks = list(
        ctx.session.scalars(select(Task).where(Task.id.in_([r.task_id for r in week.rows])))
    )
    plan = planned_cells(ctx.session, ctx.user.id, tasks, days)
    totals = dict(week.totals)
    filled = 0
    for row in week.rows:
        if row.locked:
            continue
        for day, half in sorted(plan.get(row.task_id, {}).items()):
            if row.cells.get(day):
                continue
            room = 2 - totals.get(day, 0)
            half = min(half, room)
            if half <= 0:
                continue
            log_time(TimeIn(task_id=row.task_id, day=date.fromisoformat(day), half_days=half), ctx)
            totals[day] = totals.get(day, 0) + half
            filled += half
    return PrefillOut(filled=filled)


# --- Valider (responsable du projet) ---


class ApprovalLine(BaseModel):
    task: str
    task_code: str | None = None
    #: Date ISO → demi-journées
    cells: dict[str, int]


class ApprovalOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    project: str
    project_code: str | None = None
    person: str
    week: date
    days: float
    lines: list[ApprovalLine]
    submitted_at: datetime | None = None
    #: Semaine du valideur lui-même (0.5.0, lot 7) : permise, mais signalée
    own: bool = False


class MissingOut(BaseModel):
    """Semaine non envoyée sur un projet (0.6.1, étude personnes défaillantes § 5 A) : les noms
    ne se lisent qu'ici, par qui valide les temps du projet ; ailleurs, des comptes seulement."""

    project_id: uuid.UUID
    project: str
    project_code: str | None = None
    week: date
    people: list[str]


class ApprovalsOut(BaseModel):
    items: list[ApprovalOut]
    #: Semaine passée non envoyée, par projet que l'on peut modifier
    missing: list[MissingOut] = []


def _approvable(ctx) -> list[Project]:
    ids = [p for p in ctx.directory.projects if ctx.access(p).can_edit]
    if not ids:
        return []
    return list(
        ctx.session.scalars(
            select(Project).where(Project.id.in_(ids), Project.time_validation.is_(True))
        )
    )


def _item(ctx, state: TimesheetWeek, project: Project) -> ApprovalOut:
    entries = ctx.session.scalars(
        select(TimeEntry).where(
            TimeEntry.project_id == project.id,
            TimeEntry.user_id == state.user_id,
            TimeEntry.day >= state.week,
            TimeEntry.day <= state.week + timedelta(days=6),
        )
    ).all()
    tasks = {t.id: t.name for t in project.tasks}
    codes = {t.id: t.code for t in project.tasks}
    lines: dict[uuid.UUID, dict[str, int]] = {}
    for e in entries:
        lines.setdefault(e.task_id, {})[e.day.isoformat()] = e.half_days
    return ApprovalOut(
        id=state.id,
        project_id=project.id,
        project=project.name,
        project_code=project.code,
        person=state.person_name,
        week=state.week,
        days=sum(e.half_days for e in entries) / 2,
        lines=[
            ApprovalLine(task=tasks.get(k, "?"), task_code=codes.get(k), cells=v)
            for k, v in sorted(lines.items(), key=lambda kv: tasks.get(kv[0], ""))
        ],
        submitted_at=state.submitted_at,
        own=state.user_id == ctx.user.id,
    )


def _missing(ctx, projects: dict[uuid.UUID, Project]) -> list[MissingOut]:
    """Qui n'a pas envoyé la semaine passée sur ces projets (membres actifs seulement)."""
    from app.collaboration.timesheet_reminders import unsent_weeks

    week = monday(ctx.today) - timedelta(days=7)
    by_project: dict[uuid.UUID, set[uuid.UUID]] = {}
    for (_, user_id), ids in unsent_weeks(ctx.session, list(projects), week).items():
        for project_id in ids:
            by_project.setdefault(project_id, set()).add(user_id)
    people = by_project.values()
    names = {
        u.id: u.name
        for u in ctx.session.scalars(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(
                Membership.tenant_id == ctx.tenant.id,
                Membership.active.is_(True),
                User.id.in_({u for ids in people for u in ids}),
            )
        )
    }
    return [
        MissingOut(
            project_id=project_id,
            project=projects[project_id].name,
            project_code=projects[project_id].code,
            week=week,
            people=sorted(names[u] for u in users if u in names),
        )
        for project_id, users in sorted(by_project.items(), key=lambda kv: projects[kv[0]].name)
        if any(u in names for u in users)
    ]


@router.get("/time/approvals", response_model=ApprovalsOut)
def read_approvals(ctx: Ctx) -> ApprovalsOut:
    """Semaines envoyées sur les projets que l'on peut modifier, à valider ou renvoyer, et la
    semaine passée non envoyée (les noms, seulement ici)."""
    projects = {p.id: p for p in _approvable(ctx)}
    if not projects:
        return ApprovalsOut(items=[])
    states = ctx.session.scalars(
        select(TimesheetWeek)
        .where(
            TimesheetWeek.project_id.in_(list(projects)),
            TimesheetWeek.status == "submitted",
        )
        .order_by(TimesheetWeek.week, TimesheetWeek.person_name)
    ).all()
    return ApprovalsOut(
        items=[_item(ctx, s, projects[s.project_id]) for s in states],
        missing=_missing(ctx, projects),
    )


class DecisionIn(BaseModel):
    decision: Literal["approve", "return"]
    #: Motif du renvoi, obligatoire pour renvoyer
    reason: str | None = Field(default=None, max_length=300)


@router.post("/time/approvals/{week_id}", response_model=ApprovalsOut)
def decide(week_id: uuid.UUID, body: DecisionIn, ctx: Ctx, settings: SettingsDep) -> ApprovalsOut:
    state = ctx.session.get(TimesheetWeek, week_id)
    if state is None or state.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Semaine introuvable")
    access = ctx.access(state.project_id)
    if not access.can_read:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Semaine introuvable")
    if not access.can_edit:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Seul le responsable du projet valide les temps"
        )
    if state.status != "submitted":
        raise HTTPException(status.HTTP_409_CONFLICT, "Semaine déjà traitée")
    reason = (body.reason or "").strip() or None
    if body.decision == "return" and not reason:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Dites pourquoi vous la renvoyez"
        )
    project = ctx.session.get(Project, state.project_id)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Semaine introuvable")
    state.status = "approved" if body.decision == "approve" else "returned"
    state.reason = reason if body.decision == "return" else None
    state.decided_by, state.decided_at = ctx.user.name, datetime.now(UTC)
    verb = "validée" if body.decision == "approve" else "renvoyée"
    # Validée par la personne elle-même (0.5.0, lot 7) : permis, signalé au journal du projet
    if body.decision == "approve" and state.user_id == ctx.user.id:
        verb = SELF_APPROVED
    ctx.log(
        "time",
        f"Semaine du {state.week:%d/%m/%Y} de {state.person_name} {verb}",
        project,
    )
    if body.decision == "return" and state.user_id is not None:
        from app.collaboration.notify import notify

        notify(
            ctx.session,
            settings,
            ctx.tenant.id,
            state.user_id,
            key=f"time-returned:{state.id}:{state.decided_at:%Y%m%d%H%M%S}",
            kind="time-returned",
            title=f"Semaine du {state.week:%d/%m/%Y} renvoyée : {project.name}",
            body=reason,
            link="#/",
            project_id=project.id,
            code=project.code,
        )
    ctx.session.flush()
    return read_approvals(ctx)
