"""Risques : échelle, criticité et zones de la matrice probabilité × impact.

Module pur (aucune requête en base), étude `docs/etudes/risques.md`, lots R1 et R3 (rc.7).

- Échelle 4 × 4 par défaut : probabilité et impact de 1 à 4 (pas de « milieu » refuge).
- Criticité = probabilité × impact, de 1 à 16.
- Quatre zones : faible (≤ 3), modérée (4 à 8), forte (9 à 11), critique (12 et plus).
- La gravité historique (faible / moyenne / élevée) est **calculée** depuis la criticité :
  faible ≤ 3, moyenne 4 à 8, élevée ≥ 9. Elle reste stockée pour la synthèse, les supports de
  séance figés et les exports, qui la lisent déjà.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

SCALE = 4

#: Gravité historique → probabilité × impact, pour la reprise et les clients qui n'envoient que
#: la gravité (modèles de projet, assistant de création). Décision rc.7 : moyenne → 3 × 2 et
#: élevée → 3 × 4 comme recommandé ; faible → 1 × 2 et non 2 × 2, qui donnerait 4, soit une
#: gravité « moyenne » : la reprise ne doit changer la gravité d'aucun risque existant.
LEGACY = {"low": (1, 2), "medium": (3, 2), "high": (3, 4)}

ZONES = ("low", "moderate", "high", "critical")


def criticality(probability: int, impact: int) -> int:
    return probability * impact


def zone_of(value: int) -> str:
    """Zone de la matrice pour une criticité."""
    if value >= 12:
        return "critical"
    if value >= 9:
        return "high"
    if value >= 4:
        return "moderate"
    return "low"


def severity_of(value: int) -> str:
    """Gravité historique (faible, moyenne, élevée) pour une criticité."""
    if value >= 9:
        return "high"
    if value >= 4:
        return "medium"
    return "low"


def legacy_place(severity: str | None) -> tuple[int, int]:
    return LEGACY.get(severity or "medium", LEGACY["medium"])


def clamp(value: int) -> int:
    return max(1, min(SCALE, value))


@dataclass(frozen=True)
class Placed:
    """Un risque ouvert à compter dans la matrice ; `listed` est faux pour un projet que la
    personne ne lit pas en détail (confidentiel vu d'en haut) : compté, jamais nommé."""

    probability: int
    impact: int
    listed: bool


def cells(risks: Iterable[Placed]) -> list[dict]:
    """Les seize cases (probabilité décroissante, impact croissant), toujours toutes : une case
    vide se voit. `count` compte tout ; `hidden` la part qui ne sera pas listée."""
    grid = {(p, i): [0, 0] for p in range(SCALE, 0, -1) for i in range(1, SCALE + 1)}
    for r in risks:
        key = (clamp(r.probability), clamp(r.impact))
        grid[key][0] += 1
        if not r.listed:
            grid[key][1] += 1
    return [
        {
            "probability": p,
            "impact": i,
            "criticality": criticality(p, i),
            "zone": zone_of(criticality(p, i)),
            "count": count,
            "hidden": hidden,
        }
        for (p, i), (count, hidden) in grid.items()
    ]


def worst(values: Iterable[int]) -> int:
    """Pire criticité ouverte d'un projet ; 0 s'il n'a aucun risque ouvert."""
    return max(values, default=0)
