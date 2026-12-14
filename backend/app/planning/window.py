"""Saisie par fenêtre (0.4.1, plan § 4, lot 2) : un enregistrement partiel du Gantt ne lit et ne
recalcule que les éléments qu'il peut changer (`schedule.window_of`) ; les dates et l'avancement du
projet se comptent sur les lignes légères de tous les éléments. Même résultat que le recalcul
complet (`tests/test_saisie_fenetre.py`)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import defer, lazyload
from sqlalchemy.orm.attributes import set_committed_value

from app.core.access import Access
from app.models import Dependency, Project, Task
from app.planning.schedule import follow_milestones, propagate, sync_project_from, window_of
from app.schemas import PlanChanges

#: Projet chargé sans ses collections : les éléments du planning viennent de la fenêtre
LIGHT_OPTIONS = [
    lazyload(Project.tasks),
    lazyload(Project.dependencies),
    lazyload(Project.risks),
    lazyload(Project.children),
    lazyload(Project.themes),
]


def dependency_rows(session, project_id: uuid.UUID) -> list:
    """Liens du projet en simples lignes, sans objets (0.1.16)."""
    return session.execute(
        select(
            Dependency.predecessor_id,
            Dependency.successor_id,
            Dependency.lag_days,
            Dependency.link_type,
        ).where(Dependency.project_id == project_id)
    ).all()


def open_window(session, project: Project, access: Access, body: PlanChanges):
    """Liens en lignes et lignes de tous les éléments (None : planning entier chargé)."""
    # Rien ne bouge (avancement, nom, affectation) : aucun lien à lire pour la fenêtre
    moving = any(u.start_date or u.end_date for u in body.updates)
    links = dependency_rows(session, project.id) if moving else []
    rows = _window(session, project, access, body, links)
    if rows is None and not moving:  # planning entier : ses liens aussi
        links = dependency_rows(session, project.id)
    return links, rows


def settle_window(project: Project, links, rows, calendar) -> None:
    """Recalcule les seuls éléments lus ; le projet compte les autres par leurs lignes."""
    here = {t.id for t in project.tasks}
    near = [d for d in links if d.successor_id in here]
    propagate(project.tasks, near, calendar)
    sync_project_from(project, list(project.tasks), rows)
    follow_milestones(project)


def _window(session, project: Project, access: Access, body: PlanChanges, links) -> list | None:
    """Lit les seuls éléments que la saisie peut changer et les pose comme éléments du projet pour
    la durée de l'enregistrement ; renvoie les lignes de tous les éléments. Sans fenêtre
    (prestataire, colonne du Kanban et sa limite d'en-cours, élément inconnu) : tous les
    éléments, sans leurs étiquettes, et None."""
    rows = session.execute(
        select(
            Task.id, Task.parent_id, Task.kind, Task.start_date, Task.end_date, Task.progress
        ).where(Task.project_id == project.id)
    ).all()
    known = {r.id for r in rows}
    touched = {u.id for u in body.updates}
    whole = (
        access.vendor_view
        or not touched <= known
        or any(u.board_column is not None for u in body.updates)
    )
    query = select(Task).where(Task.project_id == project.id).options(defer(Task.labels))
    if not whole:
        moved = {u.id for u in body.updates if u.start_date or u.end_date}
        query = query.where(Task.id.in_(window_of(moved, touched, rows, links)))
    tasks = sorted(session.scalars(query), key=lambda t: t.sort_order)
    # Collection posée sans événement : l'ORM n'y voit ni ajout ni retrait
    set_committed_value(project, "tasks", tasks)
    return None if whole else rows
