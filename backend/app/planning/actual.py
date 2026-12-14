"""Dates réelles d'une tâche (0.4.0, plan § 5, décision 4 du 25/11).

Saisies à l'écran, ou proposées par l'avancement quand le projet a une référence figée : quitter
0 % propose le début réel (le jour même), atteindre 100 % la fin réelle (et le début, s'il manque).
Une date saisie n'est jamais remplacée, toutes restent modifiables, aucune ne se déduit des temps
passés. Jumeau de `withProgress` (`frontend/src/gantt/schedule.ts`) : l'assistant, le Kanban et
l'écran proposent les mêmes dates.
"""

import uuid
from datetime import date

from fastapi import HTTPException, status

from app.core.refusals import Refusal
from app.models import Task, TaskKind


def apply_actual(task: Task, update, before: int, today: date, referenced: bool) -> None:
    """`update` : la modification reçue (`TaskUpdate`) ; `before` : l'avancement d'avant ;
    `referenced` : l'élément est dans la référence figée du projet."""
    if task.kind == TaskKind.phase:
        return
    sent = update.model_fields_set
    if "actual_start" in sent:
        task.actual_start = update.actual_start
    if "actual_end" in sent:
        task.actual_end = update.actual_end
    after = task.progress or 0
    if referenced and task.kind == TaskKind.task and after != before:
        if after == 100 and task.actual_end is None and "actual_end" not in sent:
            task.actual_end = today
            if task.actual_start is None and "actual_start" not in sent:
                task.actual_start = min(task.start_date, today)
        if before == 0 and after > 0 and task.actual_start is None and "actual_start" not in sent:
            task.actual_start = today
    if task.actual_start and task.actual_end and task.actual_end < task.actual_start:
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "actual.end_before_start",
            "« {name} » : la fin réelle ne peut pas précéder le début réel",
            {"name": task.name},
        )


def skill_of(session, tenant, skill_id: uuid.UUID | None) -> uuid.UUID | None:
    """Compétence demandée par une tâche (0.4.3) : de la liste de l'organisation, ou aucune."""
    from app.models import Skill

    if skill_id is None:
        return None
    skill = session.get(Skill, skill_id)
    if skill is None or skill.tenant_id != tenant.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Compétence inconnue")
    return skill.id
