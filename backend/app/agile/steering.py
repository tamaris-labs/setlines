"""Pilotage d'un programme à l'échelle (0.6.8, § 12.39) : risques classés par traitement, priorité
des features, bilan d'incrément et rétrospective du programme.

- **Risques** : ceux du projet programme et des équipes que la personne lit, et dont elle voit
  les risques (`can_see_risks`) ; les risques transverses (`CrossRisk`) n'y entrent pas. La
  classe est déduite (`program_figures.risk_class`), aucun champ n'est ajouté ; un risque
  survenu garde sa mention.
- **Priorité** (Pro « scale_priority ») : notes posées sur la feature, priorité calculée à la
  lecture ; sans note, pas de classement. Sans licence : « introuvable ».
- **Bilan** : la clôture fige le résultat de chaque équipe, les dépendances et les classes de
  risques (`ProgramIncrement.closing_snapshot`). La lecture filtre ce qui a été figé par les
  droits du moment : rien sur une équipe invisible, aucun total ni moyenne entre équipes.
- **Rétrospective** : sa propre table (`IncrementRetroItem`) ; celle d'un sprint est intacte.
  Écrire : le responsable du programme, ou qui modifie une équipe du programme ; retirer :
  l'auteur ou le responsable du programme.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.agile import increment_figures as fig
from app.agile import program_figures as pf
from app.agile.features import _features, _increment, _increment_of, _scaled
from app.agile.models import (
    Feature,
    IncrementObjective,
    IncrementRetroItem,
    ProgramIncrement,
    Story,
    StoryStatus,
)
from app.agile.scale import _children, _in_cadence
from app.core.auth import Context, Ctx
from app.core.described import one_of
from app.core.extensions import hook, licence_allows
from app.models import Project, Risk, Task
from app.projects.projects import forbidden, log

router = APIRouter(prefix="/api", tags=["agile"])

NOT_CLOSED = "Le bilan s'ouvre à la clôture de l'incrément"
COLUMNS = ("keep", "stop", "start")


# --- Risques classés ---


class RiskItemOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    label: str
    #: Projet du risque (le programme ou une équipe)
    project: str
    owner: str | None
    occurred: bool


class RiskClassOut(BaseModel):
    key: Annotated[str, one_of(*pf.CLASSES)]
    label: str
    rule: str
    items: list[RiskItemOut]


class ProgramRisksOut(BaseModel):
    classes: list[RiskClassOut]


def _risk_projects(ctx: Context, programme: Project) -> list[Project]:
    """Le programme et ses équipes visibles, dont la personne voit les risques."""
    return [p for p in [programme, *_children(ctx, programme)] if ctx.access(p.id).can_see_risks]


def _open_risks(ctx: Context, ids: list[uuid.UUID]) -> list[Risk]:
    if not ids:
        return []
    return list(
        ctx.session.scalars(
            select(Risk)
            .where(
                Risk.tenant_id == ctx.tenant.id, Risk.project_id.in_(ids), Risk.closed.is_(False)
            )
            .order_by(Risk.created_at)
        )
    )


def _class_of(r: Risk) -> str:
    return pf.risk_class(
        r.state.value if r.state else None,
        r.strategy.value if r.strategy else None,
        r.owner_id is not None,
    )


def program_risks(ctx: Context, programme: Project) -> ProgramRisksOut:
    projects = {p.id: p for p in _risk_projects(ctx, programme)}
    groups: dict[str, list[RiskItemOut]] = defaultdict(list)
    for r in _open_risks(ctx, list(projects)):
        p = projects[r.project_id]
        groups[_class_of(r)].append(
            RiskItemOut(
                id=r.id,
                project_id=p.id,
                label=r.label,
                project=p.name if p.id != programme.id else f"{p.name} (programme)",
                owner=r.owner.name if r.owner else None,
                occurred=r.state is not None and r.state.value == "occurred",
            )
        )
    return ProgramRisksOut(
        classes=[
            RiskClassOut(key=k, label=pf.CLASS_LABEL[k], rule=pf.CLASS_RULE[k], items=groups[k])
            for k in pf.CLASSES
        ]
    )


@router.get("/projects/{project_id}/scale/risks", response_model=ProgramRisksOut)
def read_program_risks(project_id: uuid.UUID, ctx: Ctx) -> ProgramRisksOut:
    return program_risks(ctx, _scaled(ctx, project_id))


# --- Priorité des features (Pro) ---


class PriorityRowOut(BaseModel):
    id: uuid.UUID
    name: str
    enabler: bool
    value: int | None
    urgency: int | None
    risk_reduction: int | None
    size: int | None
    #: Vide sans les quatre notes : la feature n'est pas classée
    priority: float | None


class PriorityOut(BaseModel):
    increment_id: uuid.UUID
    can_edit: bool
    features: list[PriorityRowOut]


def priority_allowed(ctx: Context) -> bool:
    return licence_allows("scale_priority", ctx.tenant)


def _done_features(ctx: Context, programme: Project, features: list[Feature]) -> set[uuid.UUID]:
    """Features terminées d'après les stories de toutes les équipes (comme le tableau des
    dépendances) ; celles des seules équipes invisibles sont écartées par `_hidden_features`."""
    teams = [c.id for c in programme.children]
    if not features or not teams:
        return set()
    seen: dict[uuid.UUID, list[bool]] = defaultdict(list)
    for s in ctx.session.scalars(
        select(Story).where(
            Story.tenant_id == ctx.tenant.id,
            Story.feature_id.in_([f.id for f in features]),
            Story.project_id.in_(teams),
        )
    ):
        if s.feature_id is not None:
            seen[s.feature_id].append(s.status == StoryStatus.done)
    return {fid for fid, done in seen.items() if done and all(done)}


def _hidden_features(ctx: Context, programme: Project, features: list[Feature]) -> set[uuid.UUID]:
    """Features dont toutes les stories sont chez des équipes invisibles : elles ne sortent pas."""
    visible = {c.id for c in _children(ctx, programme)}
    ids = [c.id for c in programme.children]
    teams: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    if features and ids:
        for s in ctx.session.scalars(
            select(Story).where(
                Story.tenant_id == ctx.tenant.id,
                Story.feature_id.in_([f.id for f in features]),
                Story.project_id.in_(ids),
            )
        ):
            if s.feature_id is not None:
                teams[s.feature_id].add(s.project_id)
    return {fid for fid, ts in teams.items() if not ts & visible}


@router.get("/projects/{project_id}/scale/priority", response_model=PriorityOut)
def read_priority(
    project_id: uuid.UUID, ctx: Ctx, increment_id: uuid.UUID | None = None
) -> PriorityOut:
    """Features à venir de l'incrément, les mieux notées d'abord ; les autres ensuite, dans leur
    ordre, sans priorité."""
    if not priority_allowed(ctx):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Introuvable")
    programme = _scaled(ctx, project_id)
    inc = _increment(ctx, programme, increment_id)
    features = _features(ctx, programme, inc)
    done = _done_features(ctx, programme, features) | _hidden_features(ctx, programme, features)
    rows = [
        PriorityRowOut(
            id=f.id,
            name=f.name,
            enabler=f.enabler,
            value=f.value,
            urgency=f.urgency,
            risk_reduction=f.risk_reduction,
            size=f.size,
            priority=pf.priority(f.value, f.urgency, f.risk_reduction, f.size),
        )
        for f in features
        if f.id not in done
    ]
    ranked = sorted((r for r in rows if r.priority is not None), key=lambda r: -(r.priority or 0))
    return PriorityOut(
        increment_id=inc.id,
        can_edit=ctx.access(programme.id).can_edit,
        features=ranked + [r for r in rows if r.priority is None],
    )


# --- Bilan figé à la clôture ---


def _team_results(ctx: Context, programme: Project, inc: ProgramIncrement) -> list[dict]:
    """Résultat de chaque équipe de la cadence, toutes équipes (filtrées à la lecture)."""
    teams = [c for c in programme.children if _in_cadence(c)]
    ids = [c.id for c in teams]
    objectives: dict[uuid.UUID, list[IncrementObjective]] = defaultdict(list)
    for o in ctx.session.scalars(
        select(IncrementObjective).where(
            IncrementObjective.tenant_id == ctx.tenant.id,
            IncrementObjective.increment_id == inc.id,
        )
    ):
        objectives[o.project_id].append(o)
    features = {f.id for f in _features(ctx, programme, inc)}
    stories: dict[uuid.UUID, dict[uuid.UUID, list[bool]]] = defaultdict(lambda: defaultdict(list))
    if features and ids:
        for s in ctx.session.scalars(
            select(Story).where(
                Story.tenant_id == ctx.tenant.id,
                Story.feature_id.in_(list(features)),
                Story.project_id.in_(ids),
            )
        ):
            if s.feature_id is not None:
                stories[s.project_id][s.feature_id].append(s.status == StoryStatus.done)
    out = []
    for c in teams:
        mine = objectives[c.id]
        committed = [o for o in mine if o.committed]
        mine_features = stories[c.id]
        out.append(
            {
                "id": str(c.id),
                "name": c.name,
                "committed_met": sum(
                    1
                    for o in committed
                    if o.planned_value is not None
                    and o.actual_value is not None
                    and o.actual_value >= o.planned_value
                ),
                "committed_total": len(committed),
                "planned": sum(o.planned_value or 0 for o in committed) or None,
                "actual": sum(o.actual_value or 0 for o in mine) or None,
                "predictability": fig.predictability(
                    [fig.Objective(o.committed, o.planned_value, o.actual_value) for o in mine],
                    True,
                ),
                "features_done": sum(1 for d in mine_features.values() if d and all(d)),
                "features_total": len(mine_features),
            }
        )
    return out


def _carried(ctx: Context, programme: Project, inc: ProgramIncrement) -> list[dict]:
    """Features non terminées à la clôture (toutes équipes) : reportées."""
    features = _features(ctx, programme, inc)
    ids = [c.id for c in programme.children]
    done: dict[uuid.UUID, list[bool]] = defaultdict(list)
    teams: dict[uuid.UUID, set[str]] = defaultdict(set)
    if features and ids:
        for s in ctx.session.scalars(
            select(Story).where(
                Story.tenant_id == ctx.tenant.id,
                Story.feature_id.in_([f.id for f in features]),
                Story.project_id.in_(ids),
            )
        ):
            if s.feature_id is not None:
                done[s.feature_id].append(s.status == StoryStatus.done)
                teams[s.feature_id].add(str(s.project_id))
    return [
        {"id": str(f.id), "name": f.name, "teams": sorted(teams[f.id])}
        for f in features
        if not (done[f.id] and all(done[f.id]))
    ]


def _risk_classes(ctx: Context, programme: Project) -> list[dict]:
    ids = [programme.id, *(c.id for c in programme.children)]
    return [
        {
            "project_id": str(r.project_id),
            "class": _class_of(r),
            "occurred": r.state is not None and r.state.value == "occurred",
        }
        for r in _open_risks(ctx, ids)
    ]


def build_snapshot(ctx: Context, programme: Project, inc: ProgramIncrement) -> dict:
    """Ce que la clôture fige, sur toutes les équipes ; la lecture filtre par droits."""
    dependencies = None
    rows = hook("feature_dependencies")
    if rows is not None and licence_allows("scale_dependencies", ctx.tenant):
        dependencies = rows(ctx, programme, inc)
    return {
        "closed_by": ctx.user.name,
        "teams": _team_results(ctx, programme, inc),
        "carried": _carried(ctx, programme, inc),
        "risks": _risk_classes(ctx, programme),
        "dependencies": dependencies,
    }


class ReviewTeamOut(BaseModel):
    id: uuid.UUID
    name: str
    committed_met: int
    committed_total: int
    planned: int | None
    actual: int | None
    predictability: float | None
    features_done: int
    features_total: int


class CarriedOut(BaseModel):
    id: uuid.UUID
    name: str


class RiskCountOut(BaseModel):
    key: Annotated[str, one_of(*pf.CLASSES)]
    label: str
    count: int
    occurred: int


class ReviewDependencyOut(BaseModel):
    waiting: str
    provider: str
    needed_iteration: int | None
    planned_iteration: int | None
    state: Annotated[str, one_of(*pf.DEPENDENCY_LABEL)]
    state_label: str


class RetroItemOut(BaseModel):
    id: uuid.UUID
    column: Annotated[str, one_of(*COLUMNS)]
    text: str
    author: str | None
    can_delete: bool


class ReviewOut(BaseModel):
    increment_id: uuid.UUID
    increment: str
    closed_at: datetime
    closed_by: str | None
    demo_day: date | None
    #: Faux pour un incrément clos avant la 0.6.8 : le bilan est calculé à la lecture
    frozen: bool
    teams: list[ReviewTeamOut]
    carried: list[CarriedOut]
    risks: list[RiskCountOut]
    #: Vide sans la fonction Pro des dépendances
    dependencies: list[ReviewDependencyOut] | None
    retro: list[RetroItemOut]
    conclusion: str | None
    can_edit: bool
    can_add_retro: bool


def _review_dependencies(deps: list[dict], visible: set[str]) -> list[ReviewDependencyOut]:
    """Dépendances figées, vues avec les droits du moment ; celles entre deux équipes invisibles
    ne sortent pas."""
    out = []
    for d in deps:
        w = pf.side_label(
            d["waiting"]["feature"], [tuple(t) for t in d["waiting"]["teams"]], visible
        )
        p = pf.side_label(
            d["provider"]["feature"], [tuple(t) for t in d["provider"]["teams"]], visible
        )
        if w is None and p is None:
            continue
        out.append(
            ReviewDependencyOut(
                waiting=w or pf.ANOTHER_TEAM,
                provider=p or pf.ANOTHER_TEAM,
                needed_iteration=d.get("needed_iteration"),
                planned_iteration=d.get("planned_iteration"),
                state=d["state"],
                state_label=pf.DEPENDENCY_LABEL[d["state"]],
            )
        )
    return out


def _retro_writer(ctx: Context, programme: Project) -> bool:
    if ctx.access(programme.id).can_edit:
        return True
    return any(ctx.access(c.id).can_edit for c in _children(ctx, programme))


def review_out(ctx: Context, programme: Project, inc: ProgramIncrement) -> ReviewOut:
    if inc.closed_at is None:
        raise HTTPException(status.HTTP_409_CONFLICT, NOT_CLOSED)
    snap = inc.closing_snapshot or build_snapshot(ctx, programme, inc)
    visible = {str(c.id) for c in _children(ctx, programme)}
    risky = {str(p.id) for p in _risk_projects(ctx, programme)}
    counts: dict[str, list[int]] = {k: [0, 0] for k in pf.CLASSES}
    for r in snap.get("risks") or []:
        if r["project_id"] in risky and r["class"] in counts:
            counts[r["class"]][0] += 1
            counts[r["class"]][1] += 1 if r["occurred"] else 0
    deps = snap.get("dependencies")
    demo = ctx.session.get(Task, inc.demo_task_id) if inc.demo_task_id else None
    can_edit = ctx.access(programme.id).can_edit
    items = ctx.session.scalars(
        select(IncrementRetroItem)
        .where(
            IncrementRetroItem.tenant_id == ctx.tenant.id,
            IncrementRetroItem.increment_id == inc.id,
        )
        .order_by(IncrementRetroItem.created_at)
    )
    return ReviewOut(
        increment_id=inc.id,
        increment=inc.name,
        closed_at=inc.closed_at,
        # Bilan calculé à la lecture (incrément clos avant la 0.6.8) : on ignore qui l'a clos
        closed_by=snap.get("closed_by") if inc.closing_snapshot else None,
        demo_day=demo.start_date if demo else None,
        frozen=inc.closing_snapshot is not None,
        teams=[ReviewTeamOut(**t) for t in snap.get("teams") or [] if t["id"] in visible],
        # Une feature des seules équipes invisibles ne sort pas
        carried=[
            CarriedOut(id=c["id"], name=c["name"])
            for c in snap.get("carried") or []
            if not c.get("teams") or set(c["teams"]) & visible
        ],
        risks=[
            RiskCountOut(key=k, label=pf.CLASS_LABEL[k], count=n, occurred=o)
            for k, (n, o) in counts.items()
        ],
        dependencies=None if deps is None else _review_dependencies(deps, visible),
        retro=[
            RetroItemOut(
                id=r.id,
                column=r.column,
                text=r.text,
                author=r.author,
                can_delete=can_edit or r.author_id == ctx.user.id,
            )
            for r in items
        ],
        conclusion=inc.conclusion,
        can_edit=can_edit,
        can_add_retro=_retro_writer(ctx, programme),
    )


class ConclusionIn(BaseModel):
    conclusion: str | None = Field(default=None, max_length=5000)


class IncrementRetroIn(BaseModel):
    column: str = Field(pattern="^(keep|stop|start)$")
    text: str = Field(min_length=2, max_length=500)


def _closed(ctx: Context, programme: Project, increment_id: uuid.UUID) -> ProgramIncrement:
    inc = _increment_of(ctx, programme, increment_id)
    if inc.closed_at is None:
        raise HTTPException(status.HTTP_409_CONFLICT, NOT_CLOSED)
    return inc


@router.get(
    "/projects/{project_id}/scale/increments/{increment_id}/review", response_model=ReviewOut
)
def read_review(project_id: uuid.UUID, increment_id: uuid.UUID, ctx: Ctx) -> ReviewOut:
    programme = _scaled(ctx, project_id)
    return review_out(ctx, programme, _increment_of(ctx, programme, increment_id))


@router.put(
    "/projects/{project_id}/scale/increments/{increment_id}/review", response_model=ReviewOut
)
def write_conclusion(
    project_id: uuid.UUID, increment_id: uuid.UUID, body: ConclusionIn, ctx: Ctx
) -> ReviewOut:
    programme = _scaled(ctx, project_id, "edit")
    inc = _closed(ctx, programme, increment_id)
    inc.conclusion = (body.conclusion or "").strip() or None
    log(ctx, programme, "agile_scale", f"Conclusion du bilan de l'incrément {inc.name}")
    ctx.session.flush()
    return review_out(ctx, programme, inc)


@router.post(
    "/projects/{project_id}/scale/increments/{increment_id}/retro", response_model=ReviewOut
)
def add_increment_retro(
    project_id: uuid.UUID, increment_id: uuid.UUID, body: IncrementRetroIn, ctx: Ctx
) -> ReviewOut:
    programme = _scaled(ctx, project_id)
    if not _retro_writer(ctx, programme):
        raise forbidden()
    inc = _closed(ctx, programme, increment_id)
    ctx.session.add(
        IncrementRetroItem(
            id=uuid.uuid4(),
            tenant_id=ctx.tenant.id,
            increment_id=inc.id,
            column=body.column,
            text=body.text.strip(),
            author_id=ctx.user.id,
            author=ctx.user.name,
        )
    )
    ctx.session.flush()
    return review_out(ctx, programme, inc)


@router.delete("/increment-retro/{item_id}", response_model=ReviewOut)
def delete_increment_retro(item_id: uuid.UUID, ctx: Ctx) -> ReviewOut:
    item = ctx.session.get(IncrementRetroItem, item_id)
    if item is None or item.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Point introuvable")
    inc = ctx.session.get(ProgramIncrement, item.increment_id)
    if inc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Point introuvable")
    programme = _scaled(ctx, inc.project_id)
    if not (ctx.access(programme.id).can_edit or item.author_id == ctx.user.id):
        raise forbidden()
    ctx.session.delete(item)
    ctx.session.flush()
    return review_out(ctx, programme, inc)
