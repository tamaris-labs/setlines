"""Compteurs d'usage qu'un domaine prête aux suggestions de l'organisation (0.4.2).

Un domaine enregistre ici une fonction qui compte un signal d'usage (par exemple, les personnes
surchargées sur deux projets) ; les suggestions la lisent par son nom, sans importer le domaine
(un domaine n'importe pas un autre domaine, `scripts/structure.py imports`). La fonction reçoit le
contexte de droits de la personne qui demande, et ne lit que par lui.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.core.auth import Context

UsageCounter = Callable[["Context"], int]

COUNTERS: dict[str, UsageCounter] = {}


def usage_counter(name: str) -> Callable[[UsageCounter], UsageCounter]:
    """Enregistre la fonction sous `name` ; un second enregistrement du même nom la remplace."""

    def keep(fn: UsageCounter) -> UsageCounter:
        COUNTERS[name] = fn
        return fn

    return keep


def count(name: str, ctx: Context) -> int:
    """Le signal `name`, ou 0 si aucun domaine ne l'a enregistré."""
    fn = COUNTERS.get(name)
    return fn(ctx) if fn else 0
