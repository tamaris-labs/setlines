"""Affectation d'une tâche à plusieurs personnes, chacune à un pourcentage (0.4.2).

`Task.assignee_id` reste le responsable de la tâche ; dès qu'une tâche a des affectations, il en
fait partie. Une tâche à une seule personne s'affiche comme avant : le pourcentage n'apparaît qu'à
la deuxième.

- Changer la personne de la tâche (fiche, Kanban, saisie rapide, assistant) garde les
  affectations d'accord : l'ancienne personne cède sa place (et son pourcentage) à la nouvelle ;
  retirer la personne retire son affectation.
- Le chef de projet donne la liste complète (`TaskUpdate.assignments`) : elle remplace la
  précédente, et le responsable devient la première personne de la liste s'il n'y figure plus.
"""

from __future__ import annotations

import re
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Membership
from app.planning.models import Task, TaskAssignment
from app.planning.schemas import AssignmentIn, AssignmentOut


def _rows(session: Session, task: Task) -> list[TaskAssignment]:
    return list(
        session.scalars(
            select(TaskAssignment)
            .where(TaskAssignment.task_id == task.id)
            .order_by(TaskAssignment.created_at)
        )
    )


def follow_assignee(session: Session, task: Task, before: uuid.UUID | None) -> None:
    """La personne de la tâche a changé : les affectations suivent."""
    after = task.assignee_id
    if after == before:
        return
    rows = _rows(session, task)
    old = next((r for r in rows if r.user_id == before), None)
    if after is None:
        if old is not None:
            session.delete(old)
        return
    if any(r.user_id == after for r in rows):
        # Déjà affectée : l'ancienne personne de la tâche lui laisse la main
        if old is not None:
            session.delete(old)
    elif old is not None:
        old.user_id = after
    else:
        session.add(TaskAssignment(tenant_id=task.tenant_id, task_id=task.id, user_id=after))


def apply_assignments(
    session: Session, task: Task, wanted: list[AssignmentIn] | None, before: uuid.UUID | None
) -> None:
    """Après une modification de la tâche : la liste donnée, sinon les affectations suivent."""
    if wanted is not None:
        set_assignments(session, task, wanted)
    else:
        follow_assignee(session, task, before)


def set_assignments(session: Session, task: Task, wanted: list[AssignmentIn]) -> None:
    """Liste complète des personnes de la tâche et de leur pourcentage."""
    ids = [a.user_id for a in wanted]
    if len(set(ids)) != len(ids):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Une personne figure deux fois")
    if ids:
        known = set(
            session.scalars(
                select(Membership.user_id).where(
                    Membership.tenant_id == task.tenant_id,
                    Membership.user_id.in_(ids),
                    Membership.active.is_(True),
                )
            )
        )
        if known != set(ids):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Personne inconnue")
    # Une personne seule porte toute la tâche : la fiche ne montre alors aucun pourcentage
    # (vérification par profils 0.4.2, n° 1 : un 50 % restait caché après un retrait)
    if len(wanted) == 1:
        wanted = [wanted[0].model_copy(update={"allocation_pct": 100})]
    rows = {r.user_id: r for r in _rows(session, task)}
    for user_id, old in rows.items():
        if user_id not in ids:
            session.delete(old)
    for a in wanted:
        row = rows.get(a.user_id)
        if row is None:
            session.add(
                TaskAssignment(
                    tenant_id=task.tenant_id,
                    task_id=task.id,
                    user_id=a.user_id,
                    allocation_pct=a.allocation_pct,
                )
            )
        else:
            row.allocation_pct = a.allocation_pct
    if task.assignee_id not in ids:
        task.assignee_id = ids[0] if ids else None


def assignments_of(
    session: Session, task_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[AssignmentOut]]:
    """Affectations des tâches qui en ont au moins deux (les autres s'affichent comme avant)."""
    if not task_ids:
        return {}
    out: dict[uuid.UUID, list[AssignmentOut]] = {}
    for row in session.scalars(
        select(TaskAssignment)
        .where(TaskAssignment.task_id.in_(task_ids))
        .order_by(TaskAssignment.created_at)
    ):
        out.setdefault(row.task_id, []).append(
            AssignmentOut(user_id=row.user_id, allocation_pct=row.allocation_pct)
        )
    return {k: v for k, v in out.items() if len(v) > 1}


def people_of(tasks: list[Task], shared: dict[uuid.UUID, list[AssignmentOut]]) -> set[uuid.UUID]:
    """Personnes à nommer dans le planning : celle de chaque tâche et ses autres affectées."""
    return {t.assignee_id for t in tasks if t.assignee_id} | {
        a.user_id for rows in shared.values() for a in rows
    }


# --- Import (MS Project, Excel) ---

#: « Alice Martin (50 %) » ou « Alice Martin 50 % » : une personne et sa part, écrites par l'import
_SHARE = re.compile(r"^(?P<name>.*?)\s*\(?\s*(?P<pct>\d{1,3})\s*%\s*\)?$")


def parse_owner(text: str | None) -> list[tuple[str, int]]:
    """Personnes d'une colonne « Responsable » importée, avec leur part (100 % sans mention)."""
    out = []
    for part in (text or "").split(","):
        part = part.strip()
        if not part:
            continue
        match = _SHARE.match(part)
        if match and match["name"]:
            out.append((match["name"].strip(), int(match["pct"])))
        else:
            out.append((part, 100))
    return out


def assign_imported(
    session: Session, tasks: list[Task], people: dict[str, uuid.UUID], normalize
) -> int:
    """Affectations des tâches importées dont la colonne « Responsable » nomme plusieurs
    personnes de l'organisation (0.4.2). Une seule personne reste nommée comme avant, à 100 %,
    quelle que soit sa part écrite : seule, elle porte toute la tâche (vérification 0.4.2, n° 1).
    Rend le nombre de tâches affectées."""
    count = 0
    for task in tasks:
        found: dict[uuid.UUID, int] = {}
        for name, pct in parse_owner(task.owner):
            user_id = people.get(normalize(name))
            if user_id is not None and user_id not in found:
                found[user_id] = min(100, max(5, round(pct / 5) * 5))
        if len(found) > 1:
            for user_id, pct in found.items():
                session.add(
                    TaskAssignment(
                        tenant_id=task.tenant_id,
                        task_id=task.id,
                        user_id=user_id,
                        allocation_pct=pct,
                    )
                )
            count += 1
    return count
