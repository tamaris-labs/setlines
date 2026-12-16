"""Charge hebdomadaire par personne (0.4.2) : jumeau pur du plan mensuel (`workload.py`).

Mêmes règles que le mois, à la semaine : le reste à faire de chaque tâche, au prorata de
l'affectation de la personne, étalé sur les jours ouvrés qui lui restent ; une tâche en retard sur
les deux semaines qui viennent. La capacité d'une semaine : ses jours ouvrés (à partir
d'aujourd'hui pour la semaine en cours), réduits aux jours travaillés de la personne, moins ses
absences, × quotité, moins la réserve de l'activité courante.

Une semaine commence le lundi. Aucune base ici : la lecture groupée vit dans `charge.py`.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from app.arbitrage.arbitrage import business_days
from app.core.holidays import DEFAULT_CALENDAR, WorkCalendar
from app.resources.workload import Away, Work, daily, days_off

#: Jours travaillés par défaut : lundi (1) à vendredi (5)
WEEKDAYS = "12345"


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def week_index(day: date, base: date) -> int:
    return (day - base).days // 7


def spread_weeks(
    work: Work, base: date, today: date, weeks: int, calendar: WorkCalendar = DEFAULT_CALENDAR
) -> list[float]:
    """La charge d'un travail, semaine par semaine, non arrondie."""
    out = [0.0] * weeks
    for day, value in daily(work, today, calendar):
        k = week_index(day, base)
        if 0 <= k < weeks:
            out[k] += value
    return out


def load_weeks(
    works: list[Work],
    base: date,
    today: date,
    weeks: int,
    calendar: WorkCalendar = DEFAULT_CALENDAR,
) -> list[float]:
    """Charge comptée contre la capacité : sans les interventions exceptionnelles (1.1.8)."""
    out = [0.0] * weeks
    for work in works:
        if work.exceptional:
            continue
        for k, v in enumerate(spread_weeks(work, base, today, weeks, calendar)):
            out[k] += v
    return [round(x, 1) for x in out]


def exceptional_weeks(
    works: list[Work],
    base: date,
    today: date,
    weeks: int,
    calendar: WorkCalendar = DEFAULT_CALENDAR,
) -> list[float]:
    """« Dont exceptionnel » (1.1.8) : la charge des interventions exceptionnelles, hors
    capacité, semaine par semaine ; jamais dans la surcharge."""
    out = [0.0] * weeks
    for work in works:
        if not work.exceptional:
            continue
        for k, v in enumerate(spread_weeks(work, base, today, weeks, calendar)):
            out[k] += v
    return [round(x, 1) for x in out]


def by_project(
    works: list[Work],
    base: date,
    today: date,
    weeks: int,
    calendar: WorkCalendar = DEFAULT_CALENDAR,
) -> dict[uuid.UUID | None, list[float]]:
    """La charge de chaque projet, semaine par semaine (le détail d'une personne)."""
    out: dict[uuid.UUID | None, list[float]] = {}
    for work in works:
        if work.exceptional:
            continue
        row = out.setdefault(work.project_id, [0.0] * weeks)
        for k, v in enumerate(spread_weeks(work, base, today, weeks, calendar)):
            row[k] += v
    return {p: [round(x, 1) for x in row] for p, row in out.items()}


def capacity_weeks(
    aways: list[Away],
    base: date,
    today: date,
    weeks: int,
    pct: int,
    reserve_pct: int,
    work_days: str | None = None,
    calendar: WorkCalendar = DEFAULT_CALENDAR,
) -> list[float]:
    """Capacité de chaque semaine : jours travaillés de la personne parmi les jours ouvrés de
    l'organisation (B08), moins ses absences, un jour au plus par jour (B07)."""
    share = max(0, min(pct, 100)) / 100 * (1 - max(0, min(reserve_pct, 100)) / 100)
    worked = {int(c) for c in (work_days or WEEKDAYS) if c.isdigit()}
    out = []
    for k in range(weeks):
        first = base + timedelta(weeks=k)
        last = first + timedelta(days=6)
        days = [
            d for d in business_days(max(first, today), last, calendar) if d.isoweekday() in worked
        ]
        out.append(round(max(0.0, len(days) - days_off(aways, days)) * share, 1))
    return out


@dataclass(frozen=True)
class Verdict:
    """Ce qu'on dit d'une personne : sa pire semaine et le nombre de semaines au-delà du seuil."""

    peak_pct: int | None
    over_weeks: int


def verdict(load: list[float], capacity: list[float], threshold: int) -> Verdict:
    """Pourcentage de la semaine la plus chargée et semaines au-delà du seuil. Une semaine sans
    capacité (absence, jour non travaillé) mais avec de la charge compte comme surchargée."""
    peak: int | None = None
    over = 0
    for value, cap in zip(load, capacity, strict=False):
        if cap > 0:
            pct = round(value / cap * 100)
            peak = pct if peak is None else max(peak, pct)
            if pct > threshold:
                over += 1
        elif value >= 0.5:
            over += 1
    return Verdict(peak, over)
