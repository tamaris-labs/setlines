"""Arbitrage : données du moteur, simulation et validation (lot L5, écran E5).

- Capacité d'une équipe : capacité mensuelle moins la réserve pour l'activité courante.
- Besoin d'un projet suivi en détail : reste à faire de ses tâches non terminées (effort, ou un
  jour/homme par jour ouvré), réparti sur leurs jours ouvrés restants, par équipe. Les tâches
  confiées à un prestataire ne consomment pas la capacité interne.
- Besoin d'un projet suivi en global : son profil de charge (LoadProfile).
- L'arbitrage se fait sur les projets de premier niveau ; un programme entraîne ses sous-projets.

Simuler : tout membre pilote (ou administrateur). Valider : pilote ou administrateur sur toute
l'organisation, car la validation renumérote tout le portefeuille et crée une Baseline.
"""

from __future__ import annotations

import calendar
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.arbitrage.budget_years import extra_budget_by_year, spread
from app.arbitrage.coverage import of_leaves, scenario_actions, with_extras
from app.arbitrage.labels import hidden_name
from app.arbitrage.peak import HORIZON, Item, Result, overflow, run
from app.core.access import LEVEL
from app.core.auth import Context, Ctx
from app.core.concurrency import lock_ranking
from app.core.holidays import count_working_days
from app.models import (
    Absence,
    Baseline,
    LoadProfile,
    Project,
    ProjectDependency,
    ProjectKind,
    ProjectStatus,
    Role,
    SavedScenario,
    Scope,
    TaskKind,
    Team,
    TeamCapacity,
    TeamMember,
)
from app.schemas import PeakScenario, PeakValidate, PeakView

router = APIRouter(prefix="/api/peak", tags=["arbitrage"])

#: États d'un projet que l'arbitrage a placé dans le calendrier
PLACED = ("planned", "protected")

STATUS = {
    ProjectStatus.active: "active",
    ProjectStatus.suspended: "suspended",
    ProjectStatus.stopped: "stopped",
    ProjectStatus.done: "done",
    # En préparation (rc.27) : l'arbitrage le place comme un projet à mener ; le valider le lance
    ProjectStatus.draft: "active",
}


# --- Calendrier mensuel ---


def month_start(day: date) -> date:
    return day.replace(day=1)


def month_index(day: date, base: date) -> int:
    return (day.year - base.year) * 12 + day.month - base.month


def add_months(day: date, months: int) -> date:
    year, month = divmod(day.month - 1 + months, 12)
    year, month = day.year + year, month + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


@lru_cache(maxsize=8192)
def business_days(start: date, end: date) -> tuple[date, ...]:
    """Jours ouvrés de start à end inclus : lundi à vendredi, hors jours fériés (E7).

    Gardés en mémoire (0.1.16) : les mêmes intervalles reviennent à chaque écran. Tuple, pour
    qu'aucun appelant ne modifie la valeur partagée."""
    from app.core.holidays import is_working_day

    out, current = [], start
    while current <= end:
        if is_working_day(current):
            out.append(current)
        current += timedelta(days=1)
    return tuple(out)


# --- Données du moteur ---


@dataclass
class Leaf:
    project: Project
    top: Project
    item: Item
    budget_left: float


def gross_months(session: Session, teams: list[Team], base: date) -> dict[str, list[float]]:
    """Capacité brute de chaque équipe, mois par mois : la valeur habituelle, sauf les mois
    ajustés (congés, renfort)."""
    gross = {str(t.id): [float(t.monthly_capacity_days)] * HORIZON for t in teams}
    # Équipes calculées depuis leurs membres (N1) : absences déjà comptées, à la quotité
    computed = people_months(session, teams, base)
    for team_id, months in computed.items():
        gross[team_id] = list(months)
    if teams:
        rows = list(
            session.scalars(
                select(TeamCapacity).where(
                    TeamCapacity.team_id.in_([t.id for t in teams]),
                    TeamCapacity.month >= base,
                    TeamCapacity.month < add_months(base, HORIZON),
                )
            )
        )
        for row in rows:
            gross[str(row.team_id)][month_index(row.month, base)] = float(row.days)
        adjusted = {(str(r.team_id), month_index(r.month, base)) for r in rows}
        for team_id, months in absence_days(session, teams, base).items():
            for m, days in enumerate(months):
                if days and (team_id, m) not in adjusted and team_id not in computed:
                    gross[team_id][m] = max(0.0, gross[team_id][m] - days)
    return gross


def absence_days(session: Session, teams: list[Team], base: date) -> dict[str, list[float]]:
    """Jours ouvrés d'absence des membres de chaque équipe, mois par mois (0.1.8). Un mois
    ajusté à la main (congés, renfort) garde sa valeur : l'ajustement en tient déjà compte."""
    out = {str(t.id): [0.0] * HORIZON for t in teams}
    if not teams:
        return out
    end = add_months(base, HORIZON) - timedelta(days=1)
    rows = session.execute(
        select(TeamMember.team_id, Absence)
        .join(Absence, Absence.user_id == TeamMember.user_id)
        .where(
            TeamMember.team_id.in_([t.id for t in teams]),
            Absence.tenant_id == teams[0].tenant_id,
            Absence.end_date >= base,
            Absence.start_date <= end,
        )
    )
    for team_id, absence in rows:
        weight = 0.5 if absence.half_day else 1.0
        for day in business_days(max(absence.start_date, base), min(absence.end_date, end)):
            out[str(team_id)][month_index(day, base)] += weight
    return out


def people_months(session: Session, teams: list[Team], base: date) -> dict[str, list[float]]:
    """Capacité brute calculée depuis les membres (N1), pour les équipes réglées ainsi et qui ont
    des membres : jours ouvrés du mois hors fériés, moins les absences de chacun, à sa quotité.
    Les autres équipes n'y figurent pas : leur forfait s'applique."""
    chosen = [t for t in teams if t.capacity_source == "people"]
    if not chosen:
        return {}
    members = session.execute(
        select(TeamMember.team_id, TeamMember.user_id, TeamMember.allocation_pct).where(
            TeamMember.team_id.in_([t.id for t in chosen])
        )
    ).all()
    if not members:
        return {}
    end = add_months(base, HORIZON) - timedelta(days=1)
    off: dict[uuid.UUID, list[float]] = {}
    for absence in session.scalars(
        select(Absence).where(
            Absence.tenant_id == chosen[0].tenant_id,
            Absence.user_id.in_({m.user_id for m in members}),
            Absence.end_date >= base,
            Absence.start_date <= end,
        )
    ):
        months = off.setdefault(absence.user_id, [0.0] * HORIZON)
        weight = 0.5 if absence.half_day else 1.0
        for day in business_days(max(absence.start_date, base), min(absence.end_date, end)):
            months[month_index(day, base)] += weight
    open_days = [
        len(business_days(add_months(base, k), add_months(base, k + 1) - timedelta(days=1)))
        for k in range(HORIZON)
    ]
    out: dict[str, list[float]] = {}
    for m in members:
        share = max(0, min(m.allocation_pct or 0, 100)) / 100
        away = off.get(m.user_id, [0.0] * HORIZON)
        months = out.setdefault(str(m.team_id), [0.0] * HORIZON)
        for k in range(HORIZON):
            months[k] += max(0.0, open_days[k] - away[k]) * share
    return {t: [round(v, 1) for v in months] for t, months in out.items()}


def usual_gross(session: Session, team: Team, month: date) -> float:
    """Capacité brute d'un mois avant tout ajustement à la main : le forfait, ou le calcul
    depuis les membres pour une équipe réglée ainsi (N1)."""
    if team.capacity_source == "people":
        months = people_months(session, [team], month)
        if str(team.id) in months:
            return months[str(team.id)][0]
    return float(team.monthly_capacity_days)


def net_capacity(team: Team, gross: float) -> float:
    """Capacité brute moins la réserve, moins l'activité récurrente (E11), jamais négative."""
    net = gross * (1 - (team.reserve_pct or 0) / 100) - (team.recurring_days or 0)
    return max(net, 0.0)


def capacities(
    session: Session, tenant_id, base: date
) -> tuple[dict[str, list[float]], list[Team]]:
    """Capacité nette de chaque équipe, mois par mois : réserve déduite, puis l'activité
    récurrente (E11)."""
    teams = list(
        session.scalars(select(Team).where(Team.tenant_id == tenant_id).order_by(Team.name))
    )
    gross = gross_months(session, teams, base)
    cap = {str(t.id): [net_capacity(t, g) for g in gross[str(t.id)]] for t in teams}
    return cap, teams


def task_profile(project: Project, base: date, today: date, anchor: int) -> dict[str, list[float]]:
    profile: dict[str, list[float]] = {}
    for task in project.tasks:
        if task.kind != TaskKind.task or task.team_id is None or task.vendor:
            continue
        if (task.progress or 0) >= 100:
            continue
        effort = (
            task.effort
            if task.effort is not None
            else count_working_days(task.start_date, task.end_date)
        )
        left = effort * (1 - (task.progress or 0) / 100)
        days = business_days(max(task.start_date, today), max(task.end_date, today)) or [today]
        months = profile.setdefault(str(task.team_id), [])
        for day in days:
            k = month_index(day, base) - anchor
            if k < 0:
                continue
            months.extend([0.0] * (k + 1 - len(months)))
            months[k] += left / len(days)
    return profile


def load_rows(session: Session, tenant_id) -> dict[uuid.UUID, list[LoadProfile]]:
    """Profils de charge de toute l'organisation en une requête, rangés par projet (rc.18)."""
    out: dict[uuid.UUID, list[LoadProfile]] = {}
    for row in session.scalars(select(LoadProfile).where(LoadProfile.tenant_id == tenant_id)):
        out.setdefault(row.project_id, []).append(row)
    return out


def load_profile(
    session: Session, project: Project, base: date, anchor: int, rows: list | None = None
):
    """Charge par équipe et par mois d'un projet suivi en global. `rows` : ses profils déjà lus
    (`load_rows`) ; sinon on les lit. Une case (projet, équipe, mois) est unique : l'ordre des
    lignes ne change pas le résultat."""
    profile: dict[str, list[float]] = {}
    if rows is None:
        rows = session.scalars(select(LoadProfile).where(LoadProfile.project_id == project.id))
    for row in rows:
        k = month_index(row.month, base) - anchor
        if k < 0 or month_index(row.month, base) < 0:
            continue
        months = profile.setdefault(str(row.team_id), [])
        months.extend([0.0] * (k + 1 - len(months)))
        months[k] += row.days
    return profile


def leaves(project: Project) -> list[Project]:
    kids = sorted(project.children, key=lambda p: p.name)
    return [leaf for c in kids for leaf in leaves(c)] if kids else [project] * project.is_leaf


def protected(project: Project) -> bool:
    return any(m.protected and not m.done for m in project.milestones)


def build(
    session: Session,
    tenant_id,
    today: date,
    scenario: PeakScenario | None,
    tree: list[Project] | None = None,
):
    """Projets de premier niveau dans l'ordre du scénario, et leurs feuilles pour le moteur.

    `tree` : tous les projets de l'organisation déjà lus (`api.load_tree`) ; on n'en relit alors
    que l'ordre, sans recharger chaque projet et ses tâches (rc.18)."""
    base = month_start(today)
    order = (
        select(Project.id if tree is not None else Project)
        .where(Project.tenant_id == tenant_id, Project.parent_id.is_(None))
        .order_by(Project.rank.nulls_last(), Project.name)
    )
    if tree is not None:
        by_id = {p.id: p for p in tree}
        tops = [by_id[i] for i in session.scalars(order) if i in by_id]
    else:
        tops = list(session.scalars(order))
    if scenario and scenario.order:
        position = {pid: i for i, pid in enumerate(scenario.order)}
        tops.sort(key=lambda p: position.get(p.id, len(position) + (p.rank or 999)))
    actions = scenario_actions(scenario)

    out: list[Leaf] = []
    loads = load_rows(session, tenant_id)
    for top in tops:
        action = actions.get(top.id)
        for project in leaves(top):
            if project.start_date is None or project.end_date is None:
                continue
            start = month_index(project.start_date, base)
            end = month_index(project.end_date, base)
            started = project.start_date <= today
            anchor = 0 if started else start
            # Un projet Scrum se charge par mois et par équipe (son équipe dédiée), pas par
            # tâches du planning, qui n'en porte plus (lot CD)
            if project.has_plan and getattr(project.method, "value", None) != "scrum":
                profile = task_profile(project, base, today, anchor)
            else:
                profile = load_profile(session, project, base, anchor, loads.get(project.id, []))
            state = STATUS[project.status]
            resume = month_index(project.suspended_until, base) if project.suspended_until else None
            slow = 1.0
            if action:
                if action.action == "suspend":
                    state = "suspended"
                    resume = month_index(action.until, base) if action.until else None
                elif action.action == "stop":
                    state = "stopped"
                elif action.action == "resume":
                    state, resume = "active", None
                elif action.action == "slow":
                    slow = 0.5
            item = Item(
                id=str(project.id),
                anchor=anchor,
                start=start,
                end=end,
                profile=profile,
                started=started,
                protected=protected(project) and state == "active",
                status=state,
                resume=resume,
                slow=slow,
            )
            budget = float(project.budget_planned or 0) * (1 - (project.progress or 0) / 100)
            out.append(Leaf(project, top, item, budget))
    link_dependencies(session, tenant_id, out)
    return tops, out, base


def link_dependencies(session: Session, tenant_id, leaves_: list[Leaf]) -> None:
    """Fin → début entre projets : chaque feuille attend les feuilles de ses prédécesseurs.

    Une dépendance posée sur un programme vaut pour tous ses sous-projets, des deux côtés."""
    deps = list(
        session.scalars(select(ProjectDependency).where(ProjectDependency.tenant_id == tenant_id))
    )
    if not deps:
        return
    after: dict[uuid.UUID, set[uuid.UUID]] = {}
    for d in deps:
        after.setdefault(d.successor_id, set()).add(d.predecessor_id)
    for leaf in leaves_:
        preds: set[str] = set()
        node: Project | None = leaf.project
        while node is not None:
            for pid in after.get(node.id, ()):
                predecessor = session.get(Project, pid)
                if predecessor is not None:
                    preds |= {str(p.id) for p in leaves(predecessor)}
            node = session.get(Project, node.parent_id) if node.parent_id else None
        preds.discard(str(leaf.project.id))
        leaf.item.after = sorted(preds)


def add_extras(leaves_: list[Leaf], scenario: PeakScenario | None, base: date, tops: list):
    """Projets hypothétiques insérés dans le scénario, juste avant le projet du rang demandé."""
    items = [leaf.item for leaf in leaves_]
    if not scenario or not scenario.extras:
        return items
    for extra in sorted(scenario.extras, key=lambda e: e.rank):
        start = month_index(extra.start or add_months(base, 1), base)
        item = Item(
            id=f"extra:{extra.key}",
            anchor=start,
            start=start,
            end=start + extra.months - 1,
            profile={str(extra.team_id): [extra.days_per_month] * extra.months},
        )
        target = tops[extra.rank - 1].id if extra.rank <= len(tops) else None
        first = next(
            (leaf.item for leaf in leaves_ if target is not None and leaf.top.id == target), None
        )
        items.insert(items.index(first) if first in items else len(items), item)
    return items


def apply_boosts(cap: dict[str, list[float]], boosts, base: date) -> dict[str, list[float]]:
    """Capacité nette augmentée des renforts du scénario (sans réserve : ils sont là pour les
    projets). Un renfort hors horizon ou sur une équipe inconnue est ignoré."""
    out = {t: list(v) for t, v in cap.items()}
    for b in boosts or []:
        team = str(b.team_id)
        if team not in out:
            continue
        first = month_index(month_start(b.start), base)
        for k in range(b.months):
            m = first + k
            if 0 <= m < len(out[team]):
                out[team][m] += b.days_per_month
    return out


def simulate(
    session: Session,
    tenant_id,
    today: date,
    scenario: PeakScenario | None,
    tree: list[Project] | None = None,
):
    tops, leaves_, base = build(session, tenant_id, today, scenario, tree)
    cap, teams = capacities(session, tenant_id, base)
    if scenario and scenario.boosts:
        cap = apply_boosts(cap, scenario.boosts, base)
    items = add_extras(leaves_, scenario, base, tops)
    return run(items, cap), tops, leaves_, teams, base


# --- Restitution ---


def to_dates(leaf: Leaf, result: Result, base: date) -> tuple[date | None, date | None]:
    placement = result.placements[leaf.item.id]
    if placement.start is None or placement.end is None:
        return None, None
    project = leaf.project
    start = add_months(project.start_date, placement.start - leaf.item.start)
    end = add_months(project.end_date, placement.end - leaf.item.end)
    return start, max(start, end)


def budget_by_year(leaf: Leaf, result: Result, base: date) -> dict[str, float]:
    placement = result.placements[leaf.item.id]
    if placement.state in ("stopped", "suspended", "unplannable", "done") or not leaf.budget_left:
        return {}
    return spread(placement, leaf.budget_left, base)


def _h(template: str, **values) -> str:
    """Un texte d'hypothèse dans la langue de l'écran (en-tête `X-Setline-Lang`, N30)."""
    from app.core.i18n import lang_of, t

    return t(lang_of(), template, **values)


def hypotheses(
    leaves_: list[Leaf],
    teams: list[Team],
    adjusted: dict[str, dict],
    hidden: int,
) -> tuple[list[dict], dict]:
    """Ce que le calcul suppose, dit en clair, et sa couverture (étape 3 de l'ambition de
    design : chaque chiffre de Peak vient avec ses hypothèses). Fonction pure."""
    out: list[dict] = []
    names = {str(t.id): t.name for t in teams}
    touched = sorted(names[t] for t, months in adjusted.items() if months and t in names)
    months = sum(len(m) for m in adjusted.values())
    if touched:
        out.append(
            {
                "key": "capacity",
                "text": _h(
                    "Capacité ajustée sur {months} mois (congés, renforts) : {teams} ; les "
                    "autres mois gardent la capacité habituelle.",
                    months=months,
                    teams=", ".join(touched),
                ),
            }
        )
    else:
        out.append(
            {
                "key": "capacity",
                "text": _h("Capacité identique chaque mois : aucun congé ni renfort saisi."),
                "warn": True,
            }
        )
    reserves = sorted({t.reserve_pct or 0 for t in teams})
    if reserves:
        label = (
            f"{reserves[0]} %"
            if len(reserves) == 1
            else _h("de {a} à {b} % selon l'équipe", a=reserves[0], b=reserves[-1])
        )
        out.append(
            {
                "key": "reserve",
                "text": _h("Réserve pour l'activité courante déduite : {label}.", label=label),
            }
        )
    recurring = sorted(f"{t.name} {t.recurring_days} jours" for t in teams if t.recurring_days)
    if recurring:
        out.append(
            {
                "key": "recurring",
                "text": _h(
                    "Maintenance et demandes récurrentes déduites chaque mois : {teams}.",
                    teams=", ".join(recurring),
                ),
            }
        )
    active = [x for x in leaves_ if x.item.status not in ("done", "stopped")]
    linked = sum(1 for x in active if x.item.after)
    out.append(
        {
            "key": "dependencies",
            "text": _h(
                "{n} projet(s) attendent la fin d'un autre (dépendances entre projets).", n=linked
            )
            if linked
            else _h(
                "Aucune dépendance entre projets déclarée : seuls les liens entre tâches comptent."
            ),
        }
    )
    without = [x for x in active if not any(v for m in x.item.profile.values() for v in m)]
    if without:
        out.append(
            {
                "key": "no_load",
                "text": _h(
                    "{n} projet(s) sans charge déclarée : ils gardent leurs dates et ne "
                    "consomment pas de capacité.",
                    n=len(without),
                ),
                "warn": True,
            }
        )
    out.append(
        {
            "key": "vendors",
            "text": _h(
                "Les tâches confiées à un prestataire ne consomment pas la capacité interne."
            ),
        }
    )
    if hidden:
        out.append(
            {
                "key": "hidden",
                "text": _h(
                    "{n} projet(s) non visibles pour vous pèsent sur la capacité, sans que "
                    "leurs dates soient montrées.",
                    n=hidden,
                ),
            }
        )
    out.append(
        {
            "key": "budget",
            "text": _h(
                "Budget restant réparti par exercice au prorata de la charge placée ; sans "
                "charge, à parts égales sur la durée."
            ),
        }
    )
    return out, of_leaves(active, without, hidden)


def adjusted_months(session: Session, tenant_id, base: date) -> dict[str, dict[str, dict]]:
    """Mois ajustés (congés, renforts) de chaque équipe, à partir du mois `base`."""
    out: dict[str, dict[str, dict]] = {}
    for row in session.scalars(
        select(TeamCapacity).where(TeamCapacity.tenant_id == tenant_id, TeamCapacity.month >= base)
    ):
        out.setdefault(str(row.team_id), {})[row.month.isoformat()] = {
            "days": row.days,
            "note": row.note,
            "by": row.updated_by,
        }
    return out


def decision_context(session: Session, tenant_id, result: Result, leaves_, teams, base) -> dict:
    """Ce qui était connu au moment d'une décision (étape 4, décision rejouable) : conflits,
    hypothèses, couverture. Des identifiants, jamais des noms de projets : à la relecture, les
    noms viennent des droits du jour."""
    names = {str(t.id): t.name for t in teams}
    assumed, coverage = hypotheses(leaves_, teams, adjusted_months(session, tenant_id, base), 0)
    return {
        "date": base.isoformat(),
        "conflicts": [
            {
                "team": names.get(c.team, c.team),
                "month": add_months(base, c.month).isoformat(),
                "overflow": round(c.overflow, 1),
                "projects": c.projects,
            }
            for c in result.conflicts
        ],
        "unplannable": sum(1 for p in result.placements.values() if p.state == "unplannable"),
        "hypotheses": assumed,
        "coverage": coverage,
    }


def snapshot(result: Result, tops, leaves_: list[Leaf], base: date) -> dict:
    """Contenu figé d'une Baseline : dates, rang, état et budget par exercice de chaque projet."""
    projects = {}
    for leaf in leaves_:
        start, end = to_dates(leaf, result, base)
        projects[str(leaf.project.id)] = {
            "start": start.isoformat() if start else None,
            "end": end.isoformat() if end else None,
            "state": result.placements[leaf.item.id].state,
            "budget": budget_by_year(leaf, result, base),
        }
    ranks = {str(t.id): i for i, t in enumerate(tops, start=1)}
    return {"projects": projects, "ranks": ranks}


def latest_baseline(session: Session, tenant_id) -> Baseline | None:
    return session.scalars(
        select(Baseline).where(Baseline.tenant_id == tenant_id).order_by(Baseline.created_at.desc())
    ).first()


def can_simulate(ctx: Context) -> bool:
    return ctx.actor.is_member and any(LEVEL[g.role] >= LEVEL[Role.pilot] for g in ctx.actor.grants)


def leads_a_team(ctx: Context) -> bool:
    return ctx.actor.is_member and (
        ctx.session.scalar(
            select(TeamMember.team_id)
            .join(Team, Team.id == TeamMember.team_id)
            .where(
                Team.tenant_id == ctx.tenant.id,
                TeamMember.user_id == ctx.user.id,
                TeamMember.lead.is_(True),
            )
            .limit(1)
        )
        is not None
    )


def led_team_ids(ctx: Context) -> set[uuid.UUID]:
    """Équipes dont la personne est responsable (D3) ; vide pour un invité ou un prestataire."""
    if not ctx.actor.is_member:
        return set()
    return set(
        ctx.session.scalars(
            select(TeamMember.team_id)
            .join(Team, Team.id == TeamMember.team_id)
            .where(
                Team.tenant_id == ctx.tenant.id,
                TeamMember.user_id == ctx.user.id,
                TeamMember.lead.is_(True),
            )
        )
    )


def can_read_peak(ctx: Context) -> bool:
    """Lire Arbitrage et y simuler (rien n'est écrit) : les pilotes, et le responsable d'une
    équipe (E12), qui y voit la charge de son équipe face au plan. Les projets qu'il ne lit pas
    restent « non visibles », les montants n'apparaissent que s'il les lit tous."""
    return can_simulate(ctx) or leads_a_team(ctx)


def can_validate(ctx: Context) -> bool:
    return ctx.actor.is_member and any(
        g.scope == Scope.tenant and LEVEL[g.role] >= LEVEL[Role.pilot] for g in ctx.actor.grants
    )


def view(ctx: Context, scenario: PeakScenario | None) -> PeakView:
    session = ctx.session
    from app.portfolio.api import load_tree

    # Arbre lu d'un coup (0.1.15, etudes/performances.md) : sans lui, chaque projet relisait ses
    # enfants à part (82 requêtes pour la Commune, la page la plus lente sous charge)
    tree = load_tree(session, ctx.tenant.id)
    result, tops, leaves_, teams, base = simulate(session, ctx.tenant.id, ctx.today, scenario, tree)
    baseline = latest_baseline(session, ctx.tenant.id)
    frozen = (baseline.content or {}).get("projects", {}) if baseline else {}
    names = {str(t.id): t.name for t in teams}
    amounts = all(ctx.access(leaf.project.id).can_see_amounts for leaf in leaves_)

    by_top: dict[uuid.UUID, list[Leaf]] = {}
    for leaf in leaves_:
        by_top.setdefault(leaf.top.id, []).append(leaf)

    top_of = {leaf.item.id: leaf.top for leaf in leaves_}

    def label(project: Project) -> str:
        return project.name if ctx.access(project.id).can_read else hidden_name(ctx, project.id)

    rows = []
    shifted = delay = gain = 0
    budget_now: dict[str, float] = {}
    budget_then: dict[str, float] = {}
    for rank, top in enumerate(tops, start=1):
        group = by_top.get(top.id, [])
        access = ctx.access(top.id)
        visible = access.can_read
        starts, ends, b_starts, b_ends, states = [], [], [], [], []
        until: int | None = None
        beyond = 0.0
        for leaf in group:
            s, e = to_dates(leaf, result, base)
            starts += [s] if s else []
            ends += [e] if e else []
            placement = result.placements[leaf.item.id]
            states.append(placement.state)
            if placement.state == "unplannable":
                last, left = overflow(leaf.item, placement)
                until = max([m for m in (until, last) if m is not None], default=None)
                beyond += left
            ref = frozen.get(str(leaf.project.id))
            if ref:
                b_starts += [date.fromisoformat(ref["start"])] if ref.get("start") else []
                b_ends += [date.fromisoformat(ref["end"])] if ref.get("end") else []
                for year, amount in (ref.get("budget") or {}).items():
                    budget_then[year] = budget_then.get(year, 0.0) + amount
            for year, amount in budget_by_year(leaf, result, base).items():
                budget_now[year] = budget_now.get(year, 0.0) + amount
        end, b_end = (max(ends) if ends else None), (max(b_ends) if b_ends else None)
        weeks = round((end - b_end).days / 7) if end and b_end else None
        if weeks:
            shifted += 1
            delay += max(weeks, 0)
            gain += max(-weeks, 0)
        order = ["unplannable", "suspended", "stopped", "protected", "planned", "done"]
        state = min(states, key=order.index) if states else "planned"
        if not visible:
            # Projet non visible : il garde son rang et pèse sur la capacité (les conflits
            # qu'il provoque restent lisibles chez les autres), mais rien de ses dates
            hidden = True
        else:
            hidden = False
        from app.portfolio.api import milestone_at_risk

        rows.append(
            {
                "id": top.id,
                "rank": rank,
                "name": top.name if visible else hidden_name(ctx, top.id),
                "code": top.code if visible else None,
                "masked": not visible,
                "kind": ProjectKind.project if hidden else top.kind,
                "children": 0 if hidden or not top.children else len(group),
                "status": ProjectStatus.active if hidden else top.status,
                "suspended_until": None if hidden else top.suspended_until,
                "planned_start": None
                if hidden
                else min((leaf.project.start_date for leaf in group), default=None),
                "planned_end": None
                if hidden
                else max((leaf.project.end_date for leaf in group), default=None),
                "start": None if hidden else (min(starts) if starts else None),
                "end": None if hidden else end,
                "baseline_start": None if hidden else (min(b_starts) if b_starts else None),
                "baseline_end": None if hidden else b_end,
                "delta_weeks": None if hidden else weeks,
                "state": "planned" if hidden else state,
                "protected": not hidden and any(leaf.item.protected for leaf in group),
                #: Jalon protégé prévu après sa date due : « à l'heure » sur le plan validé ne le
                #: dit pas (audit DSI, C6)
                "protected_risk": not hidden
                and any(milestone_at_risk(leaf.project) for leaf in group),
                "no_load": all(not leaf.item.profile for leaf in group),
                #: Non planifiable : dernier mois où il consomme, j/h restant hors horizon
                "placed_until": None
                if hidden or until is None
                else add_months(base, until).isoformat(),
                "beyond_days": None if hidden or state != "unplannable" else round(beyond),
                #: Projets (de premier niveau) dont celui-ci attend la fin
                "after": []
                if hidden
                else [
                    {"id": t.id, "name": label(t)}
                    for t in sorted(
                        {
                            top_of[p]
                            for leaf in group
                            for p in leaf.item.after
                            if p in top_of and top_of[p].id != top.id
                        },
                        key=lambda t: t.name,
                    )
                ],
            }
        )

    extras = []
    # Budget des demandes simulées (P14) : compté dans le scénario, et dit à part
    budget_extras: dict[str, float] = {}
    for extra in scenario.extras if scenario else []:
        for year, amount in extra_budget_by_year(extra, result, base).items():
            budget_extras[year] = budget_extras.get(year, 0.0) + amount
            budget_now[year] = budget_now.get(year, 0.0) + amount
    if scenario:
        for extra in scenario.extras:
            placement = result.placements.get(f"extra:{extra.key}")
            if placement:
                extras.append(
                    {
                        "key": extra.key,
                        "state": placement.state,
                        "start": add_months(base, placement.start)
                        if placement.start is not None
                        else None,
                        "end": add_months(base, placement.end)
                        if placement.end is not None
                        else None,
                    }
                )

    gross = gross_months(session, teams, base)
    adjusted = adjusted_months(session, ctx.tenant.id, base)
    # Capacité habituelle (sans ajustement à la main) : le forfait ou le calcul par personnes (N1)
    people = people_months(session, teams, base)
    usual = {t.id: people.get(str(t.id), [float(t.monthly_capacity_days)])[0] for t in teams}
    months = [add_months(base, m) for m in range(HORIZON)]
    reasons = {
        "blocked": "ne peut pas démarrer : le projet dont il dépend n'a pas de fin dans l'horizon",
        "overlap": "déjà commencé (ou à dates protégées) avant la fin du projet dont il dépend",
        "cycle": "dépendances en boucle : la boucle est rompue dans l'ordre du rang",
    }
    issues, seen = [], set()
    for succ, pred, why in result.broken:
        if succ not in top_of or pred not in top_of:
            continue
        a, b = top_of[succ], top_of[pred]
        if (a.id, b.id, why) in seen or a.id == b.id:
            continue
        seen.add((a.id, b.id, why))
        issues.append({"project": label(a), "after": label(b), "reason": why, "text": reasons[why]})
    # Responsable d'équipe sans rôle de pilote (N22) : ses équipes en détail face au plan, les
    # autres réduites à leur total (une seule ligne, sans nom, sans conflit ni hypothèse)
    led = None if can_simulate(ctx) else led_team_ids(ctx)
    shown = teams if led is None else [t for t in teams if t.id in led]
    others = [] if led is None else [t for t in teams if t.id not in led]
    ids_shown = {str(t.id) for t in shown}
    conflicts = [c for c in result.conflicts if led is None or c.team in ids_shown]
    if led is not None:
        adjusted = {k: v for k, v in adjusted.items() if uuid.UUID(k) in led}
    assumed, coverage = hypotheses(leaves_, shown, adjusted, sum(1 for r in rows if r["masked"]))
    team_rows = [
        {
            "id": t.id,
            "name": t.name,
            "capacity": net_capacity(t, usual[t.id]),
            "recurring_days": t.recurring_days or 0,
            "gross": usual[t.id],
            "reserve_pct": t.reserve_pct,
            "load": [round(v, 1) for v in result.load.get(str(t.id), [])],
            # Mois par mois (congés, renforts) : brute, nette, et le motif d'un mois ajusté
            "months_gross": gross[str(t.id)],
            "months_capacity": [round(v, 1) for v in result.capacity.get(str(t.id), [])],
            "adjusted": adjusted.get(str(t.id), {}),
        }
        for t in shown
    ]
    if others:

        def total(values: dict[str, list[float]]) -> list[float]:
            return [
                round(sum((values.get(str(t.id)) or [0.0] * HORIZON)[m] for t in others), 1)
                for m in range(HORIZON)
            ]

        team_rows.append(
            {
                "id": "others",
                "name": "Autres équipes",
                #: Nombre d'équipes cumulées : ni nom, ni réserve, ni mois ajusté
                "aggregate": len(others),
                "capacity": round(sum(net_capacity(t, usual[t.id]) for t in others), 1),
                "recurring_days": 0,
                "gross": round(sum(usual[t.id] for t in others), 1),
                "reserve_pct": 0,
                "load": total(result.load),
                "months_gross": total(gross),
                "months_capacity": total(result.capacity),
                "adjusted": {},
            }
        )
    return PeakView(
        dependencies=issues,
        hypotheses=assumed,
        coverage=with_extras(coverage, scenario.extras if scenario else [], amounts),
        months=[m.isoformat() for m in months],
        teams=team_rows,
        projects=rows,
        extras=extras,
        conflicts=[
            {
                "team": names.get(c.team, c.team),
                "month": months[c.month].isoformat(),
                "overflow": round(c.overflow, 1),
                "projects": [
                    next(
                        (
                            leaf.project.name
                            if ctx.access(leaf.project.id).can_read
                            else hidden_name(ctx, leaf.project.id)
                            for leaf in leaves_
                            if leaf.item.id == pid
                        ),
                        pid,
                    )
                    for pid in c.projects
                ],
                # Identifiants alignés sur les noms, pour rapprocher un conflit d'une alerte
                # (atelier) : vides pour un projet non visible, qui n'est jamais désigné
                "project_ids": [pid if _readable_id(ctx, pid) else None for pid in c.projects],
            }
            for c in conflicts
        ],
        summary={
            "shifted": shifted,
            "delay_weeks": delay,
            "gain_weeks": gain,
            "conflicts": len(conflicts),
            # Projets et demandes insérées : le compteur dit tout ce qui ne tient pas (FUN-005)
            "unplannable": sum(1 for r in rows if r["state"] == "unplannable")
            + sum(1 for e in extras if e["state"] == "unplannable"),
            "unplannable_extras": sum(1 for e in extras if e["state"] == "unplannable"),
            # Renforts du scénario : j/h ajoutés et coût (s'il est chiffré et visible)
            "boost_days": round(
                sum(b.months * b.days_per_month for b in (scenario.boosts if scenario else [])),
                1,
            ),
            "boost_cost": round(
                sum(
                    b.months * b.days_per_month * b.daily_rate
                    for b in (scenario.boosts if scenario else [])
                    if b.daily_rate
                ),
                2,
            )
            if amounts and scenario and any(b.daily_rate for b in scenario.boosts)
            else None,
        },
        budget=[
            {
                "year": year,
                "baseline": round(budget_then.get(year, 0.0)),
                "scenario": round(budget_now.get(year, 0.0)),
                "extras": round(budget_extras.get(year, 0.0)),
            }
            for year in sorted(set(budget_now) | set(budget_then))
        ]
        if amounts
        else None,
        baseline={
            "created_at": baseline.created_at,
            "author": baseline.author,
            "reason": baseline.reason,
        }
        if baseline
        else None,
        can_simulate=can_simulate(ctx),
        can_validate=can_validate(ctx),
    )


def _readable_id(ctx: Context, pid: str) -> bool:
    try:
        return ctx.access(uuid.UUID(pid)).can_read
    except ValueError:  # projet inséré d'un scénario (« extra:… »)
        return False


# --- Routes ---


def _require_read(ctx: Context) -> None:
    if not can_read_peak(ctx):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "L’arbitrage est réservé à qui pilote un portefeuille ou l’organisation, "
            "ou mène une équipe",
        )


def _require_simulate(ctx: Context) -> None:
    if not can_simulate(ctx):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "L’arbitrage est réservé à qui pilote un portefeuille ou l’organisation",
        )


@router.get("", response_model=PeakView)
def read_peak(ctx: Ctx) -> PeakView:
    _require_read(ctx)
    return view(ctx, None)


@router.post("/simulate", response_model=PeakView)
def simulate_scenario(body: PeakScenario, ctx: Ctx) -> PeakView:
    _require_read(ctx)
    return view(ctx, body)


@router.post("/validate", response_model=PeakView)
def validate(body: PeakValidate, ctx: Ctx) -> PeakView:
    """Applique le scénario (rangs, suspensions, arrêts) et fige le résultat en Baseline."""
    if not can_validate(ctx):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Valider un arbitrage est réservé aux pilotes de toute l'organisation",
        )
    session = ctx.session
    lock_ranking(session, ctx.tenant.id)
    if body.extras:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Créez d'abord les projets insérés (Nouveau projet), puis validez l'arbitrage",
        )
    if any(a.action == "slow" for a in body.actions.values()):
        # Arbitrage du 29 octobre (A1) : le ralentissement n'existe qu'en simulation ; rien sur
        # le projet ne le porterait, le valider laisserait croire à un rythme enregistré.
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Le ralentissement est une simulation : décalez les dates du projet ou suspendez-le, "
            "puis validez l'arbitrage",
        )
    if body.boosts:
        # Un renfort validé s'inscrit dans la capacité des mois concernés (brute : la réserve
        # s'appliquant à la capacité brute, on l'en tient compte pour garder le même calcul)
        apply_boosts_to_capacity(ctx, body.boosts)
    tops, _, _ = build(session, ctx.tenant.id, ctx.today, body)
    changes = []
    for rank, top in enumerate(tops, start=1):
        if top.rank != rank:
            changes.append(f"{top.name} : rang {top.rank} → {rank}")
            top.rank = rank
        action = scenario_actions(body).get(top.id)
        if not action:
            continue
        targets = [top, *leaves(top)] if top.children else [top]
        for project in targets:
            if action.action == "suspend":
                project.status, project.suspended_until = ProjectStatus.suspended, action.until
            elif action.action == "stop":
                project.status, project.suspended_until = ProjectStatus.stopped, None
            elif action.action == "resume":
                project.status, project.suspended_until = ProjectStatus.active, None
        label = {"suspend": "suspendu", "stop": "arrêté", "resume": "repris", "slow": "ralenti"}
        changes.append(f"{top.name} : {label[action.action]}")
    session.flush()
    result, tops, leaves_, teams, base = simulate(session, ctx.tenant.id, ctx.today, None)
    # Un projet en préparation que l'arbitrage validé planifie est lancé (rc.27, option B)
    # (porte de conformité bloquante, 0.5.3 : il reste en préparation, et la décision le dit)
    from app.projects.lifecycle import launch_or_hold

    held = []
    for leaf in leaves_:
        placed = result.placements.get(str(leaf.project.id))
        if not (placed and placed.state in PLACED):
            continue
        for project in dict.fromkeys([leaf.top, leaf.project]):
            if project.status == ProjectStatus.draft:
                done = launch_or_hold(ctx, project, "l'arbitrage validé")
                changes.append(f"{project.name} : {'lancé' if done else 'non lancé : conformité'}")
                held += [] if done else [project.name]
    content = snapshot(result, tops, leaves_, base)
    content["held_by_compliance"] = held
    # Décision rejouable : ce qui était connu, et ce qui a été choisi parmi quoi
    content["context"] = decision_context(session, ctx.tenant.id, result, leaves_, teams, base)
    content["decision"] = {
        "name": (body.name or "").strip() or None,
        "scenario": body.model_dump(mode="json", include={"order", "actions", "extras", "boosts"}),
        "options": [o.model_dump() for o in body.options],
    }
    session.add(
        Baseline(
            tenant_id=ctx.tenant.id,
            created_at=next_baseline_time(session, ctx.tenant.id),
            author=ctx.user.name,
            user_id=ctx.user.id,
            reason=(body.reason or "").strip() or None,
            content=content,
        )
    )
    summary = "Arbitrage validé"
    if body.reason:
        summary += f" : {body.reason.strip()}"
    ctx.log("peak", summary, after={"changes": changes})
    session.flush()
    ctx.reset()
    return view(ctx, None)


def next_baseline_time(session: Session, tenant_id) -> datetime:
    """Horodatage strictement postérieur au dernier arbitrage de l'organisation.

    La relecture d'une décision compte les arbitrages « validés depuis » par cet ordre : deux
    validations dans la même microseconde, ou une horloge recalée en arrière, ne le brouillent pas.
    """
    now = datetime.now(UTC)
    last = session.scalar(
        select(func.max(Baseline.created_at)).where(Baseline.tenant_id == tenant_id)
    )
    if last is None:
        return now
    if last.tzinfo is None:  # SQLite rend des dates sans fuseau
        last = last.replace(tzinfo=UTC)
    return max(now, last + timedelta(microseconds=1))


def initial_baseline(session: Session, tenant_id, today: date, author: str) -> None:
    """Première Baseline (jeu de démonstration, ou base qui n'en a pas encore)."""
    result, tops, leaves_, teams, base = simulate(session, tenant_id, today, None)
    content = snapshot(result, tops, leaves_, base)
    content["context"] = decision_context(session, tenant_id, result, leaves_, teams, base)
    session.add(
        Baseline(
            tenant_id=tenant_id,
            created_at=next_baseline_time(session, tenant_id),
            author=author,
            reason="Plan de référence initial",
            content=content,
        )
    )


# --- Capacité mois par mois (congés, renforts) ---


class CapacityIn(BaseModel):
    team_id: uuid.UUID
    month: date
    #: Capacité brute du mois, en jours ; vide : retour à la valeur habituelle de l'équipe
    days: int | None = Field(default=None, ge=0, le=10_000)
    note: str | None = Field(default=None, max_length=200)


@router.put("/capacity", status_code=204)
def set_capacity(body: CapacityIn, ctx: Ctx) -> None:
    """Ajuste la capacité d'une équipe pour un mois : réservé à qui valide l'arbitrage."""
    if not can_validate(ctx):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Ajuster la capacité d'un mois est réservé aux pilotes de toute l'organisation",
        )
    session = ctx.session
    team = session.get(Team, body.team_id)
    if team is None or team.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Équipe introuvable")
    month = month_start(body.month)
    if month < month_start(ctx.today):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Un mois passé ne se réajuste pas"
        )
    row = session.scalar(
        select(TeamCapacity).where(TeamCapacity.team_id == team.id, TeamCapacity.month == month)
    )
    label = f"{team.name}, {month.strftime('%m/%Y')}"
    usual = round(usual_gross(session, team, month))
    if body.days is None or body.days == usual:
        if row is not None:
            session.delete(row)
            ctx.log("peak", f"Capacité de {label} : retour à {usual} j")
    else:
        note = (body.note or "").strip() or None
        before = row.days if row else usual
        if row is None:
            row = TeamCapacity(tenant_id=ctx.tenant.id, team_id=team.id, month=month, days=0)
            session.add(row)
        row.days, row.note, row.updated_by = body.days, note, ctx.user.name
        ctx.log(
            "peak",
            f"Capacité de {label} : {before} → {body.days} j" + (f" ({note})" if note else ""),
        )
    session.commit()


# --- Contexte d'une décision (audit PC du 30 octobre, A02) ---

#: Au-delà, le lien est tronqué : une alerte ne désigne pas tout un portefeuille
CONTEXT_MAX = 50


class ContextProject(BaseModel):
    id: uuid.UUID
    name: str
    #: Projet de premier niveau (la ligne de Peak), s'il est lisible
    top_id: uuid.UUID | None
    #: Réévalué à l'ouverture : un jalon protégé dépasse toujours sa date due
    protected_risk: bool


class DecisionContextOut(BaseModel):
    projects: list[ContextProject]
    #: Projets du lien qui ne sont plus visibles, supprimés, d'une autre organisation ou
    #: illisibles : un seul compte, sans distinction, pour ne rien révéler
    missing: int
    today: date


@router.get("/context", response_model=DecisionContextOut)
def decision_context_projects(ctx: Ctx, ids: str = "") -> DecisionContextOut:
    """Projets d'un signal (Spot, tableau de bord), relus avec les droits de qui ouvre le lien.

    Le lien de l'atelier ne porte que des identifiants : il ne crée aucun droit. Un projet devenu
    invisible disparaît sans être nommé.
    """
    from app.portfolio.api import milestone_at_risk

    _require_simulate(ctx)
    tokens = [t for t in dict.fromkeys(ids.split(",")) if t.strip()][:CONTEXT_MAX]
    projects: list[ContextProject] = []
    missing = 0
    for token in tokens:
        try:
            pid = uuid.UUID(token.strip())
        except ValueError:
            missing += 1
            continue
        project = ctx.session.get(Project, pid) if ctx.access(pid).can_read else None
        if project is None or project.tenant_id != ctx.tenant.id:
            missing += 1
            continue
        top = project
        for _ in range(50):  # programme → projet → sous-projet : borné
            parent = ctx.session.get(Project, top.parent_id) if top.parent_id else None
            if parent is None:
                break
            top = parent
        projects.append(
            ContextProject(
                id=project.id,
                name=project.name,
                top_id=top.id if ctx.access(top.id).can_read else None,
                protected_risk=milestone_at_risk(project),
            )
        )
    return DecisionContextOut(projects=projects, missing=missing, today=ctx.today)


# --- Scénarios enregistrés (rouvrir, comparer) ---


class ScenarioIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    note: str | None = Field(default=None, max_length=1000)
    scenario: PeakScenario


class ScenarioOut(BaseModel):
    id: uuid.UUID
    name: str
    note: str | None
    author: str | None
    created_at: datetime
    scenario: PeakScenario
    can_delete: bool


def _scenario_out(ctx: Context, row: SavedScenario) -> ScenarioOut:
    return ScenarioOut(
        id=row.id,
        name=row.name,
        note=row.note,
        author=row.author,
        created_at=row.created_at,
        scenario=PeakScenario.model_validate(row.content or {}),
        can_delete=row.user_id == ctx.user.id or can_validate(ctx),
    )


@router.get("/scenarios", response_model=list[ScenarioOut])
def list_scenarios(ctx: Ctx) -> list[ScenarioOut]:
    """Scénarios gardés par les pilotes de l'organisation, du plus récent au plus ancien."""
    _require_simulate(ctx)
    rows = ctx.session.scalars(
        select(SavedScenario)
        .where(SavedScenario.tenant_id == ctx.tenant.id)
        .order_by(SavedScenario.created_at.desc())
    )
    return [_scenario_out(ctx, r) for r in rows]


@router.post("/scenarios", response_model=ScenarioOut, status_code=201)
def save_scenario(body: ScenarioIn, ctx: Ctx) -> ScenarioOut:
    """Garde un scénario sous un nom : rien ne change dans les projets."""
    _require_simulate(ctx)
    count = ctx.session.scalar(select(func.count()).where(SavedScenario.tenant_id == ctx.tenant.id))
    if (count or 0) >= 100:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "100 scénarios gardés au plus : supprimez les plus anciens"
        )
    row = SavedScenario(
        tenant_id=ctx.tenant.id,
        name=body.name.strip(),
        note=(body.note or "").strip() or None,
        author=ctx.user.name,
        user_id=ctx.user.id,
        content=body.scenario.model_dump(mode="json"),
    )
    ctx.session.add(row)
    ctx.log("peak", f"Scénario enregistré : {row.name}")
    ctx.session.flush()
    return _scenario_out(ctx, row)


@router.delete("/scenarios/{scenario_id}", status_code=204)
def delete_scenario(scenario_id: uuid.UUID, ctx: Ctx) -> None:
    """Son auteur, ou qui valide l'arbitrage."""
    _require_simulate(ctx)
    row = ctx.session.get(SavedScenario, scenario_id)
    if row is None or row.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scénario introuvable")
    if not (row.user_id == ctx.user.id or can_validate(ctx)):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Seul son auteur ou un pilote de l'organisation le supprime"
        )
    ctx.session.delete(row)
    ctx.log("peak", f"Scénario supprimé : {row.name}")
    ctx.session.commit()


def apply_boosts_to_capacity(ctx: Context, boosts) -> None:
    """Inscrit les renforts d'un scénario validé dans la capacité mois par mois des équipes."""
    session = ctx.session
    base = month_start(ctx.today)
    for b in boosts:
        team = session.get(Team, b.team_id)
        if team is None or team.tenant_id != ctx.tenant.id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Équipe du renfort inconnue")
        net_share = 1 - (team.reserve_pct or 0) / 100 or 1
        first = month_start(b.start)
        for k in range(b.months):
            month = add_months(first, k)
            if month < base:
                continue
            row = session.scalar(
                select(TeamCapacity).where(
                    TeamCapacity.team_id == team.id, TeamCapacity.month == month
                )
            )
            gross = row.days if row else round(usual_gross(session, team, month))
            extra = round(b.days_per_month / net_share)
            if row is None:
                row = TeamCapacity(tenant_id=ctx.tenant.id, team_id=team.id, month=month, days=0)
                session.add(row)
            row.days = gross + extra
            row.note = (b.label or "Renfort validé dans l’arbitrage")[:200]
            row.updated_by = ctx.user.name
        ctx.log(
            "peak",
            f"Renfort {team.name} : +{b.days_per_month:g} jours par mois pendant {b.months} mois",
        )
    session.flush()
