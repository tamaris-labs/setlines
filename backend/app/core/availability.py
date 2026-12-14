"""Disponibilité d'une équipe sur une période (0.6.6, décision « Partout », § 12.34) : calcul pur.

Chaque personne compte ses jours ouvrés de la période, moins ses absences (une demi-journée
retire un demi-jour). Une capacité saisie à la main reste prioritaire : elle n'est pas
recalculée ici, l'appelant la garde. Sert au programme à l'échelle et au Planning des sprints.

Nommée `team_capacity` pour ne pas se confondre avec l'outil `capacity` de l'API publique.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Away:
    """Une absence : une personne, une période, une demi-journée ou non."""

    person: Hashable
    start: date
    end: date
    half_day: bool = False


def person_days(person: Hashable, absences: Iterable[Away], days: Iterable[date]) -> float:
    """Jours disponibles d'une personne parmi les jours ouvrés `days`."""
    mine = [a for a in absences if a.person == person]
    total = 0.0
    for d in days:
        off = max(
            (0.5 if a.half_day else 1.0 for a in mine if a.start <= d <= a.end),
            default=0.0,
        )
        total += 1.0 - off
    return total


def team_capacity(
    people: Iterable[Hashable], absences: Iterable[Away], days: Iterable[date]
) -> dict[Hashable, float]:
    """Jours disponibles de chaque personne sur les jours ouvrés `days` (absences retranchées)."""
    absences, days = list(absences), list(days)
    return {p: person_days(p, absences, days) for p in people}
