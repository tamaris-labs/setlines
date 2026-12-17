"""Charge par personne, semaine par semaine, tous projets confondus (0.4.2).

Plan `docs/plan-0.4.2.md`, décisions du propriétaire du 26/11.

Lecture groupée : quelques requêtes pour toutes les personnes montrées (affectations, tâches sans
affectation, tâches de sprint, calendriers, absences), jamais une requête par personne ; le
calcul est celui du module pur `weekly.py`.

Droits, sans exception (décision du 26/11) :
- la charge nominative d'une personne est vue par elle-même, par le responsable d'une de ses
  équipes, par le PMO (pilote de toute l'organisation, droit explicite) et par le chef de projet
  pour ses seuls projets : il voit les personnes affectées à ses projets, ses projets nommés ;
- la charge totale reste juste quel que soit le lecteur : un projet que le lecteur ne lit pas (ou,
  pour un chef de projet, qui n'est pas le sien) est compté dans « Autres engagements », sans
  nom ni projet ;
- toute autre personne est introuvable ;
- l'API publique et les assistants branchés ne lisent jamais la charge par personne.

Les trois chiffres de charge (P9), définis partout pareil : **demandé** (ce que les projets
demandent aux dates qu'ils ont prévues), **après arbitrage** (ce qu'il en reste une fois les
projets placés sur la capacité, Arbitrage) et **affecté** (les tâches confiées nommément aux
personnes, au prorata de leur affectation). Les deux premiers sont par équipe et par mois, le
troisième par personne et par semaine.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, exists, func, or_, select

from app.arbitrage.arbitrage import add_months, can_simulate, can_validate, simulate
from app.core import signals
from app.core.auth import Context, Ctx
from app.core.codes import format_code
from app.core.holidays import WorkCalendar, work_calendar
from app.models import (
    Absence,
    AccountType,
    Membership,
    Project,
    ProjectStatus,
    Role,
    Sprint,
    Story,
    StoryStatus,
    Task,
    TaskAssignment,
    TaskKind,
    Team,
    TeamMember,
    User,
    WorkItem,
)
from app.portfolio.api import load_tree
from app.resources import weekly
from app.resources.teams import _open_sprint
from app.resources.workload import Away, Work, load_months

router = APIRouter(prefix="/api", tags=["charge"])

#: Horizon par défaut (12 semaines), plafond (52) ; le téléphone en demande 4
WEEKS = 12
MAX_WEEKS = 52
#: Libellé de la ligne qui regroupe les projets que le lecteur ne voit pas nommément
OTHERS = "Autres engagements"


# --- Schémas ---


class WeekLoad(BaseModel):
    week: date
    #: Charge affectée (j/h) et capacité de la personne (j/h) sur la semaine
    load: float
    capacity: float
    #: Dont exceptionnel (1.1.8) : interventions exceptionnelles, hors capacité, en plus de
    #: `load` ; jamais dans la surcharge
    exceptional: float = 0


class PersonWeeks(BaseModel):
    user_id: uuid.UUID
    name: str
    #: Quotité retenue (%) : celle de la personne, sinon la plus haute de ses équipes
    work_pct: int
    #: Jours travaillés (« 12345 » : lundi à vendredi) ; vide : ceux de l'organisation
    work_days: str | None = None
    weeks: list[WeekLoad]
    #: Pourcentage de la semaine la plus chargée ; vide sans capacité sur l'horizon
    peak_pct: int | None
    #: Semaines au-delà du seuil d'alerte
    over_weeks: int
    #: Équipes de la personne (pour filtrer)
    teams: list[uuid.UUID] = []


class ProjectWeeks(BaseModel):
    #: Projet nommé ; vide pour « Autres engagements »
    project_id: uuid.UUID | None
    #: Code du projet nommé (1.2.1)
    code: str | None = None
    name: str
    weeks: list[float]


class PersonDetail(PersonWeeks):
    projects: list[ProjectWeeks]
    #: Quotité propre à la personne (vide : celle de ses équipes)
    own_pct: int | None = None
    #: Régler la quotité et les jours travaillés : responsable d'une de ses équipes, PMO, admin
    can_set_calendar: bool = False


class LoadTeamRef(BaseModel):
    id: uuid.UUID
    name: str


class LoadPeople(BaseModel):
    #: Seuil d'alerte de l'organisation (%)
    threshold: int
    #: Personnes montrées : les surcharges d'abord
    people: list[PersonWeeks]
    teams: list[LoadTeamRef]
    #: Ce que voit le lecteur : « all » (PMO), sinon ses équipes et ses projets
    scope: str


class PersonCalendarIn(BaseModel):
    #: Quotité, par pas de 5 % ; vide : celle de ses équipes
    work_pct: int | None = Field(default=None, ge=5, le=100, multiple_of=5)
    #: Jours travaillés, chiffres de 1 (lundi) à 5 (vendredi) ; vide : lundi à vendredi
    work_days: str | None = Field(default=None, pattern=r"^[1-5]{1,5}$")


class LoadAlertIn(BaseModel):
    load_alert_pct: int = Field(ge=50, le=200)


class LoadAlertOut(BaseModel):
    load_alert_pct: int


# --- Qui voit qui ---


@dataclass
class Viewer:
    """Ce que le lecteur peut voir : tout le monde (PMO), ses équipes, ses projets."""

    me: uuid.UUID
    pmo: bool
    #: Membres des équipes dont il est responsable
    led: set[uuid.UUID] = field(default_factory=set)
    #: Projets dont il est chef de projet (responsable ou au-dessus)
    managed: set[uuid.UUID] = field(default_factory=set)
    #: Personnes affectées à ses projets
    crew: set[uuid.UUID] = field(default_factory=set)

    def full(self, user_id: uuid.UUID) -> bool:
        """Voit toute la charge de la personne (projets lisibles nommés)."""
        return self.pmo or user_id == self.me or user_id in self.led

    def sees(self, user_id: uuid.UUID) -> bool:
        return self.full(user_id) or user_id in self.crew


def viewer_of(ctx: Context) -> Viewer:
    ctx.require_member()
    viewer = Viewer(ctx.user.id, can_validate(ctx))
    if viewer.pmo:
        return viewer
    led_teams = select(TeamMember.team_id).where(
        TeamMember.user_id == ctx.user.id, TeamMember.lead.is_(True)
    )
    viewer.led = set(
        ctx.session.scalars(
            select(TeamMember.user_id)
            .join(Team, Team.id == TeamMember.team_id)
            .where(Team.tenant_id == ctx.tenant.id, TeamMember.team_id.in_(led_teams))
        )
    )
    viewer.managed = {p for p in ctx.directory.projects if ctx.access(p).at_least(Role.manager)}
    if viewer.managed:
        viewer.crew = _people_on(ctx, viewer.managed)
    return viewer


def _people_on(ctx: Context, projects: set[uuid.UUID]) -> set[uuid.UUID]:
    """Personnes affectées à une tâche ouverte de ces projets."""
    open_task = and_(
        Task.tenant_id == ctx.tenant.id,
        Task.project_id.in_(projects),
        Task.kind == TaskKind.task,
        Task.progress < 100,
    )
    ids = set(
        ctx.session.scalars(
            select(TaskAssignment.user_id)
            .join(Task, Task.id == TaskAssignment.task_id)
            .where(open_task)
        )
    )
    ids |= set(
        ctx.session.scalars(
            select(Task.assignee_id).where(open_task, Task.assignee_id.is_not(None))
        )
    )
    return ids


def _members(ctx: Context) -> dict[uuid.UUID, tuple[User, Membership]]:
    """Personnes internes actives de l'organisation, avec leur appartenance."""
    rows = ctx.session.execute(
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(
            Membership.tenant_id == ctx.tenant.id,
            Membership.active.is_(True),
            Membership.account_type == AccountType.member,
        )
    )
    return {u.id: (u, m) for u, m in rows}


# --- Lecture groupée ---


def _key(name: str | None) -> str:
    return (name or "").strip().lower()


def works_of(ctx: Context, people: dict[uuid.UUID, User]) -> dict[uuid.UUID, list[Work]]:
    """Le travail ouvert de chaque personne, sur tous les projets actifs, en trois requêtes :
    ses affectations (au prorata), les tâches sans affectation où elle est la personne de la
    tâche (ou nommée par un import), ses tâches de sprint."""
    out: dict[uuid.UUID, list[Work]] = {u: [] for u in people}
    if not people:
        return out
    ids = list(people)
    tenant = ctx.tenant.id
    active = and_(
        Project.id == Task.project_id,
        Project.status == ProjectStatus.active,
    )
    cols = (
        Task.id,
        Task.project_id,
        Task.name,
        Task.start_date,
        Task.end_date,
        Task.progress,
        Task.effort,
        Task.exceptional,
    )
    # L'effort saisi se partage au prorata des pourcentages (unités de MS Project) ; sans effort,
    # chacun passe son pourcentage de temps sur la tâche
    totals = (
        select(
            TaskAssignment.task_id.label("task_id"),
            func.sum(TaskAssignment.allocation_pct).label("total"),
        )
        .where(TaskAssignment.tenant_id == tenant)
        .group_by(TaskAssignment.task_id)
        .subquery()
    )
    for (
        user_id,
        pct,
        total,
        _tid,
        pid,
        name,
        start,
        end,
        progress,
        effort,
        rare,
    ) in ctx.session.execute(
        select(TaskAssignment.user_id, TaskAssignment.allocation_pct, totals.c.total, *cols)
        .join(Task, Task.id == TaskAssignment.task_id)
        .join(totals, totals.c.task_id == Task.id)
        .join(Project, active)
        .where(
            TaskAssignment.tenant_id == tenant,
            TaskAssignment.user_id.in_(ids),
            Task.kind == TaskKind.task,
            Task.progress < 100,
        )
    ):
        out[user_id].append(
            Work(
                start,
                end,
                progress or 0,
                effort,
                name,
                pct / (total or pct),
                pid,
                pct / 100,
                bool(rare),
            )
        )
    # Tâches sans affectation : la personne de la tâche, ou le nom venu d'un import
    by_name = {_key(u.name): uid for uid, u in people.items()}
    assigned = exists().where(TaskAssignment.task_id == Task.id)
    for _tid, pid, name, start, end, progress, effort, rare, who, owner in ctx.session.execute(
        select(*cols, Task.assignee_id, Task.owner)
        .join(Project, active)
        .where(
            Task.tenant_id == tenant,
            Task.kind == TaskKind.task,
            Task.progress < 100,
            ~assigned,
            or_(Task.assignee_id.in_(ids), func.lower(func.trim(Task.owner)).in_(list(by_name))),
        )
    ):
        uid = who if who in out else by_name.get(_key(owner))
        if uid is not None:
            out[uid].append(
                Work(start, end, progress or 0, effort, name, 1.0, pid, exceptional=bool(rare))
            )
    # Tâches de sprint (Scrum), à 7 h par jour ; sans estimation, la règle du tiers
    for item, sprint in ctx.session.execute(
        select(WorkItem, Sprint)
        .join(Story, Story.id == WorkItem.story_id)
        .join(Sprint, Sprint.id == Story.sprint_id)
        .join(Project, Project.id == WorkItem.project_id)
        .where(
            WorkItem.tenant_id == tenant,
            WorkItem.assignee_id.in_(ids),
            WorkItem.status != StoryStatus.done,
            Project.status == ProjectStatus.active,
            _open_sprint(ctx.today),
        )
    ):
        if item.assignee_id is None:
            continue
        effort = item.estimate_hours / 7 if item.estimate_hours else None
        out[item.assignee_id].append(
            Work(sprint.start_date, sprint.end_date, 0, effort, item.title, 1.0, item.project_id)
        )
    _stories(ctx, out, by_name)
    return out


def _stories(ctx: Context, out: dict[uuid.UUID, list[Work]], by_name: dict[str, uuid.UUID]):
    """Stories portées par chacun (D5, N19), comme le plan mensuel (`teams._story_works`) : une
    story non découpée pèse entière (règle du tiers), une story découpée par ses tâches ouvertes
    que personne ne porte. Deux requêtes pour toutes les personnes."""
    rows = ctx.session.execute(
        select(Story, Sprint)
        .join(Sprint, Sprint.id == Story.sprint_id)
        .join(Project, Project.id == Story.project_id)
        .where(
            Story.tenant_id == ctx.tenant.id,
            Story.status != StoryStatus.done,
            Project.status == ProjectStatus.active,
            _open_sprint(ctx.today),
            or_(
                Story.owner_id.in_(list(out)),
                Story.owner_id.is_(None)
                & func.lower(func.trim(Story.owner_name)).in_(list(by_name)),
            ),
        )
    ).all()
    if not rows:
        return
    split: dict[uuid.UUID, list[WorkItem]] = {}
    for item in ctx.session.scalars(
        select(WorkItem).where(WorkItem.story_id.in_([story.id for story, _ in rows]))
    ):
        if item.story_id is not None:
            split.setdefault(item.story_id, []).append(item)
    for story, sprint in rows:
        uid = story.owner_id if story.owner_id in out else by_name.get(_key(story.owner_name))
        if uid is None:
            continue
        effort = None
        if story.id in split:
            loose = [
                i
                for i in split[story.id]
                if i.status != StoryStatus.done
                and i.assignee_id is None
                and not _key(i.assignee_name)
            ]
            if not loose:
                continue
            hours = sum(i.estimate_hours or 0 for i in loose)
            effort = hours / 7 if hours else None
        out[uid].append(
            Work(sprint.start_date, sprint.end_date, 0, effort, story.title, 1.0, story.project_id)
        )


@dataclass(frozen=True)
class Calendar:
    pct: int
    reserve: int
    days: str | None
    teams: list[uuid.UUID]


def calendars_of(
    ctx: Context, members: dict[uuid.UUID, tuple[User, Membership]], ids: list[uuid.UUID]
) -> dict[uuid.UUID, Calendar]:
    """Quotité (la sienne, sinon la plus haute de ses équipes), réserve (la plus basse de ses
    équipes, aucune hors équipe) et jours travaillés de chaque personne, en une requête."""
    links: dict[uuid.UUID, list[tuple[uuid.UUID, int, int]]] = {i: [] for i in ids}
    if ids:
        for team_id, user_id, pct, reserve in ctx.session.execute(
            select(
                TeamMember.team_id, TeamMember.user_id, TeamMember.allocation_pct, Team.reserve_pct
            )
            .join(Team, Team.id == TeamMember.team_id)
            .where(Team.tenant_id == ctx.tenant.id, TeamMember.user_id.in_(ids))
        ):
            links[user_id].append((team_id, pct, reserve or 0))
    out = {}
    for uid in ids:
        mine = links[uid]
        membership = members[uid][1] if uid in members else None
        own = membership.work_pct if membership else None
        out[uid] = Calendar(
            pct=own or max((p for _, p, _ in mine), default=100),
            reserve=min((r for _, _, r in mine), default=0),
            days=membership.work_days if membership else None,
            teams=[t for t, _, _ in mine],
        )
    return out


def aways_of(ctx: Context, ids: list[uuid.UUID], since: date) -> dict[uuid.UUID, list[Away]]:
    out: dict[uuid.UUID, list[Away]] = {i: [] for i in ids}
    if not ids:
        return out
    for a in ctx.session.scalars(
        select(Absence).where(
            Absence.tenant_id == ctx.tenant.id, Absence.user_id.in_(ids), Absence.end_date >= since
        )
    ):
        out[a.user_id].append(Away(a.start_date, a.end_date, a.half_day))
    return out


def _person(
    user: User,
    works: list[Work],
    cal: Calendar,
    aways: list[Away],
    base: date,
    today: date,
    weeks: int,
    threshold: int,
    calendar: WorkCalendar,
) -> PersonWeeks:
    load = weekly.load_weeks(works, base, today, weeks, calendar)
    rare = weekly.exceptional_weeks(works, base, today, weeks, calendar)
    caps = weekly.capacity_weeks(
        aways, base, today, weeks, cal.pct, cal.reserve, cal.days, calendar=calendar
    )
    v = weekly.verdict(load, caps, threshold)
    return PersonWeeks(
        user_id=user.id,
        name=user.name,
        work_pct=cal.pct,
        work_days=cal.days,
        weeks=[
            WeekLoad(
                week=base + timedelta(weeks=k),
                load=load[k],
                capacity=caps[k],
                exceptional=rare[k],
            )
            for k in range(weeks)
        ],
        peak_pct=v.peak_pct,
        over_weeks=v.over_weeks,
        teams=cal.teams,
    )


def people_load(
    ctx: Context, users: dict[uuid.UUID, User], weeks: int, members=None, works=None
) -> list[PersonWeeks]:
    """Charge hebdomadaire de ces personnes, lecture groupée ; les surcharges d'abord."""
    members = members if members is not None else _members(ctx)
    ids = list(users)
    base = weekly.monday(ctx.today)
    works = works if works is not None else works_of(ctx, users)
    cals = calendars_of(ctx, members, ids)
    aways = aways_of(ctx, ids, base)
    threshold = ctx.tenant.load_alert_pct or 100
    calendar = work_calendar(ctx.tenant)
    rows = [
        _person(users[i], works[i], cals[i], aways[i], base, ctx.today, weeks, threshold, calendar)
        for i in ids
    ]
    rows.sort(key=lambda p: (-p.over_weeks, -(p.peak_pct or 0), p.name))
    return rows


def _weeks(asked: int | None) -> int:
    return max(1, min(asked or WEEKS, MAX_WEEKS))


# --- Routes ---


@router.get("/load/people", response_model=LoadPeople)
def load_people(
    ctx: Ctx,
    weeks: int | None = Query(default=None, ge=1, le=MAX_WEEKS),
    team: uuid.UUID | None = None,
) -> LoadPeople:
    """Personnes dont le lecteur voit la charge, semaine par semaine ; les surcharges d'abord."""
    viewer = viewer_of(ctx)
    members = _members(ctx)
    users = {uid: u for uid, (u, _) in members.items() if viewer.sees(uid)}
    rows = people_load(ctx, users, _weeks(weeks), members)
    teams = {t for p in rows for t in p.teams}
    named = (
        {
            t.id: t.name
            for t in ctx.session.scalars(select(Team).where(Team.id.in_(teams)).order_by(Team.name))
        }
        if teams
        else {}
    )
    if team is not None:
        if team not in named:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Équipe introuvable")
        rows = [p for p in rows if team in p.teams]
    return LoadPeople(
        threshold=ctx.tenant.load_alert_pct or 100,
        people=rows,
        teams=[LoadTeamRef(id=i, name=n) for i, n in sorted(named.items(), key=lambda x: x[1])],
        scope="all" if viewer.pmo else "mine",
    )


@router.get("/load/me", response_model=PersonWeeks)
def my_weeks(ctx: Ctx, weeks: int | None = Query(default=None, ge=1, le=MAX_WEEKS)) -> PersonWeeks:
    """Sa propre charge, semaine par semaine (« Ma charge »)."""
    ctx.require_member()
    return people_load(ctx, {ctx.user.id: ctx.user}, _weeks(weeks))[0]


@router.get("/load/people/{user_id}", response_model=PersonDetail)
def person_detail(
    user_id: uuid.UUID, ctx: Ctx, weeks: int | None = Query(default=None, ge=1, le=MAX_WEEKS)
) -> PersonDetail:
    """La charge d'une personne, projet par projet ; « Autres engagements » pour ce que le
    lecteur ne voit pas nommément."""
    viewer = viewer_of(ctx)
    members = _members(ctx)
    if user_id not in members or not viewer.sees(user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Personne introuvable")
    user = members[user_id][0]
    n = _weeks(weeks)
    row = people_load(ctx, {user_id: user}, n, members)[0]
    base = weekly.monday(ctx.today)
    works = works_of(ctx, {user_id: user})[user_id]
    full = viewer.full(user_id)

    def named(pid) -> bool:
        if pid is None:
            return False
        if not full:
            return pid in viewer.managed
        access = ctx.access(pid)
        return access.can_read and not access.vendor_view

    shown: dict[uuid.UUID | None, list[float]] = {}
    for pid, values in weekly.by_project(
        works, base, ctx.today, n, work_calendar(ctx.tenant)
    ).items():
        key = pid if named(pid) else None
        row_ = shown.setdefault(key, [0.0] * n)
        for k, v in enumerate(values):
            row_[k] = round(row_[k] + v, 1)
    found = (
        ctx.session.execute(
            select(Project.id, Project.name, Project.number).where(
                Project.id.in_([p for p in shown if p])
            )
        ).all()
        if any(shown)
        else []
    )
    names = {pid: name for pid, name, _ in found}
    codes = {pid: format_code("project", number) for pid, _, number in found}
    projects = sorted(
        (
            ProjectWeeks(
                project_id=pid,
                code=codes.get(pid) if pid else None,
                name=names.get(pid, OTHERS) if pid else OTHERS,
                weeks=v,
            )
            for pid, v in shown.items()
            if any(x > 0 for x in v)
        ),
        key=lambda p: (p.project_id is None, -sum(p.weeks), p.name),
    )
    return PersonDetail(
        **row.model_dump(),
        projects=projects,
        own_pct=members[user_id][1].work_pct,
        can_set_calendar=ctx.actor.is_admin or viewer.pmo or user_id in viewer.led,
    )


@router.put("/load/people/{user_id}/calendar", status_code=status.HTTP_204_NO_CONTENT)
def set_calendar(user_id: uuid.UUID, body: PersonCalendarIn, ctx: Ctx) -> Response:
    """Quotité et jours travaillés de la personne : responsable d'une de ses équipes, PMO,
    administrateur. Vides : la quotité de ses équipes et le calendrier de l'organisation."""
    viewer = viewer_of(ctx)
    members = _members(ctx)
    if user_id not in members or not viewer.sees(user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Personne introuvable")
    if not (ctx.actor.is_admin or viewer.pmo or user_id in viewer.led):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Réservé au responsable de l'équipe de la personne, au PMO et à l'administrateur",
        )
    user, membership = members[user_id]
    days = body.work_days
    if days is not None:
        days = "".join(sorted(set(days)))
        days = None if days == weekly.WEEKDAYS else days
    if (membership.work_pct, membership.work_days) != (body.work_pct, days):
        membership.work_pct, membership.work_days = body.work_pct, days
        ctx.log("équipe", f"Calendrier de {user.name} modifié")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/admin/load-alert", response_model=LoadAlertOut)
def read_alert(ctx: Ctx) -> LoadAlertOut:
    ctx.require_admin()
    return LoadAlertOut(load_alert_pct=ctx.tenant.load_alert_pct or 100)


@router.put("/admin/load-alert", response_model=LoadAlertOut)
def set_alert(body: LoadAlertIn, ctx: Ctx) -> LoadAlertOut:
    """Seuil d'alerte de surcharge de l'organisation (100 % par défaut) : l'administrateur."""
    ctx.require_admin()
    if ctx.tenant.load_alert_pct != body.load_alert_pct:
        ctx.tenant.load_alert_pct = body.load_alert_pct
        ctx.log("réglage", f"Seuil d'alerte de surcharge : {body.load_alert_pct} %")
    return LoadAlertOut(load_alert_pct=body.load_alert_pct)


# --- Proposition (règle du découpage § 2) ---


@signals.usage_counter("overloaded_people")
def overloaded_on_two_projects(ctx: Context) -> int:
    """Personnes sur au moins deux projets dont une semaine dépasse la capacité (100 %), sur
    l'horizon par défaut : le signal qui propose la charge par personne."""
    members = _members(ctx)
    users = {uid: u for uid, (u, _) in members.items()}
    works = works_of(ctx, users)
    busy = {uid: u for uid, u in users.items() if len({w.project_id for w in works[uid]}) >= 2}
    if not busy:
        return 0
    rows = people_load(ctx, busy, WEEKS, members, works)
    return sum(1 for p in rows if p.peak_pct is not None and p.peak_pct > 100)


# --- Trois chiffres, par équipe et par mois (P9) ---

#: Mois des trois chiffres ; en dessous de trois membres, le chiffre « affecté » reconnaîtrait la
#: personne : il n'est pas donné (même règle que les temps saisis de la fiche d'équipe)
FIGURE_MONTHS = 6
SMALL_TEAM = 3


class MonthFigures(BaseModel):
    month: date
    #: Ce que les projets demandent à l'équipe aux dates qu'ils ont prévues (j/h)
    requested: float
    #: Ce qu'il en reste une fois les projets placés sur la capacité, Arbitrage (j/h)
    arbitrated: float
    #: Les tâches confiées nommément aux membres, au prorata (j/h) ; vide sous trois membres
    assigned: float | None
    #: Capacité nette de l'équipe (j/h)
    capacity: float


class TeamFigures(BaseModel):
    id: uuid.UUID
    name: str
    months: list[MonthFigures]


def team_figures(ctx: Context) -> list[TeamFigures]:
    """Les trois chiffres de chaque équipe que la personne voit (ses équipes, toutes pour un
    pilote), mois par mois. Tous les projets comptent, sans être nommés (« combien, jamais
    quoi », #301) ; jamais par personne."""
    ctx.require_member()
    mine = set(
        ctx.session.scalars(select(TeamMember.team_id).where(TeamMember.user_id == ctx.user.id))
    )
    pilot = can_simulate(ctx)
    teams = [
        t
        for t in ctx.session.scalars(
            select(Team).where(Team.tenant_id == ctx.tenant.id).order_by(Team.name)
        )
        if pilot or t.id in mine
    ]
    if not teams:
        return []
    tree = load_tree(ctx.session, ctx.tenant.id)
    result, _, leaves, _, base = simulate(ctx.session, ctx.tenant.id, ctx.today, None, tree)
    requested: dict[str, list[float]] = {}
    for leaf in leaves:
        if leaf.item.status in ("done", "stopped"):
            continue
        for team, values in leaf.item.profile.items():
            row = requested.setdefault(team, [0.0] * FIGURE_MONTHS)
            for k, v in enumerate(values):
                month = leaf.item.anchor + k
                if 0 <= month < FIGURE_MONTHS:
                    row[month] += v
    links: dict[uuid.UUID, list[uuid.UUID]] = {t.id: [] for t in teams}
    for team_id, user_id in ctx.session.execute(
        select(TeamMember.team_id, TeamMember.user_id).where(TeamMember.team_id.in_(list(links)))
    ):
        links[team_id].append(user_id)
    people = {
        u.id: u
        for u in ctx.session.scalars(
            select(User).where(User.id.in_({u for ids in links.values() for u in ids}))
        )
    }
    works = works_of(ctx, people)
    out = []
    for team in teams:
        key = str(team.id)
        ids = [u for u in links[team.id] if u in works]
        assigned = (
            load_months(
                [w for u in ids for w in works[u]],
                base,
                ctx.today,
                FIGURE_MONTHS,
                work_calendar(ctx.tenant),
            )
            if len(ids) >= SMALL_TEAM
            else None
        )
        load = result.load.get(key, [])
        caps = result.capacity.get(key, [])
        asked = requested.get(key, [0.0] * FIGURE_MONTHS)
        out.append(
            TeamFigures(
                id=team.id,
                name=team.name,
                months=[
                    MonthFigures(
                        month=add_months(base, k),
                        requested=round(asked[k], 1),
                        arbitrated=round(load[k], 1) if k < len(load) else 0.0,
                        assigned=assigned[k] if assigned is not None else None,
                        capacity=round(caps[k], 1) if k < len(caps) else 0.0,
                    )
                    for k in range(FIGURE_MONTHS)
                ],
            )
        )
    return out


@router.get("/load/teams", response_model=list[TeamFigures])
def read_team_figures(ctx: Ctx) -> list[TeamFigures]:
    """Charge demandée, après arbitrage et affectée, par équipe et par mois."""
    return team_figures(ctx)
