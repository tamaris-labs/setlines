"""Indicateurs du portefeuille : données de la carte (Carte) et tableau de bord par rôle.

Lot L6, cahier des charges section 6 et 8 ter. Les consolidations se font dans le navigateur
(module pur `frontend/src/lib/indicators.ts`) à partir des valeurs par projet données ici, déjà
filtrées par les droits : un projet invisible n'apparaît pas, un projet confidentiel vu d'en haut
n'apparaît que masqué (état et montants), les montants sont vides pour qui ne les voit pas.
"""

from __future__ import annotations

from datetime import UTC, date

from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.orm import lazyload, selectinload

from app.arbitrage.arbitrage import (
    add_months,
    can_simulate,
    latest_baseline,
    led_team_ids,
    month_start,
    simulate,
)
from app.core import links
from app.core.access import LEVEL
from app.core.auth import Context, Ctx, aware, org_today
from app.core.holidays import count_working_days
from app.models import (
    ActivityLog,
    LoadProfile,
    OrgUnit,
    Portfolio,
    Project,
    ProjectStatus,
    ProjectType,
    Role,
    Scope,
    TaskKind,
    Team,
    Theme,
    WeatherReport,
)
from app.portfolio.api import load_tree, milestone_at_risk, unread_leaves, visible_leaves
from app.portfolio.load import LoadFacts, _profiles, request_load  # noqa: F401 (réexporté)
from app.portfolio.portfolio_count import counted, tally
from app.projects.projection import OUTLOOK_HYPOTHESES
from app.risks.risk_matrix import SCALE, Placed, cells, worst
from app.schemas import DashboardOut, MapOut, RiskMatrixOut

SEA = {"rough": 2, "swell": 1}

router = APIRouter(prefix="/api", tags=["indicateurs"])


def _efforts(
    session,
    project: Project,
    today: date,
    profiles: dict | None = None,
    facts: LoadFacts | None = None,
) -> tuple[float, float]:
    """Charge totale et reste à faire (j/h) : tâches suivies en détail, ou profil de charge.
    `profiles` : profils de charge de l'organisation déjà lus (`_profiles`), sinon une requête.
    `facts` : charge calculée dans la base (`load_facts`), sans lire les tâches (#383)."""
    if facts is not None and project.id in facts.has_plan:
        return facts.total.get(project.id, 0.0), facts.left.get(project.id, 0.0)
    if facts is None and project.has_plan:
        total = left = 0.0
        for task in project.tasks:
            if task.kind != TaskKind.task or task.vendor:
                continue
            effort = task.effort
            if effort is None:
                effort = count_working_days(task.start_date, task.end_date)
            total += effort
            left += effort * (1 - (task.progress or 0) / 100)
        return total, left
    if profiles is not None:
        rows = [(month, days) for month, days, _ in profiles.get(project.id, ())]
    else:
        rows = session.execute(
            select(LoadProfile.month, LoadProfile.days).where(LoadProfile.project_id == project.id)
        ).all()
    total = sum(days for _, days in rows)
    left = sum(days for month, days in rows if month >= month_start(today))
    return total, left


def _main_team(session, project: Project, profiles: dict | None = None, children=None, facts=None):
    """Équipe qui porte le plus de charge : tâches suivies en détail, ou profil de charge ;
    pour un programme, la charge de tous ses sous-projets."""
    weight = _team_weights(session, project, profiles, children, facts)
    return max(weight, key=weight.get) if weight else None


def _team_weights(
    session, project: Project, profiles: dict | None = None, children=None, facts=None
) -> dict:
    weight: dict = {}
    kids = project.children if children is None else children.get(project.id, ())
    for child in kids:
        for team, w in _team_weights(session, child, profiles, children, facts).items():
            weight[team] = weight.get(team, 0.0) + w
    if facts is not None and project.id in facts.has_plan:
        for team, w in facts.teams.get(project.id, {}).items():
            weight[team] = weight.get(team, 0.0) + w
    elif facts is None and project.has_plan:
        for task in project.tasks:
            if task.kind != TaskKind.task or task.team_id is None:
                continue
            effort = task.effort
            if effort is None:
                effort = count_working_days(task.start_date, task.end_date)
            weight[task.team_id] = weight.get(task.team_id, 0.0) + effort
    else:
        if profiles is not None:
            rows = [(team, days) for _, days, team in profiles.get(project.id, ())]
        else:
            rows = session.execute(
                select(LoadProfile.team_id, LoadProfile.days).where(
                    LoadProfile.project_id == project.id
                )
            ).all()
        for team_id, days in rows:
            weight[team_id] = weight.get(team_id, 0.0) + float(days)
    return weight


def _children(projects: list[Project]) -> dict | None:
    """Enfants de chaque projet, rattachés en mémoire (B-24) ; l'ordre ne change pas les sommes."""
    by_id = {p.id for p in projects}
    out: dict = {}
    for p in projects:
        if p.parent_id in by_id:
            out.setdefault(p.parent_id, []).append(p)
    return out


def _last_updates(session, tenant_id, models: tuple = (ActivityLog, WeatherReport)) -> dict:
    out: dict = {}
    for model in models:
        rows = session.execute(
            select(model.project_id, func.max(model.created_at))
            .where(model.tenant_id == tenant_id, model.project_id.is_not(None))
            .group_by(model.project_id)
        ).all()
        for pid, moment in rows:
            if moment is not None and moment.tzinfo is None:
                moment = moment.replace(tzinfo=UTC)
            if pid not in out or (moment and moment > out[pid]):
                out[pid] = moment
    return out


def _merged(*maps: dict) -> dict:
    """La plus récente des dates de plusieurs `_last_updates`, comme un seul appel."""
    out: dict = {}
    for m in maps:
        for pid, moment in m.items():
            if pid not in out or (moment and moment > out[pid]):
                out[pid] = moment
    return out


def project_rows(ctx: Context) -> list[dict]:
    """Une ligne par projet visible (ou masqué), avec ses valeurs propres."""
    session, today = ctx.session, ctx.today
    baseline = latest_baseline(session, ctx.tenant.id)
    frozen = (baseline.content or {}).get("projects", {}) if baseline else {}
    updates = _last_updates(session, ctx.tenant.id)
    portfolios = {
        p.id: p
        for p in session.scalars(select(Portfolio).where(Portfolio.tenant_id == ctx.tenant.id))
    }
    # Capacité (B-24, rc.26) : tâches, thèmes et risques lus d'avance, enfants rattachés en
    # mémoire et profils de charge en une requête ; avant, une à deux requêtes par projet
    projects = list(
        session.scalars(
            select(Project)
            .where(Project.tenant_id == ctx.tenant.id)
            .options(
                lazyload(Project.tasks),  # la charge vient de `load_facts`, calculée dans la base
                # Ni liens du planning ni enfants relus : les enfants sont rattachés en
                # mémoire (`_children`), les liens ne servent pas ici (0.1.16)
                lazyload(Project.dependencies),
                lazyload(Project.children),
                selectinload(Project.themes),
                selectinload(Project.risks),
            )
        )
    )
    by_id = {p.id: p for p in projects}
    children = _children(projects)
    profiles, facts = request_load(session, ctx.tenant.id)
    rows = []
    for p in projects:
        access = ctx.access(p.id)
        if not (access.can_read or access.masked):
            continue
        masked = access.masked
        top = p
        while top.parent_id and top.parent_id in by_id:
            top = by_id[top.parent_id]
        pf = portfolios.get(p.portfolio_id)
        total, left = _efforts(session, p, today, profiles, facts)
        ref = frozen.get(str(p.id)) or {}
        ref_end = date.fromisoformat(ref["end"]) if ref.get("end") else None
        slip = (p.end_date - ref_end).days if p.end_date and ref_end else None
        delta = round(slip / 7) if slip is not None else None
        last = updates.get(p.id)
        amounts = access.can_see_amounts
        rows.append(
            {
                "id": p.id,
                "name": "Projet confidentiel" if masked else p.name,
                "code": None if masked else p.code,
                "masked": masked,
                "kind": p.kind,
                "parent_id": p.parent_id,
                "top_id": top.id,
                "rank": top.rank,
                "portfolio_id": p.portfolio_id,
                "org_unit_id": pf.org_unit_id if pf else None,
                "type_id": None if masked else p.type_id,
                "theme_ids": []
                if masked
                else [pt.theme_id for pt in sorted(p.themes, key=lambda t: not t.is_primary)],
                "status": p.status,
                "archived": p.archived_at is not None,
                # Ligne masquée : montants et charge pour les consolidations, rien d'individuel
                "weather": None if masked else p.weather,
                "progress": None if masked else p.progress or 0,
                "budget_planned": float(p.budget_planned or 0) if amounts else None,
                "budget_committed": float(p.budget_committed or 0) if amounts else None,
                "budget_spent": float(p.budget_spent or 0) if amounts else None,
                "effort_total": round(total, 1),
                "effort_left": round(left, 1),
                "delta_weeks": None if masked else delta,
                # Écart en jours (assistant par MCP, 0.3.4) ; hors du schéma de la carte
                "delta_days": None if masked else slip,
                "protected_risk": False if masked else facts.milestone_at_risk(p.id, p.end_date),
                # Pire criticité ouverte (0 : aucun risque ouvert) ; vide si on ne voit pas les
                # risques du projet (prestataire, ligne masquée) : la carte reste neutre
                "risk_max": worst(r.criticality for r in p.risks if not r.closed)
                if access.can_see_risks
                else None,
                # En jours du calendrier de l'organisation, pas en tranches de 24 h glissantes :
                # deux lectures à quelques secondes d'écart rendent le même nombre (12 novembre)
                "stale_days": None if masked or not last else (today - org_today(moment=last)).days,
                "start_date": None if masked else p.start_date,
                "end_date": None if masked else p.end_date,
                "has_plan": False if masked else p.id in facts.has_plan,
                "method": None if masked else p.method,
                "team_id": None if masked else _main_team(session, p, profiles, children, facts),
                "fiscal_year": None if masked or not pf else pf.fiscal_year,
            }
        )
    return rows


def rows_at(ctx: Context, when: date) -> list[dict]:
    """Projets visibles tels qu'ils étaient à une date (lot CM, curseur temporel).

    Les droits sont ceux d'aujourd'hui : un projet invisible le reste, les montants restent
    retirés à qui ne doit pas les voir. Un projet sans photo à cette date n'existait pas encore.
    """
    from app.portfolio.snapshots import at

    snaps = at(ctx.session, ctx.tenant.id, when)
    out = []
    for row in project_rows(ctx):
        snap = snaps.get(row["id"])
        if snap is None:
            continue
        if not row["masked"]:
            row["weather"] = snap.weather
            row["progress"] = snap.progress
            row["start_date"] = snap.start_date
            row["end_date"] = snap.end_date
        row["status"] = snap.status
        for key in ("budget_planned", "budget_committed", "budget_spent"):
            if row[key] is not None:
                row[key] = float(getattr(snap, key) or 0)
        # Ni écart à la référence ni fraîcheur : elles n'ont de sens qu'aujourd'hui
        row["delta_weeks"] = None
        row["delta_days"] = None
        row["stale_days"] = None
        row["protected_risk"] = False
        row["risk_max"] = None  # le registre n'a pas de photo datée
        out.append(row)
    return out


def rows_ahead(ctx: Context, when: date) -> list[dict]:
    """Projets visibles projetés à une date future (rc.12, lot EJ), au rythme constaté.

    Mêmes lignes et mêmes droits qu'aujourd'hui (`project_rows`) : la projection ne lit que les
    tâches que la personne voit (`visible_works`) ; une ligne masquée reste celle du jour, sans
    rien de projeté (ni état, ni dates). Montants et charge : ceux du jour.
    """
    from app.projects.projection import outlook, visible_works

    by_id = {
        p.id: p
        for p in ctx.session.scalars(select(Project).where(Project.tenant_id == ctx.tenant.id))
    }
    out = []
    for row in project_rows(ctx):
        row["stale_days"] = None
        row["risk_max"] = None  # le registre des risques n'est pas projeté
        p = by_id[row["id"]]
        works, partial = ([], False) if row["masked"] else visible_works(ctx, p, ctx.access(p.id))
        if row["masked"] or partial:
            # Rien de projeté sur une ligne masquée, ni sur une partie seulement d'un projet
            row["delta_weeks"] = None
            row["delta_days"] = None
            row["protected_risk"] = False
            out.append(row)
            continue
        o = outlook(
            works,
            ctx.today,
            when,
            project_start=p.start_date,
            project_end=p.end_date,
            project_progress=p.progress or 0,
            status=p.status.value,
            weather=p.weather.value,
            protected=[
                (m.start_date, m.due_date)
                for m in p.milestones
                if m.protected and not m.done and m.due_date is not None
            ],
            protected_risk_today=row["protected_risk"],
        )
        row["outlook"] = {
            "phase": o.phase,
            "basis": o.basis,
            "planned_pct": o.planned_pct,
            "forecast_end": o.forecast_end,
            "slip_days": o.slip_days,
        }
        if o.basis == "frozen":
            # Terminé, suspendu ou arrêté : la ligne du jour, sans écart projeté
            row["delta_weeks"] = None
            row["delta_days"] = None
            out.append(row)
            continue
        row["progress"] = round(o.projected_pct)
        row["weather"] = o.weather
        if o.phase == "done":
            row["status"] = ProjectStatus.done
        row["delta_weeks"] = round(o.slip_days / 7) if o.slip_days is not None else None
        row["delta_days"] = o.slip_days
        row["protected_risk"] = o.protected_risk
        out.append(row)
    return out


@router.get("/map/dates", response_model=list[date])
def map_dates(ctx: Ctx) -> list[date]:
    """Dates des photos du portefeuille, de la plus ancienne à la plus récente."""
    ctx.require_member()
    from app.portfolio.snapshots import dates

    return dates(ctx.session, ctx.tenant.id)


@router.get("/map", response_model=MapOut)
def portfolio_map(ctx: Ctx, at: date | None = None) -> MapOut:
    """Données de la carte : structure (directions, portefeuilles, thèmes, types) et projets ;
    avec `at` passé, le portefeuille tel qu'il était à cette date ; avec `at` futur, sa
    projection au rythme constaté (`projection`, hypothèses dans `hypotheses`)."""
    ctx.require_member()
    session, t = ctx.session, ctx.tenant.id
    past = at is not None and at < ctx.today
    ahead = at is not None and at > ctx.today
    if past:
        projects = rows_at(ctx, at)
    elif ahead:
        projects = rows_ahead(ctx, at)
    else:
        projects = project_rows(ctx)
    return MapOut(
        tenant=ctx.tenant.name,
        org_units=[
            {"id": u.id, "name": u.name, "parent_id": u.parent_id}
            for u in session.scalars(
                select(OrgUnit).where(OrgUnit.tenant_id == t).order_by(OrgUnit.name)
            )
        ],
        portfolios=[
            {"id": p.id, "code": p.code, "name": p.name, "org_unit_id": p.org_unit_id}
            for p in session.scalars(
                select(Portfolio).where(Portfolio.tenant_id == t).order_by(Portfolio.name)
            )
        ],
        themes=[
            {"id": x.id, "name": x.name}
            for x in session.scalars(select(Theme).where(Theme.tenant_id == t).order_by(Theme.name))
        ],
        types=[
            {"id": x.id, "name": x.name}
            for x in session.scalars(
                select(ProjectType).where(ProjectType.tenant_id == t).order_by(ProjectType.name)
            )
        ],
        teams=[
            {"id": x.id, "name": x.name}
            for x in session.scalars(select(Team).where(Team.tenant_id == t).order_by(Team.name))
        ],
        projects=projects,
        hidden=0 if past or ahead else unread_leaves(ctx, {p["id"] for p in projects}),
        today=ctx.today,
        at=at if past or ahead else None,
        projection=ahead,
        hypotheses=OUTLOOK_HYPOTHESES if ahead else [],
    )


# --- Tableau de bord par rôle ---


def _profile(ctx: Context) -> str:
    """Profil du tableau de bord : direction, pilote, responsable, contributeur, lecteur…"""
    actor = ctx.actor
    if not actor.is_member:
        return "vendor" if actor.account_type.value == "vendor" else "guest"
    top = max((LEVEL[g.role] for g in actor.grants), default=0)
    if any(g.scope == Scope.tenant and LEVEL[g.role] >= LEVEL[Role.pilot] for g in actor.grants):
        return "direction"
    if top >= LEVEL[Role.pilot]:
        return "pilot"
    if top >= LEVEL[Role.manager]:
        return "manager"
    if top >= LEVEL[Role.contributor]:
        return "contributor"
    return "reader"


def pending_arbitrations(ctx: Context, profile: str) -> dict | None:
    """Arbitrages en attente du périmètre (lot ED) : direction et pilotes seulement.

    Direction : tous les projets qu'elle lit ; pilote : ceux où elle est pilote. Un projet
    invisible, ou confidentiel vu d'en haut (ligne masquée), ne compte pas : on n'en lit pas la
    question. Ceux adressés à la personne elle-même n'y sont pas : ils sont dans « Arbitrages à
    rendre ». Les plus en retard d'abord, douze au plus ; les nombres comptent tout.
    """
    if profile not in ("direction", "pilot"):
        return None
    from app.models import ArbitrationRequest, ArbitrationStatus

    rows = ctx.session.scalars(
        select(ArbitrationRequest)
        .where(
            ArbitrationRequest.tenant_id == ctx.tenant.id,
            ArbitrationRequest.status == ArbitrationStatus.pending,
        )
        .order_by(ArbitrationRequest.due_date, ArbitrationRequest.created_at)
    ).all()
    # Noms tirés de l'arbre déjà lu par le tableau de bord (1.2.0, profilage)
    names = {p.id: (p.name, p.code) for p in load_tree(ctx.session, ctx.tenant.id)}
    items = []
    for r in rows:
        a = ctx.access(r.project_id)
        if not a.can_read or a.vendor_view:
            continue
        if profile == "pilot" and not a.at_least(Role.pilot):
            continue
        # Ceux qu'on attend de la personne sont déjà dans « Arbitrages à rendre » (rc.12)
        if r.recipient_id == ctx.user.id:
            continue
        items.append(
            {
                "id": r.id,
                "code": r.code,
                "project_id": r.project_id,
                "project": names.get(r.project_id, ("", None))[0],
                "project_code": names.get(r.project_id, ("", None))[1],
                "question": r.question,
                "recipient": r.recipient_name,
                "due_date": r.due_date,
                "late": r.due_date < ctx.today,
            }
        )
    return {
        "pending": len(items),
        "late": sum(1 for i in items if i["late"]),
        "items": items[:12],
    }


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(ctx: Ctx) -> DashboardOut:
    """Tableau de bord : mes projets, prochaines échéances, à surveiller, charge des équipes."""
    session, today = ctx.session, ctx.today
    profile = _profile(ctx)
    # Une lecture pour tout l'arbre (rc.18) : ni une requête par projet pour ses enfants, ni
    # pour ses risques ; le calcul de charge plus bas réutilise ces mêmes objets
    projects = load_tree(session, ctx.tenant.id, risks=True)
    leaves = [p for p in projects if p.is_leaf]

    def mine(p: Project) -> bool:
        # Ses projets : un droit sur le projet, sur son portefeuille ou sur sa direction ; un droit
        # sur toute l'organisation ne fait pas « mes projets » (audit élu, C17)
        access = ctx.access(p.id)
        return access.can_read and any(g.scope != Scope.tenant for g in access.sources)

    readable = [p for p in leaves if ctx.access(p.id).can_read]
    my_projects = [p for p in readable if mine(p)]
    scope = readable if profile in ("direction", "pilot", "reader") else my_projects
    # Un pilote de direction suit son périmètre : les projets où il a un rôle de pilote
    if profile == "pilot":
        scope = [p for p in readable if ctx.access(p.id).at_least(Role.pilot)] or my_projects
    # Règle unique (D-22, #302) : en cours seulement, comme la liste et la Vue d'ensemble ; le
    # chiffre du portefeuille compte aussi les confidentiels masqués, que la personne ne lit pas
    hidden = 0
    portfolio = None
    if profile in ("direction", "pilot", "reader"):
        scope = [p for p in scope if counted(p)]
        seen = visible_leaves(ctx)
        portfolio = tally(seen, lambda p: ctx.access(p.id).masked)
        hidden = unread_leaves(ctx, {p.id for p in seen})

    def next_milestone(p: Project):
        upcoming = sorted(
            (m for m in p.milestones if not m.done and m.start_date >= today),
            key=lambda m: m.start_date,
        )
        return upcoming[0] if upcoming else None

    company = ctx.actor.company_id
    rows = []
    # « Rien à signaler » (0.3.0, choix du 24/11) : jours depuis la dernière météo, ou le lancement,
    # et le droit de la redonner (le même que pour la déclarer : modifier le projet)
    # Météo lue une fois pour la requête (1.2.0, profilage) : « À surveiller » la reprend plus bas
    weather_news = _last_updates(session, ctx.tenant.id, (WeatherReport,))
    news = weather_news if my_projects else {}
    for p in sorted(my_projects or [], key=lambda x: (x.rank or 999, x.name)):
        nxt = next_milestone(p)
        last_news = news.get(p.id) or p.launched_at
        quiet = (today - org_today(moment=aware(last_news))).days if last_news else None
        declare = p.status == ProjectStatus.active and ctx.access(p.id).can_edit
        late = sum(
            1
            for t in p.tasks
            if t.kind == TaskKind.task and t.end_date < today and (t.progress or 0) < 100
        )
        rows.append(
            {
                "id": p.id,
                "code": p.code,
                "name": p.name,
                "weather": p.weather,
                "progress": p.progress or 0,
                "role": ctx.access(p.id).role,
                "next_milestone": {"code": nxt.code, "name": nxt.name, "date": nxt.start_date}
                if nxt
                else None,
                "late_tasks": late,
                "quiet_days": quiet,
                "can_declare": declare,
                "open_risks": sum(1 for r in p.risks if not r.closed)
                if ctx.access(p.id).can_see_risks
                else None,
            }
        )

    deadlines = []
    for p in scope:
        for m in p.milestones:
            if not m.done and m.start_date >= today:
                deadlines.append(
                    {
                        "date": m.start_date,
                        "kind": "milestone",
                        "code": m.code,
                        "name": m.name,
                        "project_id": p.id,
                        # L'objet lui-même (lot SJ, rc.19) : sa fiche dans le planning
                        "link": links.task(p.id, m.id),
                        "project": p.name,
                        "project_code": p.code,
                        "protected": m.protected,
                    }
                )
    if profile == "vendor" and company:
        for p in readable:
            for t in p.tasks:
                if t.company_id == company and (t.progress or 0) < 100 and t.end_date >= today:
                    deadlines.append(
                        {
                            "date": t.end_date,
                            "kind": "task",
                            "code": t.code,
                            "name": t.name,
                            "project_id": p.id,
                            "link": links.task(p.id, t.id),
                            "project": p.name,
                            "project_code": p.code,
                            "protected": False,
                        }
                    )
    # Ordre stable (PostgreSQL ne garantit pas celui des égalités) : date, projet, nom
    deadlines.sort(key=lambda d: (d["date"], d["project"], d["name"], str(d["project_id"])))

    updates = _merged(weather_news, _last_updates(session, ctx.tenant.id, (ActivityLog,)))
    watch: list[dict] = []
    if profile not in ("vendor", "guest", "contributor"):
        for p in scope:
            reasons = []
            if p.weather.value == "rough":
                reasons.append("grosse mer")
            elif p.weather.value == "swell":
                reasons.append("houle")
            if milestone_at_risk(p):
                reasons.append("date protégée menacée")
            last = updates.get(p.id)
            stale = last is None or (ctx.today - org_today(moment=last)).days > 30
            # Fin reculée au-delà de la référence de lancement (N9, 0.1.17) : le comité l'inscrit
            # déjà d'office, le tableau de bord la dit aussi
            ref = (p.reference or {}).get("end_date") if p.status == ProjectStatus.active else None
            if ref and p.end_date and p.end_date > date.fromisoformat(ref):
                weeks = -(-(p.end_date - date.fromisoformat(ref)).days // 7)
                reasons.append(f"fin reculée de {weeks} sem. depuis le lancement")
            if p.status == ProjectStatus.active and stale:
                reasons.append("pas de mise à jour depuis 30 jours")
            if reasons:
                watch.append(
                    {
                        "id": p.id,
                        "code": p.code,
                        "name": p.name,
                        "weather": p.weather,
                        "reasons": reasons,
                    }
                )
        # La plus grosse mer d'abord, puis par nom : un ordre stable d'un appel à l'autre
        watch.sort(key=lambda w: (-SEA.get(w["weather"].value, 0), w["name"], str(w["id"])))

    teams = None
    # Pilotes : toutes les équipes ; responsable d'équipe : la sienne ou les siennes seulement (N18)
    led = None if can_simulate(ctx) else led_team_ids(ctx)
    if led is None or led:
        sim = simulate(session, ctx.tenant.id, today, None, projects)
        result, _, leaves_, team_list, base = sim
        # Charge prévue aux dates du plan (audit visuel 0.1.11) : la simulation repousse ce qui
        # dépasse, si bien qu'une équipe saturée paraissait à 100 % chaque mois ; la demande
        # montre le dépassement que l'Arbitrage résout
        demand: dict[str, list[float]] = {}
        for leaf in leaves_:
            item = leaf.item
            if item.status != "active":
                continue
            for team_key, months in item.profile.items():
                row = demand.setdefault(team_key, [0.0] * 6)
                for k, need in enumerate(months):
                    if 0 <= item.anchor + k < 6:
                        row[item.anchor + k] += need
        teams = []
        for team in team_list:
            if led is not None and team.id not in led:
                continue
            load = demand.get(str(team.id), [0.0] * 6)
            caps = result.capacity.get(str(team.id), [])
            teams.append(
                {
                    "id": team.id,
                    "name": team.name,
                    "months": [
                        {
                            "month": add_months(base, i),
                            "load": round(v, 1),
                            "capacity": round(caps[i], 1) if i < len(caps) else None,
                        }
                        for i, v in enumerate(load)
                    ],
                }
            )

    # Chiffres : en cours seulement, quel que soit le profil (0.2.1, C1) ; un projet en
    # préparation reste dans « Mes projets » et ses échéances, hors des totaux
    tallied = [p for p in scope if counted(p)]
    return DashboardOut(
        arbitrations=pending_arbitrations(ctx, profile),
        top_risks=top_risks(ctx, scope) if profile in ("direction", "pilot") else None,
        profile=profile,
        my_projects=rows,
        deadlines=deadlines[:10],
        watch=watch[:12],
        teams=teams,
        counts={
            "scope": len(tallied),
            **(
                {
                    "portfolio": portfolio.count,
                    "masked": portfolio.masked,
                    "hidden": hidden,
                    "preparing": portfolio.preparing,
                    "closed": portfolio.closed,
                }
                if portfolio
                else {}
            ),
            "rough": sum(1 for p in tallied if p.weather.value == "rough"),
            "swell": sum(1 for p in tallied if p.weather.value == "swell"),
            "protected_risk": sum(1 for p in tallied if milestone_at_risk(p)),
        },
        protected_risk_ids=[p.id for p in tallied if milestone_at_risk(p)],
    )


# --- Risques du portefeuille (rc.7, lot R3) ---


def _risk_row(p: Project, r) -> dict:
    return {
        "id": r.id,
        "code": r.code,
        "label": r.label,
        "project_id": p.id,
        "project": p.name,
        "project_code": p.code,
        "scope": "project",
        "owner": r.owner.name if r.owner else None,
        "action": r.action,
        "due_date": r.due_date,
        "probability": r.probability,
        "impact": r.impact,
        "criticality": r.criticality,
        "zone": r.zone,
        "category": r.category,
        "state": r.state,
    }


def _order(row: dict):
    return (-row["criticality"], row["due_date"] or date.max, row["label"])


def top_risks(ctx: Context, scope: list[Project], limit: int = 10) -> list[dict]:
    """Tableau de bord direction et pilote : les risques ouverts les plus critiques du périmètre
    (projets lisibles seulement), puis par échéance d'action la plus proche. Les risques
    transverses que la personne voit (rc.12, reste du lot R4) y figurent aussi."""
    from app.risks.cross_risks import matrix_row, visible

    rows = [
        _risk_row(p, r)
        for p in scope
        if ctx.access(p.id).can_see_risks
        for r in p.risks
        if not r.closed
    ]
    rows += [matrix_row(ctx, r) for r in visible(ctx)]
    return sorted(rows, key=_order)[:limit]


@router.get("/risks/matrix", response_model=RiskMatrixOut)
def risk_matrix(ctx: Ctx) -> RiskMatrixOut:
    """Matrice consolidée des risques ouverts des projets lisibles. Un projet confidentiel vu
    d'en haut est compté, jamais nommé ; un projet dont la personne ne voit pas les risques
    (règle `can_see_risks`) ne donne que des compteurs. Prestataires et invités : rien."""
    ctx.require_member()
    projects = ctx.session.scalars(select(Project).where(Project.tenant_id == ctx.tenant.id))
    placed: list[Placed] = []
    listed: list[dict] = []
    counted = set()
    for p in projects:
        access = ctx.access(p.id)
        if not (access.can_read or access.masked):
            continue
        detail = access.can_see_risks
        for r in p.risks:
            if r.closed:
                continue
            counted.add(p.id)
            placed.append(Placed(r.probability, r.impact, listed=detail))
            if detail:
                listed.append(_risk_row(p, r))
    # Risques transverses (rc.10, lot R4) : ceux de la direction ou du portefeuille visibles
    from app.risks.cross_risks import matrix_row, targets, visible

    cross = visible(ctx)
    for r in cross:
        placed.append(Placed(r.probability, r.impact, listed=True))
        listed.append(matrix_row(ctx, r))
    grid = cells(placed)
    return RiskMatrixOut(
        scale=SCALE,
        cells=grid,
        risks=sorted(listed, key=_order),
        total=len(placed),
        hidden=sum(c["hidden"] for c in grid),
        projects=len(counted),
        cross=len(cross),
        cross_targets=targets(ctx),
    )
