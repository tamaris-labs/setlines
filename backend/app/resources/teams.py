"""Équipes (0.1.8, étude docs/etudes/equipes.md) : qui fait quoi dans une équipe, et quelques
outils simples pour l'analyser (regrouper, filtrer, un graphique, des totaux, un export).

Droits, sans exception :
- une tâche n'apparaît que si son projet est lisible par la personne (comme Mon travail) ;
- totaux et graphiques sont toujours à l'échelle de l'équipe, jamais par personne ;
- le nom de la personne qui porte une tâche n'est donné qu'aux membres de l'équipe (et à son
  responsable) : un pilote voit le travail par projet et par échéance, sans les noms ;
- l'export nominatif est réservé au responsable de l'équipe (et inscrit au journal) ;
- plan de charge par personne (0.1.9) : toute l'équipe pour son responsable, sa seule ligne
  pour un membre, rien pour un pilote ; la quotité se règle par le responsable ou l'administrateur ;
- les membres et le responsable se gèrent par l'administrateur ; le responsable ajoute et
  retire des membres et gère leurs absences ; chacun déclare les siennes.

La charge face à la capacité est celle du plan validé, calculée par le même moteur qu'Arbitrage
sur les seuls projets que la personne peut lire. Une absence ne porte aucun motif.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, HTTPException, Response, status
from openpyxl import Workbook
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, or_, select

from app.arbitrage.arbitrage import add_months, can_simulate, month_start, simulate
from app.arbitrage.workbooks import (
    DATE,
    HEADER_ROW,
    PERCENT,
    XLSX,
    _filter,
    _formats,
    _table,
    _title,
    slug,
    to_bytes,
)
from app.collaboration.work import LIGHT
from app.core.auth import Context, Ctx
from app.core.refusals import conflict
from app.models import (
    Absence,
    AccountType,
    LoadProfile,
    Membership,
    OrgUnit,
    Project,
    ProjectStatus,
    RoleAssignment,
    Scope,
    Sprint,
    SprintStatus,
    Story,
    StoryStatus,
    Task,
    TaskEvent,
    TaskKind,
    Team,
    TeamMember,
    TimeEntry,
    User,
    Weather,
    WorkItem,
)
from app.portfolio.api import load_tree
from app.resources import workload
from app.resources.assigned import task_shares

router = APIRouter(prefix="/api", tags=["équipes"])

#: Mois montrés par le graphique de charge, semaines par celui des tâches terminées
MONTHS = 6
WEEKS = 12
#: En dessous, le total des temps saisis reconnaîtrait la personne : réservé aux membres
SMALL_TEAM = 3


# --- Schémas ---


class TeamRow(BaseModel):
    id: uuid.UUID
    name: str
    org_unit: str | None
    members: int
    is_member: bool
    is_lead: bool
    #: Charge et capacité nette du mois en cours (j/h)
    load: float | None
    capacity: float | None
    late: int
    due_soon: int


class MemberOut(BaseModel):
    user_id: uuid.UUID
    name: str
    lead: bool
    allocation_pct: int = 100


class AbsenceOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    start_date: date
    end_date: date
    half_day: bool


class TeamTask(BaseModel):
    id: uuid.UUID
    title: str
    project_id: uuid.UUID
    project: str
    start: date
    due: date
    progress: int
    late: bool
    #: Personne qui porte la tâche, seulement pour les membres de l'équipe ; sinon None
    person: str | None
    #: Confiée à l'équipe sans personne désignée
    to_team: bool
    #: Reste à faire estimé (j/h) : effort × part restante
    remaining: float | None
    labels: list[uuid.UUID] = []
    stage: str | None = None
    can_update: bool
    link: str


class MonthItem(BaseModel):
    """Un travail qui pèse sur le mois (E10) : « tâche · projet » et ses jours/homme."""

    label: str
    days: float


class MonthLoad(BaseModel):
    month: date
    load: float
    capacity: float
    #: Détail du mois, au plan de charge par personne seulement (E10)
    items: list[MonthItem] = []


class PersonLoad(BaseModel):
    """Plan de charge d'une personne (0.1.9) : sa charge face à sa capacité, mois par mois."""

    user_id: uuid.UUID
    name: str
    allocation_pct: int
    tasks: int
    months: list[MonthLoad]


class MyLoad(BaseModel):
    allocation_pct: int
    reserve_pct: int
    tasks: int
    months: list[MonthLoad]


class WeekDone(BaseModel):
    week: date
    count: int


class ProjectRef(BaseModel):
    id: uuid.UUID
    name: str
    weather: Weather


class TeamDetail(BaseModel):
    id: uuid.UUID
    name: str
    org_unit: str | None
    is_member: bool
    is_lead: bool
    #: Gérer les membres et leurs absences : administrateur ou responsable
    can_manage: bool
    #: Nommer les personnes (regrouper par personne) : membres et responsable
    can_see_people: bool
    #: Exporter avec la colonne des personnes : responsable seul
    can_export_people: bool
    #: Choisir le responsable : administrateur
    can_set_lead: bool
    can_arbitrate: bool
    members: list[MemberOut]
    absences: list[AbsenceOut]
    tasks: list[TeamTask]
    months: list[MonthLoad]
    weeks: list[WeekDone]
    #: Temps saisis par l'équipe sur 4 semaines (demi-journées) ; None si non montré
    time_half_days: int | None
    #: Plan de charge par personne : toute l'équipe pour son responsable, sa ligne pour un membre
    people: list[PersonLoad] = []
    #: Régler la quotité : responsable et administrateur
    can_set_allocation: bool = False
    #: Tâches confiées à l'équipe sans personne (D5) : leur charge, mois par mois, « à répartir »
    #: entre les membres ; montrée au responsable seul
    pool: list[MonthLoad] = []
    #: Stories des sprints de l'équipe sans porteur (N19) : à répartir aussi ; responsable seul
    pool_stories: list[MonthLoad] = []
    projects: list[ProjectRef]


class MemberIn(BaseModel):
    user_id: uuid.UUID


class LeadIn(BaseModel):
    lead: bool


class AllocationIn(BaseModel):
    #: Par pas de 5 % (N23) : 15, 25, 35 % pour un temps partagé
    allocation_pct: int = Field(ge=5, le=100, multiple_of=5)


class AbsenceIn(BaseModel):
    user_id: uuid.UUID | None = None
    start_date: date
    end_date: date
    half_day: bool = False

    @model_validator(mode="after")
    def _span(self):
        if self.end_date < self.start_date:
            raise ValueError("La fin précède le début")
        if (self.end_date - self.start_date).days > 366:
            raise ValueError("Une absence dure au plus un an")
        if self.half_day and self.end_date != self.start_date:
            raise ValueError("Une demi-journée commence et finit le même jour")
        return self


class Candidate(BaseModel):
    user_id: uuid.UUID
    name: str


class CandidatesOut(BaseModel):
    people: list[Candidate] = Field(default_factory=list)


# --- Qui voit quoi ---


def _members(ctx: Context, team: Team) -> list[tuple[TeamMember, User]]:
    return list(
        ctx.session.execute(
            select(TeamMember, User)
            .join(User, User.id == TeamMember.user_id)
            .where(TeamMember.team_id == team.id)
            .order_by(User.name)
        ).all()
    )


def _my_links(ctx: Context) -> dict[uuid.UUID, bool]:
    """Équipes de la personne, et si elle en est responsable."""
    rows = ctx.session.execute(
        select(TeamMember.team_id, TeamMember.lead)
        .join(Team, Team.id == TeamMember.team_id)
        .where(Team.tenant_id == ctx.tenant.id, TeamMember.user_id == ctx.user.id)
    )
    return {team_id: lead for team_id, lead in rows}


def _visible_team(ctx: Context, team_id: uuid.UUID) -> tuple[Team, bool, bool]:
    """L'équipe si la personne peut la voir (membre, responsable, pilote) ; sinon introuvable."""
    ctx.require_member()
    team = ctx.session.get(Team, team_id)
    if team is None or team.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Équipe introuvable")
    mine = _my_links(ctx)
    if team.id not in mine and not can_simulate(ctx):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Équipe introuvable")
    return team, team.id in mine, mine.get(team.id, False)


def _can_manage(ctx: Context, is_lead: bool) -> bool:
    return ctx.actor.is_admin or is_lead


# --- Travail de l'équipe ---


class _Readable:
    """Projets lisibles et actifs, mis en cache pour une requête."""

    def __init__(self, ctx: Context):
        self.ctx = ctx
        self.cache: dict[uuid.UUID, Project | None] = {}
        self.loaded: list[Project] | None = None

    def __call__(self, project_id: uuid.UUID) -> Project | None:
        if self.loaded is None:
            # Tous les projets en une requête, colonnes seules (0.2.2) : les lectures suivantes
            # se servent en mémoire, au lieu d'une requête par projet
            self.loaded = list(
                self.ctx.session.scalars(
                    select(Project).where(Project.tenant_id == self.ctx.tenant.id).options(*LIGHT)
                )
            )
        if project_id not in self.cache:
            project = None
            if self.ctx.access(project_id).can_read:
                # Nom, météo et statut seulement : rien de ses tâches ni de ses risques (0.2.2)
                project = self.ctx.session.get(Project, project_id, options=LIGHT)
                if project is not None and project.status != ProjectStatus.active:
                    project = None
            self.cache[project_id] = project
        return self.cache[project_id]


def _scope(team: Team, members: list[tuple[TeamMember, User]]):
    """Condition SQL des tâches de l'équipe : confiées à l'équipe, ou à un de ses membres."""
    ids = [u.id for _, u in members]
    names = [u.name.strip().lower() for _, u in members]
    conditions = [Task.team_id == team.id]
    if ids:
        conditions.append(Task.assignee_id.in_(ids))
        conditions.append(func.lower(func.trim(Task.owner)).in_(names))
    return or_(*conditions)


def _tasks(
    ctx: Context, team: Team, members, see_people: bool, readable: _Readable
) -> list[TeamTask]:
    today = ctx.today
    by_id = {u.id: u.name for _, u in members}
    by_name = {u.name.strip().lower(): u.name for _, u in members}
    rows = ctx.session.scalars(
        select(Task).where(
            Task.tenant_id == ctx.tenant.id,
            Task.kind == TaskKind.task,
            Task.progress < 100,
            _scope(team, members),
        )
    )
    out = []
    for t in rows:
        project = readable(t.project_id)
        if project is None:
            continue
        access = ctx.access(t.project_id)
        if access.vendor_view:
            continue
        person = by_id.get(t.assignee_id) if t.assignee_id else None
        person = person or by_name.get((t.owner or "").strip().lower())
        progress = t.progress or 0
        remaining = round(t.effort * (100 - progress) / 100, 1) if t.effort else None
        out.append(
            TeamTask(
                id=t.id,
                title=t.name,
                project_id=project.id,
                project=project.name,
                start=t.start_date,
                due=t.end_date,
                progress=progress,
                late=t.end_date < today,
                person=person if see_people else None,
                to_team=person is None,
                remaining=remaining,
                labels=t.labels or [],
                stage=t.board_column,
                can_update=access.can_update_progress,
                link=f"#/projets/{project.id}/planning?tache={t.id}",
            )
        )
    out.sort(key=lambda i: (not i.late, i.due, i.title))
    return out


def _load(ctx: Context, team: Team) -> list[MonthLoad]:
    """Charge du plan validé face à la capacité nette, sur tous les projets de l'organisation.

    La charge d'une équipe ne dépend pas de qui la regarde (D1, audits DSI et responsable
    d'équipe) : les projets que la personne ne lit pas comptent dans les jours, sans être
    nommés, comme le veut la règle de #301 (« combien, jamais quoi »)."""
    tree = load_tree(ctx.session, ctx.tenant.id)
    result, _, _, _, base = simulate(ctx.session, ctx.tenant.id, ctx.today, None, tree)
    load = result.load.get(str(team.id), [])
    caps = result.capacity.get(str(team.id), [])
    return [
        MonthLoad(
            month=add_months(base, i),
            load=round(load[i], 1) if i < len(load) else 0.0,
            capacity=round(caps[i], 1) if i < len(caps) else 0.0,
        )
        for i in range(MONTHS)
    ]


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _done_weeks(ctx: Context, team: Team, members, readable: _Readable) -> list[WeekDone]:
    """Tâches de l'équipe passées à 100 % chaque semaine, sur les projets lisibles."""
    first = _monday(ctx.today) - timedelta(weeks=WEEKS - 1)
    since = datetime.combine(first, time.min)
    rows = ctx.session.execute(
        select(TaskEvent.task_id, TaskEvent.project_id, TaskEvent.at)
        .join(Task, Task.id == TaskEvent.task_id)
        .where(
            TaskEvent.tenant_id == ctx.tenant.id,
            TaskEvent.at >= since,
            or_(TaskEvent.progress >= 100, TaskEvent.stage == "done"),
            Task.kind == TaskKind.task,
            _scope(team, members),
        )
    )
    weeks: dict[date, set[uuid.UUID]] = {first + timedelta(weeks=i): set() for i in range(WEEKS)}
    for task_id, project_id, at in rows:
        if readable(project_id) is None:
            continue
        week = _monday(at.date())
        if week in weeks:
            weeks[week].add(task_id)
    return [WeekDone(week=w, count=len(ids)) for w, ids in weeks.items()]


def _time(ctx: Context, team: Team, members, is_member: bool, readable: _Readable) -> int | None:
    if "time" in (ctx.tenant.hidden_modules or []):
        return None
    if len(members) < SMALL_TEAM and not is_member:
        return None
    since = ctx.today - timedelta(days=28)
    ids = [u.id for _, u in members]
    condition = TimeEntry.team_id == team.id
    if ids:
        condition = or_(condition, TimeEntry.user_id.in_(ids))
    rows = ctx.session.execute(
        select(TimeEntry.project_id, func.sum(TimeEntry.half_days))
        .where(TimeEntry.tenant_id == ctx.tenant.id, TimeEntry.day >= since, condition)
        .group_by(TimeEntry.project_id)
    )
    return int(sum(n or 0 for project_id, n in rows if readable(project_id) is not None))


def _linked_projects(ctx: Context, team: Team) -> set[uuid.UUID]:
    """Projets où l'équipe est engagée : charge prévue au plan, rôle sur le projet, ou tâche
    qui lui est confiée."""
    ids = set(
        ctx.session.scalars(select(LoadProfile.project_id).where(LoadProfile.team_id == team.id))
    )
    ids |= set(
        ctx.session.scalars(
            select(RoleAssignment.scope_id).where(
                RoleAssignment.team_id == team.id, RoleAssignment.scope == Scope.project
            )
        )
    )
    ids |= set(
        ctx.session.scalars(
            select(Task.project_id).where(
                Task.tenant_id == ctx.tenant.id, Task.team_id == team.id, Task.progress < 100
            )
        )
    )
    return {i for i in ids if i}


def _projects(ctx: Context, team: Team, tasks: list[TeamTask], readable: _Readable):
    ids = {t.project_id for t in tasks} | _linked_projects(ctx, team)
    out = [p for pid in ids if pid and (p := readable(pid)) is not None]
    out.sort(key=lambda p: p.name)
    return [ProjectRef(id=p.id, name=p.name, weather=p.weather) for p in out]


def _absences(ctx: Context, members, can_manage: bool) -> list[AbsenceOut]:
    """Absences à venir : toutes pour qui gère l'équipe, les siennes pour un membre."""
    names = {u.id: u.name for _, u in members}
    ids = list(names) if can_manage else [i for i in names if i == ctx.user.id]
    if not ids:
        return []
    rows = ctx.session.scalars(
        select(Absence)
        .where(
            Absence.tenant_id == ctx.tenant.id,
            Absence.user_id.in_(ids),
            Absence.end_date >= ctx.today,
        )
        .order_by(Absence.start_date)
    )
    return [
        AbsenceOut(
            id=a.id,
            user_id=a.user_id,
            name=names[a.user_id],
            start_date=a.start_date,
            end_date=a.end_date,
            half_day=a.half_day,
        )
        for a in rows
    ]


def _org_unit(ctx: Context, team: Team) -> str | None:
    if team.org_unit_id is None:
        return None
    unit = ctx.session.get(OrgUnit, team.org_unit_id)
    return unit.name if unit else None


# --- Plan de charge par personne (0.1.9) ---


def _person_works(ctx: Context, user: User, readable: _Readable) -> list[workload.Work]:
    """Tâches ouvertes de la personne (affectée, ou nommée responsable par un import), sur les
    projets lisibles par qui regarde."""
    out = []
    for t, share, rate in task_shares(ctx, user):
        project = readable(t.project_id)
        if project is None or ctx.access(t.project_id).vendor_view:
            continue
        out.append(
            workload.Work(
                t.start_date,
                t.end_date,
                t.progress or 0,
                t.effort,
                f"{t.name} · {project.name}",
                share,
                t.project_id,
                rate,
            )
        )
    # Tâches de sprint (Scrum) : sur les jours du sprint, en cours ou prévu, à 7 h par jour ;
    # sans estimation, la règle du tiers (audit Scrum du 12 novembre)
    items = ctx.session.execute(
        select(WorkItem, Sprint)
        .join(Story, Story.id == WorkItem.story_id)
        .join(Sprint, Sprint.id == Story.sprint_id)
        .where(
            WorkItem.tenant_id == ctx.tenant.id,
            WorkItem.assignee_id == user.id,
            WorkItem.status != StoryStatus.done,
            _open_sprint(ctx.today),
        )
    )
    for item, sprint in items:
        project = readable(item.project_id)
        if project is None or ctx.access(item.project_id).vendor_view:
            continue
        effort = item.estimate_hours / 7 if item.estimate_hours else None
        label = f"{item.title} · {project.name} ({sprint.name})"
        out.append(workload.Work(sprint.start_date, sprint.end_date, 0, effort, label))
    # Stories portées par la personne (D5, N19), nommée par son identifiant ou par son nom
    # (import, jeu de démonstration) : ce que leurs tâches ne confient à personne
    owned = or_(
        Story.owner_id == user.id,
        Story.owner_id.is_(None) & (func.lower(func.trim(Story.owner_name)) == _key(user.name)),
    )
    out += _story_works(ctx, owned, readable)
    return out


def _key(name: str | None) -> str:
    return (name or "").strip().lower()


def _open_sprint(today: date):
    """Sprint qui pèse sur le plan de charge : en cours, ou prévu et pas encore passé (N19)."""
    return or_(
        Sprint.status == SprintStatus.active,
        (Sprint.status == SprintStatus.planned) & (Sprint.end_date >= today),
    )


def _story_works(ctx: Context, condition, readable: _Readable) -> list[workload.Work]:
    """Stories ouvertes d'un sprint en cours ou prévu, filtrées par `condition`, et la part de
    chacune que personne d'autre ne porte (N19) :
    - non découpée : toute la story, règle du tiers sur les jours du sprint ;
    - découpée en tâches : ses tâches ouvertes sans personne (leurs heures, ou le tiers sans
      estimation) ; une tâche qui a sa personne pèse chez elle, jamais deux fois.
    Une story du backlog, hors de tout sprint, n'a pas de dates : elle ne pèse sur aucun mois."""
    rows = ctx.session.execute(
        select(Story, Sprint)
        .join(Sprint, Sprint.id == Story.sprint_id)
        .where(
            Story.tenant_id == ctx.tenant.id,
            Story.status != StoryStatus.done,
            _open_sprint(ctx.today),
            condition,
        )
    ).all()
    if not rows:
        return []
    split: dict[uuid.UUID, list[WorkItem]] = {}
    for item in ctx.session.scalars(
        select(WorkItem).where(WorkItem.story_id.in_([story.id for story, _ in rows]))
    ):
        split.setdefault(item.story_id, []).append(item)
    out = []
    for story, sprint in rows:
        project = readable(story.project_id)
        if project is None or ctx.access(story.project_id).vendor_view:
            continue
        label = f"{story.title} · {project.name} ({sprint.name})"
        if story.id not in split:
            out.append(workload.Work(sprint.start_date, sprint.end_date, 0, None, label))
            continue
        loose = [
            i
            for i in split[story.id]
            if i.status != StoryStatus.done and i.assignee_id is None and not _key(i.assignee_name)
        ]
        if loose:
            hours = sum(i.estimate_hours or 0 for i in loose)
            effort = hours / 7 if hours else None
            out.append(workload.Work(sprint.start_date, sprint.end_date, 0, effort, label))
    return out


def _pool(ctx: Context, team: Team, members, is_lead: bool, readable: _Readable):
    """Tâches confiées à l'équipe que personne ne porte encore (D5) : leur reste à faire, étalé
    comme celui d'une personne, sans capacité en face (elles ne pèsent chez aucun membre)."""
    if not is_lead:
        return []
    ids = {u.id for _, u in members}
    names = {u.name.strip().lower() for _, u in members}
    rows = ctx.session.scalars(
        select(Task).where(
            Task.tenant_id == ctx.tenant.id,
            Task.kind == TaskKind.task,
            Task.progress < 100,
            Task.team_id == team.id,
        )
    )
    works = []
    for t in rows:
        if t.assignee_id in ids or (t.owner or "").strip().lower() in names:
            continue
        project = readable(t.project_id)
        if project is None or ctx.access(t.project_id).vendor_view:
            continue
        label = f"{t.name} · {project.name}"
        works.append(workload.Work(t.start_date, t.end_date, t.progress or 0, t.effort, label))
    return _spread(ctx, works)


def _pool_stories(ctx: Context, team: Team, is_lead: bool, readable: _Readable):
    """Stories sans porteur des sprints de l'équipe (N19) : sur ses projets, les stories d'un
    sprint en cours ou prévu que personne ne porte, ou la part de leurs tâches sans personne.
    Montrées au responsable seul, en jours, à côté des tâches à répartir."""
    if not is_lead:
        return []
    projects = _linked_projects(ctx, team)
    if not projects:
        return []
    nobody = (
        Story.project_id.in_(projects)
        & Story.owner_id.is_(None)
        & (func.coalesce(func.trim(Story.owner_name), "") == "")
    )
    return _spread(ctx, _story_works(ctx, nobody, readable))


def _spread(ctx: Context, works: list[workload.Work]) -> list[MonthLoad]:
    """Travail à répartir, mois par mois, sans capacité en face."""
    if not works:
        return []
    base = month_start(ctx.today)
    load = workload.load_months(works, base, ctx.today, MONTHS)
    return _months(load, [0.0] * MONTHS, base, workload.month_items(works, base, ctx.today, MONTHS))


def _aways(ctx: Context, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[workload.Away]]:
    out: dict[uuid.UUID, list[workload.Away]] = {u: [] for u in user_ids}
    if not user_ids:
        return out
    rows = ctx.session.scalars(
        select(Absence).where(
            Absence.tenant_id == ctx.tenant.id,
            Absence.user_id.in_(user_ids),
            Absence.end_date >= month_start(ctx.today),
        )
    )
    for a in rows:
        out[a.user_id].append(workload.Away(a.start_date, a.end_date, a.half_day))
    return out


def _months(
    load: list[float],
    caps: list[float],
    base: date,
    items: list[list[tuple[str, float]]] | None = None,
) -> list[MonthLoad]:
    return [
        MonthLoad(
            month=add_months(base, i),
            load=load[i],
            capacity=caps[i],
            items=[MonthItem(label=label, days=days) for label, days in (items or [])[i]]
            if items
            else [],
        )
        for i in range(MONTHS)
    ]


def _people(
    ctx: Context, team: Team, members, is_member: bool, is_lead: bool, readable: _Readable
) -> list[PersonLoad]:
    """Le responsable voit toute l'équipe ; un membre, sa seule ligne ; les autres, rien."""
    if is_lead:
        shown = members
    elif is_member:
        shown = [(m, u) for m, u in members if u.id == ctx.user.id]
    else:
        return []
    base = month_start(ctx.today)
    aways = _aways(ctx, [u.id for _, u in shown])
    out = []
    for m, u in shown:
        works = _person_works(ctx, u, readable)
        out.append(
            PersonLoad(
                user_id=u.id,
                name=u.name,
                allocation_pct=m.allocation_pct,
                tasks=len(works),
                months=_months(
                    workload.load_months(works, base, ctx.today, MONTHS),
                    workload.capacity_months(
                        aways[u.id],
                        base,
                        ctx.today,
                        MONTHS,
                        m.allocation_pct,
                        team.reserve_pct or 0,
                    ),
                    base,
                    workload.month_items(works, base, ctx.today, MONTHS),
                ),
            )
        )
    return out


# --- Routes ---


@router.get("/teams", response_model=list[TeamRow])
def list_teams(ctx: Ctx) -> list[TeamRow]:
    """Équipes de la personne ; toutes pour un pilote. La plus chargée d'abord."""
    ctx.require_member()
    mine = _my_links(ctx)
    query = select(Team).where(Team.tenant_id == ctx.tenant.id).order_by(Team.name)
    teams = [t for t in ctx.session.scalars(query) if t.id in mine or can_simulate(ctx)]
    if not teams:
        return []
    readable = _Readable(ctx)
    # Même charge que la fiche d'équipe, quel que soit le lecteur (D1) : tous les projets
    tree = load_tree(ctx.session, ctx.tenant.id)
    result, _, _, _, _ = simulate(ctx.session, ctx.tenant.id, ctx.today, None, tree)
    soon = ctx.today + timedelta(weeks=4)
    rows = []
    for team in teams:
        members = _members(ctx, team)
        tasks = _tasks(ctx, team, members, False, readable)
        load = result.load.get(str(team.id), [])
        caps = result.capacity.get(str(team.id), [])
        rows.append(
            TeamRow(
                id=team.id,
                name=team.name,
                org_unit=_org_unit(ctx, team),
                members=len(members),
                is_member=team.id in mine,
                is_lead=mine.get(team.id, False),
                load=round(load[0], 1) if load else None,
                capacity=round(caps[0], 1) if caps else None,
                late=sum(1 for t in tasks if t.late),
                due_soon=sum(1 for t in tasks if not t.late and t.due <= soon),
            )
        )

    def ratio(r: TeamRow) -> float:
        return (r.load or 0) / r.capacity if r.capacity else 0.0

    rows.sort(key=lambda r: (-ratio(r), r.name))
    return rows


@router.get("/teams/{team_id}", response_model=TeamDetail)
def team_detail(team_id: uuid.UUID, ctx: Ctx) -> TeamDetail:
    team, is_member, is_lead = _visible_team(ctx, team_id)
    members = _members(ctx, team)
    manage = _can_manage(ctx, is_lead)
    see_people = is_member
    readable = _Readable(ctx)
    tasks = _tasks(ctx, team, members, see_people, readable)
    return TeamDetail(
        id=team.id,
        name=team.name,
        org_unit=_org_unit(ctx, team),
        is_member=is_member,
        is_lead=is_lead,
        can_manage=manage,
        can_see_people=see_people,
        can_export_people=is_lead,
        can_set_lead=ctx.actor.is_admin,
        can_arbitrate=can_simulate(ctx),
        members=[
            MemberOut(user_id=u.id, name=u.name, lead=m.lead, allocation_pct=m.allocation_pct)
            for m, u in members
        ],
        absences=_absences(ctx, members, manage),
        tasks=tasks,
        months=_load(ctx, team),
        weeks=_done_weeks(ctx, team, members, readable),
        time_half_days=_time(ctx, team, members, is_member, readable),
        projects=_projects(ctx, team, tasks, readable),
        people=_people(ctx, team, members, is_member, is_lead, readable),
        can_set_allocation=manage,
        pool=_pool(ctx, team, members, is_lead, readable),
        pool_stories=_pool_stories(ctx, team, is_lead, readable),
    )


def _require_manage(ctx: Context, team_id: uuid.UUID) -> Team:
    team, _, is_lead = _visible_team(ctx, team_id)
    if not _can_manage(ctx, is_lead):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Réservé au responsable de l'équipe et à l'administrateur"
        )
    return team


def _person(ctx: Context, user_id: uuid.UUID) -> User:
    """Une personne de l'organisation, compte interne actif (pas un invité ni un prestataire)."""
    row = ctx.session.execute(
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .where(
            Membership.tenant_id == ctx.tenant.id,
            Membership.user_id == user_id,
            Membership.active.is_(True),
            Membership.account_type == AccountType.member,
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Personne introuvable")
    return row


@router.get("/teams/{team_id}/candidates", response_model=CandidatesOut)
def candidates(team_id: uuid.UUID, ctx: Ctx) -> CandidatesOut:
    """Personnes qu'on peut ajouter à l'équipe."""
    team = _require_manage(ctx, team_id)
    inside = {u.id for _, u in _members(ctx, team)}
    rows = ctx.session.scalars(
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .where(
            Membership.tenant_id == ctx.tenant.id,
            Membership.active.is_(True),
            Membership.account_type == AccountType.member,
        )
        .order_by(User.name)
    )
    return CandidatesOut(
        people=[Candidate(user_id=u.id, name=u.name) for u in rows if u.id not in inside]
    )


@router.post("/teams/{team_id}/members", status_code=status.HTTP_204_NO_CONTENT)
def add_member(team_id: uuid.UUID, body: MemberIn, ctx: Ctx) -> Response:
    team = _require_manage(ctx, team_id)
    person = _person(ctx, body.user_id)
    if ctx.session.get(TeamMember, (team.id, person.id)) is None:
        ctx.session.add(TeamMember(team_id=team.id, user_id=person.id))
        ctx.log("équipe", f"{person.name} rejoint l'équipe {team.name}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/teams/{team_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(team_id: uuid.UUID, user_id: uuid.UUID, ctx: Ctx) -> Response:
    team = _require_manage(ctx, team_id)
    link = ctx.session.get(TeamMember, (team.id, user_id))
    if link is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Personne introuvable dans l'équipe")
    if link.lead and not ctx.actor.is_admin:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Seul l'administrateur retire un responsable d'équipe"
        )
    person = ctx.session.get(User, user_id)
    ctx.session.delete(link)
    ctx.log("équipe", f"{person.name if person else 'Une personne'} retiré(e) de {team.name}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/teams/{team_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def set_lead(team_id: uuid.UUID, user_id: uuid.UUID, body: LeadIn, ctx: Ctx) -> Response:
    ctx.require_admin()
    team, _, _ = _visible_team(ctx, team_id)
    link = ctx.session.get(TeamMember, (team.id, user_id))
    if link is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Personne introuvable dans l'équipe")
    if link.lead != body.lead:
        link.lead = body.lead
        person = ctx.session.get(User, user_id)
        who = person.name if person else "Une personne"
        what = "nommé(e) responsable" if body.lead else "n'est plus responsable"
        ctx.log("équipe", f"{who} {what} de l'équipe {team.name}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/teams/{team_id}/members/{user_id}/allocation", status_code=status.HTTP_204_NO_CONTENT)
def set_allocation(
    team_id: uuid.UUID, user_id: uuid.UUID, body: AllocationIn, ctx: Ctx
) -> Response:
    """Quotité d'un membre (temps partiel) : le responsable de l'équipe ou l'administrateur."""
    team = _require_manage(ctx, team_id)
    link = ctx.session.get(TeamMember, (team.id, user_id))
    if link is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Personne introuvable dans l'équipe")
    if link.allocation_pct != body.allocation_pct:
        link.allocation_pct = body.allocation_pct
        person = ctx.session.get(User, user_id)
        who = person.name if person else "Une personne"
        ctx.log("équipe", f"Quotité de {who} dans {team.name} : {body.allocation_pct} %")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me/load", response_model=MyLoad)
def my_load(ctx: Ctx) -> MyLoad:
    """Son propre plan de charge (Mon travail) : toutes ses tâches ouvertes, face à sa capacité.
    Quotité : la plus haute de ses équipes ; réserve : la plus basse (aucune hors équipe)."""
    ctx.require_member()
    links = ctx.session.execute(
        select(TeamMember, Team)
        .join(Team, Team.id == TeamMember.team_id)
        .where(Team.tenant_id == ctx.tenant.id, TeamMember.user_id == ctx.user.id)
    ).all()
    pct = max((m.allocation_pct for m, _ in links), default=100)
    reserve = min((t.reserve_pct or 0 for _, t in links), default=0)
    base = month_start(ctx.today)
    works = _person_works(ctx, ctx.user, _Readable(ctx))
    aways = _aways(ctx, [ctx.user.id])[ctx.user.id]
    return MyLoad(
        allocation_pct=pct,
        reserve_pct=reserve,
        tasks=len(works),
        months=_months(
            workload.load_months(works, base, ctx.today, MONTHS),
            workload.capacity_months(aways, base, ctx.today, MONTHS, pct, reserve),
            base,
            workload.month_items(works, base, ctx.today, MONTHS),
        ),
    )


def _may_handle_absence(ctx: Context, user_id: uuid.UUID) -> bool:
    """Soi-même, l'administrateur, ou le responsable d'une équipe de la personne."""
    if user_id == ctx.user.id or ctx.actor.is_admin:
        return True
    led = [t for t, lead in _my_links(ctx).items() if lead]
    if not led:
        return False
    return (
        ctx.session.scalar(
            select(func.count())
            .select_from(TeamMember)
            .where(TeamMember.user_id == user_id, TeamMember.team_id.in_(led))
        )
        > 0
    )


@router.post("/absences", response_model=AbsenceOut, status_code=status.HTTP_201_CREATED)
def add_absence(body: AbsenceIn, ctx: Ctx) -> AbsenceOut:
    ctx.require_member()
    user_id = body.user_id or ctx.user.id
    person = _person(ctx, user_id)
    if not _may_handle_absence(ctx, user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Personne introuvable")
    # Une absence envoyée deux fois ne compte pas deux fois (audit 0.1.9)
    overlap = ctx.session.scalar(
        select(func.count())
        .select_from(Absence)
        .where(
            Absence.tenant_id == ctx.tenant.id,
            Absence.user_id == user_id,
            Absence.start_date <= body.end_date,
            Absence.end_date >= body.start_date,
        )
    )
    if overlap:
        raise conflict("Cette absence chevauche une absence déjà déclarée")
    absence = Absence(
        tenant_id=ctx.tenant.id,
        user_id=user_id,
        start_date=body.start_date,
        end_date=body.end_date,
        half_day=body.half_day,
    )
    ctx.session.add(absence)
    ctx.log("absence", f"Absence de {person.name} enregistrée")
    ctx.session.flush()
    return AbsenceOut(
        id=absence.id,
        user_id=user_id,
        name=person.name,
        start_date=absence.start_date,
        end_date=absence.end_date,
        half_day=absence.half_day,
    )


@router.delete("/absences/{absence_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_absence(absence_id: uuid.UUID, ctx: Ctx) -> Response:
    ctx.require_member()
    absence = ctx.session.get(Absence, absence_id)
    if (
        absence is None
        or absence.tenant_id != ctx.tenant.id
        or not _may_handle_absence(ctx, absence.user_id)
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Absence introuvable")
    person = ctx.session.get(User, absence.user_id)
    ctx.session.delete(absence)
    ctx.log("absence", f"Absence de {person.name if person else 'une personne'} retirée")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Export ---


def team_workbook(team: Team, tasks: list[TeamTask], people: bool, today: date) -> Workbook:
    book = Workbook()
    sheet = book.active
    sheet.title = "Travail"
    _title(
        sheet,
        f"Équipe {team.name}",
        f"Travail ouvert · {len(tasks)} tâches · exporté le {today.strftime('%d/%m/%Y')}",
    )
    headers = ["Projet", "Tâche"]
    widths: list[float] = [30, 44]
    if people:
        headers.append("Personne")
        widths.append(22)
    headers += ["Début", "Fin", "Avancement", "Reste (j/h)", "En retard"]
    widths += [12, 12, 11, 11, 10]
    _table(sheet, headers, widths)
    row = HEADER_ROW + 1
    for t in tasks:
        values: list = [t.project, t.title]
        if people:
            values.append(t.person or "Confié à l'équipe")
        values += [t.start, t.due, t.progress / 100, t.remaining, "oui" if t.late else None]
        for col, value in enumerate(values, start=1):
            sheet.cell(row, col, value)
        shift = 1 if people else 0
        _formats(sheet, row, {3 + shift: DATE, 4 + shift: DATE, 5 + shift: PERCENT})
        row += 1
    _filter(sheet, len(headers))
    return book


@router.get("/teams/{team_id}/work.xlsx")
def team_xlsx(
    team_id: uuid.UUID,
    ctx: Ctx,
    late: bool = False,
    project: uuid.UUID | None = None,
    weeks: int | None = None,
) -> Response:
    """Le travail de l'équipe tel qu'il est filtré à l'écran ; les noms pour le responsable."""
    team, is_member, is_lead = _visible_team(ctx, team_id)
    members = _members(ctx, team)
    tasks = _tasks(ctx, team, members, is_member, _Readable(ctx))
    if late:
        tasks = [t for t in tasks if t.late]
    if project:
        tasks = [t for t in tasks if t.project_id == project]
    if weeks:
        limit = ctx.today + timedelta(weeks=weeks)
        tasks = [t for t in tasks if t.late or t.due <= limit]
    content = to_bytes(team_workbook(team, tasks, is_lead, ctx.today))
    ctx.log("export", f"Travail de l'équipe {team.name} exporté en Excel")
    name = f"equipe-{slug(team.name) or 'equipe'}-{ctx.today.isoformat()}"
    return Response(
        content,
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'},
    )
