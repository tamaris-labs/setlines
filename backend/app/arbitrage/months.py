"""Calendrier mensuel de l'arbitrage et jours de capacité des équipes (sorti d'`arbitrage.py`
à la 1.1.7) : mois, jours ouvrés au calendrier de l'organisation (B08), absences comptées un
jour au plus par jour et par personne (B07), capacité calculée depuis les membres (N1)."""

from __future__ import annotations

import calendar
import uuid
from datetime import date, timedelta
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.arbitrage.peak import HORIZON
from app.core.holidays import DEFAULT_CALENDAR, WorkCalendar, work_calendar
from app.models import Absence, Team, TeamMember, Tenant


def month_start(day: date) -> date:
    return day.replace(day=1)


def month_index(day: date, base: date) -> int:
    return (day.year - base.year) * 12 + day.month - base.month


def add_months(day: date, months: int) -> date:
    year, month = divmod(day.month - 1 + months, 12)
    year, month = day.year + year, month + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


@lru_cache(maxsize=8192)
def business_days(
    start: date, end: date, calendar: WorkCalendar = DEFAULT_CALENDAR
) -> tuple[date, ...]:
    """Jours ouvrés de start à end inclus : lundi à vendredi, hors fériés de la région et jours
    non travaillés de l'organisation (E7 ; calendrier de l'organisation, B08, 1.1.7).

    Gardés en mémoire (0.1.16) : les mêmes intervalles reviennent à chaque écran ; le calendrier
    fait partie de la clé. Tuple, pour qu'aucun appelant ne modifie la valeur partagée."""
    out, current = [], start
    while current <= end:
        if calendar.is_working(current):
            out.append(current)
        current += timedelta(days=1)
    return tuple(out)


def tenant_calendar(session: Session, tenant_id) -> WorkCalendar:
    """Le calendrier ouvré réglé par l'organisation (région, fermetures)."""
    return work_calendar(session.get(Tenant, tenant_id))


def _days_off(absences, base: date, end: date, calendar: WorkCalendar) -> dict[date, float]:
    """Jours ouvrés d'absence d'une personne : un jour au plus par jour, quelles que soient ses
    absences (même règle que `core.availability.person_days`, B07, 1.1.7)."""
    off: dict[date, float] = {}
    for absence in absences:
        weight = 0.5 if absence.half_day else 1.0
        for day in business_days(
            max(absence.start_date, base), min(absence.end_date, end), calendar
        ):
            off[day] = max(off.get(day, 0.0), weight)
    return off


def absence_days(
    session: Session, teams: list[Team], base: date, calendar: WorkCalendar | None = None
) -> dict[str, list[float]]:
    """Jours ouvrés d'absence des membres de chaque équipe, mois par mois (0.1.8). Un mois
    ajusté à la main (congés, renfort) garde sa valeur : l'ajustement en tient déjà compte.
    Une personne ne perd pas plus d'un jour par jour (B07)."""
    out = {str(t.id): [0.0] * HORIZON for t in teams}
    if not teams:
        return out
    calendar = calendar or tenant_calendar(session, teams[0].tenant_id)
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
    mine: dict[tuple, list] = {}
    for team_id, absence in rows:
        mine.setdefault((team_id, absence.user_id), []).append(absence)
    for (team_id, _), absences in mine.items():
        for day, weight in _days_off(absences, base, end, calendar).items():
            out[str(team_id)][month_index(day, base)] += weight
    return out


def people_months(
    session: Session, teams: list[Team], base: date, calendar: WorkCalendar | None = None
) -> dict[str, list[float]]:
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
    calendar = calendar or tenant_calendar(session, chosen[0].tenant_id)
    end = add_months(base, HORIZON) - timedelta(days=1)
    by_person: dict[uuid.UUID, list[Absence]] = {}
    for absence in session.scalars(
        select(Absence).where(
            Absence.tenant_id == chosen[0].tenant_id,
            Absence.user_id.in_({m.user_id for m in members}),
            Absence.end_date >= base,
            Absence.start_date <= end,
        )
    ):
        by_person.setdefault(absence.user_id, []).append(absence)
    off: dict[uuid.UUID, list[float]] = {}
    for user_id, absences in by_person.items():
        months = off.setdefault(user_id, [0.0] * HORIZON)
        for day, weight in _days_off(absences, base, end, calendar).items():
            months[month_index(day, base)] += weight
    open_days = [
        calendar.count(add_months(base, k), add_months(base, k + 1) - timedelta(days=1))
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
