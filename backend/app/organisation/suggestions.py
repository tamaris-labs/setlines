"""Fonctions avancées proposées quand le besoin apparaît (0.3.1, étude de design § 3.8).

« Simple au démarrage, puissant à l'activation » : une fonction masquée se propose, une fois,
quand l'usage la rend utile (le deuxième projet appelle le Panorama, la première ligne de budget
le budget détaillé…). La règle est pure : les seuils et les modules vivent ici, sans accès à la
base. La route ne compte que ce que l'administrateur lit (elle lui est réservée : c'est lui qui
active) et ne change rien : activer passe par `PUT /api/admin/modules`. Refuser (« Plus tard »)
se garde dans le navigateur de la personne.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from app.core import signals
from app.core.auth import Context, Ctx
from app.models import (
    Absence,
    AccountType,
    BudgetLine,
    Membership,
    ProjectDependency,
    Request,
    Task,
    TaskKind,
    TimeEntry,
)
from app.organisation.modules import MODULES, hidden_of

router = APIRouter(prefix="/api", tags=["fonctions"])

#: (module masqué, ce qu'on compte, seuil) : le plus avancé en dernier
RULES: tuple[tuple[str, str, int], ...] = (
    ("map", "projects", 2),
    ("budget_detail", "budget_lines", 1),
    ("scoring", "requests", 5),
    ("peak", "projects", 8),
    # 0.4.2 : une personne sur deux projets au-delà de sa capacité appelle la charge par personne
    ("teams", "overloaded_people", 1),
    # 0.4.2 : trois projets planifiés, liés ou non, appellent le Gantt multi-projets
    ("planning_multi", "planned_projects", 3),
    # 0.4.3 : dix absences saisies à la main, ou vingt personnes, appellent l'import des absences
    # (les compétences, Pro depuis la 0.6.0, ne sont plus suggérées par le socle)
    ("absence_import", "absences", 10),
    ("absence_import", "people", 20),
)


@dataclass(frozen=True)
class Counts:
    projects: int = 0
    requests: int = 0
    budget_lines: int = 0
    #: Signaux prêts pour les règles de la 0.4.1 à la 0.4.3 (0.4.0, sans règle encore) : liens
    #: entre projets lus, personnes affectées à leurs tâches, personnes qui y ont saisi des temps
    project_links: int = 0
    assigned_people: int = 0
    people_with_time: int = 0
    planned_projects: int = 0
    #: Personnes sur au moins deux projets dont une semaine dépasse la capacité (0.4.2)
    overloaded_people: int = 0
    #: Absences saisies à la main et personnes internes actives (0.4.3)
    absences: int = 0
    people: int = 0


class Suggestion(BaseModel):
    module: str
    #: Ce qui a déclenché la proposition : projects, requests, budget_lines, overloaded_people ou
    #: planned_projects
    because: str
    count: int
    threshold: int


def suggest(hidden: set[str], counts: Counts) -> list[Suggestion]:
    """Modules masqués que l'usage rend utiles, dans l'ordre des règles."""
    out: list[Suggestion] = []
    for module, key, threshold in RULES:
        n = getattr(counts, key)
        if module in hidden and module in MODULES and n >= threshold:
            if any(s.module == module for s in out):
                continue
            out.append(Suggestion(module=module, because=key, count=n, threshold=threshold))
    return out


def counts_for(ctx: Context) -> Counts:
    """Ce que la personne lit : projets visibles, demandes, lignes de budget des projets dont
    elle voit les montants ; liens, personnes affectées et temps de ses projets visibles (0.4.0)."""
    ids = [p for p in ctx.directory.projects if ctx.access(p).can_read]
    amounts = [p for p in ids if ctx.access(p).can_see_amounts]
    session, tenant = ctx.session, ctx.tenant.id
    lines = (
        session.scalar(
            select(func.count()).where(
                BudgetLine.tenant_id == tenant, BudgetLine.project_id.in_(amounts)
            )
        )
        if amounts
        else 0
    )
    requests = session.scalar(select(func.count()).where(Request.tenant_id == tenant)) or 0
    links = assigned = timed = planned = 0
    if ids:
        links = (
            session.scalar(
                select(func.count()).where(
                    ProjectDependency.tenant_id == tenant,
                    ProjectDependency.predecessor_id.in_(ids),
                    ProjectDependency.successor_id.in_(ids),
                )
            )
            or 0
        )
        assigned = (
            session.scalar(
                select(func.count(func.distinct(Task.assignee_id))).where(
                    Task.tenant_id == tenant,
                    Task.project_id.in_(ids),
                    Task.assignee_id.is_not(None),
                )
            )
            or 0
        )
        planned = (
            session.scalar(
                select(func.count(func.distinct(Task.project_id))).where(
                    Task.tenant_id == tenant,
                    Task.project_id.in_(ids),
                    Task.kind == TaskKind.task,
                )
            )
            or 0
        )
        timed = (
            session.scalar(
                select(func.count(func.distinct(TimeEntry.user_id))).where(
                    TimeEntry.tenant_id == tenant,
                    TimeEntry.project_id.in_(ids),
                    TimeEntry.user_id.is_not(None),
                )
            )
            or 0
        )
    return Counts(
        projects=len(ids),
        requests=requests,
        budget_lines=lines or 0,
        project_links=links or 0,
        assigned_people=assigned or 0,
        people_with_time=timed or 0,
        planned_projects=planned or 0,
        absences=session.scalar(
            select(func.count()).where(Absence.tenant_id == tenant, Absence.external_id.is_(None))
        )
        or 0,
        people=session.scalar(
            select(func.count()).where(
                Membership.tenant_id == tenant,
                Membership.active.is_(True),
                Membership.account_type == AccountType.member,
            )
        )
        or 0,
    )


@router.get("/admin/suggestions", response_model=list[Suggestion])
def read_suggestions(ctx: Ctx) -> list[Suggestion]:
    """Fonctions à proposer à l'administrateur, selon l'usage de l'organisation."""
    ctx.require_admin()
    hidden = hidden_of(ctx.tenant)
    counts = counts_for(ctx)
    if "teams" in hidden:
        # Calcul de la charge de chacun (Ressources) : seulement quand la fonction est à proposer
        counts = replace(counts, overloaded_people=signals.count("overloaded_people", ctx))
    return suggest(hidden, counts)
