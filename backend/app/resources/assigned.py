"""Tâches ouvertes d'une personne et sa part de chacune (0.4.2), pour le plan mensuel.

Une tâche qui a des affectations pèse chez chacune de ses personnes : l'effort saisi au prorata
de son pourcentage sur la somme des pourcentages de la tâche (unités de MS Project), et sans effort
saisi, son pourcentage de temps chaque jour. Une tâche sans affectation pèse entièrement chez sa
personne, ou chez la personne nommée par un import (comme avant la 0.4.2). La lecture groupée de
toutes les personnes, à la semaine, vit dans `charge.py`.
"""

from __future__ import annotations

from sqlalchemy import and_, exists, func, or_, select

from app.core.auth import Context
from app.models import Task, TaskAssignment, TaskKind, User


def task_shares(ctx: Context, user: User) -> list[tuple[Task, float, float]]:
    """(tâche, part de l'effort, part du temps) de chaque tâche ouverte de la personne."""
    tenant = ctx.tenant.id
    mine = dict(
        ctx.session.execute(
            select(TaskAssignment.task_id, TaskAssignment.allocation_pct).where(
                TaskAssignment.tenant_id == tenant, TaskAssignment.user_id == user.id
            )
        ).all()
    )
    totals = (
        dict(
            ctx.session.execute(
                select(TaskAssignment.task_id, func.sum(TaskAssignment.allocation_pct))
                .where(TaskAssignment.tenant_id == tenant, TaskAssignment.task_id.in_(list(mine)))
                .group_by(TaskAssignment.task_id)
            ).all()
        )
        if mine
        else {}
    )
    unassigned = and_(
        ~exists().where(TaskAssignment.task_id == Task.id),
        or_(
            Task.assignee_id == user.id,
            func.lower(func.trim(Task.owner)) == user.name.strip().lower(),
        ),
    )
    rows = ctx.session.scalars(
        select(Task).where(
            Task.tenant_id == tenant,
            Task.kind == TaskKind.task,
            Task.progress < 100,
            or_(Task.id.in_(list(mine)), unassigned) if mine else unassigned,
        )
    )
    out = []
    for t in rows:
        pct = mine.get(t.id, 100)
        out.append((t, pct / (totals.get(t.id) or pct), pct / 100))
    return out
