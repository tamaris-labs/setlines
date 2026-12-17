"""« Depuis la semaine dernière » : la semaine d'un décideur (passe de design 0.3.0, § 4).

Une seule définition (étude `docs/etudes/design-0.3.0.md`, § 4) : la météo d'aujourd'hui comparée
à la dernière météo déclarée avant le lundi de la semaine en cours (`WeatherReport.created_at`,
dans le fuseau de l'organisation). Un projet sans déclaration avant ce lundi est « inchangé ».

Sert deux écrans :
- la vue du périmètre d'un décideur (A1, E18) : `scope=mine`, les projets que la personne suit
  par un rôle sur une direction, un portefeuille ou le projet, ou comme commanditaire ;
  « délégation » pour un élu (public), « périmètre » sinon ;
- le premier écran de la direction générale (B2, N33) : `scope=all`, tout ce qu'elle lit.

Aucun droit propre : seuls les projets que la personne lit entrent (`ctx.access`), un confidentiel
masqué n'y est pas (on n'en lit pas la météo), et les décisions ne portent que sur ces projets.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.core.access import Access
from app.core.auth import Context, Ctx, aware, org_today
from app.core.config import get_settings
from app.models import (
    ArbitrationRequest,
    ArbitrationStatus,
    OrgUnit,
    Portfolio,
    Role,
    Scope,
    Weather,
    WeatherReport,
)
from app.portfolio.api import (
    PortfolioIndex,
    load_tree,
    milestone_at_risk,
    router,
    unread_leaves,
)
from app.portfolio.portfolio_count import counted, tally
from app.portfolio.schemas import WeekDecision, WeekOut, WeekProject, WeekReason

_SEVERITY = {Weather.calm: 0, Weather.swell: 1, Weather.rough: 2}


# --- Calcul pur ---


def week_start(today: date) -> date:
    """Lundi de la semaine en cours."""
    return today - timedelta(days=today.weekday())


def cutoff_of(monday: date, zone: str) -> datetime:
    """Lundi 0 h dans le fuseau de l'organisation."""
    return datetime.combine(monday, time.min, tzinfo=ZoneInfo(zone))


def weather_before(reports: Iterable[tuple[Weather, datetime]], cutoff: datetime) -> Weather | None:
    """Dernière météo déclarée avant `cutoff` ; `reports` dans n'importe quel ordre."""
    best: tuple[datetime, Weather] | None = None
    for weather, at in reports:
        at = aware(at)
        if at < cutoff and (best is None or at > best[0]):
            best = (at, weather)
    return best[1] if best else None


def change_of(current: Weather, before: Weather | None) -> str:
    """« worse », « better » ou « same » ; sans déclaration avant lundi : « same »."""
    if before is None or before == current:
        return "same"
    return "worse" if _SEVERITY[current] > _SEVERITY[before] else "better"


def rough_since(current: Weather, reports: Iterable[tuple[Weather, datetime]]) -> datetime | None:
    """Depuis quand le projet est en grosse mer : la première déclaration de la série de
    « grosse mer » la plus récente. Rien si le projet n'est pas en grosse mer, ou si la dernière
    déclaration n'en est pas une (météo posée autrement)."""
    if current != Weather.rough:
        return None
    since = None
    latest_first = sorted(((w, aware(a)) for w, a in reports), key=lambda r: r[1], reverse=True)
    for weather, at in latest_first:
        if weather != Weather.rough:
            break
        since = at
    return since


# --- Périmètre ---


def in_perimeter(a: Access) -> bool:
    """Suivi par un rôle sur sa direction, son portefeuille ou le projet, ou comme commanditaire ;
    un droit sur toute l'organisation ne fait pas un périmètre (même règle que « Mes projets »)."""
    return a.can_read and (a.sponsor or any(g.scope != Scope.tenant for g in a.sources))


def _reason(a: Access, units: dict, portfolios: dict) -> str:
    """Pourquoi ce projet est dans le périmètre : la source la plus large d'abord."""
    for scope in (Scope.org_unit, Scope.portfolio):
        for g in a.sources:
            if g.scope == scope:
                name = (units if scope == Scope.org_unit else portfolios).get(g.scope_id)
                if name:
                    kind = "Direction" if scope == Scope.org_unit else "Portefeuille"
                    return f"{kind} « {name} »"
    if any(g.scope == Scope.project for g in a.sources):
        return "Un rôle sur le projet"
    return "Commanditaire du projet"


def _named(ctx: Context, units: dict, portfolios: dict) -> list[str]:
    """Directions et portefeuilles sur lesquels la personne a un rôle : le nom du périmètre."""
    names = []
    for g in ctx.actor.grants:
        name = None
        if g.scope == Scope.org_unit:
            name = units.get(g.scope_id)
        elif g.scope == Scope.portfolio:
            name = portfolios.get(g.scope_id)
        if name and name not in names:
            names.append(name)
    return names


def _delegation(ctx: Context) -> bool:
    """Une délégation (public) : la lecture de direction d'un élu sur une direction ou un
    portefeuille (D8). Un pilote de direction a un périmètre, pas une délégation."""
    return ctx.tenant.sector != "private" and any(
        g.role == Role.reader and g.scope in (Scope.org_unit, Scope.portfolio)
        for g in ctx.actor.grants
    )


# --- Route ---


def _decisions(
    ctx: Context, ids: set[uuid.UUID], names: dict, monday: datetime
) -> tuple[list[WeekDecision], int]:
    """Décisions en attente sur ces projets (les plus urgentes d'abord), et celles prises depuis
    lundi. Un prestataire n'en lit aucune ; la question reste celle que lit la fiche."""
    if not ids:
        return [], 0
    rows = ctx.session.scalars(
        select(ArbitrationRequest)
        .where(
            ArbitrationRequest.tenant_id == ctx.tenant.id,
            ArbitrationRequest.project_id.in_(ids),
            ArbitrationRequest.status.in_([ArbitrationStatus.pending, ArbitrationStatus.decided]),
        )
        .order_by(ArbitrationRequest.due_date, ArbitrationRequest.created_at)
    ).all()
    pending, decided = [], 0
    for r in rows:
        a = ctx.access(r.project_id)
        if not a.can_read or a.vendor_view:
            continue
        if r.status == ArbitrationStatus.decided:
            decided += bool(r.answered_at and aware(r.answered_at) >= monday)
            continue
        pending.append(
            WeekDecision(
                id=r.id,
                project_id=r.project_id,
                code=r.code,
                project=names.get(r.project_id, ("", None))[0],
                project_code=names.get(r.project_id, ("", None))[1],
                question=r.question,
                recipient=r.recipient_name,
                mine=r.recipient_id == ctx.user.id,
                due_date=r.due_date,
                late=r.due_date < ctx.today,
            )
        )
    return pending, decided


@router.get("/portfolio/week", response_model=WeekOut)
def portfolio_week(ctx: Ctx, scope: Literal["mine", "all"] = "mine") -> WeekOut:
    """La semaine d'un décideur : météo de chaque projet, comparée à la semaine dernière, et les
    décisions qui attendent, sur son périmètre (`mine`) ou sur tout ce qu'il lit (`all`)."""
    ctx.require_member()
    whole = scope == "all"
    session, t = ctx.session, ctx.tenant.id
    settings = get_settings()
    monday = week_start(ctx.today)
    cutoff = cutoff_of(monday, settings.timezone)

    leaves = [p for p in load_tree(session, t) if p.is_leaf]
    seen = [p for p in leaves if ctx.access(p.id).can_read or ctx.access(p.id).masked]
    readable = [p for p in seen if ctx.access(p.id).can_read]
    perimeter = [p for p in readable if in_perimeter(ctx.access(p.id))]
    chosen = readable if whole else perimeter
    rows = sorted((p for p in chosen if counted(p)), key=lambda p: (p.rank or 999, p.name))

    units = dict(
        session.execute(select(OrgUnit.id, OrgUnit.name).where(OrgUnit.tenant_id == t)).all()
    )
    portfolios = dict(
        session.execute(select(Portfolio.id, Portfolio.name).where(Portfolio.tenant_id == t)).all()
    )
    reports: dict[uuid.UUID, list[tuple[Weather, datetime]]] = {}
    if rows:
        for pid, weather, at in session.execute(
            select(WeatherReport.project_id, WeatherReport.weather, WeatherReport.created_at).where(
                WeatherReport.tenant_id == t,
                WeatherReport.project_id.in_([p.id for p in rows]),
            )
        ):
            reports.setdefault(pid, []).append((weather, at))

    index = PortfolioIndex(session, t)
    projects = []
    for p in rows:
        history = reports.get(p.id, [])
        before = weather_before(history, cutoff)
        since = rough_since(p.weather, history)
        ref = index.get(p.portfolio_id)
        projects.append(
            WeekProject(
                id=p.id,
                code=None if ctx.access(p.id).masked else p.code,
                name=p.name,
                weather=p.weather,
                before=before,
                change=change_of(p.weather, before),
                rough_since=org_today(moment=since) if since else None,
                portfolio=ref.name if ref else None,
                protected_milestone_at_risk=milestone_at_risk(p),
            )
        )

    reasons: dict[str, int] = {}
    if not whole:
        for p in rows:
            key = _reason(ctx.access(p.id), units, portfolios)
            reasons[key] = reasons.get(key, 0) + 1

    def masked(p) -> bool:
        return ctx.access(p.id).masked

    count = tally(chosen if not whole else seen, masked)
    names = {p.id: (p.name, p.code) for p in readable}
    pending, decided = _decisions(ctx, {p.id for p in rows}, names, cutoff)
    perimeter_count = sum(1 for p in perimeter if counted(p))
    return WeekOut(
        scope="all" if whole else "mine",
        kind="organisation" if whole else ("delegation" if _delegation(ctx) else "perimeter"),
        names=[] if whole else _named(ctx, units, portfolios),
        organisation=ctx.tenant.name,
        since=monday,
        projects=projects,
        weather={w: sum(1 for x in projects if x.weather == w) for w in Weather},
        worse=sum(1 for x in projects if x.change == "worse"),
        better=sum(1 for x in projects if x.change == "better"),
        reasons=[WeekReason(label=k, count=v) for k, v in reasons.items()],
        preparing=count.preparing,
        closed=count.closed,
        masked=count.masked if whole else 0,
        hidden=unread_leaves(ctx, {p.id for p in seen}) if whole else 0,
        perimeter=perimeter_count,
        organisation_total=sum(1 for p in readable if counted(p)),
        decisions=pending[:5],
        decisions_pending=len(pending),
        decisions_late=sum(1 for d in pending if d.late),
        decisions_taken=decided,
    )
