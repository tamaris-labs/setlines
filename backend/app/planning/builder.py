"""Construction d'un planning à partir d'une liste d'éléments (lot L4).

Les modèles de projets et l'import Excel produisent la même description, une liste de
`PlanItem` ; `materialize` en fait des phases, tâches, jalons et liens d'un projet, refuse les
liens qui créeraient une boucle, puis applique les règles du planning (section 2).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta

from app.models import Dependency, MilestoneKind, Project, Task, TaskKind
from app.planning.models import LINK_TYPES
from app.planning.schedule import propagate, sync_project


@dataclass
class PlanItem:
    key: str
    kind: TaskKind
    name: str
    start: date | None = None
    end: date | None = None
    parent: str | None = None  # clé d'une phase
    progress: int = 0
    milestone_kind: MilestoneKind | None = None
    vendor: bool = False
    owner: str | None = None
    team_id: uuid.UUID | None = None
    #: (clé du prédécesseur, décalage) ou, depuis la 0.4.0, (clé, décalage, type FS/SS/FF/SF)
    deps: list[tuple[str, int] | tuple[str, int, str]] = field(default_factory=list)
    row: int | None = None  # ligne d'origine dans le fichier importé
    #: Début et fin réels (0.4.0), repris d'un import
    actual_start: date | None = None
    actual_end: date | None = None


@dataclass
class Built:
    tasks: dict[str, Task]
    dropped_links: list[tuple[PlanItem, PlanItem]]  # liens refusés (boucle)
    shifted: list[tuple[PlanItem, date]]  # tâches décalées pour respecter leurs liens


def add_business_days(start: date, days: int) -> date:
    """Dernier jour d'une tâche de `days` jours ouvrés commençant à `start` (inclus)."""
    current = start
    while current.weekday() >= 5:
        current += timedelta(days=1)
    remaining = max(days, 1) - 1
    while remaining:
        current += timedelta(days=1)
        if current.weekday() < 5:
            remaining -= 1
    return current


def sub_business_days(end: date, days: int) -> date:
    """Premier jour d'une tâche de `days` jours ouvrés se terminant à `end` (inclus)."""
    current = end
    while current.weekday() >= 5:
        current -= timedelta(days=1)
    remaining = max(days, 1) - 1
    while remaining:
        current -= timedelta(days=1)
        if current.weekday() < 5:
            remaining -= 1
    return current


def materialize(
    project: Project, items: list[PlanItem], first_order: int = 10, calendar=None
) -> Built:
    """Ajoute les éléments au projet. Les phases reçoivent leurs dates de leurs tâches."""
    tasks: dict[str, Task] = {}
    order = first_order
    for item in items:
        start = item.start or item.end
        end = item.end or item.start
        if item.kind == TaskKind.milestone:
            end = start
        if item.kind == TaskKind.phase and start is None:
            start = end = project.start_date or date.today()
        protected = item.milestone_kind not in (None, MilestoneKind.internal)
        task = Task(
            id=uuid.uuid4(),
            tenant_id=project.tenant_id,
            project_id=project.id,
            parent_id=tasks[item.parent].id if item.parent in tasks else None,
            kind=item.kind,
            name=item.name[:200],
            start_date=start,
            end_date=max(start, end),
            progress=item.progress if item.kind == TaskKind.task else 0,
            done=item.kind == TaskKind.milestone and item.progress >= 100,
            milestone_kind=(item.milestone_kind or MilestoneKind.internal)
            if item.kind == TaskKind.milestone
            else None,
            due_date=start if item.kind == TaskKind.milestone and protected else None,
            vendor=item.vendor,
            owner=item.owner,
            team_id=item.team_id,
            sort_order=order,
            actual_start=item.actual_start if item.kind != TaskKind.phase else None,
            actual_end=item.actual_end if item.kind != TaskKind.phase else None,
        )
        order += 10
        tasks[item.key] = task
        project.tasks.append(task)

    by_key = {i.key: i for i in items}
    dropped: list[tuple[PlanItem, PlanItem]] = []
    # Liens déjà acceptés, par prédécesseur : un nouveau lien ferme une boucle si son successeur
    # atteint déjà son prédécesseur. Avant (0.1.16), tout le planning était retrié à chaque lien :
    # 20 s pour 2 700 liens importés de MS Project ; même résultat, liens retenus dans le même ordre
    after: dict[uuid.UUID, list[uuid.UUID]] = {}
    for dep in project.dependencies:
        after.setdefault(dep.predecessor_id, []).append(dep.successor_id)

    def reaches(start: uuid.UUID, goal: uuid.UUID) -> bool:
        seen, stack = {start}, [start]
        while stack:
            node = stack.pop()
            if node == goal:
                return True
            for nxt in after.get(node, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return False

    for item in items:
        for spec in item.deps:
            pred_key, lag = spec[0], spec[1]
            kind = str(next(iter(spec[2:]), "FS"))
            pred = tasks.get(pred_key)
            if pred is None or pred_key == item.key:
                continue
            if TaskKind.phase in (pred.kind, tasks[item.key].kind):
                continue
            succ = tasks[item.key]
            if reaches(succ.id, pred.id):
                dropped.append((by_key[pred_key], item))
                continue
            after.setdefault(pred.id, []).append(succ.id)
            project.dependencies.append(
                Dependency(
                    tenant_id=project.tenant_id,
                    predecessor_id=pred.id,
                    successor_id=succ.id,
                    lag_days=lag,
                    link_type=kind if kind in LINK_TYPES else "FS",
                )
            )

    before = {key: t.start_date for key, t in tasks.items()}
    propagate(project.tasks, project.dependencies, calendar)
    shifted = [
        (by_key[key], t.start_date)
        for key, t in tasks.items()
        if t.kind != TaskKind.phase and t.start_date != before[key]
    ]
    sync_project(project)
    return Built(tasks=tasks, dropped_links=dropped, shifted=shifted)
