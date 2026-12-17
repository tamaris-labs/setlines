"""Fil du travail (espace de travail continu, étape 1, décidé le 29 octobre).

Pour une tâche du planning, ce qui l'entoure : la demande d'origine, le projet, la phase, le
jalon qu'elle précède, les stories qui la font avancer, les actions dont elle est issue, les
décisions du projet. Trois natures, jamais confondues :
- « declared » : un lien posé par quelqu'un (demande devenue projet, story reliée, action
  transformée en tâche, décision prise en séance pour ce projet) ;
- « computed » : déduit du planning (dépendances jusqu'à un jalon), qui change avec lui ;
- une absence est dite (« absent »), jamais comblée par un rapprochement probable.

Mêmes droits que les écrans : un prestataire ne voit que la tâche, son projet, sa phase et le
jalon suivant ; les demandes ne se montrent qu'aux membres ; un élément hors des droits n'apparaît
pas. Lecture seule, à chaque ouverture de la fiche : rien n'est gardé.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select

from app.core import links
from app.core.auth import Ctx
from app.core.i18n import lang_of
from app.core.i18n import t as t_
from app.governance.instances import action_out, project_read
from app.models import (
    Action,
    Decision,
    Dependency,
    Project,
    Request,
    RequestStatus,
    Story,
    StoryStatus,
    Task,
    TaskKind,
)
from app.planning.schedule import sync_project
from app.projects.lifecycle import settle, watch
from app.projects.projects import forbidden, log
from app.schemas import ReasonIn

router = APIRouter(prefix="/api", tags=["fil du travail"])

REQUEST_STATUS = {
    RequestStatus.submitted: "déposée",
    RequestStatus.review: "en instruction",
    RequestStatus.arbitration: "à arbitrer",
    RequestStatus.accepted: "acceptée",
    RequestStatus.rejected: "refusée",
    RequestStatus.on_hold: "en attente",
    RequestStatus.withdrawn: "retirée",
}
STORY_STATUS = {
    StoryStatus.todo: "à faire",
    StoryStatus.doing: "en cours",
    StoryStatus.done: "terminée",
}


class ThreadNode(BaseModel):
    kind: Literal["request", "project", "phase", "task", "milestone", "story", "action", "decision"]
    relation: Literal["declared", "computed", "here"]
    id: uuid.UUID
    #: Code court (1.2.0) : P-, T-, S-, A-, DC- ; la demande le porte déjà dans son titre
    code: str | None = None
    title: str
    detail: str | None = None
    late: bool = False
    link: str | None = None


class ThreadOut(BaseModel):
    nodes: list[ThreadNode]
    #: Ce qui n'existe pas, dit en clair (« Aucune story liée »)
    absent: list[str]


def _task_for(ctx, task_id: uuid.UUID) -> tuple[Task, Project, object]:
    task = ctx.session.get(Task, task_id)
    if task is None or task.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tâche introuvable")
    access = ctx.access(task.project_id)
    if not access.can_read or (access.vendor_view and task.company_id != ctx.actor.company_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tâche introuvable")
    project = ctx.session.get(Project, task.project_id)
    return task, project, access


def _next_milestone(ctx, task: Task) -> Task | None:
    """Premier jalon atteint en suivant les dépendances depuis la tâche (lien calculé)."""
    seen, frontier, found = {task.id}, [task.id], []
    while frontier:
        rows = ctx.session.scalars(
            select(Dependency.successor_id).where(Dependency.predecessor_id.in_(frontier))
        ).all()
        frontier = []
        for successor in rows:
            if successor in seen:
                continue
            seen.add(successor)
            t = ctx.session.get(Task, successor)
            if t is None:
                continue
            if t.kind == TaskKind.milestone:
                found.append(t)
            else:
                frontier.append(successor)
    return min(found, key=lambda t: t.start_date) if found else None


@router.get("/tasks/{task_id}/thread", response_model=ThreadOut)
def task_thread(task_id: uuid.UUID, ctx: Ctx) -> ThreadOut:
    task, project, access = _task_for(ctx, task_id)
    nodes: list[ThreadNode] = []
    absent: list[str] = []
    member_view = ctx.actor.is_member and not access.vendor_view

    if member_view:
        origin = ctx.session.scalar(select(Request).where(Request.project_id == project.id))
        if origin is not None:
            nodes.append(
                ThreadNode(
                    kind="request",
                    relation="declared",
                    id=origin.id,
                    title=f"{origin.code} « {origin.title} »",
                    detail=REQUEST_STATUS.get(origin.status, origin.status.value),
                    link=f"#/demandes/{origin.id}",
                )
            )
        else:
            absent.append("Aucune demande d'origine")
    nodes.append(
        ThreadNode(
            kind="project",
            relation="declared",
            id=project.id,
            code=project.code,
            title=project.name,
            detail=f"{project.progress or 0} %",
            link=f"#/projets/{project.id}",
        )
    )
    if task.parent_id:
        phase = ctx.session.get(Task, task.parent_id)
        if phase is not None:
            nodes.append(
                ThreadNode(
                    kind="phase",
                    relation="declared",
                    id=phase.id,
                    code=phase.code,
                    title=phase.name,
                )
            )
    nodes.append(
        ThreadNode(
            kind="task",
            relation="here",
            id=task.id,
            code=task.code,
            title=task.name,
            detail=f"{task.progress or 0} %",
            late=task.end_date < ctx.today and (task.progress or 0) < 100,
        )
    )
    milestone = _next_milestone(ctx, task)
    if milestone is not None:
        due = milestone.due_date or milestone.start_date
        margin = (due - task.end_date).days
        nodes.append(
            ThreadNode(
                kind="milestone",
                relation="computed",
                id=milestone.id,
                code=milestone.code,
                title=milestone.name,
                detail=(t_(lang_of(ctx.user), "protégé · ") if milestone.protected else "")
                + (
                    t_(lang_of(ctx.user), "{n} j de marge", n=margin)
                    if margin >= 0
                    else t_(lang_of(ctx.user), "dépassé de {n} j", n=-margin)
                ),
                late=margin < 0,
                link=f"#/projets/{project.id}/planning?tache={milestone.id}",
            )
        )
    else:
        absent.append("Aucun jalon après cette tâche dans le planning")

    if not access.vendor_view:
        stories = ctx.session.scalars(
            select(Story).where(Story.task_id == task.id).order_by(Story.rank)
        ).all()
        for s in stories:
            nodes.append(
                ThreadNode(
                    kind="story",
                    relation="declared",
                    id=s.id,
                    code=s.code,
                    title=s.title,
                    detail=STORY_STATUS.get(s.status, s.status.value)
                    + (f" · {s.points} pts" if s.points else ""),
                    link=f"#/projets/{project.id}/agile?story={s.id}",
                )
            )
        # Une story n'a de sens qu'en Scrum : ailleurs, son absence n'est pas à signaler (F17)
        if not stories and project.method.value == "scrum":
            absent.append("Aucune story liée")
        for a in ctx.session.scalars(select(Action).where(Action.task_id == task.id)):
            nodes.append(
                ThreadNode(
                    kind="action",
                    relation="declared",
                    id=a.id,
                    code=a.code,
                    title=a.text[:200],
                    detail=("faite" if a.done else a.owner_name or "sans porteur"),
                    late=bool(not a.done and a.due_date and a.due_date < ctx.today),
                    link=links.action(project.id, a.id),
                )
            )
        decisions = ctx.session.scalars(
            select(Decision)
            .where(Decision.project_id == project.id, Decision.replaced.is_(False))
            .order_by(Decision.decided_on.desc())
            .limit(2)
        ).all()
        for d in decisions:
            nodes.append(
                ThreadNode(
                    kind="decision",
                    relation="declared",
                    id=d.id,
                    code=d.code,
                    title=d.text[:200],
                    detail=f"{d.decided_on:%d/%m/%Y}",
                    link=links.decision(project.id, d.id),
                )
            )
        if not decisions:
            absent.append("Aucune décision enregistrée pour ce projet")
    lang = lang_of(ctx.user)  # 0.2.1, L3 : l'écran anglais affichait ces phrases en français
    return ThreadOut(nodes=nodes, absent=[t_(lang, a) for a in absent])


# --- Une action devient une tâche du planning ---


@router.post("/actions/{action_id}/task", status_code=201)
def action_to_task(action_id: uuid.UUID, ctx: Ctx, body: ReasonIn | None = None):
    """« En faire une tâche » : l'action reste au registre, une tâche naît dans le planning.

    Réservé au responsable du projet (il organise le planning) ; la tâche reprend le texte, le
    porteur et l'échéance, et commence aujourd'hui.
    """
    a = ctx.session.get(Action, action_id)
    if a is None or a.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Action introuvable")
    project, access = project_read(ctx, a.project_id)
    if not access.can_edit:
        raise forbidden("Seul le responsable du projet organise son planning")
    ref_before = watch(project)
    if a.task_id and ctx.session.get(Task, a.task_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette action a déjà sa tâche")
    start = ctx.today
    end = a.due_date if a.due_date and a.due_date >= start else start + timedelta(days=7)
    last = ctx.session.scalar(
        select(func.max(Task.sort_order)).where(Task.project_id == project.id)
    )
    task = Task(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        project_id=project.id,
        kind=TaskKind.task,
        name=a.text.strip()[:200],
        start_date=start,
        end_date=end,
        owner=a.owner_name,
        sort_order=(last or 0) + 1,
    )
    ctx.session.add(task)
    ctx.session.flush()  # la tâche existe avant que l'action la désigne
    a.task_id = task.id
    ctx.session.flush()
    ctx.session.refresh(project)
    sync_project(project)
    settle(ctx, project, ref_before, body.reason if body else None)
    log(ctx, project, "plan", f"Tâche créée depuis une action : {task.name[:150]}")
    ctx.session.flush()
    return action_out(ctx, a)
