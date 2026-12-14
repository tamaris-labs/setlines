"""Calculs sans base d'un incrément à l'échelle (0.6.7, § 12.38) : prévisibilité d'une équipe,
état d'une feature, répartition réalisée de la capacité. Fonctions pures, testées par table de
cas (`tests/test_increment_figures.py`). Aucune ne mélange deux équipes : l'appelant les sert une
équipe à la fois, après le filtre de droits.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

#: États d'une feature, écrits en texte à l'écran (« En retard » en gras, jamais en couleur)
UPCOMING, ONGOING, LATE, DONE = "upcoming", "ongoing", "late", "done"


@dataclass(frozen=True)
class Objective:
    committed: bool
    planned: int | None
    actual: int | None


def predictability(objectives: list[Objective], closed: bool) -> float | None:
    """Valeur obtenue ÷ valeur prévue des objectifs engagés ; les objectifs non engagés comptent
    seulement au numérateur. « Non calculée » (None) avant la clôture, ou sans objectif engagé
    qui ait une valeur prévue."""
    if not closed:
        return None
    planned = sum(o.planned or 0 for o in objectives if o.committed)
    if planned <= 0:
        return None
    return sum(o.actual or 0 for o in objectives) / planned


def feature_state(done: int, total: int, started: int, target_end: date | None, today: date) -> str:
    """État d'une feature, d'après les stories qu'on en voit :
    - terminée quand toutes ses stories le sont (au moins une) ;
    - en retard quand l'itération visée est finie sans qu'elle le soit ;
    - en cours dès qu'une story est commencée ou terminée ;
    - à venir sinon."""
    if total > 0 and done == total:
        return DONE
    if target_end is not None and today > target_end:
        return LATE
    if done or started:
        return ONGOING
    return UPCOMING


@dataclass(frozen=True)
class Done:
    """Ce qu'une équipe a terminé : poids (points en Scrum, 1 par élément en Kanban) et sorte
    (`feature`, `enabler` ou `maintenance` quand la story n'a pas de feature)."""

    weight: int
    kind: str


def split(done: list[Done]) -> dict[str, float] | None:
    """Part réalisée de chaque sorte pour **une** équipe, en pourcentages ; None sans rien de
    terminé. Les parts de deux équipes ne s'additionnent pas (points et éléments différent)."""
    total = sum(d.weight for d in done)
    if total <= 0:
        return None
    out = {"feature": 0.0, "enabler": 0.0, "maintenance": 0.0}
    for d in done:
        out[d.kind] += d.weight
    return {k: round(100 * v / total, 1) for k, v in out.items()}
