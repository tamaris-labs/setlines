"""Agile à l'échelle, contenu d'un incrément (0.6.7, § 12.38) : features du programme, objectifs
de chaque équipe, prévisibilité, clôture et jalon de démonstration.

- Une feature appartient au programme ; les stories la choisissent depuis leur fiche
  (`Story.feature_id`, contrôle « même programme » dans `sprints.update_story`).
- Droits : lire le programme suffit pour lire ses features ; les comptes de stories, les
  équipes citées et les objectifs ne portent que sur les équipes que la personne lit, calculés
  après ce filtre. Aucune moyenne ni aucun total entre équipes.
- Écritures : features, valeurs des objectifs, clôture et démonstration demandent le droit de
  modifier le programme ; une équipe écrit ses objectifs avec le droit de modifier son projet
  et de lire le programme. Les valeurs sont inscrites au journal du programme. La clôture fige
  les objectifs.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update

from app.agile import increment_figures as fig
from app.agile import program_figures as pf
from app.agile.models import (
    Feature,
    IncrementObjective,
    ProgramIncrement,
    Story,
    StoryStatus,
)
from app.agile.scale import (
    _child,
    _children,
    _enabled,
    _in_cadence,
    _increments,
    _its,
    _pick,
    _program,
    scale_on,
)
from app.agile.sprints import FeatureRef
from app.collaboration.notify import access_of
from app.core.auth import Context, Ctx
from app.core.described import one_of
from app.core.extensions import licence_allows
from app.core.holidays import work_calendar
from app.models import Project, Task, TaskKind, User
from app.projects.projects import forbidden, log, propagate, remove_task, sync_project

router = APIRouter(prefix="/api", tags=["agile"])

CLOSED = "Cet incrément est clôturé : ses objectifs sont figés"

STATE_LABEL = {
    fig.UPCOMING: "À venir",
    fig.ONGOING: "En cours",
    fig.LATE: "En retard",
    fig.DONE: "Terminée",
}


# --- Schémas ---


class FeatureIn(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    benefit: str | None = Field(default=None, max_length=2000)
    enabler: bool = False
    reason: str | None = Field(default=None, max_length=60)
    iteration: int | None = Field(default=None, ge=1, le=8)
    owner_id: uuid.UUID | None = None
    description: str | None = Field(default=None, max_length=10_000)
    increment_id: uuid.UUID | None = None


class FeaturePatch(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=200)
    benefit: str | None = Field(default=None, max_length=2000)
    enabler: bool | None = None
    reason: str | None = Field(default=None, max_length=60)
    iteration: int | None = Field(default=None, ge=1, le=8)
    owner_id: uuid.UUID | None = None
    description: str | None = Field(default=None, max_length=10_000)
    #: Notes de priorité (0.6.8, Pro « scale_priority ») : 1 à 10, ou vide
    value: int | None = Field(default=None, ge=1, le=10)
    urgency: int | None = Field(default=None, ge=1, le=10)
    risk_reduction: int | None = Field(default=None, ge=1, le=10)
    size: int | None = Field(default=None, ge=1, le=10)


NOTES = ("value", "urgency", "risk_reduction", "size")
NOTE_LABEL = {
    "value": "valeur",
    "urgency": "urgence",
    "risk_reduction": "réduction du risque",
    "size": "taille",
}


class FeatureOut(BaseModel):
    id: uuid.UUID
    #: Code lisible (0.8.4, app/core/codes.py) : « P-12 », « T-4 »…
    code: str | None = None
    name: str
    benefit: str | None
    enabler: bool
    reason: str | None
    iteration: int | None
    owner_id: uuid.UUID | None
    owner: str | None
    description: str | None
    #: Équipes que la personne voit et qui ont au moins une story de la feature
    teams: list[str]
    #: Stories des seules équipes visibles
    stories_done: int
    stories_total: int
    state: Annotated[str, one_of(fig.UPCOMING, fig.ONGOING, fig.LATE, fig.DONE)]
    state_label: str
    #: Notes de priorité et priorité calculée (0.6.8) ; vides sans la licence « scale_priority »
    value: int | None = None
    urgency: int | None = None
    risk_reduction: int | None = None
    size: int | None = None
    priority: float | None = None


class FeatureStoryOut(BaseModel):
    id: uuid.UUID
    code: str | None = None
    title: str
    team: str
    team_id: uuid.UUID
    status: StoryStatus


class FeatureDetailOut(FeatureOut):
    stories: list[FeatureStoryOut]


class ObjectiveIn(BaseModel):
    team_id: uuid.UUID
    text: str = Field(min_length=3, max_length=300)
    committed: bool = True
    planned_value: int | None = Field(default=None, ge=1, le=10)


class ObjectivePatch(BaseModel):
    text: str | None = Field(default=None, min_length=3, max_length=300)
    committed: bool | None = None
    planned_value: int | None = Field(default=None, ge=1, le=10)
    actual_value: int | None = Field(default=None, ge=0, le=10)


class ObjectiveOut(BaseModel):
    id: uuid.UUID
    text: str
    committed: bool
    planned_value: int | None
    actual_value: int | None


class TeamObjectivesOut(BaseModel):
    id: uuid.UUID
    name: str
    #: Valeur obtenue ÷ valeur prévue (0 à n) ; vide = « non calculée »
    predictability: float | None
    objectives: list[ObjectiveOut]
    #: La personne peut écrire les objectifs de cette équipe
    can_write: bool


class DemoOut(BaseModel):
    task_id: uuid.UUID
    name: str
    day: date


class IterationRef(BaseModel):
    number: int
    end: date


class ContentOut(BaseModel):
    increment_id: uuid.UUID
    increment: str
    start_date: date
    end_date: date
    closed_at: datetime | None
    demo: DemoOut | None
    #: Itérations hors « innovation et planification », pour l'itération visée
    iterations: list[IterationRef]
    can_edit: bool
    features: list[FeatureOut]
    enablers: int
    teams: list[TeamObjectivesOut]


class DemoIn(BaseModel):
    day: date | None = None


# --- Lectures ---


def _increment(ctx: Context, programme: Project, wanted: uuid.UUID | None) -> ProgramIncrement:
    inc = _pick(_increments(ctx, programme), wanted, ctx.today)
    if inc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Incrément introuvable")
    return inc


def _iteration_ends(programme: Project, inc: ProgramIncrement) -> dict[int, date]:
    return {i.number: i.end for i in _its(programme, inc) if not i.ip}


def _feature_rows(
    ctx: Context, features: list[Feature], teams: dict[uuid.UUID, Project]
) -> dict[uuid.UUID, list[Story]]:
    """Stories des features, sur les seules équipes visibles (en un lot)."""
    out: dict[uuid.UUID, list[Story]] = defaultdict(list)
    if not features or not teams:
        return out
    rows = ctx.session.scalars(
        select(Story).where(
            Story.tenant_id == ctx.tenant.id,
            Story.feature_id.in_([f.id for f in features]),
            Story.project_id.in_(list(teams)),
        )
    )
    for s in rows:
        if s.feature_id is not None:
            out[s.feature_id].append(s)
    return out


def _feature_out(
    f: Feature,
    stories: list[Story],
    teams: dict[uuid.UUID, Project],
    ends: dict[int, date],
    today: date,
    notes: bool = False,
) -> FeatureOut:
    done = sum(1 for s in stories if s.status == StoryStatus.done)
    started = sum(1 for s in stories if s.status != StoryStatus.todo)
    names = sorted({teams[s.project_id].name for s in stories if s.project_id in teams})
    state = fig.feature_state(
        done, len(stories), started, ends.get(f.iteration) if f.iteration else None, today
    )
    return FeatureOut(
        id=f.id,
        code=f.code,
        name=f.name,
        benefit=f.benefit,
        enabler=f.enabler,
        reason=f.reason,
        iteration=f.iteration,
        owner_id=f.owner_id,
        owner=f.owner_name,
        description=f.description,
        teams=names,
        stories_done=done,
        stories_total=len(stories),
        state=state,
        state_label=STATE_LABEL[state],
        **(_notes(f) if notes else {}),
    )


def _notes(f: Feature) -> dict:
    return {
        "value": f.value,
        "urgency": f.urgency,
        "risk_reduction": f.risk_reduction,
        "size": f.size,
        "priority": pf.priority(f.value, f.urgency, f.risk_reduction, f.size),
    }


def notes_open(ctx: Context) -> bool:
    """Notes de priorité ouvertes par la licence (Pro « scale_priority »)."""
    return licence_allows("scale_priority", ctx.tenant)


def _features(ctx: Context, programme: Project, inc: ProgramIncrement) -> list[Feature]:
    return list(
        ctx.session.scalars(
            select(Feature)
            .where(
                Feature.tenant_id == ctx.tenant.id,
                Feature.project_id == programme.id,
                Feature.increment_id == inc.id,
            )
            .order_by(Feature.rank, Feature.created_at)
        )
    )


def content_out(ctx: Context, programme: Project, inc: ProgramIncrement) -> ContentOut:
    can_edit = ctx.access(programme.id).can_edit
    # Équipes de la cadence seulement : un cycle en V, ou une équipe retirée, n'a pas d'objectifs
    visible = {c.id: c for c in _children(ctx, programme) if _in_cadence(c)}
    ends = _iteration_ends(programme, inc)
    features = _features(ctx, programme, inc)
    by_feature = _feature_rows(ctx, features, visible)
    objectives: dict[uuid.UUID, list[IncrementObjective]] = defaultdict(list)
    if visible:
        for o in ctx.session.scalars(
            select(IncrementObjective)
            .where(
                IncrementObjective.tenant_id == ctx.tenant.id,
                IncrementObjective.increment_id == inc.id,
                IncrementObjective.project_id.in_(list(visible)),
            )
            .order_by(IncrementObjective.rank, IncrementObjective.created_at)
        ):
            objectives[o.project_id].append(o)
    closed = inc.closed_at is not None
    teams = []
    for c in visible.values():
        mine = objectives[c.id]
        teams.append(
            TeamObjectivesOut(
                id=c.id,
                name=c.name,
                predictability=fig.predictability(
                    [fig.Objective(o.committed, o.planned_value, o.actual_value) for o in mine],
                    closed,
                ),
                objectives=[ObjectiveOut.model_validate(o, from_attributes=True) for o in mine],
                can_write=not closed and (can_edit or ctx.access(c.id).can_edit),
            )
        )
    demo = ctx.session.get(Task, inc.demo_task_id) if inc.demo_task_id else None
    return ContentOut(
        increment_id=inc.id,
        increment=inc.name,
        start_date=inc.start_date,
        end_date=inc.end_date,
        closed_at=inc.closed_at,
        demo=DemoOut(task_id=demo.id, name=demo.name, day=demo.start_date) if demo else None,
        iterations=[IterationRef(number=n, end=e) for n, e in sorted(ends.items())],
        can_edit=can_edit,
        features=[
            _feature_out(f, by_feature[f.id], visible, ends, ctx.today, notes_open(ctx))
            for f in features
        ],
        enablers=sum(1 for f in features if f.enabler),
        teams=teams,
    )


def features_for_story(ctx: Context, project: Project) -> list[FeatureRef]:
    """Features que la fiche d'une story propose : celles du programme parent, quand il a
    l'option active et que la personne le lit ; sinon rien (le champ n'apparaît pas)."""
    parent = ctx.session.get(Project, project.parent_id) if project.parent_id else None
    if parent is None or not parent.agile_scale or not ctx.access(parent.id).can_read:
        return []
    if not scale_on(ctx):
        return []
    return [
        FeatureRef(id=f.id, code=f.code, name=f.name, enabler=f.enabler)
        for f in ctx.session.scalars(
            select(Feature)
            .where(Feature.tenant_id == ctx.tenant.id, Feature.project_id == parent.id)
            .order_by(Feature.name)
        )
    ]


def check_story_feature(ctx: Context, project: Project, feature_id: uuid.UUID) -> None:
    """La feature est l'une de celles que la fiche propose : même programme, qui a l'option et
    que la personne lit (422 sinon, sans dire si l'identifiant existe ailleurs)."""
    if all(f.id != feature_id for f in features_for_story(ctx, project)):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Feature inconnue dans ce programme"
        )


# --- Aides d'écriture ---


def _scaled(ctx: Context, project_id: uuid.UUID, need: str = "read") -> Project:
    programme = _program(ctx, project_id, need)
    _enabled(ctx, programme)
    return programme


def _feature(ctx: Context, feature_id: uuid.UUID, need: str) -> tuple[Feature, Project]:
    f = ctx.session.get(Feature, feature_id)
    if f is None or f.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Feature introuvable")
    programme = _scaled(ctx, f.project_id, need)
    return f, programme


def _owner(ctx: Context, programme: Project, owner_id: uuid.UUID | None) -> tuple:
    if owner_id is None:
        return None, None
    user = ctx.session.get(User, owner_id)
    a = access_of(ctx, owner_id, programme.id) if user else None
    if user is None or a is None or not a.can_read:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Cette personne ne lit pas le programme"
        )
    return user.id, user.name


def _objective(
    ctx: Context, objective_id: uuid.UUID
) -> tuple[IncrementObjective, ProgramIncrement, Project]:
    o = ctx.session.get(IncrementObjective, objective_id)
    if o is None or o.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Objectif introuvable")
    inc = ctx.session.get(ProgramIncrement, o.increment_id)
    if inc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Objectif introuvable")
    programme = _scaled(ctx, inc.project_id)
    _child(ctx, programme, o.project_id)  # équipe invisible : introuvable
    return o, inc, programme


def _open(inc: ProgramIncrement) -> None:
    if inc.closed_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, CLOSED)


def _team_writer(ctx: Context, programme: Project, team: Project) -> None:
    if not (ctx.access(programme.id).can_edit or ctx.access(team.id).can_edit):
        raise forbidden()


def _increment_of(ctx: Context, programme: Project, inc_id: uuid.UUID) -> ProgramIncrement:
    inc = ctx.session.get(ProgramIncrement, inc_id)
    if inc is None or inc.project_id != programme.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Incrément introuvable")
    return inc


# --- Routes ---


@router.get("/projects/{project_id}/scale/content", response_model=ContentOut)
def read_content(
    project_id: uuid.UUID, ctx: Ctx, increment_id: uuid.UUID | None = None
) -> ContentOut:
    programme = _scaled(ctx, project_id)
    return content_out(ctx, programme, _increment(ctx, programme, increment_id))


@router.post("/projects/{project_id}/scale/features", response_model=ContentOut)
def create_feature(project_id: uuid.UUID, body: FeatureIn, ctx: Ctx) -> ContentOut:
    programme = _scaled(ctx, project_id, "edit")
    inc = _increment(ctx, programme, body.increment_id)
    owner_id, owner_name = _owner(ctx, programme, body.owner_id)
    rank = ctx.session.scalar(
        select(func.count(Feature.id)).where(
            Feature.tenant_id == ctx.tenant.id, Feature.project_id == programme.id
        )
    )
    f = Feature(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        project_id=programme.id,
        increment_id=inc.id,
        name=body.name.strip(),
        benefit=body.benefit,
        enabler=body.enabler,
        reason=(body.reason or "").strip() or None if body.enabler else None,
        iteration=body.iteration,
        owner_id=owner_id,
        owner_name=owner_name,
        description=body.description,
        rank=rank or 0,
    )
    ctx.session.add(f)
    log(ctx, programme, "feature", f"Feature « {f.name} » créée")
    ctx.session.flush()
    return content_out(ctx, programme, inc)


@router.get("/features/{feature_id}", response_model=FeatureDetailOut)
def read_feature(feature_id: uuid.UUID, ctx: Ctx) -> FeatureDetailOut:
    f, programme = _feature(ctx, feature_id, "read")
    visible = {c.id: c for c in _children(ctx, programme)}
    stories = _feature_rows(ctx, [f], visible)[f.id]
    inc = ctx.session.get(ProgramIncrement, f.increment_id) if f.increment_id else None
    ends = _iteration_ends(programme, inc) if inc else {}
    base = _feature_out(f, stories, visible, ends, ctx.today, notes_open(ctx))
    return FeatureDetailOut(
        **base.model_dump(),
        stories=[
            FeatureStoryOut(
                id=s.id,
                code=s.code,
                title=s.title,
                team=visible[s.project_id].name,
                team_id=s.project_id,
                status=s.status,
            )
            for s in sorted(stories, key=lambda s: (visible[s.project_id].name, s.rank))
        ],
    )


@router.patch("/features/{feature_id}", response_model=ContentOut)
def update_feature(feature_id: uuid.UUID, body: FeaturePatch, ctx: Ctx) -> ContentOut:
    f, programme = _feature(ctx, feature_id, "edit")
    changes = body.model_dump(exclude_unset=True)
    for key in ("name", "benefit", "iteration", "description"):
        if key in changes and (key != "name" or changes[key]):
            setattr(f, key, changes[key].strip() if key == "name" else changes[key])
    if changes.get("enabler") is not None:
        f.enabler = changes["enabler"]
    if "reason" in changes:
        f.reason = (changes["reason"] or "").strip() or None
    if not f.enabler:
        f.reason = None
    # Le panneau renvoie toujours le responsable : on ne le revérifie que s'il change
    if "owner_id" in changes and changes["owner_id"] != f.owner_id:
        f.owner_id, f.owner_name = _owner(ctx, programme, changes["owner_id"])
    notes = [k for k in NOTES if k in changes and changes[k] != getattr(f, k)]
    if notes and not notes_open(ctx):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Introuvable")
    for key in notes:
        before = getattr(f, key)
        setattr(f, key, changes[key])
        log(
            ctx,
            programme,
            "feature",
            f"Note de {NOTE_LABEL[key]} de « {f.name} » : {changes[key] or '—'}",
            before={key: before},
            after={key: changes[key]},
        )
    log(ctx, programme, "feature", f"Feature « {f.name} » modifiée")
    ctx.session.flush()
    inc = _increment(ctx, programme, f.increment_id)
    return content_out(ctx, programme, inc)


@router.delete("/features/{feature_id}", response_model=ContentOut)
def delete_feature(feature_id: uuid.UUID, ctx: Ctx) -> ContentOut:
    """Supprimer une feature : ses stories restent, sans feature."""
    f, programme = _feature(ctx, feature_id, "edit")
    inc = _increment(ctx, programme, f.increment_id)
    log(ctx, programme, "feature", f"Feature « {f.name} » supprimée")
    ctx.session.execute(
        update(Story)
        .where(Story.tenant_id == ctx.tenant.id, Story.feature_id == f.id)
        .values(feature_id=None)
    )
    ctx.session.delete(f)
    ctx.session.flush()
    return content_out(ctx, programme, inc)


@router.post(
    "/projects/{project_id}/scale/increments/{increment_id}/objectives",
    response_model=ContentOut,
)
def create_objective(
    project_id: uuid.UUID, increment_id: uuid.UUID, body: ObjectiveIn, ctx: Ctx
) -> ContentOut:
    programme = _scaled(ctx, project_id)
    inc = _increment_of(ctx, programme, increment_id)
    team = _child(ctx, programme, body.team_id)
    _team_writer(ctx, programme, team)
    _open(inc)
    if not _in_cadence(team):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Cette équipe ne suit pas la cadence du programme",
        )
    if body.planned_value is not None and not ctx.access(programme.id).can_edit:
        raise forbidden("Le responsable du programme donne la valeur des objectifs")
    rank = ctx.session.scalar(
        select(func.count(IncrementObjective.id)).where(
            IncrementObjective.tenant_id == ctx.tenant.id,
            IncrementObjective.increment_id == inc.id,
            IncrementObjective.project_id == team.id,
        )
    )
    o = IncrementObjective(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        increment_id=inc.id,
        project_id=team.id,
        text=body.text.strip(),
        committed=body.committed,
        planned_value=body.planned_value,
        rank=rank or 0,
    )
    ctx.session.add(o)
    log(ctx, programme, "objective", f"Objectif de {team.name} ajouté : {o.text}")
    ctx.session.flush()
    return content_out(ctx, programme, inc)


@router.patch("/objectives/{objective_id}", response_model=ContentOut)
def update_objective(objective_id: uuid.UUID, body: ObjectivePatch, ctx: Ctx) -> ContentOut:
    o, inc, programme = _objective(ctx, objective_id)
    team = _child(ctx, programme, o.project_id)
    _team_writer(ctx, programme, team)
    _open(inc)
    changes = body.model_dump(exclude_unset=True)
    values = {"planned_value", "actual_value"} & set(changes)
    if values and not ctx.access(programme.id).can_edit:
        raise forbidden("Le responsable du programme donne la valeur des objectifs")
    if changes.get("text"):
        o.text = changes["text"].strip()
    if changes.get("committed") is not None:
        o.committed = changes["committed"]
    for key in sorted(values):
        before = getattr(o, key)
        if before != changes[key]:
            setattr(o, key, changes[key])
            what = "prévue" if key == "planned_value" else "obtenue"
            log(
                ctx,
                programme,
                "objective",
                f"Valeur {what} de « {o.text} » ({team.name}) : {changes[key] or '—'}",
                before={key: before},
                after={key: changes[key]},
            )
    ctx.session.flush()
    return content_out(ctx, programme, inc)


@router.delete("/objectives/{objective_id}", response_model=ContentOut)
def delete_objective(objective_id: uuid.UUID, ctx: Ctx) -> ContentOut:
    o, inc, programme = _objective(ctx, objective_id)
    team = _child(ctx, programme, o.project_id)
    _team_writer(ctx, programme, team)
    _open(inc)
    log(ctx, programme, "objective", f"Objectif de {team.name} retiré : {o.text}")
    ctx.session.delete(o)
    ctx.session.flush()
    return content_out(ctx, programme, inc)


@router.post(
    "/projects/{project_id}/scale/increments/{increment_id}/close", response_model=ContentOut
)
def close_increment(project_id: uuid.UUID, increment_id: uuid.UUID, ctx: Ctx) -> ContentOut:
    """Clôturer l'incrément : la prévisibilité de chaque équipe se calcule et ne bouge plus."""
    programme = _scaled(ctx, project_id, "edit")
    inc = _increment_of(ctx, programme, increment_id)
    _open(inc)
    from app.agile.steering import build_snapshot  # le bilan lit ce module : import à l'appel

    inc.closed_at = datetime.now(UTC)
    # Bilan (0.6.8) : résultat, dépendances et classes de risques figés à la clôture
    inc.closing_snapshot = build_snapshot(ctx, programme, inc)
    log(ctx, programme, "agile_scale", f"Incrément {inc.name} clôturé")
    ctx.session.flush()
    return content_out(ctx, programme, inc)


@router.put(
    "/projects/{project_id}/scale/increments/{increment_id}/demo", response_model=ContentOut
)
def set_demo(project_id: uuid.UUID, increment_id: uuid.UUID, body: DemoIn, ctx: Ctx) -> ContentOut:
    """Démonstration de fin d'incrément : un jalon du planning du programme, créé, déplacé ou
    supprimé ; la date tient dans l'incrément."""
    programme = _scaled(ctx, project_id, "edit")
    inc = _increment_of(ctx, programme, increment_id)
    task = ctx.session.get(Task, inc.demo_task_id) if inc.demo_task_id else None
    if body.day is None:
        if task is not None:
            # Comme un jalon retiré du planning : ses liens partent avec lui
            remove_task(programme, task)
            inc.demo_task_id = None
            log(ctx, programme, "agile_scale", f"Démonstration de l'incrément {inc.name} retirée")
    else:
        if not inc.start_date <= body.day <= inc.end_date:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "La démonstration se tient pendant l'incrément",
            )
        if task is None:
            last = ctx.session.scalar(
                select(func.max(Task.sort_order)).where(
                    Task.tenant_id == ctx.tenant.id, Task.project_id == programme.id
                )
            )
            task = Task(
                id=uuid.uuid4(),
                tenant_id=ctx.tenant.id,
                project_id=programme.id,
                kind=TaskKind.milestone,
                name=f"Démonstration de l'incrément {inc.name}"[:200],
                start_date=body.day,
                end_date=body.day,
                sort_order=(last or 0) + 1,
            )
            programme.tasks.append(task)
            ctx.session.flush()
            inc.demo_task_id = task.id
        else:
            task.start_date = task.end_date = body.day
            # Comme un jalon déplacé dans le planning : la suite se recale
            propagate(programme.tasks, programme.dependencies, work_calendar(ctx.tenant))
        log(
            ctx,
            programme,
            "agile_scale",
            f"Démonstration de l'incrément {inc.name} le {body.day.strftime('%d/%m/%Y')}",
        )
    ctx.session.flush()
    sync_project(programme)
    ctx.session.flush()
    return content_out(ctx, programme, inc)
