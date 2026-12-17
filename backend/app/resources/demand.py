"""Qui sollicite les équipes (0.1.8) : la charge du plan, ventilée par direction du projet.

Deux lectures d'un même calcul, sur les 6 prochains mois du plan d'arbitrage :

- par équipe : un tableau croisé équipes × directions qui portent les projets, avec le total
  des équipes de la personne (celles dont elle est membre, ou rattachées à une direction ou un
  service où elle a un rôle) ;
- par projet : les équipes qu'il mobilise, quelle que soit leur direction.

Mêmes droits que la fiche Équipe : le calcul ne porte que sur les projets lisibles (un projet
invisible ne pèse sur rien), les équipes vues sont celles de la personne ou toutes pour un
pilote. Le coût interne (jours × taux journalier de l'équipe) n'est donné qu'à qui voit les
montants de chaque projet concerné ; sinon les jours seuls.
"""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select

from app.arbitrage.arbitrage import add_months, can_simulate, simulate
from app.core.auth import Context, Ctx
from app.models import DailyRate, OrgUnit, Portfolio, Project, Scope, Team, TimeEntry
from app.portfolio.api import load_tree
from app.resources.teams import MONTHS, _my_links, _Readable
from app.resources.timesheet import cost_of, rate_on
from app.resources.validated import costing_entries

router = APIRouter(prefix="/api", tags=["équipes"])

#: Sous une demi-journée sur 6 mois, un reliquat de calcul : ni case ni ligne
SIGNIFICANT = 0.5


class UnitRef(BaseModel):
    id: uuid.UUID | None
    name: str


class DemandProject(BaseModel):
    id: uuid.UUID
    code: str | None = None
    name: str
    days: float
    cost: float | None


class DemandCell(BaseModel):
    unit_id: uuid.UUID | None
    days: float
    cost: float | None
    projects: list[DemandProject]


class DemandTeam(BaseModel):
    id: uuid.UUID
    name: str
    org_unit: str | None
    mine: bool
    days: float
    cost: float | None
    cells: list[DemandCell]


class DemandOut(BaseModel):
    start: date
    months: int
    units: list[UnitRef]
    teams: list[DemandTeam]
    #: Au moins un coût montré : la colonne des euros n'apparaît que dans ce cas
    show_amounts: bool


class ProjectTeam(BaseModel):
    team_id: uuid.UUID
    name: str
    org_unit: str | None
    days: float
    cost: float | None


class ProjectDemandOut(BaseModel):
    start: date
    months: int
    teams: list[ProjectTeam]
    days: float
    cost: float | None
    #: Coût interne réalisé : temps saisis valorisés (montants visibles seulement)
    spent: float | None


def _sum(values: list[float | None]) -> float | None:
    """Somme de coûts ; inconnue dès qu'un coût manque (pas de total partiel trompeur)."""
    if not values or any(v is None for v in values):
        return None
    return round(sum(v for v in values if v is not None), 2)


class _Plan:
    """Plan validé sur les projets lisibles : jours par (équipe, projet du haut, mois)."""

    def __init__(self, ctx: Context):
        self.ctx = ctx
        self.readable = _Readable(ctx)
        tree = [p for p in load_tree(ctx.session, ctx.tenant.id) if self.readable(p.id)]
        result, _, leaves, _, base = simulate(ctx.session, ctx.tenant.id, ctx.today, None, tree)
        self.base = base
        self.rates = list(
            ctx.session.scalars(select(DailyRate).where(DailyRate.tenant_id == ctx.tenant.id))
        )
        self.top: dict[uuid.UUID, Project] = {}
        #: (équipe, projet du haut) → jours par mois de l'horizon
        self.days: dict[tuple[str, uuid.UUID], dict[int, float]] = {}
        #: (équipe, projet feuille) → jours par mois, et le projet du haut de chaque feuille
        self.leaf: dict[tuple[str, uuid.UUID], dict[int, float]] = {}
        self.top_of: dict[uuid.UUID, uuid.UUID] = {}
        for leaf in leaves:
            placement = result.placements.get(leaf.item.id)
            if placement is None:
                continue
            self.top[leaf.top.id] = leaf.top
            self.top_of[leaf.project.id] = leaf.top.id
            for team, months in placement.consumed.items():
                for month, amount in months.items():
                    if 0 <= month < MONTHS and amount > 0:
                        cell = self.days.setdefault((team, leaf.top.id), {})
                        cell[month] = cell.get(month, 0.0) + amount
                        mine = self.leaf.setdefault((team, leaf.project.id), {})
                        mine[month] = mine.get(month, 0.0) + amount

    def cost(self, team_id: uuid.UUID, project_id: uuid.UUID, months: dict[int, float]):
        """Coût interne prévu, au taux en vigueur chaque mois ; None si montants cachés."""
        if not self.ctx.access(project_id).can_see_amounts:
            return None
        total = 0.0
        for month, amount in months.items():
            rate = rate_on(self.rates, team_id, add_months(self.base, month))
            if rate is None:
                return None
            total += rate * amount
        return round(total, 2)


def _units(ctx: Context) -> dict[uuid.UUID, OrgUnit]:
    rows = ctx.session.scalars(select(OrgUnit).where(OrgUnit.tenant_id == ctx.tenant.id))
    return {u.id: u for u in rows}


def _within(unit_id: uuid.UUID | None, roots: set[uuid.UUID], units) -> bool:
    """L'entité est l'une des racines, ou rangée dessous (un service d'une direction)."""
    seen = set()
    while unit_id is not None and unit_id not in seen:
        if unit_id in roots:
            return True
        seen.add(unit_id)
        unit = units.get(unit_id)
        unit_id = unit.parent_id if unit else None
    return False


def _project_unit(ctx: Context, project: Project) -> uuid.UUID | None:
    if project.portfolio_id is None:
        return None
    portfolio = ctx.session.get(Portfolio, project.portfolio_id)
    return portfolio.org_unit_id if portfolio else None


@router.get("/teams/demand", response_model=DemandOut)
def teams_demand(ctx: Ctx) -> DemandOut:
    """Tableau croisé : ce que chaque direction demande aux équipes visibles, sur 6 mois."""
    ctx.require_member()
    links = _my_links(ctx)
    pilot = can_simulate(ctx)
    teams = [
        t
        for t in ctx.session.scalars(
            select(Team).where(Team.tenant_id == ctx.tenant.id).order_by(Team.name)
        )
        if t.id in links or pilot
    ]
    plan = _Plan(ctx)
    units = _units(ctx)
    roots = {g.scope_id for g in ctx.actor.grants if g.scope == Scope.org_unit and g.scope_id}
    unit_of = {pid: _project_unit(ctx, p) for pid, p in plan.top.items()}
    totals: dict[uuid.UUID | None, float] = {}
    rows = []
    for team in teams:
        cells: dict[uuid.UUID | None, list[DemandProject]] = {}
        for (team_key, pid), months in plan.days.items():
            if team_key != str(team.id):
                continue
            days = round(sum(months.values()), 1)
            if days < SIGNIFICANT:
                continue
            cells.setdefault(unit_of.get(pid), []).append(
                DemandProject(
                    id=pid,
                    code=plan.top[pid].code,
                    name=plan.top[pid].name,
                    days=days,
                    cost=plan.cost(team.id, pid, months),
                )
            )
        out_cells = []
        for unit_id, projects in cells.items():
            projects.sort(key=lambda p: (-p.days, p.name))
            days = round(sum(p.days for p in projects), 1)
            totals[unit_id] = totals.get(unit_id, 0.0) + days
            out_cells.append(
                DemandCell(
                    unit_id=unit_id,
                    days=days,
                    cost=_sum([p.cost for p in projects]),
                    projects=projects,
                )
            )
        rows.append(
            DemandTeam(
                id=team.id,
                name=team.name,
                org_unit=units[team.org_unit_id].name if team.org_unit_id in units else None,
                mine=team.id in links or _within(team.org_unit_id, roots, units),
                days=round(sum(c.days for c in out_cells), 1),
                cost=_sum([c.cost for c in out_cells]),
                cells=out_cells,
            )
        )
    order = sorted(totals, key=lambda u: (-totals[u], units[u].name if u in units else "~"))
    return DemandOut(
        start=plan.base,
        months=MONTHS,
        units=[
            UnitRef(id=u, name=units[u].name if u in units else "Sans direction") for u in order
        ],
        teams=rows,
        show_amounts=any(c.cost is not None for r in rows for c in r.cells),
    )


@router.get("/projects/{project_id}/team-demand", response_model=ProjectDemandOut)
def project_demand(project_id: uuid.UUID, ctx: Ctx) -> ProjectDemandOut:
    """Les équipes que le projet mobilise sur 6 mois, et son coût interne prévu et réalisé."""
    ctx.require_member()
    access = ctx.access(project_id)
    project = ctx.session.get(Project, project_id) if access.can_read else None
    if project is None or project.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Projet introuvable")
    plan = _Plan(ctx)
    units = _units(ctx)
    teams = {
        str(t.id): t
        for t in ctx.session.scalars(select(Team).where(Team.tenant_id == ctx.tenant.id))
    }
    # Le projet et ses sous-projets : une feuille compte si elle est le projet ou rangée dessous
    per_team: dict[str, dict[int, float]] = {}
    for (team_key, leaf_id), months in plan.leaf.items():
        if leaf_id != project_id and plan.top_of.get(leaf_id) != project_id:
            continue
        acc = per_team.setdefault(team_key, {})
        for month, amount in months.items():
            acc[month] = acc.get(month, 0.0) + amount
    rows = []
    for team_key, months in per_team.items():
        team = teams.get(team_key)
        if team is None or sum(months.values()) < SIGNIFICANT:
            continue
        rows.append(
            ProjectTeam(
                team_id=team.id,
                name=team.name,
                org_unit=units[team.org_unit_id].name if team.org_unit_id in units else None,
                days=round(sum(months.values()), 1),
                cost=plan.cost(team.id, project_id, months),
            )
        )
    rows.sort(key=lambda r: (-r.days, r.name))
    spent = None
    if access.can_see_amounts:
        ids = [project_id] + [
            p.id
            for p in ctx.session.scalars(select(Project).where(Project.parent_id == project_id))
        ]
        entries = list(
            ctx.session.scalars(
                select(TimeEntry).where(
                    TimeEntry.tenant_id == ctx.tenant.id, TimeEntry.project_id.in_(ids)
                )
            )
        )
        if entries:
            # Projets à temps validés : seules les semaines validées coûtent (0.5.0)
            spent = cost_of(costing_entries(ctx.session, entries)[0], plan.rates)[0]
    return ProjectDemandOut(
        start=plan.base,
        months=MONTHS,
        teams=rows,
        days=round(sum(r.days for r in rows), 1),
        cost=_sum([r.cost for r in rows]),
        spent=spent,
    )
