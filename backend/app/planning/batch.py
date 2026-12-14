"""Actions groupées sur les tâches (0.8.0, étude `docs/etudes/actions-groupees.md`).

Chaque tâche passe par l'écriture unitaire du planning (`apply_changes`, `delete_task`) avec
l'identité de la personne : un contributeur change l'avancement de ses tâches, le responsable
tout, un prestataire seulement les tâches de son entreprise. Rien de plus, rien de moins.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.auth import Ctx
from app.core.batch import MAX_BATCH, BatchBefore, BatchOut, run_batch
from app.core.refusals import invalid, not_found
from app.models import Task, TaskKind
from app.planning.plan import PlanChanges, apply_changes, delete_task
from app.projects.schemas import ReasonIn
from app.projects.trash import HEADER
from app.schemas import TaskUpdate

router = APIRouter(prefix="/api", tags=["planning"])

LABELS = {
    "progress": "Avancement (action groupée)",
    "assign": "Personne (action groupée)",
    "shift": "Échéance décalée (action groupée)",
    "restore": "Action groupée annulée",
}


class TaskBatchIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_BATCH)
    #: progress : avancement ; assign : confier ou retirer la personne ; shift : décaler les
    #: dates de `days` jours ; trash : mettre à la corbeille ; restore : remettre les valeurs
    #: d'avant (« Annuler »), celles que la première réponse a rendues
    action: Literal["progress", "assign", "shift", "trash", "restore"]
    progress: int | None = Field(default=None, ge=0, le=100)
    assignee_id: uuid.UUID | None = None
    unassign: bool = False
    days: int | None = Field(default=None, ge=-365, le=365)
    #: Motif d'un écart à la référence, pour un projet lancé
    reason: str | None = Field(default=None, max_length=300)
    #: Les tâches cochées et les successeurs que le décalage a poussés : deux lots au plus
    values: dict[str, BatchBefore] = Field(default_factory=dict, max_length=2 * MAX_BATCH)


def _check(body: TaskBatchIn) -> None:
    """Les paramètres de l'action, vérifiés une fois pour tout le lot."""
    if body.action == "progress" and body.progress is None:
        raise invalid("Avancement attendu")
    if body.action == "assign" and body.assignee_id is None and not body.unassign:
        raise invalid("Personne attendue")
    if body.action == "shift" and not body.days:
        raise invalid("Nombre de jours attendu")


@router.post("/tasks/batch", response_model=BatchOut)
def tasks_batch(body: TaskBatchIn, ctx: Ctx) -> BatchOut:
    """Une même action sur plusieurs tâches ; chacune vérifiée comme si on agissait sur elle
    seule. Le résultat dit ce qui est fait, ce qui est refusé et pourquoi ; une tâche que la
    personne ne voit pas n'y figure pas."""
    _check(body)
    # Dates de chaque tâche des projets touchés, lues avant toute écriture : un décalage part
    # d'elles, pas des dates qu'une tâche liée du même lot vient de pousser, et les successeurs
    # poussés par le recalcul sont rendus pour « Annuler » (relecture de la 0.8.0)
    dates: dict[uuid.UUID, tuple[date, date]] = {}
    seen: set[uuid.UUID] = set()

    def snapshot(project_id: uuid.UUID) -> None:
        if project_id in seen:
            return
        seen.add(project_id)
        rows = ctx.session.execute(
            select(Task.id, Task.start_date, Task.end_date).where(Task.project_id == project_id)
        )
        for tid, start, end in rows:
            dates[tid] = (start, end)

    def one(task_id: uuid.UUID) -> BatchBefore | None:
        task = ctx.session.get(Task, task_id)
        if task is None or task.tenant_id != ctx.tenant.id:
            raise not_found("Tâche")
        access = ctx.access(task.project_id)
        if not access.can_read or (access.vendor_view and task.company_id != ctx.actor.company_id):
            raise not_found("Tâche")
        snapshot(task.project_id)
        if body.action == "trash":
            response = Response()
            delete_task(task_id, ctx, response, ReasonIn(reason=body.reason))
            trash = response.headers.get(HEADER)
            return BatchBefore(trash_id=uuid.UUID(trash)) if trash else None
        start, end = dates.get(task.id, (task.start_date, task.end_date))
        # Seuls les champs de l'action : « Annuler » ne remet jamais ce qu'un collègue a changé
        # entre-temps (relecture sécurité de la 0.8.0)
        if body.action == "progress":
            was = BatchBefore(progress=task.progress or 0)
        elif body.action == "assign":
            was = BatchBefore(
                assignee_id=task.assignee_id, unassigned=task.assignee_id is None or None
            )
        else:
            was = BatchBefore(start_date=start, end_date=end)
        update = _update(task, body, start, end)
        if update is None:
            return None
        changes = PlanChanges(updates=[update], label=LABELS[body.action], reason=body.reason)
        apply_changes(task.project_id, changes, ctx, partial=True)
        return was

    ids = body.ids
    if body.action == "restore":
        # Toutes les valeurs rendues, successeurs poussés compris, chacune vérifiée comme une
        # écriture unitaire
        keys = [k for k in map(_id, body.values) if k is not None]
        ids = list(dict.fromkeys([*ids, *keys]))
        if len(ids) > 2 * MAX_BATCH:
            raise invalid("400 tâches au plus à remettre")  # 2 * MAX_BATCH

        # Les plus tôt d'abord : un successeur ne revient en arrière qu'après sa tâche amont,
        # sans quoi le recalcul (qui n'avance jamais une tâche) le repousserait
        def first(tid: uuid.UUID) -> date:
            was = body.values.get(str(tid))
            return (was.start_date if was else None) or date.max

        ids = sorted(ids, key=first)
    out = run_batch(ctx, ids, one)
    if body.action == "shift":
        _pushed(ctx, out, dates)
    return out


def _id(key: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(key)
    except ValueError:
        return None


def _pushed(ctx: Ctx, out: BatchOut, dates: dict[uuid.UUID, tuple[date, date]]) -> None:
    """Les tâches que le recalcul a poussées sans qu'on les coche : leurs dates d'avant rejoignent
    `before`, pour qu'« Annuler » les remette aussi (même projet, mêmes droits d'écriture)."""
    done = set(out.done)
    moved = []
    for tid, (start, end) in dates.items():
        if tid in done:
            continue
        task = ctx.session.get(Task, tid)
        if task is None or task.kind == TaskKind.phase:  # une phase suit ses tâches
            continue
        if (task.start_date, task.end_date) != (start, end):
            moved.append((start, tid, end))
    room = 2 * MAX_BATCH - len(out.before)  # ce que « Annuler » pourra remettre
    for start, tid, end in sorted(moved)[: max(room, 0)]:
        out.before[str(tid)] = BatchBefore(start_date=start, end_date=end)


def _update(task: Task, body: TaskBatchIn, start: date, end: date) -> TaskUpdate | None:
    """L'écriture unitaire qui correspond à l'action, pour cette tâche."""
    if body.action == "progress":
        if task.kind != TaskKind.task:
            raise invalid("Seule une tâche a un avancement")
        return TaskUpdate(id=task.id, progress=body.progress)
    if body.action == "assign":
        if body.unassign or body.assignee_id is None:
            return TaskUpdate(id=task.id, unassign=True)
        return TaskUpdate(id=task.id, assignee_id=body.assignee_id)
    if body.action == "shift":
        days = timedelta(days=body.days or 0)
        if task.kind == TaskKind.milestone:
            return TaskUpdate(id=task.id, start_date=start + days)
        return TaskUpdate(id=task.id, start_date=start + days, end_date=end + days)
    # restore : les valeurs rendues pour cette tâche, seulement celles qui ont changé depuis,
    # pour qu'un contributeur défasse son avancement sans toucher aux dates
    was = body.values.get(str(task.id))
    if was is None:  # rien à remettre pour cette tâche : elle n'est pas citée
        raise not_found("Tâche")
    fields: dict = {}
    if was.progress is not None and task.kind == TaskKind.task and was.progress != task.progress:
        fields["progress"] = was.progress
    if was.start_date is not None and was.start_date != task.start_date:
        fields["start_date"] = was.start_date
    if was.end_date is not None and task.kind == TaskKind.task and was.end_date != task.end_date:
        fields["end_date"] = was.end_date
    if was.unassigned and task.assignee_id is not None:
        fields["unassign"] = True
    elif was.assignee_id is not None and was.assignee_id != task.assignee_id:
        fields["assignee_id"] = was.assignee_id
    return TaskUpdate(id=task.id, **fields) if fields else None
