"""Temps passés (lot U, décidé le 29 octobre).

- Saisie à la demi-journée, par la personne elle-même, sans validation du responsable.
- Facultative, ou obligatoire selon un réglage du projet : « obligatoire » ne bloque rien, il
  signale les jours ouvrés passés sans saisie (ma semaine).
- « Reste à faire » facultatif à chaque saisie : s'il est renseigné, l'avancement de la tâche
  devient passé ÷ (passé + reste), la mesure la plus fiable (le temps consommé seul n'est pas
  un avancement).
- Valorisation au taux journalier de l'équipe, en vigueur le jour du temps passé ; jamais pour
  un prestataire (son coût est dans les commandes) ; visible seulement de qui voit les montants.

Droits : on saisit sur une tâche dont on peut mettre à jour l'avancement (contributeur et
au-dessus ; prestataire, sur les tâches confiées à son entreprise). Chacun voit ses temps ; le
responsable et les lecteurs du projet en voient les totaux.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.access import VENDOR_REFUSAL, Access
from app.core.auth import Ctx, teams_of
from app.core.cells import csv_text
from app.core.described import one_of
from app.core.holidays import WorkCalendar, work_calendar
from app.core.i18n import lang_of, t
from app.core.refusals import Refusal
from app.models import (
    AccountType,
    DailyRate,
    Project,
    Task,
    TaskAssignment,
    TaskKind,
    Team,
    TimeEntry,
    TimesheetWeek,
)
from app.planning.schedule import sync_project
from app.projects.projects import forbidden, log
from app.resources.approvals import LOCKED, planned_cells, refuse_if_locked, states_for
from app.resources.time_kinds import (
    EXCEPTIONAL_KINDS,
    KIND_LABELS,
    KINDS,
    VENDOR_KIND,
    TimeKind,
    kind_for,
)
from app.resources.validated import costing_entries

router = APIRouter(prefix="/api", tags=["temps passés"])

#: Jusqu'où on peut saisir en arrière (jours)
BACKFILL_DAYS = 62


def days(half: int | float) -> float:
    return half / 2


def shown_day(calendar: WorkCalendar, day: date, has_time: bool) -> bool:
    """Jour montré d'emblée dans « Ma semaine » (0.5.1, propriétaire, 28/11) : du lundi au
    vendredi ; le samedi ou le dimanche s'il porte déjà un temps de la personne ou que le
    calendrier ouvré de l'organisation le compte travaillé. Les autres se déplient sous
    « Week-end » et se saisissent avec un type (1.1.8)."""
    return day.weekday() < 5 or has_time or calendar.is_working(day)


# --- Valorisation ---


def rate_on(rates: list[DailyRate], team_id, day: date) -> float | None:
    """Taux en vigueur ce jour-là pour l'équipe : le dernier dont la date d'effet est passée."""
    valid = [r for r in rates if r.team_id == team_id and r.valid_from <= day]
    return float(max(valid, key=lambda r: r.valid_from).amount) if valid else None


def cost_of(entries: list[TimeEntry], rates: list[DailyRate]) -> tuple[float, float]:
    """Coût valorisé et jours non valorisés (sans taux ; prestataires exclus du calcul)."""
    total, unrated = 0.0, 0.0
    for e in entries:
        if e.vendor:
            continue
        rate = rate_on(rates, e.team_id, e.day) if e.team_id else None
        if rate is None:
            unrated += days(e.half_days)
        else:
            total += rate * days(e.half_days)
    return round(total, 2), unrated


# --- Saisie ---


class TimeIn(BaseModel):
    task_id: uuid.UUID
    day: date
    #: 0 (efface), 1 (une demi-journée) ou 2 (la journée)
    half_days: int = Field(ge=0, le=2)
    #: Reste à faire, en demi-journées ; vide : l'avancement ne change pas
    remaining_half_days: int | None = Field(default=None, ge=0, le=2000)
    comment: str | None = Field(default=None, max_length=300)
    #: Facturable au client (lot PB) ; vide : oui sur un projet client, non sinon
    billable: bool | None = None
    #: Type (1.1.8) : exigé un jour non travaillé (astreinte, heures supplémentaires,
    #: intervention d'un prestataire) ; vide : `normal`, ou celui du temps déjà saisi
    kind: TimeKind | None = None


class EntryOut(BaseModel):
    day: date
    half_days: int
    remaining_half_days: int | None
    comment: str | None
    billable: bool = False
    kind: Annotated[str, one_of(*KINDS)] = "normal"


class TaskTimeOut(BaseModel):
    task_id: uuid.UUID
    #: Jours passés par tout le monde, et par moi
    spent_days: float
    my_days: float
    #: Charge prévue de la tâche (effort), si renseignée
    planned_days: float | None
    progress: int
    required: bool
    can_log: bool
    mine: list[EntryOut]
    #: Par personne : seulement pour le responsable du projet
    people: list[dict] | None = None
    #: Projet client (lot PB) : le temps est proposé facturable
    client_project: bool = False
    #: Temps validés (0.4.3) : lundis de mes semaines envoyées ou validées sur ce projet
    locked_weeks: list[date] = []
    #: Jours non travaillés de l'organisation sur les deux dernières semaines (1.1.8) : leur
    #: saisie exige un type, parmi `kinds` (l'intervention seule pour un prestataire)
    off_days: list[date] = []
    kinds: list[Annotated[str, one_of(*EXCEPTIONAL_KINDS)]] = list(EXCEPTIONAL_KINDS)


def _task(ctx, task_id: uuid.UUID) -> tuple[Task, Project, Access]:
    task = ctx.session.get(Task, task_id)
    if task is None or task.tenant_id != ctx.tenant.id or task.kind != TaskKind.task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tâche introuvable")
    access = ctx.access(task.project_id)
    if access.vendor_view and task.company_id != ctx.actor.company_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tâche introuvable")
    if not access.can_read and not assigned(ctx, task):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tâche introuvable")
    return task, ctx.session.get(Project, task.project_id), access


def assigned(ctx, task: Task) -> bool:
    """La personne est affectée à la tâche (responsable ou affectation, 0.4.2). Hors de l'équipe
    du projet, l'affectation donne la saisie de son temps sur cette tâche seulement (0.5.0,
    lot 7, ajouté par le propriétaire le 27/11) : rien d'autre du projet ne s'ouvre."""
    if ctx.actor.company_id is not None:
        return False
    if task.assignee_id == ctx.user.id:
        return True
    return (
        ctx.session.scalar(
            select(TaskAssignment.id).where(
                TaskAssignment.task_id == task.id, TaskAssignment.user_id == ctx.user.id
            )
        )
        is not None
    )


def _can_log(ctx, task: Task, access) -> bool:
    if access.vendor_view:
        return task.company_id is not None and task.company_id == ctx.actor.company_id
    return access.can_update_progress or assigned(ctx, task)


def _locked_weeks(ctx, project: Project) -> list[date]:
    if not project.time_validation:
        return []
    return sorted(
        ctx.session.scalars(
            select(TimesheetWeek.week).where(
                TimesheetWeek.project_id == project.id,
                TimesheetWeek.user_id == ctx.user.id,
                TimesheetWeek.status.in_(("submitted", "approved")),
            )
        )
    )


def _off_days(ctx, back: int) -> list[date]:
    """Jours non travaillés de l'organisation, d'aujourd'hui à `back` jours en arrière."""
    calendar = work_calendar(ctx.tenant)
    span = (ctx.today - timedelta(days=n) for n in range(back, -1, -1))
    return [d for d in span if not calendar.is_working(d)]


def _kinds(ctx) -> list[str]:
    """Types qu'une personne saisit un jour non travaillé : l'intervention seule pour un
    prestataire (son surcoût est dans la commande)."""
    # Même critère que la saisie (`access.vendor_view`) : le type de compte
    vendor = ctx.actor.account_type == AccountType.vendor
    return [VENDOR_KIND] if vendor else list(EXCEPTIONAL_KINDS)


def task_time(ctx, task: Task, project: Project, access) -> TaskTimeOut:
    entries = ctx.session.scalars(select(TimeEntry).where(TimeEntry.task_id == task.id)).all()
    mine = sorted((e for e in entries if e.user_id == ctx.user.id), key=lambda e: e.day)
    people = None
    if access.can_edit:
        by: dict[str, float] = {}
        for e in entries:
            by[e.person_name] = by.get(e.person_name, 0) + days(e.half_days)
        people = [{"name": n, "days": d} for n, d in sorted(by.items())]
    return TaskTimeOut(
        task_id=task.id,
        spent_days=sum(days(e.half_days) for e in entries),
        my_days=sum(days(e.half_days) for e in mine),
        planned_days=task.effort,
        progress=task.progress or 0,
        required=bool(project.time_required),
        can_log=_can_log(ctx, task, access),
        mine=[
            EntryOut(
                day=e.day,
                half_days=e.half_days,
                remaining_half_days=e.remaining_half_days,
                comment=e.comment,
                billable=bool(e.billable),
                kind=e.kind or "normal",
            )
            for e in mine[-10:]
        ],
        people=people,
        client_project=bool(project.client_name),
        locked_weeks=_locked_weeks(ctx, project),
        off_days=_off_days(ctx, 14),
        kinds=_kinds(ctx),
    )


@router.get("/tasks/{task_id}/time", response_model=TaskTimeOut)
def read_task_time(task_id: uuid.UUID, ctx: Ctx) -> TaskTimeOut:
    task, project, access = _task(ctx, task_id)
    return task_time(ctx, task, project, access)


@router.put("/time", response_model=TaskTimeOut)
def log_time(body: TimeIn, ctx: Ctx) -> TaskTimeOut:
    """Saisir (ou corriger, ou effacer avec 0) le temps d'une journée sur une tâche."""
    task, project, access = _task(ctx, body.task_id)
    if not _can_log(ctx, task, access):
        raise forbidden("Vos droits sur ce projet ne permettent pas de saisir des temps")
    refuse_if_locked(ctx.session, project, ctx.user.id, body.day)
    if body.day > ctx.today:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Pas de temps dans le futur")
    if body.day < ctx.today - timedelta(days=BACKFILL_DAYS):
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "timesheet.backfill_limit",
            "Saisie possible sur les {backfill_days} derniers jours",
            {"backfill_days": BACKFILL_DAYS},
        )
    session = ctx.session
    existing = session.scalar(
        select(TimeEntry).where(
            TimeEntry.task_id == task.id,
            TimeEntry.user_id == ctx.user.id,
            TimeEntry.day == body.day,
        )
    )
    others = session.scalars(
        select(TimeEntry.half_days).where(
            TimeEntry.tenant_id == ctx.tenant.id,
            TimeEntry.user_id == ctx.user.id,
            TimeEntry.day == body.day,
            TimeEntry.task_id != task.id,
        )
    ).all()
    kind = "normal"
    if body.half_days:
        kind = kind_for(
            work_calendar(ctx.tenant),
            body.day,
            body.kind,
            existing.kind if existing is not None else None,
            bool(access.vendor_view),
        )
    if sum(others) + body.half_days > 2:
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "timesheet.half_days_used",
            "Une journée compte deux demi-journées : vous en avez déjà saisi {sum} ailleurs ce "
            "jour-là",
            {"sum": sum(others)},
        )
    if body.half_days == 0:
        if existing is not None:
            session.delete(existing)
    else:
        if existing is None:
            team = task.team_id
            if team is None and not access.vendor_view:
                mine = teams_of(session, ctx.user.id)
                team = mine[0].id if mine else None
            existing = TimeEntry(
                tenant_id=ctx.tenant.id,
                project_id=project.id,
                task_id=task.id,
                user_id=ctx.user.id,
                person_name=ctx.user.name,
                team_id=None if access.vendor_view else team,
                vendor=bool(access.vendor_view),
                day=body.day,
                half_days=body.half_days,
                billable=bool(project.client_name),
            )
            session.add(existing)
        existing.half_days = body.half_days
        existing.kind = kind
        existing.comment = (body.comment or "").strip() or None
        existing.remaining_half_days = body.remaining_half_days
        if body.billable is not None:
            existing.billable = body.billable
    session.flush()
    if body.remaining_half_days is not None and body.half_days:
        spent = sum(
            session.scalars(select(TimeEntry.half_days).where(TimeEntry.task_id == task.id)).all()
        )
        total = spent + body.remaining_half_days
        if total:
            new = round(100 * spent / total)
            # Le reste à faire ne fait que monter l'avancement : les temps saisis ici ne disent
            # pas le travail fait avant (une tâche à 50 % tombait à 6 %, audit 0.1.9)
            if new > (task.progress or 0):
                task.progress = min(new, 100)
                session.flush()
                sync_project(project)
                log(ctx, project, "plan", f"Avancement de « {task.name} » : {task.progress} %")
    session.flush()
    return task_time(ctx, task, project, access)


# --- Ma semaine ---


class WeekRow(BaseModel):
    task_id: uuid.UUID
    task: str
    task_code: str | None = None
    project_id: uuid.UUID
    project: str
    project_code: str | None = None
    required: bool
    #: Date ISO → demi-journées
    cells: dict[str, int]
    #: Projet à temps validés (0.4.3) et semaine envoyée ou validée : la ligne ne change plus
    validation: bool = False
    locked: bool = False
    #: Préremplissage (0.4.3) : ce que mes affectations prévoient, date ISO → demi-journées
    planned: dict[str, int] = {}
    #: Type des temps exceptionnels (1.1.8), date ISO → type ; un temps `normal` n'y est pas
    kinds: dict[str, Annotated[str, one_of(*EXCEPTIONAL_KINDS)]] = {}


class WeekState(BaseModel):
    project_id: uuid.UUID
    project: str
    project_code: str | None = None
    #: draft (à envoyer), submitted (envoyée), approved (validée) ou returned (renvoyée)
    status: Annotated[str, one_of("draft", "submitted", "approved", "returned")]
    reason: str | None = None


class WeekOut(BaseModel):
    days: list[date]
    rows: list[WeekRow]
    #: Jours ouvrés passés incomplets alors qu'un de mes projets demande la saisie
    missing: list[date]
    totals: dict[str, int]
    #: État de la semaine sur chaque projet à temps validés où je saisis (0.4.3)
    weeks: list[WeekState] = []
    #: Jours repliés sous « Week-end » (1.1.8) : le samedi et le dimanche non travaillés et sans
    #: temps, qui se déplient pour saisir une intervention
    weekend: list[date] = []
    #: Jours non travaillés de l'organisation parmi `days` et `weekend` (1.1.8) : leur saisie
    #: exige un type
    off_days: list[date] = []
    #: Types que la personne peut saisir un jour non travaillé : l'intervention seule pour un
    #: prestataire
    kinds: list[Annotated[str, one_of(*EXCEPTIONAL_KINDS)]] = list(EXCEPTIONAL_KINDS)


@router.get("/me/time", response_model=WeekOut)
def my_week(ctx: Ctx, start: date | None = None) -> WeekOut:
    from app.collaboration.work import LIGHT, my_work

    monday = (start or ctx.today) - timedelta(days=(start or ctx.today).weekday())
    entries = ctx.session.scalars(
        select(TimeEntry).where(
            TimeEntry.tenant_id == ctx.tenant.id,
            TimeEntry.user_id == ctx.user.id,
            TimeEntry.day >= monday,
            TimeEntry.day <= monday + timedelta(days=6),
        )
    ).all()
    # Samedi et dimanche montrés s'ils portent un temps ou sont travaillés (0.5.1, lot 5)
    calendar = work_calendar(ctx.tenant)
    timed_days = {e.day for e in entries}
    seven = [monday + timedelta(days=i) for i in range(7)]
    week = [d for d in seven if shown_day(calendar, d, d in timed_days)]
    # Les tâches en retard confiées à d'autres (« À relancer », N16) ne se saisissent pas ici
    task_ids = [
        i.id for i in my_work(ctx) if i.kind == "task" and i.can_update and i.via != "votre projet"
    ]
    # Tâches où la personne est affectée sans être de l'équipe du projet (0.5.0, lot 7)
    from app.resources.assigned import task_shares

    task_ids += [t.id for t, _, _ in task_shares(ctx, ctx.user) if t.id not in task_ids]
    task_ids += [e.task_id for e in entries]
    # Une ligne par tâche, même saisie plusieurs jours (vérification 0.5.0)
    task_ids = list(dict.fromkeys(task_ids))
    rows: list[WeekRow] = []
    # Tâches et projets lus en une fois, projets sans leurs relations (0.2.2) : avant, six
    # requêtes par ligne
    tasks = {t.id: t for t in ctx.session.scalars(select(Task).where(Task.id.in_(task_ids)))}
    states = states_for(ctx.session, ctx.user.id, monday)
    plan = planned_cells(ctx.session, ctx.user.id, list(tasks.values()), week)
    projects = {
        p.id: p
        for p in ctx.session.scalars(
            select(Project)
            .where(Project.id.in_({t.project_id for t in tasks.values()}))
            .options(*LIGHT)
        )
    }
    for task_id in task_ids:
        task = tasks.get(task_id)
        if task is None:
            continue
        access = ctx.access(task.project_id)
        if not _can_log(ctx, task, access) or not (access.can_read or assigned(ctx, task)):
            continue
        project = projects[task.project_id]
        rows.append(
            WeekRow(
                task_id=task.id,
                task=task.name,
                task_code=task.code,
                project_id=project.id,
                project=project.name,
                project_code=project.code,
                required=bool(project.time_required),
                cells={e.day.isoformat(): e.half_days for e in entries if e.task_id == task.id},
                validation=bool(project.time_validation),
                locked=bool(project.time_validation)
                and getattr(states.get(project.id), "status", None) in LOCKED,
                planned=plan.get(task.id, {}),
                kinds={
                    e.day.isoformat(): e.kind
                    for e in entries
                    if e.task_id == task.id and e.kind in EXCEPTIONAL_KINDS
                },
            )
        )
    totals = {d.isoformat(): 0 for d in week}
    for e in entries:
        totals[e.day.isoformat()] = totals.get(e.day.isoformat(), 0) + e.half_days
    required = any(r.required for r in rows)
    missing = [
        d
        for d in week
        if required
        and d < ctx.today
        and totals[d.isoformat()] < 2
        # Un férié ou une fermeture n'est jamais incomplet (1.1.8, relecture)
        and calendar.is_working(d)
    ]
    timed = {r.project_id for r in rows if r.validation and any(r.cells.values())}
    weeks = [
        WeekState(
            project_id=r.project_id,
            project=r.project,
            project_code=r.project_code,
            status=getattr(states.get(r.project_id), "status", "draft"),
            reason=getattr(states.get(r.project_id), "reason", None),
        )
        for r in {r.project_id: r for r in rows if r.project_id in timed or r.locked}.values()
    ]
    return WeekOut(
        days=week,
        rows=rows,
        missing=missing,
        totals=totals,
        weeks=weeks,
        weekend=[d for d in seven if d not in week],
        off_days=[d for d in seven if not calendar.is_working(d)],
        kinds=_kinds(ctx),
    )


# --- Synthèse d'un projet ---


class ProjectTimeRow(BaseModel):
    task_id: uuid.UUID
    task: str
    task_code: str | None = None
    planned_days: float | None
    spent_days: float
    progress: int
    cost: float | None = None
    #: Dont temps exceptionnel (1.1.8) : saisi un jour non travaillé avec un type
    exceptional_days: float = 0


class SelfApproved(BaseModel):
    person: str
    week: date


class ProjectTimeOut(BaseModel):
    rows: list[ProjectTimeRow]
    spent_days: float
    by_team: list[dict]
    #: Coût valorisé au taux journalier ; vide pour qui ne voit pas les montants
    cost: float | None = None
    unrated_days: float | None = None
    vendor_days: float
    required: bool
    #: Temps facturable (lot PB) : jours et part du temps passé
    billable_days: float = 0
    #: Dont temps exceptionnel (1.1.8), par type ; coûté au taux normal, sans majoration
    exceptional_days: float = 0
    by_kind: dict[Annotated[str, one_of(*EXCEPTIONAL_KINDS)], float] = {}
    #: Projet à temps validés (0.5.0) : jours saisis dont la semaine n'est pas encore validée,
    #: qui ne coûtent pas encore ; vide sans validation des temps
    pending_days: float | None = None
    #: Semaines validées par la personne qui les a saisies (0.5.0, lot 7) : signalées
    self_approved: list[SelfApproved] = []


def _require_time_reader(access) -> None:
    """Temps nominatifs de l'équipe (B-14, S-23) : contributeur et au-dessus sur le projet.

    Un lecteur (membre ou invité) reçoit 403. Un prestataire n'a pas cette synthèse (404 plus
    haut) : il saisit et relit ses propres temps par `/me/time` et `/tasks/{id}/time`."""
    if not access.can_update_progress:
        raise forbidden("Les temps passés sont réservés aux contributeurs et au-dessus")


def _self_approved(ctx, project: Project) -> list[SelfApproved]:
    """Semaines validées par la personne elle-même (permis, signalé : question 5 du 27/11)."""
    if not project.time_validation:
        return []
    weeks = ctx.session.scalars(
        select(TimesheetWeek)
        .where(TimesheetWeek.project_id == project.id, TimesheetWeek.status == "approved")
        .order_by(TimesheetWeek.week)
    )
    return [
        SelfApproved(person=w.person_name, week=w.week)
        for w in weeks
        if w.decided_by and w.decided_by == w.person_name
    ]


@router.get("/projects/{project_id}/time", response_model=ProjectTimeOut)
def project_time(project_id: uuid.UUID, ctx: Ctx) -> ProjectTimeOut:
    access = ctx.access(project_id)
    project = ctx.session.get(Project, project_id)
    if project is None or not access.can_read:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Projet introuvable")
    if access.vendor_view:
        raise HTTPException(status.HTTP_403_FORBIDDEN, VENDOR_REFUSAL)
    _require_time_reader(access)
    entries = ctx.session.scalars(select(TimeEntry).where(TimeEntry.project_id == project.id)).all()
    amounts = access.can_see_amounts
    rates = (
        ctx.session.scalars(select(DailyRate).where(DailyRate.tenant_id == ctx.tenant.id)).all()
        if amounts
        else []
    )
    teams = {
        t.id: t.name
        for t in ctx.session.scalars(select(Team).where(Team.tenant_id == ctx.tenant.id))
    }
    # Projet à temps validés : seules les semaines validées coûtent, le reste est « à valider »
    costing, pending = costing_entries(ctx.session, list(entries))
    rows = []
    for task in sorted(project.tasks, key=lambda t: (t.start_date, t.sort_order)):
        if task.kind != TaskKind.task:
            continue
        mine = [e for e in entries if e.task_id == task.id]
        mine_costing = [e for e in costing if e.task_id == task.id]
        rows.append(
            ProjectTimeRow(
                task_id=task.id,
                task=task.name,
                task_code=task.code,
                planned_days=task.effort,
                spent_days=sum(days(e.half_days) for e in mine),
                progress=task.progress or 0,
                cost=cost_of(mine_costing, rates)[0] if amounts and rates else None,
                exceptional_days=sum(
                    days(e.half_days) for e in mine if e.kind in EXCEPTIONAL_KINDS
                ),
            )
        )
    by_team: dict[str, float] = {}
    for e in entries:
        key = "Prestataires" if e.vendor else teams.get(e.team_id, "Sans équipe")
        by_team[key] = by_team.get(key, 0) + days(e.half_days)
    total, unrated = cost_of(costing, rates)
    by_kind: dict[str, float] = {}
    for e in entries:
        if e.kind in EXCEPTIONAL_KINDS:
            by_kind[e.kind] = by_kind.get(e.kind, 0) + days(e.half_days)
    return ProjectTimeOut(
        exceptional_days=sum(by_kind.values()),
        by_kind=dict(sorted(by_kind.items())),
        pending_days=pending if project.time_validation and amounts else None,
        self_approved=_self_approved(ctx, project),
        rows=rows,
        spent_days=sum(days(e.half_days) for e in entries),
        by_team=[{"team": k, "days": v} for k, v in sorted(by_team.items())],
        cost=total if amounts and rates else None,
        unrated_days=unrated if amounts and rates else None,
        vendor_days=sum(days(e.half_days) for e in entries if e.vendor),
        required=bool(project.time_required),
        billable_days=sum(days(e.half_days) for e in entries if e.billable),
    )


# --- Taux journaliers (administration) ---


class RateIn(BaseModel):
    team_id: uuid.UUID
    amount: float = Field(gt=0, le=100_000)
    valid_from: date


class RateOut(RateIn):
    id: uuid.UUID
    team: str
    updated_by: str | None


class RatesOut(BaseModel):
    rates: list[RateOut]
    teams: list[dict]


def _rates(ctx) -> RatesOut:
    teams = {
        t.id: t.name
        for t in ctx.session.scalars(
            select(Team).where(Team.tenant_id == ctx.tenant.id).order_by(Team.name)
        )
    }
    rows = ctx.session.scalars(
        select(DailyRate)
        .where(DailyRate.tenant_id == ctx.tenant.id)
        .order_by(DailyRate.valid_from.desc())
    )
    return RatesOut(
        rates=[
            RateOut(
                id=r.id,
                team_id=r.team_id,
                team=teams.get(r.team_id, "?"),
                amount=float(r.amount),
                valid_from=r.valid_from,
                updated_by=r.updated_by,
            )
            for r in rows
        ],
        teams=[{"id": str(i), "name": n} for i, n in teams.items()],
    )


@router.get("/admin/rates", response_model=RatesOut)
def read_rates(ctx: Ctx) -> RatesOut:
    ctx.require_admin()
    return _rates(ctx)


@router.post("/admin/rates", response_model=RatesOut, status_code=201)
def add_rate(body: RateIn, ctx: Ctx) -> RatesOut:
    """Nouveau taux d'une équipe à partir d'une date ; même date : le taux est corrigé."""
    ctx.require_admin()
    team = ctx.session.get(Team, body.team_id)
    if team is None or team.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Équipe inconnue")
    row = ctx.session.scalar(
        select(DailyRate).where(
            DailyRate.team_id == team.id, DailyRate.valid_from == body.valid_from
        )
    )
    if row is None:
        row = DailyRate(tenant_id=ctx.tenant.id, team_id=team.id, valid_from=body.valid_from)
        ctx.session.add(row)
    row.amount, row.updated_by = body.amount, ctx.user.name
    ctx.log(
        "rates", f"Taux journalier de {team.name} : {body.amount:.0f} € dès le {body.valid_from}"
    )
    ctx.session.flush()
    return _rates(ctx)


@router.delete("/admin/rates/{rate_id}", response_model=RatesOut)
def delete_rate(rate_id: uuid.UUID, ctx: Ctx) -> RatesOut:
    ctx.require_admin()
    row = ctx.session.get(DailyRate, rate_id)
    if row is None or row.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Taux introuvable")
    ctx.log("rates", f"Taux journalier retiré (dès le {row.valid_from})")
    ctx.session.delete(row)
    ctx.session.flush()
    return _rates(ctx)


# --- Export pour la facturation (lot PB, rc.20) ---


@router.get("/projects/{project_id}/time.csv")
def project_time_csv(project_id: uuid.UUID, ctx: Ctx, billable: bool = False) -> Response:
    """Temps passés du projet (facturables seuls avec ?billable=true), pour la facturation :
    date, personne, tâche, jours, facturable, commentaire, puis type (1.1.8, en fin de ligne : les
    colonnes d'avant gardent leur position). Mêmes droits que la lecture des temps ; jamais les
    taux ni les montants."""
    access = ctx.access(project_id)
    project = ctx.session.get(Project, project_id)
    if project is None or not access.can_read:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Projet introuvable")
    if access.vendor_view:
        raise HTTPException(status.HTTP_403_FORBIDDEN, VENDOR_REFUSAL)
    _require_time_reader(access)
    query = select(TimeEntry).where(TimeEntry.project_id == project.id)
    if billable:
        query = query.where(TimeEntry.billable.is_(True))
    tasks = {task.id: task.name for task in project.tasks}
    # Dans la langue de la personne, comme le classeur du budget (1.0.6, constat 1.0.3)
    lang = lang_of(ctx.user)
    head = ("Date", "Personne", "Tâche", "Jours", "Facturable", "Commentaire", "Type")
    rows = [[t(lang, h) for h in head]]
    comma = lang != "en"
    for e in sorted(ctx.session.scalars(query), key=lambda e: (e.day, e.person_name)):
        amount = str(days(e.half_days))
        rows.append(
            [
                e.day.isoformat(),
                e.person_name,
                tasks.get(e.task_id, ""),
                amount.replace(".", ",") if comma else amount,
                t(lang, "oui" if e.billable else "non"),
                e.comment or "",
                t(lang, KIND_LABELS.get(e.kind or "normal", "normal")),
            ]
        )
    if lang == "en":
        name = "billable-time" if billable else "time"
    else:
        name = "temps-facturables" if billable else "temps"
    return Response(
        "﻿" + csv_text(rows),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}.csv"'},
    )
