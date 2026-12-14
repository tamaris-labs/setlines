"""Historique des tâches (lot CG) : chaque création, changement d'étape, d'avancement ou de date
prévue d'un jalon laisse un évènement, quel que soit l'écran qui l'a fait (écoute de la
session). Rien à appeler depuis les routes."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from app.agile.board import stage_of
from app.models import Task, TaskEvent, TaskKind


def _changed(task: Task, attr: str) -> bool:
    return bool(inspect(task).attrs[attr].history.has_changes())


@event.listens_for(Session, "before_flush")
def record(session: Session, _ctx, _instances) -> None:
    now = datetime.now(UTC)
    for obj in list(session.new):
        if isinstance(obj, Task) and obj.kind != TaskKind.phase and obj.tenant_id:
            session.add(
                TaskEvent(
                    tenant_id=obj.tenant_id,
                    project_id=obj.project_id,
                    task=obj,
                    at=now,
                    stage=stage_of(obj.progress or 0) if obj.kind == TaskKind.task else None,
                    progress=obj.progress or 0 if obj.kind == TaskKind.task else None,
                    planned=obj.start_date if obj.kind == TaskKind.milestone else None,
                )
            )
    for obj in list(session.dirty):
        if not isinstance(obj, Task) or obj.kind == TaskKind.phase:
            continue
        if obj.kind == TaskKind.task and _changed(obj, "progress"):
            session.add(
                TaskEvent(
                    tenant_id=obj.tenant_id,
                    project_id=obj.project_id,
                    task_id=obj.id,
                    at=now,
                    stage=stage_of(obj.progress or 0),
                    progress=obj.progress or 0,
                )
            )
        elif obj.kind == TaskKind.milestone and _changed(obj, "start_date"):
            session.add(
                TaskEvent(
                    tenant_id=obj.tenant_id,
                    project_id=obj.project_id,
                    task_id=obj.id,
                    at=now,
                    planned=obj.start_date,
                )
            )
