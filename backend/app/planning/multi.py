"""Gantt multi-projets (0.4.1, plan § 4, lot 3) : plusieurs projets sur un planning, en lecture.

Une lecture groupée, filtrée par les droits **avant** de lire : la liste des projets lisibles vient
du contexte de droits (`ctx.access`, comme `portfolio/load.py`), puis trois requêtes au plus, quel
que soit le nombre de projets : les projets, leurs phases et jalons dans la fenêtre de dates, les
tâches des seuls projets dépliés. Aucun objet `Project` n'est construit, aucune tâche hors de la
fenêtre n'est lue : 5 000 tâches ne se chargent jamais d'un coup.

- Un projet que la personne ne lit pas n'apparaît pas, ni comme ligne, ni comme bout d'un lien
  entre projets : aucune trace (décision du 26/11). Un prestataire ne lit ici aucun projet (il ne
  voit d'un planning que les tâches confiées à son entreprise) ; la ligne masquée d'un projet
  confidentiel non plus.
- Liens entre projets : les dépendances fin → début de l'Arbitrage (`ProjectDependency`), quand
  les deux projets sont lisibles.
- Ni montant, ni risque : la vue ne montre que des dates, un avancement et une météo.
- Lecture seule : un appui ouvre le Gantt du projet, où l'on modifie.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import or_, select

from app.core.auth import Context, Ctx
from app.core.codes import format_code
from app.core.described import WeatherName, one_of
from app.models import (
    Method,
    Project,
    ProjectDependency,
    ProjectKind,
    ProjectStatus,
    Task,
    TaskKind,
)
from app.portfolio.api import programme_figures, shared_programme_figures

router = APIRouter()

#: Fenêtre par défaut autour d'aujourd'hui (plan § 2) et largeur maximale
WINDOW = timedelta(days=183)
MAX_WINDOW = timedelta(days=3 * 366)
#: Projets dépliés à la fois (tâches lues) : au-delà, on replie
MAX_OPEN = 12


class MultiItem(BaseModel):
    """Phase, tâche ou jalon d'un projet, tel que la vue le dessine."""

    id: uuid.UUID
    #: Code lisible (T-12), devant le nom (1.2.1)
    code: str | None = None
    project_id: uuid.UUID
    parent_id: uuid.UUID | None = None
    kind: Annotated[str, one_of("phase", "task", "milestone")]
    name: str
    start_date: date
    end_date: date
    progress: int = 0
    done: bool = False


class MultiProject(BaseModel):
    id: uuid.UUID
    code: str | None = None
    name: str
    #: Programme parent, s'il est lu lui aussi (sinon le projet se range au premier niveau)
    parent_id: uuid.UUID | None = None
    kind: Annotated[str, one_of(ProjectKind)]
    method: Annotated[str, one_of(Method)]
    weather: WeatherName | None = None
    start_date: date | None = None
    end_date: date | None = None
    progress: int = 0
    #: Planning détaillé : au moins une tâche (sinon, la barre du projet seule)
    has_plan: bool = False
    #: Tâches du projet lues (projet déplié)
    open: bool = False
    #: Modifiable par la personne : l'appui ouvre son Gantt pour modifier
    can_edit: bool = False


class MultiLink(BaseModel):
    """Lien entre projets, fin → début : le successeur attend la fin du prédécesseur."""

    predecessor_id: uuid.UUID
    successor_id: uuid.UUID


class MultiPlanOut(BaseModel):
    start: date
    end: date
    projects: list[MultiProject]
    #: Phases et jalons de chaque projet, plus les tâches des projets dépliés, dans la fenêtre
    items: list[MultiItem]
    links: list[MultiLink]


def readable(ctx: Context, ids) -> set[uuid.UUID]:
    """Projets que la personne lit ici : ni ligne masquée, ni vue de prestataire."""
    out = set()
    for pid in ids:
        access = ctx.access(pid)
        if access.can_read and not access.masked and not access.vendor_view:
            out.add(pid)
    return out


@router.get("/planning/multi", response_model=MultiPlanOut)
def multi_plan(
    ctx: Ctx,
    portfolio_id: uuid.UUID | None = None,
    program_id: uuid.UUID | None = None,
    start: date | None = None,
    end: date | None = None,
    open: Annotated[list[uuid.UUID], Query()] = [],  # noqa: A002, B006 (paramètre de l'API)
) -> MultiPlanOut:
    ctx.require_member()
    today = ctx.today
    start = start or today - WINDOW
    end = end or today + WINDOW
    if end < start or end - start > MAX_WINDOW:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Fenêtre de dates invalide (trois ans au plus)"
        )
    places = ctx.directory.projects
    if program_id is not None:
        if program_id not in readable(ctx, [program_id]):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Programme introuvable")
        scope = _descendants(places, program_id)
    elif portfolio_id is not None:
        scope = {pid for pid in places if _portfolio(places, pid) == portfolio_id}
    else:
        scope = set(places)
    shown = readable(ctx, scope)
    if not shown:
        return MultiPlanOut(start=start, end=end, projects=[], items=[], links=[])

    # 1. Les projets, en colonnes simples, hors brouillons et projets clos depuis la fenêtre
    rows = ctx.session.execute(
        select(
            Project.id,
            Project.number,
            Project.name,
            Project.parent_id,
            Project.kind,
            Project.method,
            Project.weather,
            Project.start_date,
            Project.end_date,
            Project.progress,
            Project.status,
            Project.budget_planned,
        ).where(Project.tenant_id == ctx.tenant.id, Project.id.in_(shown))
    ).all()
    rolled = _programmes(ctx, rows)
    rows = [
        r
        for r in rows
        if r.status != ProjectStatus.draft
        and (r.end_date is None or r.end_date >= start)
        and (r.start_date is None or r.start_date <= end)
    ]
    ids = {r.id for r in rows}
    opened = [pid for pid in open if pid in ids][:MAX_OPEN]

    # 2. Phases et jalons de tous, tâches des seuls projets dépliés, dans la fenêtre
    kinds = or_(Task.kind.in_([TaskKind.phase, TaskKind.milestone]), Task.project_id.in_(opened))
    items = ctx.session.execute(
        select(
            Task.id,
            Task.number,
            Task.project_id,
            Task.parent_id,
            Task.kind,
            Task.name,
            Task.start_date,
            Task.end_date,
            Task.progress,
            Task.done,
        )
        .where(
            Task.tenant_id == ctx.tenant.id,
            Task.project_id.in_(ids),
            Task.end_date >= start,
            Task.start_date <= end,
            kinds,
        )
        .order_by(Task.project_id, Task.sort_order, Task.start_date)
    ).all()
    planned = {
        pid
        for (pid,) in ctx.session.execute(
            select(Task.project_id)
            .where(Task.project_id.in_(ids), Task.kind == TaskKind.task)
            .group_by(Task.project_id)
        )
    }

    # 3. Liens entre projets, seulement entre projets montrés
    links = ctx.session.execute(
        select(ProjectDependency.predecessor_id, ProjectDependency.successor_id).where(
            ProjectDependency.tenant_id == ctx.tenant.id,
            ProjectDependency.predecessor_id.in_(ids),
            ProjectDependency.successor_id.in_(ids),
        )
    ).all()

    projects = [
        MultiProject(
            id=r.id,
            code=format_code("project", r.number),
            name=r.name,
            parent_id=r.parent_id if r.parent_id in ids else None,
            kind=getattr(r.kind, "value", r.kind),
            method=getattr(r.method, "value", r.method),
            # Un programme porte le cumul de ses sous-projets lus, comme la liste des projets
            weather=rolled[r.id][1] if r.id in rolled else getattr(r.weather, "value", r.weather),
            start_date=r.start_date,
            end_date=r.end_date,
            progress=(rolled[r.id][0] if r.id in rolled else r.progress) or 0,
            has_plan=r.id in planned,
            open=r.id in opened,
            can_edit=ctx.access(r.id).can_edit,
        )
        for r in sorted(rows, key=lambda r: (r.start_date or date.max, r.name))
    ]
    return MultiPlanOut(
        start=start,
        end=end,
        projects=projects,
        items=[
            MultiItem(
                id=i.id,
                code=format_code("task", i.number),
                project_id=i.project_id,
                parent_id=i.parent_id,
                kind=getattr(i.kind, "value", i.kind),
                name=i.name,
                start_date=i.start_date,
                end_date=i.end_date,
                progress=i.progress or 0,
                done=bool(i.done),
            )
            for i in items
        ],
        links=[MultiLink(predecessor_id=a, successor_id=b) for a, b in links],
    )


def _descendants(places: dict, root: uuid.UUID) -> set[uuid.UUID]:
    children: dict = {}
    for pid, place in places.items():
        if place.parent_id:
            children.setdefault(place.parent_id, []).append(pid)
    out, stack = {root}, [root]
    while stack:
        for child in children.get(stack.pop(), ()):
            if child not in out:
                out.add(child)
                stack.append(child)
    return out


def _portfolio(places: dict, pid: uuid.UUID) -> uuid.UUID | None:
    """Portefeuille d'un projet : le sien ou celui de son premier parent qui en a un."""
    seen = 0
    current = places.get(pid)
    while current is not None and seen < 50:
        if current.portfolio_id:
            return current.portfolio_id
        current = places.get(current.parent_id) if current.parent_id else None
        seen += 1
    return None


def _programmes(ctx: Context, rows) -> dict[uuid.UUID, tuple[int | None, str | None]]:
    """Avancement et météo cumulés de chaque programme montré, sur ses sous-projets lus : le
    calcul de la liste des projets (`programme_figures`), montants des seuls projets dont la
    personne voit les montants. Rien n'en sort que l'avancement et la météo."""
    children: dict[uuid.UUID, list] = {}
    # Charge des sous-projets : elle pondère l'avancement d'un programme (0.5.0, lot 5)
    from app.portfolio.indicators import _efforts, _profiles
    from app.portfolio.load import load_facts

    facts = load_facts(ctx.session, ctx.tenant.id)
    profiles = _profiles(ctx.session, ctx.tenant.id)
    for r in rows:
        if r.parent_id:
            children.setdefault(r.parent_id, []).append(r)

    def node(r) -> SimpleNamespace:
        amounts = ctx.access(r.id).can_see_amounts
        return SimpleNamespace(
            kind=r.kind,
            status=r.status,
            progress=r.progress,
            weather=r.weather,
            effort_total=round(_efforts(ctx.session, r, ctx.today, profiles, facts)[0], 1),
            budget_planned=float(r.budget_planned or 0) if amounts else None,
            budget_committed=None,
            budget_spent=None,
            children=[node(c) for c in children.get(r.id, [])],
        )

    out: dict[uuid.UUID, tuple[int | None, str | None]] = {}
    for r in rows:
        if r.id not in children:
            continue
        tree = node(r)
        figures = programme_figures(tree, tree.children)
        if figures:
            weather = figures["weather"]
            out[r.id] = (figures["progress"], getattr(weather, "value", weather))
        # Les mêmes pour tous les lecteurs du programme (décision « A » du 09/12, 1.0.0)
        if (shared := shared_programme_figures(ctx).get(r.id)) is not None:
            out[r.id] = (shared["progress"], getattr(shared["weather"], "value", shared["weather"]))
    return out
