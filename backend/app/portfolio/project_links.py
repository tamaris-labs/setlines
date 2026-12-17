"""Dépendances entre projets (Arbitrage, priorité 3) : fin → début.

« Ce projet attend la fin de tel autre » : le responsable du projet qui attend la déclare, à
partir d'un projet qu'il voit. Peak en tient compte (app/arbitrage/peak.py) : un projet non démarré
est
placé après ceux dont il dépend ; un projet déjà commencé ne bouge pas, l'écart est signalé.
Un projet invisible apparaît sous « Projet non visible », sans dates.
"""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select

from app.core.auth import Context, Ctx
from app.core.refusals import Refusal
from app.models import Project, ProjectDependency, Visibility
from app.portfolio.link_loops import would_loop
from app.projects.projects import forbidden, log, project_for

router = APIRouter(prefix="/api", tags=["dépendances"])


class LinkedProject(BaseModel):
    id: uuid.UUID  # identifiant de la dépendance
    project_id: uuid.UUID | None  # vide : projet non visible
    code: str | None = None  # aux mêmes conditions (1.2.1)
    name: str
    start_date: date | None = None
    end_date: date | None = None
    note: str | None = None


class DependenciesOut(BaseModel):
    #: Projets dont celui-ci attend la fin
    waits_for: list[LinkedProject]
    #: Projets qui attendent la fin de celui-ci
    blocks: list[LinkedProject]
    can_edit: bool


class DependencyIn(BaseModel):
    predecessor_id: uuid.UUID
    note: str | None = Field(default=None, max_length=200)


def _named(other: Project) -> str:
    """Nom d'un projet lié pour le journal du projet qui attend, lu par tous ses lecteurs : un
    projet restreint ou confidentiel n'y est pas nommé (1.0.0 ; intrusion 0.8.1, droits F1)."""
    if other.visibility == Visibility.open:
        return f"« {other.name} »"
    return "un projet à diffusion restreinte"


def _linked(ctx: Context, dep: ProjectDependency, other_id: uuid.UUID) -> LinkedProject:
    other = ctx.session.get(Project, other_id)
    if other is None or not ctx.access(other.id).can_read:
        return LinkedProject(id=dep.id, project_id=None, name="Projet non visible")
    return LinkedProject(
        id=dep.id,
        project_id=other.id,
        code=other.code,
        name=other.name,
        start_date=other.start_date,
        end_date=other.end_date,
        note=dep.note,
    )


def _project(ctx: Context, project_id: uuid.UUID, need: str = "read"):
    project, access = project_for(ctx, project_id)
    if access.vendor_view:  # un prestataire ne voit que ses tâches
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Projet introuvable")
    if need == "edit" and not access.can_edit:
        raise forbidden("Seul le responsable du projet déclare ce qu'il attend")
    return project, access


def _lineage(ctx: Context, project: Project) -> set[uuid.UUID]:
    """Le projet, ses parents et ses sous-projets : une dépendance entre eux n'a pas de sens."""
    out = {project.id}
    node = project
    while node.parent_id:
        out.add(node.parent_id)
        node = ctx.session.get(Project, node.parent_id)
    stack = list(project.children)
    while stack:
        child = stack.pop()
        out.add(child.id)
        stack.extend(child.children)
    return out


def _waits_on(ctx: Context, start: uuid.UUID, target: uuid.UUID) -> bool:
    """Vrai si `start` attend déjà, directement ou non, la fin de `target`."""
    rows = ctx.session.scalars(
        select(ProjectDependency).where(ProjectDependency.tenant_id == ctx.tenant.id)
    )
    after: dict[uuid.UUID, set[uuid.UUID]] = {}
    for d in rows:
        after.setdefault(d.successor_id, set()).add(d.predecessor_id)
    seen, stack = set(), [start]
    while stack:
        node = stack.pop()
        if node == target:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(after.get(node, ()))
    return False


def _out(ctx: Context, project: Project, can_edit: bool) -> DependenciesOut:
    rows = ctx.session.scalars(
        select(ProjectDependency).where(
            or_(
                ProjectDependency.successor_id == project.id,
                ProjectDependency.predecessor_id == project.id,
            )
        )
    ).all()
    waits = [_linked(ctx, d, d.predecessor_id) for d in rows if d.successor_id == project.id]
    blocks = [_linked(ctx, d, d.successor_id) for d in rows if d.predecessor_id == project.id]
    key = lambda x: (x.project_id is None, x.name)  # noqa: E731
    return DependenciesOut(
        waits_for=sorted(waits, key=key), blocks=sorted(blocks, key=key), can_edit=can_edit
    )


@router.get("/projects/{project_id}/dependencies", response_model=DependenciesOut)
def read_dependencies(project_id: uuid.UUID, ctx: Ctx) -> DependenciesOut:
    project, access = _project(ctx, project_id)
    return _out(ctx, project, access.can_edit)


@router.post("/projects/{project_id}/dependencies", response_model=DependenciesOut, status_code=201)
def add_dependency(project_id: uuid.UUID, body: DependencyIn, ctx: Ctx) -> DependenciesOut:
    """Déclare que ce projet attend la fin d'un autre : son responsable seul."""
    project, _ = _project(ctx, project_id, "edit")
    predecessor, _ = _project(ctx, body.predecessor_id)
    if predecessor.id in _lineage(ctx, project):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Un projet ne dépend ni de lui-même, ni de ses sous-projets, ni de son programme",
        )
    if _waits_on(ctx, predecessor.id, project.id):
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "project_link.loop",
            "« {name} » attend déjà la fin de ce projet : ce serait une boucle",
            {"name": predecessor.name},
        )
    if would_loop(ctx.session, ctx.tenant.id, link=(project.id, predecessor.id)):
        # Boucle par un programme (1.2.0, option C) : X attend P, un projet de P attend X
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "project_link.programme_loop",
            "« {name} » attend déjà la fin de ce projet par un programme ou un sous-projet : "
            "ce serait une boucle",
            {"name": predecessor.name},
        )
    exists = ctx.session.scalar(
        select(ProjectDependency).where(
            ProjectDependency.predecessor_id == predecessor.id,
            ProjectDependency.successor_id == project.id,
        )
    )
    if exists:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette dépendance existe déjà")
    note = (body.note or "").strip() or None
    ctx.session.add(
        ProjectDependency(
            tenant_id=ctx.tenant.id,
            predecessor_id=predecessor.id,
            successor_id=project.id,
            note=note,
            created_by=ctx.user.name,
        )
    )
    log(ctx, project, "dependency", f"Attend la fin de {_named(predecessor)}")
    ctx.session.flush()
    return _out(ctx, project, True)


@router.delete(
    "/projects/{project_id}/dependencies/{dependency_id}", response_model=DependenciesOut
)
def remove_dependency(project_id: uuid.UUID, dependency_id: uuid.UUID, ctx: Ctx) -> DependenciesOut:
    """Retire une dépendance : le responsable du projet qui attend."""
    project, access = _project(ctx, project_id)
    dep = ctx.session.get(ProjectDependency, dependency_id)
    if dep is None or project.id not in (dep.successor_id, dep.predecessor_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dépendance introuvable")
    if not ctx.access(dep.successor_id).can_edit:
        raise forbidden("Seul le responsable du projet qui attend retire la dépendance")
    successor = ctx.session.get(Project, dep.successor_id)
    other = ctx.session.get(Project, dep.predecessor_id)
    ctx.session.delete(dep)
    if successor is not None and other is not None:
        log(ctx, successor, "dependency", f"N'attend plus {_named(other)}")
    ctx.session.flush()
    return _out(ctx, project, access.can_edit)
