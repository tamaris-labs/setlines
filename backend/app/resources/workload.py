"""Plan de charge par personne (0.1.9, docs/etudes/equipes.md) : module pur, sans base.

Charge d'un mois : le reste à faire des tâches de la personne (effort × part restante), étalé sur
les jours ouvrés qui restent jusqu'à l'échéance, comme le fait Arbitrage pour les équipes.
Sans effort saisi, une tâche occupe un tiers du temps chaque jour ouvré qui lui reste : compter
un plein temps par tâche faisait d'un technicien sur cinq tâches un agent à 500 % (audit 0.1.9).
Une tâche en retard s'étale sur les deux semaines qui viennent, au lieu de tout peser aujourd'hui.

Affectation en pourcentage (0.4.2) : une personne affectée à 50 % d'une tâche en porte la moitié
(`Work.share`). Le jumeau hebdomadaire vit dans `weekly.py` et partage `daily`.

Capacité d'un mois : jours ouvrés (à partir d'aujourd'hui pour le mois en cours), moins les jours
d'absence, × quotité, moins la réserve de l'activité courante.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

from app.arbitrage.arbitrage import add_months, business_days, month_index
from app.core.holidays import count_working_days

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


@dataclass(frozen=True)
class Away:
    start: date
    end: date
    half_day: bool = False


def add_days_business(start: date, n: int) -> date:
    """Une date assez lointaine pour contenir `n` jours ouvrés à partir de `start`."""
    return date.fromordinal(start.toordinal() + n * 2 + 7)


def remaining(work: Work) -> float:
    if work.effort is not None:
        effort = work.effort * work.share
    else:
        effort = count_working_days(work.start, work.end) * DEFAULT_SHARE * work.rate
    return effort * (1 - min(max(work.progress, 0), 100) / 100)


def daily(work: Work, today: date) -> Iterator[tuple[date, float]]:
    """La charge d'un travail, jour ouvré par jour ouvré, à partir d'aujourd'hui."""
    left = remaining(work)
    if left <= 0:
        return
    if work.end < today:
        days = business_days(today, add_days_business(today, LATE_DAYS))[:LATE_DAYS]
    else:
        days = business_days(max(work.start, today), work.end)
    days = days or (today,)
    # Sans effort saisi, on ne sait pas ce qui reste : la tâche occupe sa part de temps
    # chaque jour, sans rattrapage tassé sur les derniers jours
    if work.effort is None and work.end >= today:
        per_day = DEFAULT_SHARE * work.rate
    else:
        per_day = left / len(days)
    for day in days:
        yield day, per_day


def spread(work: Work, base: date, today: date, months: int) -> list[float]:
    """La charge d'un travail, mois par mois, non arrondie."""
    out = [0.0] * months
    for day, value in daily(work, today):
        k = month_index(day, base)
        if 0 <= k < months:
            out[k] += value
    return out


def load_months(works: list[Work], base: date, today: date, months: int) -> list[float]:
    out = [0.0] * months
    for work in works:
        for k, v in enumerate(spread(work, base, today, months)):
            out[k] += v
    return [round(x, 1) for x in out]


def month_items(
    works: list[Work], base: date, today: date, months: int
) -> list[list[tuple[str, float]]]:
    """Ce qui compose chaque mois (E10) : les travaux qui y pèsent, le plus lourd d'abord."""
    out: list[list[tuple[str, float]]] = [[] for _ in range(months)]
    for work in works:
        for k, v in enumerate(spread(work, base, today, months)):
            if v >= 0.05:
                out[k].append((work.label, round(v, 1)))
    return [sorted(m, key=lambda x: (-x[1], x[0])) for m in out]


def capacity_months(
    aways: list[Away], base: date, today: date, months: int, pct: int, reserve_pct: int
) -> list[float]:
    share = max(0, min(pct, 100)) / 100 * (1 - max(0, min(reserve_pct, 100)) / 100)
    out = []
    for k in range(months):
        first = add_months(base, k)
        last = add_months(base, k + 1).toordinal() - 1
        days = set(business_days(max(first, today), date.fromordinal(last)))
        off = 0.0
        for away in aways:
            for day in business_days(max(away.start, first), min(away.end, date.fromordinal(last))):
                if day in days:
                    off += 0.5 if away.half_day else 1.0
        out.append(round(max(0.0, len(days) - off) * share, 1))
    return out
