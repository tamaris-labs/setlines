"""Vérification des données (lot L10) : ce qui manque ou se contredit dans un projet.

Le cœur est pur (faits → constats), testé sans base. La route ne regarde que les projets que la
personne peut lire, et ne vérifie les montants que si elle les voit. Aucune IA : l'assistant peut
expliquer un constat, mais les constats eux-mêmes sont calculés.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import lazyload, selectinload

from app.core.auth import Ctx
from app.core.codes import with_code
from app.core.i18n import day_text, lang_of
from app.core.i18n import t as t_
from app.models import Method, Project, ProjectStatus, Task, TaskKind
from app.portfolio.indicators import _last_updates

router = APIRouter(prefix="/api")

Level = Literal["error", "warning", "info"]
STALE_DAYS = 30
LEVEL_ORDER = {"error": 0, "warning": 1, "info": 2}


@dataclass
class TaskFact:
    name: str
    kind: str
    start: date
    end: date
    progress: int
    done: bool
    protected: bool = False
    due: date | None = None
    #: Code lisible (T-45, 1.2.1) : les constats citent la tâche par son code et son nom
    code: str | None = None


@dataclass
class ProjectFacts:
    name: str
    status: str
    objective: str | None
    manager: str | None
    start: date | None
    end: date | None
    progress: int
    weather_set: bool
    has_children: bool
    has_plan: bool
    budget_planned: float | None  # None : montants non visibles, non vérifiés
    budget_committed: float | None
    stale_days: int | None
    tasks: list[TaskFact] = field(default_factory=list)
    budget_spent: float | None = None
    is_subproject: bool = False


@dataclass
class Finding:
    code: str
    level: Level
    message: str
    fix: str  # où corriger : « fiche », « planning », « météo »


def check(p: ProjectFacts, today: date, lang: str = "fr") -> list[Finding]:
    out: list[Finding] = []
    active = p.status == ProjectStatus.active
    add = lambda code, level, message, fix: out.append(Finding(code, level, message, fix))  # noqa: E731

    if not (p.objective or "").strip() and not p.is_subproject:
        add(
            "no_objective", "warning", t_(lang, "Pas d'objectif : à quoi sert ce projet ?"), "fiche"
        )
    if not (p.manager or "").strip():
        add("no_manager", "warning", t_(lang, "Pas de responsable désigné"), "fiche")
    if not p.start or not p.end:
        add("no_dates", "error", t_(lang, "Dates de début ou de fin manquantes"), "fiche")
    elif p.end < p.start:
        add("dates_reversed", "error", t_(lang, "La fin est avant le début"), "fiche")
    if active and p.end and p.end < today and p.progress < 100:
        add(
            "past_end",
            "error",
            t_(
                lang,
                "Date de fin dépassée ({day}) à {progress} % : replanifier ou clore",
                day=day_text(p.end, lang),
                progress=p.progress,
            ),
            "planning",
        )
    if active and p.progress >= 100:
        add(
            "done_not_closed",
            "info",
            t_(lang, "Avancement à 100 % : le projet peut être clos"),
            "fiche",
        )
    if (
        active
        and p.start
        and (today - p.start).days > 45
        and p.progress == 0
        and not p.has_children
    ):
        add(
            "no_progress",
            "warning",
            t_(lang, "Démarré depuis plus de six semaines, avancement à 0 %"),
            "planning",
        )
    if active and p.stale_days is not None and p.stale_days > STALE_DAYS:
        add(
            "stale",
            "warning",
            t_(
                lang,
                "Aucune mise à jour depuis {n} jours : projet en tunnel ?",
                n=p.stale_days,
            ),
            "météo",
        )
    if active and not p.weather_set:
        add("no_weather", "info", t_(lang, "Aucune météo renseignée"), "météo")
    if not p.has_plan and not p.has_children and active:
        add(
            "no_plan",
            "info",
            t_(lang, "Pas de planning : les alertes de retard restent aveugles"),
            "planning",
        )
    if p.budget_planned is not None and p.budget_committed is not None:
        if p.budget_planned <= 0 and p.budget_committed > 0:
            add(
                "no_budget", "warning", t_(lang, "Des dépenses engagées sans budget prévu"), "fiche"
            )
        elif p.budget_planned > 0 and p.budget_committed > p.budget_planned:
            over = round((p.budget_committed / p.budget_planned - 1) * 100)
            add(
                "over_budget",
                "error",
                t_(lang, "Engagé supérieur au prévu (+{over} %)", over=over),
                "fiche",
            )
        if p.budget_spent and p.budget_planned > 0 and p.budget_spent > p.budget_planned:
            add("overspent", "error", t_(lang, "Réalisé (factures) supérieur au prévu"), "fiche")

    late_tasks = [
        t for t in p.tasks if t.kind == TaskKind.task and t.end < today and t.progress < 100
    ]
    if late_tasks:
        names = ", ".join(with_code(t.code, t.name) for t in late_tasks[:3])
        more = t_(lang, " et {n} autres", n=len(late_tasks) - 3) if len(late_tasks) > 3 else ""
        add(
            "late_tasks",
            "warning",
            (
                t_(lang, "1 tâche échue non terminée : {names}", names=names)
                if len(late_tasks) == 1
                else t_(
                    lang,
                    "{n} tâches échues non terminées : {names}{more}",
                    n=len(late_tasks),
                    names=names,
                    more=more,
                )
            ),
            "planning",
        )
    for t in p.tasks:
        if t.kind != TaskKind.milestone or t.done:
            continue
        if t.protected and t.due and t.start > t.due:
            add(
                "protected_late",
                "error",
                t_(
                    lang,
                    "Jalon protégé « {name} » prévu après sa date due ({day})",
                    name=with_code(t.code, t.name),
                    day=day_text(t.due, lang),
                ),
                "planning",
            )
        elif t.start < today:
            add(
                "milestone_past",
                "warning",
                t_(
                    lang,
                    "Jalon « {name} » passé ({day}) et non coché",
                    name=with_code(t.code, t.name),
                    day=day_text(t.start, lang),
                ),
                "planning",
            )
    out.sort(key=lambda f: LEVEL_ORDER[f.level])
    return out


def score(findings: list[Finding]) -> int:
    """Note de complétude sur 100 : une erreur coûte 20, une alerte 8, une information 2."""
    cost = {"error": 20, "warning": 8, "info": 2}
    return max(0, 100 - sum(cost[f.level] for f in findings))


# --- Route ---


class FindingOut(BaseModel):
    code: str
    level: Level
    message: str
    fix: str


class ProjectQuality(BaseModel):
    id: uuid.UUID
    code: str | None = None
    name: str
    score: int
    can_edit: bool
    findings: list[FindingOut]


class QualityOut(BaseModel):
    projects: list[ProjectQuality]
    total: int
    errors: int
    warnings: int


def facts_of(
    project: Project,
    can_see_amounts: bool,
    stale_days: int | None,
    has_children: bool | None = None,
) -> ProjectFacts:
    return ProjectFacts(
        name=project.name,
        status=project.status,
        objective=project.objective,
        manager=project.manager,
        start=project.start_date,
        end=project.end_date,
        progress=project.progress or 0,
        weather_set=project.weather is not None,
        has_children=bool(project.children) if has_children is None else has_children,
        # Un projet Scrum se planifie par son backlog et ses sprints (audit DSI, C8)
        has_plan=project.has_plan or project.method == Method.scrum,
        is_subproject=project.parent_id is not None,
        budget_planned=float(project.budget_planned or 0) if can_see_amounts else None,
        budget_committed=float(project.budget_committed or 0) if can_see_amounts else None,
        budget_spent=float(project.budget_spent or 0) if can_see_amounts else None,
        stale_days=stale_days,
        tasks=[
            TaskFact(
                name=t.name,
                kind=t.kind,
                start=t.start_date,
                end=t.end_date,
                progress=t.progress,
                done=t.done,
                protected=t.protected,
                due=t.due_date,
                code=t.code,
            )
            for t in project.tasks
        ],
    )


@router.get("/quality", response_model=QualityOut)
def quality(ctx: Ctx, mine: bool = False) -> QualityOut:
    """Constats sur les projets lisibles ; « mine » : ceux que je peux modifier. Réservée aux
    membres de l'organisation, comme son écran (R2, 0.2.1)."""
    ctx.require_member()
    now = datetime.now(UTC)
    updates = _last_updates(ctx.session, ctx.tenant.id)
    lang = lang_of(ctx.user)
    rows = []
    # Tâches lues d'avance, enfants déduits en mémoire (0.2.2) : avant, une requête par projet
    projects = list(
        ctx.session.scalars(
            select(Project)
            .where(Project.tenant_id == ctx.tenant.id)
            .options(
                selectinload(Project.tasks).defer(Task.labels),
                lazyload(Project.children),
                lazyload(Project.dependencies),
                lazyload(Project.risks),
                lazyload(Project.themes),
            )
        )
    )
    parents = {p.parent_id for p in projects if p.parent_id}
    for p in projects:
        a = ctx.access(p.id)
        if not a.can_read or a.vendor_view or (mine and not a.can_edit):
            continue
        if p.status in (ProjectStatus.done, ProjectStatus.stopped):
            continue
        last = updates.get(p.id)
        found = check(
            facts_of(p, a.can_see_amounts, (now - last).days if last else None, p.id in parents),
            ctx.today,
            lang,
        )
        rows.append(
            ProjectQuality(
                id=p.id,
                code=p.code,
                name=p.name,
                score=score(found),
                can_edit=a.can_edit,
                findings=[FindingOut(**f.__dict__) for f in found],
            )
        )
    rows.sort(key=lambda r: (r.score, r.name))
    every = [f for r in rows for f in r.findings]
    return QualityOut(
        projects=rows,
        total=len(every),
        errors=sum(f.level == "error" for f in every),
        warnings=sum(f.level == "warning" for f in every),
    )
