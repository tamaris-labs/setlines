"""Plan de charge par personne (0.1.9, docs/etudes/equipes.md) : module pur, sans base.

Charge d'un mois : le reste à faire des tâches de la personne (effort × part restante), étalé sur
les jours ouvrés qui restent jusqu'à l'échéance, comme le fait Arbitrage pour les équipes.
Sans effort saisi, une tâche occupe un tiers du temps chaque jour ouvré qui lui reste : compter
un plein temps par tâche faisait d'un technicien sur cinq tâches un agent à 500 % (audit 0.1.9).
Une tâche en retard s'étale sur les deux semaines qui viennent, au lieu de tout peser aujourd'hui.

Affectation en pourcentage (0.4.2) : une personne affectée à 50 % d'une tâche en porte la moitié
(`Work.share`). Le jumeau hebdomadaire vit dans `weekly.py` et partage `daily`.

Intervention exceptionnelle (1.1.8) : sa charge s'étale sur ses jours calendaires, week-end
compris, et se compte hors capacité. Elle n'entre ni dans la charge ni dans la surcharge ; elle
se lit à part (« dont exceptionnel », `exceptional_load`).

Capacité d'un mois : jours ouvrés (à partir d'aujourd'hui pour le mois en cours), moins les jours
d'absence, × quotité, moins la réserve de l'activité courante.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

from app.arbitrage.arbitrage import add_months, business_days, month_index
from app.core.holidays import DEFAULT_CALENDAR, WorkCalendar

#: Part du temps d'une tâche sans effort saisi
DEFAULT_SHARE = 1 / 3
#: Jours ouvrés sur lesquels s'étale le reste d'une tâche en retard
LATE_DAYS = 10


@dataclass(frozen=True)
class Work:
    start: date
    end: date
    progress: int
    effort: float | None
    #: Ce que l'on montre au détail d'un mois (E10) : « tâche · projet »
    label: str = ""
    #: Part de l'effort saisi portée par la personne (0.4.2) : son pourcentage sur la somme des
    #: pourcentages de la tâche, comme les unités de MS Project (une seule personne : tout)
    share: float = 1.0
    #: Projet du travail (0.4.2) : le détail par projet de la charge hebdomadaire
    project_id: uuid.UUID | None = None
    #: Part de son temps que la personne donne à la tâche (0.4.2) : sans effort saisi, elle y
    #: passe ce pourcentage de la règle du tiers chaque jour
    rate: float = 1.0
    #: Intervention exceptionnelle (1.1.8) : hors capacité, sur ses jours calendaires
    exceptional: bool = False


@dataclass(frozen=True)
class Away:
    start: date
    end: date
    half_day: bool = False


def add_days_business(start: date, n: int) -> date:
    """Une date assez lointaine pour contenir `n` jours ouvrés à partir de `start`."""
    return date.fromordinal(start.toordinal() + n * 2 + 7)


def calendar_days(start: date, end: date) -> list[date]:
    """Tous les jours de `start` à `end` inclus, week-end compris (intervention exceptionnelle)."""
    return [date.fromordinal(n) for n in range(start.toordinal(), end.toordinal() + 1)]


def remaining(work: Work, calendar: WorkCalendar = DEFAULT_CALENDAR) -> float:
    if work.effort is not None:
        effort = work.effort * work.share
    elif work.exceptional:
        effort = len(calendar_days(work.start, work.end)) * DEFAULT_SHARE * work.rate
    else:
        effort = calendar.count(work.start, work.end) * DEFAULT_SHARE * work.rate
    return effort * (1 - min(max(work.progress, 0), 100) / 100)


def daily(
    work: Work, today: date, calendar: WorkCalendar = DEFAULT_CALENDAR
) -> Iterator[tuple[date, float]]:
    """La charge d'un travail, jour ouvré par jour ouvré, à partir d'aujourd'hui, sur les jours
    ouvrés de l'organisation (B08, 1.1.7)."""
    left = remaining(work, calendar)
    if left <= 0:
        return
    if work.exceptional:
        # Ses jours calendaires, week-end compris ; passée, elle pèse aujourd'hui
        days: tuple[date, ...] = (
            tuple(calendar_days(max(work.start, today), work.end)) if work.end >= today else ()
        )
    elif work.end < today:
        days = business_days(today, add_days_business(today, LATE_DAYS), calendar)[:LATE_DAYS]
    else:
        days = business_days(max(work.start, today), work.end, calendar)
    days = days or (today,)
    # Sans effort saisi, on ne sait pas ce qui reste : la tâche occupe sa part de temps
    # chaque jour, sans rattrapage tassé sur les derniers jours
    if work.effort is None and work.end >= today:
        per_day = DEFAULT_SHARE * work.rate
    else:
        per_day = left / len(days)
    for day in days:
        yield day, per_day


def spread(
    work: Work, base: date, today: date, months: int, calendar: WorkCalendar = DEFAULT_CALENDAR
) -> list[float]:
    """La charge d'un travail, mois par mois, non arrondie."""
    out = [0.0] * months
    for day, value in daily(work, today, calendar):
        k = month_index(day, base)
        if 0 <= k < months:
            out[k] += value
    return out


def load_months(
    works: list[Work],
    base: date,
    today: date,
    months: int,
    calendar: WorkCalendar = DEFAULT_CALENDAR,
) -> list[float]:
    """Charge comptée contre la capacité : sans les interventions exceptionnelles (1.1.8)."""
    out = [0.0] * months
    for work in works:
        if work.exceptional:
            continue
        for k, v in enumerate(spread(work, base, today, months, calendar)):
            out[k] += v
    return [round(x, 1) for x in out]


def exceptional_months(
    works: list[Work],
    base: date,
    today: date,
    months: int,
    calendar: WorkCalendar = DEFAULT_CALENDAR,
) -> list[float]:
    """« Dont exceptionnel » (1.1.8) : la charge des interventions exceptionnelles, hors
    capacité, mois par mois."""
    out = [0.0] * months
    for work in works:
        if not work.exceptional:
            continue
        for k, v in enumerate(spread(work, base, today, months, calendar)):
            out[k] += v
    return [round(x, 1) for x in out]


def month_items(
    works: list[Work],
    base: date,
    today: date,
    months: int,
    calendar: WorkCalendar = DEFAULT_CALENDAR,
) -> list[list[tuple[str, float]]]:
    """Ce qui compose chaque mois (E10) : les travaux qui y pèsent, le plus lourd d'abord."""
    out: list[list[tuple[str, float]]] = [[] for _ in range(months)]
    for work in works:
        if work.exceptional:
            continue
        for k, v in enumerate(spread(work, base, today, months, calendar)):
            if v >= 0.05:
                out[k].append((work.label, round(v, 1)))
    return [sorted(m, key=lambda x: (-x[1], x[0])) for m in out]


def days_off(aways: list[Away], days) -> float:
    """Jours d'absence d'une personne parmi `days` : un jour au plus par jour, quelles que soient
    ses absences, la plus forte comptant (même règle que `core.availability.person_days`, B07)."""
    return sum(
        max((0.5 if a.half_day else 1.0 for a in aways if a.start <= day <= a.end), default=0.0)
        for day in days
    )


def capacity_months(
    aways: list[Away],
    base: date,
    today: date,
    months: int,
    pct: int,
    reserve_pct: int,
    calendar: WorkCalendar = DEFAULT_CALENDAR,
) -> list[float]:
    share = max(0, min(pct, 100)) / 100 * (1 - max(0, min(reserve_pct, 100)) / 100)
    out = []
    for k in range(months):
        first = add_months(base, k)
        last = add_months(base, k + 1).toordinal() - 1
        days = business_days(max(first, today), date.fromordinal(last), calendar)
        out.append(round(max(0.0, len(days) - days_off(aways, days)) * share, 1))
    return out
