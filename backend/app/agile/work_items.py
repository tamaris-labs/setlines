"""Espaces par méthode (lot BB) : épics Scrum, tâches de story et sous-tâches.

Une seule façon de créer, quelle que soit la méthode : une liste de titres, chacun avec sa
profondeur (0 : tâche, 1 : sous-tâche de la ligne au-dessus), sous une story (Scrum) ou sous
une tâche du planning (carte Kanban, tâche du cycle en V). Coller plusieurs lignes ou les taper
une à une passe par la même route.

Droits : lire suit le projet ; créer, cocher et s'affecter demandent de pouvoir mettre à jour
l'avancement (l'équipe se répartit le travail) ; supprimer et gérer les épics, de pouvoir
modifier le projet. Un prestataire n'y a pas accès.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.auth import Context, Ctx
from app.models import (
    Epic,
    Membership,
    Method,
    Project,
    Sprint,
    Story,
    StoryStatus,
    Task,
    TaskKind,
    User,
    WorkItem,
)
from app.projects.projects import forbidden, project_for
from app.projects.trash import put_in_trash

router = APIRouter(prefix="/api", tags=["travail"])

MAX_LINES = 100


class EpicIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class EpicPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    #: Objectif de l'épic (0.1.14) ; une chaîne vide le retire
    description: str | None = Field(default=None, max_length=10_000)
    done: bool | None = None
    rank: int | None = None
    #: Livraison visée : un jalon du projet ; vide pour la retirer
    release_id: uuid.UUID | None = None


class EpicOut(BaseModel):
    id: uuid.UUID
    #: Code lisible (0.8.4, app/core/codes.py) : « P-12 », « T-4 »…
    code: str | None = None
    name: str
    description: str | None = None
    rank: int
    done: bool
    release_id: uuid.UUID | None = None


class Line(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    depth: int = Field(default=0, ge=0, le=1)


class WorkItemsIn(BaseModel):
    story_id: uuid.UUID | None = None
    task_id: uuid.UUID | None = None
    #: Rattacher toutes les lignes sous un élément existant (elles deviennent ses sous-tâches)
    parent_id: uuid.UUID | None = None
    lines: list[Line] = Field(min_length=1, max_length=MAX_LINES)


class WorkItemPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    status: StoryStatus | None = None
    assignee_id: uuid.UUID | None = None
    #: Retirer la personne affectée (assignee_id vide ne suffit pas à le dire)
    unassign: bool = False
    estimate_hours: float | None = Field(default=None, ge=0, le=1000)
    rank: int | None = None
    #: Tab / Maj+Tab : faire une sous-tâche de l'élément donné, ou la remonter (« root »)
    parent_id: uuid.UUID | None = None
    outdent: bool = False


class WorkItemOut(BaseModel):
    id: uuid.UUID
    #: Code lisible « T-45 », dans la suite des tâches (1.2.1)
    code: str | None = None
    story_id: uuid.UUID | None
    task_id: uuid.UUID | None
    parent_id: uuid.UUID | None
    title: str
    status: StoryStatus
    assignee_id: uuid.UUID | None
    assignee_name: str | None
    estimate_hours: float | None
    rank: int


def _out(w: WorkItem) -> WorkItemOut:
    return WorkItemOut(
        id=w.id,
        code=w.code,
        story_id=w.story_id,
        task_id=w.task_id,
        parent_id=w.parent_id,
        title=w.title,
        status=w.status,
        assignee_id=w.assignee_id,
        assignee_name=w.assignee_name,
        estimate_hours=w.estimate_hours,
        rank=w.rank,
    )


def _no_vendor(ctx: Context, project: Project):
    if ctx.access(project.id).vendor_view:
        raise forbidden()


def _items(ctx: Context, project: Project, story_id=None, task_id=None) -> list[WorkItemOut]:
    q = select(WorkItem).where(
        WorkItem.tenant_id == ctx.tenant.id, WorkItem.project_id == project.id
    )
    if story_id:
        q = q.where(WorkItem.story_id == story_id)
    if task_id:
        q = q.where(WorkItem.task_id == task_id)
    return [_out(w) for w in ctx.session.scalars(q.order_by(WorkItem.rank, WorkItem.created_at))]


# Épics ------------------------------------------------------------------------------------


def _epics(ctx: Context, project: Project) -> list[EpicOut]:
    rows = ctx.session.scalars(
        select(Epic)
        .where(Epic.tenant_id == ctx.tenant.id, Epic.project_id == project.id)
        .order_by(Epic.rank, Epic.created_at)
    )
    return [
        EpicOut(
            id=e.id,
            code=e.code,
            name=e.name,
            description=e.description,
            rank=e.rank,
            done=e.done,
            release_id=e.release_id,
        )
        for e in rows
    ]


@router.get("/projects/{project_id}/epics", response_model=list[EpicOut])
def list_epics(project_id: uuid.UUID, ctx: Ctx):
    project, _ = project_for(ctx, project_id, "read")
    _no_vendor(ctx, project)
    return _epics(ctx, project)


@router.post("/projects/{project_id}/epics", response_model=list[EpicOut], status_code=201)
def create_epic(project_id: uuid.UUID, body: EpicIn, ctx: Ctx):
    project, _ = project_for(ctx, project_id, "edit")
    last = max((e.rank for e in _epics(ctx, project)), default=0)
    ctx.session.add(
        Epic(tenant_id=ctx.tenant.id, project_id=project.id, name=body.name, rank=last + 10)
    )
    ctx.session.flush()
    return _epics(ctx, project)


def _epic(ctx: Context, epic_id: uuid.UUID, need: str) -> tuple[Epic, Project]:
    e = ctx.session.get(Epic, epic_id)
    if e is None or e.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Épic introuvable")
    project, _ = project_for(ctx, e.project_id, need)
    return e, project


@router.patch("/epics/{epic_id}", response_model=list[EpicOut])
def patch_epic(epic_id: uuid.UUID, body: EpicPatch, ctx: Ctx):
    e, project = _epic(ctx, epic_id, "edit")
    changes = body.model_dump(exclude_unset=True)
    if "release_id" in changes:
        target = changes.pop("release_id")
        if target is not None:
            m = ctx.session.get(Task, target)
            if m is None or m.project_id != project.id or m.kind != TaskKind.milestone:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    "La livraison doit être un jalon du projet",
                )
        e.release_id = target
    if "description" in changes:
        e.description = (changes.pop("description") or "").strip() or None
    for field, value in changes.items():
        if value is not None:
            setattr(e, field, value)
    ctx.session.flush()
    return _epics(ctx, project)


@router.delete("/epics/{epic_id}", response_model=list[EpicOut])
def delete_epic(epic_id: uuid.UUID, ctx: Ctx, response: Response):
    """Les stories de l'épic restent au backlog, sans épic."""
    e, project = _epic(ctx, epic_id, "edit")
    put_in_trash(ctx, project.id, "epic", [e.id], e.name, response)
    ctx.session.delete(e)
    ctx.session.flush()
    return _epics(ctx, project)


# Tâches et sous-tâches ---------------------------------------------------------------------


@router.get("/projects/{project_id}/work-items", response_model=list[WorkItemOut])
def list_items(
    project_id: uuid.UUID,
    ctx: Ctx,
    story_id: uuid.UUID | None = None,
    task_id: uuid.UUID | None = None,
    sprint_id: uuid.UUID | None = None,
):
    project, _ = project_for(ctx, project_id, "read")
    _no_vendor(ctx, project)
    if sprint_id:
        # Tableau du sprint (lot CJ) : toutes les tâches des stories du sprint
        stories = select(Story.id).where(Story.sprint_id == sprint_id)
        rows = ctx.session.scalars(
            select(WorkItem)
            .where(WorkItem.project_id == project.id, WorkItem.story_id.in_(stories))
            .order_by(WorkItem.rank, WorkItem.created_at)
        )
        return [_out(w) for w in rows]
    return _items(ctx, project, story_id, task_id)


def _holder(ctx: Context, project: Project, story_id, task_id):
    """Vérifie la story ou la tâche du planning qui porte les éléments."""
    if (story_id is None) == (task_id is None):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Indiquer une story ou une tâche, pas les deux"
        )
    holder = ctx.session.get(Story if story_id else Task, story_id or task_id)
    if holder is None or holder.project_id != project.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément introuvable dans ce projet")
    return holder


@router.post("/projects/{project_id}/work-items", response_model=list[WorkItemOut], status_code=201)
def create_items(project_id: uuid.UUID, body: WorkItemsIn, ctx: Ctx):
    """Crée une ou plusieurs lignes ; une ligne de profondeur 1 est la sous-tâche de la ligne de
    profondeur 0 qui la précède (ou de `parent_id`)."""
    project, _ = project_for(ctx, project_id, "progress")
    _no_vendor(ctx, project)
    session = ctx.session
    if body.parent_id is not None:
        parent = session.get(WorkItem, body.parent_id)
        if parent is None or parent.project_id != project.id or parent.parent_id is not None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Le parent doit être une tâche du même projet",
            )
        story_id, task_id = parent.story_id, parent.task_id
    else:
        _holder(ctx, project, body.story_id, body.task_id)
        story_id, task_id, parent = body.story_id, body.task_id, None
    if parent is None and body.lines[0].depth > 0:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "La première ligne ne peut être une sous-tâche"
        )
    existing = _items(ctx, project, story_id, task_id)
    rank = max((w.rank for w in existing), default=0)
    last_top = parent
    for line in body.lines:
        rank += 10
        item = WorkItem(
            tenant_id=ctx.tenant.id,
            project_id=project.id,
            story_id=story_id,
            task_id=task_id,
            parent_id=parent.id if parent else (last_top.id if line.depth else None),
            title=line.title.strip(),
            status=StoryStatus.todo,
            rank=rank,
        )
        session.add(item)
        session.flush()
        if parent is None and line.depth == 0:
            last_top = item
    session.flush()
    return _items(ctx, project, story_id, task_id)


def _item(ctx: Context, item_id: uuid.UUID, need: str) -> tuple[WorkItem, Project]:
    w = ctx.session.get(WorkItem, item_id)
    if w is None or w.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément introuvable")
    project, _ = project_for(ctx, w.project_id, need)
    _no_vendor(ctx, project)
    return w, project


def _member(ctx: Context, user_id: uuid.UUID) -> User:
    m = ctx.session.scalar(
        select(Membership).where(
            Membership.tenant_id == ctx.tenant.id,
            Membership.user_id == user_id,
            # Invitation pas encore acceptée : personne inconnue, comme pour planifier (1.0.4)
            Membership.active.is_(True),
        )
    )
    user = ctx.session.get(User, user_id) if m else None
    if user is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Personne inconnue")
    return user


@router.patch("/work-items/{item_id}", response_model=list[WorkItemOut])
def patch_item(item_id: uuid.UUID, body: WorkItemPatch, ctx: Ctx):
    w, project = _item(ctx, item_id, "progress")
    changes = body.model_dump(exclude_unset=True)
    if "title" in changes and body.title:
        w.title = body.title.strip()
    if body.status is not None and body.status != w.status:
        w.status = body.status
        w.done_at = datetime.now(UTC) if body.status == StoryStatus.done else None
    if body.unassign:
        w.assignee_id, w.assignee_name = None, None
    elif body.assignee_id is not None:
        user = _member(ctx, body.assignee_id)
        if not ctx.access(project.id).can_edit and user.id != ctx.actor.user_id:
            # Un contributeur s'affecte lui-même ; affecter les autres revient au pilote
            raise forbidden("Vous pouvez prendre une tâche pour vous, pas la confier")
        w.assignee_id, w.assignee_name = user.id, user.name
    if "estimate_hours" in changes:
        w.estimate_hours = body.estimate_hours
    if body.rank is not None:
        w.rank = body.rank
    if body.outdent:
        w.parent_id = None
    elif body.parent_id is not None:
        target = ctx.session.get(WorkItem, body.parent_id)
        children = ctx.session.scalar(select(WorkItem.id).where(WorkItem.parent_id == w.id))
        if (
            target is None
            or target.id == w.id
            or target.parent_id is not None
            or (target.story_id, target.task_id) != (w.story_id, w.task_id)
            or children is not None
        ):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Un seul niveau de sous-tâches"
            )
        w.parent_id = target.id
    ctx.session.flush()
    return _items(ctx, project, w.story_id, w.task_id)


@router.delete("/work-items/{item_id}", response_model=list[WorkItemOut])
def delete_item(item_id: uuid.UUID, ctx: Ctx, response: Response):
    w, project = _item(ctx, item_id, "edit")
    put_in_trash(ctx, project.id, "work_item", [w.id], w.title, response)
    story_id, task_id = w.story_id, w.task_id
    ctx.session.delete(w)
    ctx.session.flush()
    return _items(ctx, project, story_id, task_id)


# Changement de méthode ---------------------------------------------------------------------

METHOD_LABEL = {"waterfall": "Par phases", "scrum": "Scrum", "kanban": "Kanban"}


class MethodChangeOut(BaseModel):
    from_method: str
    to_method: str
    counts: dict[str, int]
    effects: list[str]


@router.get("/projects/{project_id}/method-change", response_model=MethodChangeOut)
def method_change(project_id: uuid.UUID, to: Method, ctx: Ctx):
    """Aperçu de la conversion, pour l'administrateur : rien n'est supprimé, ce qui ne sert
    plus dans la nouvelle méthode reste lisible."""
    project, _ = project_for(ctx, project_id, "read")
    if not ctx.actor.is_admin:
        raise forbidden()
    session = ctx.session

    def count(model, *where) -> int:
        return len(
            session.scalars(select(model.id).where(model.project_id == project.id, *where)).all()
        )

    counts = {
        "sprints": count(Sprint),
        "stories": count(Story),
        "epics": count(Epic),
        "tasks": count(Task, Task.kind == TaskKind.task),
        "phases": count(Task, Task.kind == TaskKind.phase),
        "work_items": count(WorkItem),
    }
    src, dst = project.method.value, to.value
    effects: list[str] = []
    if src == dst:
        effects.append("Le projet suit déjà cette méthode.")
    else:
        if src == "scrum":
            effects.append(
                f"{counts['sprints']} sprint(s) et {counts['stories']} story(s) restent "
                "consultables, en lecture ; vélocité et burndown ne sont plus calculés."
            )
        if dst == "scrum":
            effects.append(
                "Le backlog part vide : les tâches du planning restent au Gantt ; "
                "créez les stories et rattachez-les si besoin."
            )
            if project.children:
                effects.append("Un projet Scrum n'a pas de sous-projets : détachez-les d'abord.")
        if dst == "kanban":
            effects.append(
                f"Les {counts['tasks']} tâche(s) du planning deviennent les cartes du tableau, "
                "rangées selon leur avancement."
            )
        if dst == "waterfall":
            effects.append(
                f"Les {counts['phases']} phase(s) deviennent les lots ; les tâches gardent "
                "dates et dépendances."
            )
        effects.append("Tâches et sous-tâches sont conservées ; la conversion est journalisée.")
    return MethodChangeOut(from_method=src, to_method=dst, counts=counts, effects=effects)
