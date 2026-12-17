"""Agile à l'échelle (0.6.6, § 12.32 à 12.34) : option d'un programme dont les équipes suivent
une cadence commune, découpée en incréments et en itérations (`app/agile/cadence.py`).

- Réservée au programme sans sous-programme ; ses enfants directs sont les équipes : un Scrum
  suit les itérations par ses sprints, un Kanban suit la cadence sans sprint (éléments en cours et
  terminés), un cycle en V reste hors cadence avec ses jalons. Un enfant peut être retiré de la
  cadence : il reste dans le programme.
- Droits : la personne ne voit que les équipes qu'elle lit (un projet invisible n'apparaît pas,
  ni sa charge ni sa capacité) ; les totaux se calculent après ce filtre. Aucun total de points
  entre équipes. Le réglage demande le droit de modifier le programme ; le recalage d'un sprint,
  celui de modifier le projet de l'équipe.
- « Non aligné » se calcule à la lecture ; le recalage ne déplace que des sprints prévus, pas
  encore commencés.
- Les lectures se font en lot sur les enfants (`project_id IN (...)`).
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.agile import cadence
from app.agile.models import ProgramIncrement, Sprint, SprintKind, SprintStatus, Story, StoryStatus
from app.agile.sprints import _overlap
from app.agile.team_people import absences_of, people_of, working_days
from app.core.auth import Context, Ctx, day_bounds
from app.core.availability import team_capacity
from app.models import (
    Method,
    Project,
    ProjectKind,
    Task,
    TaskEvent,
    TaskKind,
)
from app.organisation.modules import hidden_of
from app.projects.projects import forbidden, log, project_for

router = APIRouter(prefix="/api", tags=["agile"])

MODULE = "agile_scale"
HOURS_PER_DAY = 6  # comme le Planning des sprints (`sprint_planning.py`)
OFF = (
    "Agile à l'échelle est coupé dans cette organisation : l'administration le montre dans les "
    "réglages de l'organisation (taille Portefeuille, ou module montré)"
)
NOT_PROGRAM = "Agile à l'échelle s'active sur un programme"
NESTED = (
    "Agile à l'échelle s'applique à un programme sans sous-programme : ses projets sont les équipes"
)


# --- Schémas ---


class ScaleIn(BaseModel):
    enabled: bool
    cadence_start: date | None = None
    iteration_count: int = Field(default=5, ge=4, le=6)
    iteration_weeks: int = Field(default=2, ge=2, le=3)
    ip_iteration: bool = True
    #: Enfants directs retirés de la cadence (les autres Scrum et Kanban la suivent)
    excluded: list[uuid.UUID] | None = None


class IncrementOut(BaseModel):
    id: uuid.UUID
    code: str | None = None
    name: str
    start_date: date
    end_date: date
    #: Clôture (0.6.8 : la vue « Bilan » n'apparaît qu'une fois l'incrément clos)
    closed_at: datetime | None = None


class IterationOut(BaseModel):
    number: int
    start: date
    end: date
    #: Itération « innovation et planification », commune à toutes les équipes
    ip: bool
    current: bool


class CellOut(BaseModel):
    iteration: int
    sprint_id: uuid.UUID
    name: str
    status: str
    start: date
    end: date
    #: Points livrés d'un sprint clos (jamais additionnés entre équipes)
    done_points: int | None = None
    aligned: bool


class TeamOut(BaseModel):
    id: uuid.UUID
    code: str | None = None
    name: str
    method: str
    manager: str | None
    #: Retiré de la cadence, ou cycle en V : hors cadence
    off_cadence: bool
    cells: list[CellOut] = []
    misaligned: int = 0
    #: Kanban : éléments terminés depuis le début de l'incrément, et en cours
    flow_done: int | None = None
    flow_doing: int | None = None
    #: Hors cadence : prochain jalon
    milestone: str | None = None
    milestone_date: date | None = None


class SummaryOut(BaseModel):
    current_iteration: int | None
    iteration_count: int
    stories_done: int
    flow_done: int
    active_sprints: int
    misaligned: int


class ScaleOut(BaseModel):
    enabled: bool
    #: L'option peut s'activer ici (programme sans sous-programme, module montré)
    available: bool
    #: Pourquoi elle ne peut pas l'être, le cas échéant
    reason: str | None = None
    can_edit: bool
    cadence_start: date | None
    iteration_count: int | None
    iteration_weeks: int | None
    ip_iteration: bool | None
    increments: list[IncrementOut]
    increment: IncrementOut | None = None
    iterations: list[IterationOut] = []
    teams: list[TeamOut] = []
    off_cadence: list[TeamOut] = []
    summary: SummaryOut | None = None


class LoadRow(BaseModel):
    iteration: int
    sprint_id: uuid.UUID | None
    #: Points prévus du sprint de l'itération (engagement, sinon points de ses stories)
    planned: int | None
    #: Jours-personne disponibles, absences retranchées ; capacité saisie prioritaire
    capacity_days: float
    #: Capacité en points : vélocité de l'équipe × disponibilité (vide sans vélocité)
    capacity_points: int | None
    over: bool


class Proposal(BaseModel):
    sprint_id: uuid.UUID
    name: str
    start: date
    end: date
    iteration: int
    to_start: date
    to_end: date


class TeamLoadOut(BaseModel):
    id: uuid.UUID
    name: str
    method: str
    manager: str | None
    off_cadence: bool
    velocity: float | None
    rows: list[LoadRow]
    proposals: list[Proposal]
    can_edit_team: bool


class RealignIn(BaseModel):
    sprint_ids: list[uuid.UUID] = Field(min_length=1, max_length=20)


class CadenceIn(BaseModel):
    excluded: bool


# --- Lectures ---


def scale_on(ctx: Context) -> bool:
    return MODULE not in hidden_of(ctx.tenant)


def _program(ctx: Context, project_id: uuid.UUID, need: str = "read") -> Project:
    project, _ = project_for(ctx, project_id, need)
    return project


def _children(ctx: Context, programme: Project) -> list[Project]:
    """Enfants directs que la personne lit : les autres n'apparaissent pas."""
    return [c for c in programme.children if ctx.access(c.id).can_read]


def _nested(ctx: Context, programme: Project) -> bool:
    ids = [c.id for c in programme.children]
    if not ids:
        return False
    return bool(
        ctx.session.scalar(
            select(func.count(Project.id)).where(
                Project.tenant_id == ctx.tenant.id, Project.parent_id.in_(ids)
            )
        )
    )


def _unavailable(ctx: Context, programme: Project) -> str | None:
    if not scale_on(ctx):
        return OFF
    if programme.kind != ProjectKind.program:
        return NOT_PROGRAM
    if _nested(ctx, programme):
        return NESTED
    return None


def _increments(ctx: Context, programme: Project) -> list[ProgramIncrement]:
    return list(
        ctx.session.scalars(
            select(ProgramIncrement)
            .where(
                ProgramIncrement.tenant_id == ctx.tenant.id,
                ProgramIncrement.project_id == programme.id,
            )
            .order_by(ProgramIncrement.start_date)
        )
    )


def _pick(incs: list[ProgramIncrement], wanted: uuid.UUID | None, today: date):
    if wanted:
        found = next((i for i in incs if i.id == wanted), None)
        if found is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Incrément introuvable")
        return found
    return (
        next((i for i in incs if i.start_date <= today <= i.end_date), None)
        or next((i for i in incs if i.start_date > today), None)
        or (incs[-1] if incs else None)
    )


def _its(programme: Project, inc: ProgramIncrement) -> list[cadence.Iteration]:
    return cadence.iterations(
        inc.start_date, inc.iteration_count, inc.iteration_weeks, bool(inc.ip_iteration)
    )


def _in_cadence(c: Project) -> bool:
    return not c.cadence_excluded and c.method in (Method.scrum, Method.kanban)


def _sprints(ctx: Context, ids: list[uuid.UUID], a: date, b: date) -> list[Sprint]:
    if not ids:
        return []
    return list(
        ctx.session.scalars(
            select(Sprint)
            .where(
                Sprint.tenant_id == ctx.tenant.id,
                Sprint.project_id.in_(ids),
                Sprint.start_date <= b,
                Sprint.end_date >= a,
            )
            .order_by(Sprint.start_date)
        )
    )


def _cells(sprints: list[Sprint], its: list[cadence.Iteration]) -> list[CellOut]:
    out = []
    for s in sprints:
        if s.kind != SprintKind.sprint:
            continue
        it = cadence.match(s.start_date, s.end_date, its) or cadence.placed(
            s.start_date, s.end_date, its
        )
        if it is None:
            continue
        out.append(
            CellOut(
                iteration=it.number,
                sprint_id=s.id,
                name=s.name,
                status=s.status.value,
                start=s.start_date,
                end=s.end_date,
                done_points=s.done_points if s.status == SprintStatus.closed else None,
                aligned=cadence.aligned(s.start_date, s.end_date, its),
            )
        )
    return out


def _flow(ctx: Context, ids: list[uuid.UUID], since: date) -> dict[uuid.UUID, tuple[int, int]]:
    """Kanban : par projet, éléments terminés depuis `since` et éléments en cours (en lot)."""
    if not ids:
        return {}
    tasks = ctx.session.execute(
        select(Task.id, Task.project_id, Task.progress).where(
            Task.tenant_id == ctx.tenant.id, Task.project_id.in_(ids), Task.kind == TaskKind.task
        )
    ).all()
    finished = set(
        ctx.session.scalars(
            select(TaskEvent.task_id).where(
                TaskEvent.tenant_id == ctx.tenant.id,
                TaskEvent.project_id.in_(ids),
                TaskEvent.stage == "done",
                TaskEvent.at >= since,
            )
        )
    )
    out: dict[uuid.UUID, list[int]] = {i: [0, 0] for i in ids}
    for tid, pid, progress in tasks:
        p = progress or 0
        if p >= 100 and tid in finished:
            out[pid][0] += 1
        elif 0 < p < 100:
            out[pid][1] += 1
    return {k: (v[0], v[1]) for k, v in out.items()}


def _next_milestones(ctx: Context, ids: list[uuid.UUID], today: date) -> dict[uuid.UUID, Task]:
    if not ids:
        return {}
    rows = ctx.session.scalars(
        select(Task)
        .where(
            Task.tenant_id == ctx.tenant.id,
            Task.project_id.in_(ids),
            Task.kind == TaskKind.milestone,
            Task.start_date >= today,
        )
        .order_by(Task.start_date)
    )
    out: dict[uuid.UUID, Task] = {}
    for t in rows:
        out.setdefault(t.project_id, t)
    return out


def _team(c: Project, off: bool) -> TeamOut:
    return TeamOut(
        id=c.id, code=c.code, name=c.name, method=c.method.value, manager=c.manager, off_cadence=off
    )


def scale_out(ctx: Context, programme: Project, wanted: uuid.UUID | None = None) -> ScaleOut:
    a = ctx.access(programme.id)
    reason = _unavailable(ctx, programme)
    incs = _increments(ctx, programme) if programme.agile_scale else []
    base = ScaleOut(
        enabled=programme.agile_scale and reason is None,
        available=reason is None,
        reason=reason,
        can_edit=a.can_edit and reason is None,
        cadence_start=programme.cadence_start,
        iteration_count=programme.iteration_count,
        iteration_weeks=programme.iteration_weeks,
        ip_iteration=programme.ip_iteration,
        increments=[IncrementOut.model_validate(i, from_attributes=True) for i in incs],
    )
    inc = _pick(incs, wanted, ctx.today) if base.enabled else None
    if inc is None:
        return base
    today = ctx.today
    its = _its(programme, inc)
    now = cadence.current(its, today)
    children = _children(ctx, programme)
    inside = [c for c in children if _in_cadence(c)]
    outside = [c for c in children if not _in_cadence(c)]
    scrum = [c.id for c in inside if c.method == Method.scrum]
    kanban = [c.id for c in inside if c.method == Method.kanban]
    by_team: dict[uuid.UUID, list[Sprint]] = defaultdict(list)
    for s in _sprints(ctx, scrum, inc.start_date, inc.end_date):
        by_team[s.project_id].append(s)
    flow = _flow(ctx, kanban, inc.start_date)
    teams = []
    for c in inside:
        t = _team(c, False)
        if c.method == Method.scrum:
            t.cells = _cells(by_team[c.id], its)
            # Un sprint clos ne se recale plus : il n'entre pas dans l'alerte
            t.misaligned = sum(1 for x in t.cells if not x.aligned and x.status != "closed")
        else:
            t.flow_done, t.flow_doing = flow.get(c.id, (0, 0))
        teams.append(t)
    marks = _next_milestones(ctx, [c.id for c in outside], today)
    off = []
    for c in outside:
        t = _team(c, True)
        if m := marks.get(c.id):
            t.milestone, t.milestone_date = m.name, m.start_date
        off.append(t)
    stories = 0
    if scrum:
        low, high = day_bounds(inc.start_date, inc.end_date)  # fuseau de l'organisation (B20)
        stories = (
            ctx.session.scalar(
                select(func.count(Story.id)).where(
                    Story.tenant_id == ctx.tenant.id,
                    Story.project_id.in_(scrum),
                    Story.status == StoryStatus.done,
                    Story.done_at >= low,
                    Story.done_at < high,
                )
            )
            or 0
        )
    base.increment = IncrementOut.model_validate(inc, from_attributes=True)
    base.iterations = [
        IterationOut(number=i.number, start=i.start, end=i.end, ip=i.ip, current=i == now)
        for i in its
    ]
    base.teams, base.off_cadence = teams, off
    base.summary = SummaryOut(
        current_iteration=now.number if now and not now.ip else None,
        iteration_count=inc.iteration_count,
        stories_done=stories,
        flow_done=sum(t.flow_done or 0 for t in teams),
        active_sprints=sum(1 for t in teams for x in t.cells if x.status == "active"),
        misaligned=sum(t.misaligned for t in teams),
    )
    return base


# --- Capacité, en lot ---


def _velocity(ctx: Context, project_id: uuid.UUID) -> float | None:
    done: list[int] = [
        x
        for x in ctx.session.scalars(
            select(Sprint.done_points)
            .where(
                Sprint.tenant_id == ctx.tenant.id,
                Sprint.project_id == project_id,
                Sprint.kind == SprintKind.sprint,
                Sprint.status == SprintStatus.closed,
                Sprint.done_points.is_not(None),
            )
            .order_by(Sprint.end_date.desc())
            .limit(3)
        )
        if x is not None
    ]
    return sum(done) / len(done) if done else None


def team_load(
    ctx: Context, programme: Project, child: Project, inc: ProgramIncrement
) -> TeamLoadOut:
    its = [i for i in _its(programme, inc) if not i.ip]
    sprints = _sprints(ctx, [child.id], inc.start_date, inc.end_date)
    people = people_of(ctx, [child.id])[child.id]
    away = absences_of(ctx, people, inc.start_date, inc.end_date)
    points = (
        dict(
            ctx.session.execute(
                select(Story.sprint_id, func.sum(Story.points))
                .where(Story.sprint_id.in_([s.id for s in sprints]))
                .group_by(Story.sprint_id)
            ).all()
        )
        if sprints
        else {}
    )
    velocity = _velocity(ctx, child.id) if child.method == Method.scrum else None
    rows = []
    for it in its:
        sp = next(
            (
                s
                for s in sprints
                if s.kind == SprintKind.sprint
                and (
                    cadence.match(s.start_date, s.end_date, its)
                    or cadence.placed(s.start_date, s.end_date, its)
                )
                == it
            ),
            None,
        )
        days = working_days(it.start, it.end)
        free = team_capacity(people, away, days)
        saved = (sp.capacity or {}) if sp else {}
        # Une capacité saisie à la main (Planning des sprints, en heures) reste prioritaire
        cap = sum(
            float(saved[str(p)]) / HOURS_PER_DAY if str(p) in saved else free[p] for p in people
        )
        nominal = len(people) * len(days)
        planned = None
        if sp is not None:
            planned = (
                sp.committed_points
                if sp.committed_points is not None
                else int(points.get(sp.id) or 0)
            )
        cap_points = round(velocity * cap / nominal) if velocity and nominal else None
        rows.append(
            LoadRow(
                iteration=it.number,
                sprint_id=sp.id if sp else None,
                planned=planned,
                capacity_days=round(cap, 1),
                capacity_points=cap_points,
                over=planned is not None and cap_points is not None and planned > cap_points,
            )
        )
    spans = [
        cadence.SprintSpan(s.id, s.kind.value, s.status.value, s.start_date, s.end_date)
        for s in sprints
    ]
    names: dict = {s.id: s for s in sprints}
    props = [
        Proposal(
            sprint_id=names[sid].id,
            name=names[sid].name,
            start=names[sid].start_date,
            end=names[sid].end_date,
            iteration=it.number,
            to_start=it.start,
            to_end=it.end,
        )
        for sid, it in cadence.proposals(spans, its, ctx.today)
    ]
    return TeamLoadOut(
        id=child.id,
        name=child.name,
        method=child.method.value,
        manager=child.manager,
        off_cadence=not _in_cadence(child),
        velocity=velocity,
        rows=rows,
        proposals=props,
        can_edit_team=ctx.access(child.id).can_edit,
    )


def _child(ctx: Context, programme: Project, child_id: uuid.UUID) -> Project:
    """Un enfant direct que la personne lit ; sinon « introuvable »."""
    child = next((c for c in programme.children if c.id == child_id), None)
    if child is None or not ctx.access(child.id).can_read:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Projet introuvable")
    return child


def _enabled(ctx: Context, programme: Project) -> None:
    reason = _unavailable(ctx, programme)
    if reason == OFF:
        raise forbidden(OFF)
    if reason or not programme.agile_scale:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, reason or "Agile à l'échelle n'est pas actif"
        )


# --- Routes ---


@router.get("/projects/{project_id}/scale", response_model=ScaleOut)
def read_scale(project_id: uuid.UUID, ctx: Ctx, increment_id: uuid.UUID | None = None) -> ScaleOut:
    return scale_out(ctx, _program(ctx, project_id), increment_id)


def _add_increment(ctx: Context, programme: Project, start: date) -> ProgramIncrement:
    same_year = sum(1 for i in _increments(ctx, programme) if i.start_date.year == start.year)
    count, weeks = programme.iteration_count or 5, programme.iteration_weeks or 2
    inc = ProgramIncrement(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        project_id=programme.id,
        name=cadence.increment_name(start, same_year + 1),
        start_date=start,
        end_date=cadence.increment_end(start, count, weeks, bool(programme.ip_iteration)),
        rank=len(_increments(ctx, programme)),
        iteration_count=count,
        iteration_weeks=weeks,
        ip_iteration=bool(programme.ip_iteration),
    )
    ctx.session.add(inc)
    ctx.session.flush()
    return inc


def _replan(ctx: Context, programme: Project) -> None:
    """Les incréments pas encore commencés suivent les réglages de la cadence : le premier part
    du début indiqué, les suivants s'enchaînent. Un incrément commencé garde ses dates."""
    count, weeks = programme.iteration_count or 5, programme.iteration_weeks or 2
    previous: ProgramIncrement | None = None
    for inc in _increments(ctx, programme):
        if inc.start_date > ctx.today:
            if previous is None:
                inc.start_date = programme.cadence_start or inc.start_date
            else:
                inc.start_date = cadence.next_start(previous.end_date)
            inc.iteration_count, inc.iteration_weeks = count, weeks
            inc.ip_iteration = bool(programme.ip_iteration)
            inc.end_date = cadence.increment_end(inc.start_date, count, weeks, inc.ip_iteration)
        previous = inc


@router.put("/projects/{project_id}/scale", response_model=ScaleOut)
def write_scale(project_id: uuid.UUID, body: ScaleIn, ctx: Ctx) -> ScaleOut:
    """Activer, régler ou couper l'option (gestionnaire du programme). Couper ne supprime rien."""
    programme = _program(ctx, project_id, "edit")
    reason = _unavailable(ctx, programme)
    if reason == OFF:
        raise forbidden(OFF)
    if reason and body.enabled:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, reason)
    if body.enabled:
        start = body.cadence_start or programme.cadence_start
        if start is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Indiquez le début du premier incrément"
            )
        programme.cadence_start = start
        programme.iteration_count = body.iteration_count
        programme.iteration_weeks = body.iteration_weeks
        programme.ip_iteration = body.ip_iteration
        if body.excluded is not None:
            out = set(body.excluded)
            for c in programme.children:
                if ctx.access(c.id).can_read:
                    # Réactiver après une coupure garde les retraits d'avant (le formulaire ne
                    # les connaît pas, l'option étant coupée) : ils s'ajoutent à ceux cochés
                    c.cadence_excluded = c.id in out or (
                        not programme.agile_scale and c.cadence_excluded
                    )
        was = programme.agile_scale
        programme.agile_scale = True
        if not _increments(ctx, programme):
            _add_increment(ctx, programme, start)
        else:
            _replan(ctx, programme)
        log(
            ctx,
            programme,
            "agile_scale",
            "Agile à l'échelle réglé" if was else "Agile à l'échelle activé",
        )
    elif programme.agile_scale:
        programme.agile_scale = False
        log(ctx, programme, "agile_scale", "Agile à l'échelle coupé")
    ctx.session.flush()
    return scale_out(ctx, programme)


@router.post("/projects/{project_id}/scale/increments", response_model=ScaleOut)
def plan_increment(project_id: uuid.UUID, ctx: Ctx) -> ScaleOut:
    """Planifier l'incrément suivant, aux réglages de la cadence."""
    programme = _program(ctx, project_id, "edit")
    _enabled(ctx, programme)
    incs = _increments(ctx, programme)
    start = cadence.next_start(incs[-1].end_date) if incs else programme.cadence_start
    if start is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Cadence sans date de début")
    inc = _add_increment(ctx, programme, start)
    log(ctx, programme, "agile_scale", f"Incrément {inc.name} planifié")
    return scale_out(ctx, programme, inc.id)


@router.get("/projects/{project_id}/scale/teams/{child_id}", response_model=TeamLoadOut)
def read_team(
    project_id: uuid.UUID, child_id: uuid.UUID, ctx: Ctx, increment_id: uuid.UUID | None = None
) -> TeamLoadOut:
    programme = _program(ctx, project_id)
    _enabled(ctx, programme)
    child = _child(ctx, programme, child_id)
    inc = _pick(_increments(ctx, programme), increment_id, ctx.today)
    if inc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Incrément introuvable")
    return team_load(ctx, programme, child, inc)


@router.put("/projects/{project_id}/scale/teams/{child_id}", response_model=ScaleOut)
def set_cadence(project_id: uuid.UUID, child_id: uuid.UUID, body: CadenceIn, ctx: Ctx) -> ScaleOut:
    """Retirer un projet de la cadence (ou l'y remettre) : il reste dans le programme, ses
    sprints et ses stories ne bougent pas."""
    programme = _program(ctx, project_id, "edit")
    _enabled(ctx, programme)
    child = _child(ctx, programme, child_id)
    if child.cadence_excluded != body.excluded:
        child.cadence_excluded = body.excluded
        verb = "retiré de" if body.excluded else "remis dans"
        log(ctx, programme, "agile_scale", f"{child.name} {verb} la cadence")
    ctx.session.flush()
    return scale_out(ctx, programme)


@router.post("/projects/{project_id}/scale/teams/{child_id}/realign", response_model=TeamLoadOut)
def realign(
    project_id: uuid.UUID,
    child_id: uuid.UUID,
    body: RealignIn,
    ctx: Ctx,
    increment_id: uuid.UUID | None = None,
) -> TeamLoadOut:
    """Recaler des sprints proposés sur les dates des itérations : seulement des sprints prévus,
    pas encore commencés ; le droit de modifier le projet de l'équipe."""
    programme = _program(ctx, project_id)
    _enabled(ctx, programme)
    child = _child(ctx, programme, child_id)
    project_for(ctx, child.id, "edit")
    inc = _pick(_increments(ctx, programme), increment_id, ctx.today)
    if inc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Incrément introuvable")
    load = team_load(ctx, programme, child, inc)
    offered = {p.sprint_id: p for p in load.proposals}
    for sid in body.sprint_ids:
        p = offered.get(sid)
        if p is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Seul un sprint prévu, pas encore commencé, se recale",
            )
        sp = ctx.session.get(Sprint, sid)
        if sp is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Sprint introuvable")
        # Jamais deux sprints de l'équipe sur les mêmes jours (règle des sprints, 409)
        _overlap(ctx, child, p.to_start, p.to_end, skip=sp.id)
        sp.start_date, sp.end_date = p.to_start, p.to_end
        log(ctx, child, "sprint", f"{sp.name} recalé sur l'itération {p.iteration}")
    ctx.session.flush()
    return team_load(ctx, programme, child, inc)
