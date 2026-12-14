"""Planning complet dans les jeux d'essai (0.4.0, plan § 8).

Le projet en cours le mieux classé reçoit un lien début-début (DD) et un lien fin-fin (FF), pour
que la même démo serve l'écran (colonne Préd., flèches) et l'assistant branché (`project`,
`include: plan`). Dans la Métropole, sa référence est figée et ses dates réelles posées : les
colonnes « Écart », « Déb. réel » et « Fin réelle » ont de quoi se lire.

Appelé par `load_dataset` après la gouvernance, jamais par la démonstration publique (ses chiffres
sont figés par les tests). Sans effet si le projet a déjà des liens.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Dependency, Project, ProjectStatus, Task, TaskKind, Tenant, Visibility
from app.projects.lifecycle import reference_of


def _project(session: Session, tenant: Tenant) -> tuple[Project, list[Task]] | None:
    """Premier projet en cours, ouvert, sans sous-projets, avec trois tâches au moins."""
    for project in session.scalars(
        select(Project)
        .where(Project.tenant_id == tenant.id, Project.status == ProjectStatus.active)
        .order_by(Project.rank.is_(None), Project.rank, Project.name)
    ):
        if project.children or project.visibility != Visibility.open:
            continue
        tasks = list(
            session.scalars(
                select(Task)
                .where(Task.project_id == project.id, Task.kind == TaskKind.task)
                .order_by(Task.sort_order, Task.start_date)
            )
        )
        if len(tasks) >= 3:
            return project, tasks
    return None


def add_links_and_actuals(
    session: Session, tenant: Tenant, today: date | None = None, freeze: bool = False
) -> str | None:
    """Liens DD et FF (et, avec `freeze`, référence figée et dates réelles) ; renvoie le nom du
    projet touché, ou `None`."""
    today = today or date.today()
    session.flush()
    found = _project(session, tenant)
    if found is None:
        return None
    project, tasks = found
    ids = [t.id for t in tasks]
    if session.scalar(select(Dependency.id).where(Dependency.successor_id.in_(ids))):
        return None
    first, second, third = tasks[:3]
    # Les dates du jeu respectent déjà les liens : aucun recalcul, aucune barre ne bouge
    ss_lag = max(0, min(5, (second.start_date - first.start_date).days))
    ff_lag = max(0, min(3, (third.end_date - second.end_date).days))
    session.add_all(
        [
            Dependency(
                tenant_id=tenant.id,
                project_id=project.id,
                predecessor_id=first.id,
                successor_id=second.id,
                link_type="SS",
                lag_days=ss_lag,
            ),
            Dependency(
                tenant_id=tenant.id,
                project_id=project.id,
                predecessor_id=second.id,
                successor_id=third.id,
                link_type="FF",
                lag_days=ff_lag,
            ),
        ]
    )
    if freeze and not project.reference:
        session.refresh(project)
        reference = reference_of(project)
        # La référence date du lancement : ce qui reste à faire était prévu une semaine plus tôt
        for task in tasks:
            if (task.progress or 0) < 100 and str(task.id) in reference["tasks"]:
                reference["tasks"][str(task.id)] = {
                    "start": (task.start_date - timedelta(days=7)).isoformat(),
                    "end": (task.end_date - timedelta(days=7)).isoformat(),
                }
        project.reference = reference
        for task in tasks:
            if (task.progress or 0) > 0 and task.start_date <= today:
                task.actual_start = min(task.start_date + timedelta(days=2), today)
            if (task.progress or 0) == 100 and task.end_date <= today:
                task.actual_end = min(task.end_date + timedelta(days=2), today)
    session.flush()
    return project.name
