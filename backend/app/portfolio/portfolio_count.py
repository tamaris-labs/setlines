"""Règle unique de comptage du portefeuille (décision D-22, #302).

Un seul chiffre fait foi pour « le nombre de projets » : les projets **en cours** (lancés ou
suspendus), hors programmes, qu'on les lise ou qu'ils soient confidentiels (ligne masquée). Le
reste n'est pas caché, il est dit à côté : « et 1 en préparation, 1 terminé ». La liste des
projets, la Vue d'ensemble (`frontend/src/lib/portfolioCount.ts`), le tableau de bord et
l'assistant appliquent cette règle ; `tests/test_portfolio_count.py` compare leurs totaux.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from app.models import ProjectStatus

#: Statuts comptés dans le portefeuille
IN_PROGRESS = frozenset({ProjectStatus.active, ProjectStatus.suspended})
#: Statuts dits « terminés » à côté du chiffre
CLOSED = frozenset({ProjectStatus.done, ProjectStatus.stopped})


def counted(project) -> bool:
    """Le projet entre-t-il dans les totaux du portefeuille ?"""
    return project.status in IN_PROGRESS


@dataclass(frozen=True)
class Tally:
    #: Projets en cours, confidentiels compris
    count: int
    #: Dont confidentiels masqués
    masked: int
    #: Laissés de côté : en préparation, terminés ou arrêtés
    preparing: int
    closed: int


def tally(leaves: Iterable, is_masked: Callable[[object], bool]) -> Tally:
    """Compte des projets feuilles visibles (lisibles ou masqués) selon la règle unique."""
    leaves = list(leaves)
    kept = [p for p in leaves if counted(p)]
    return Tally(
        count=len(kept),
        masked=sum(1 for p in kept if is_masked(p)),
        preparing=sum(1 for p in leaves if p.status == ProjectStatus.draft),
        closed=sum(1 for p in leaves if p.status in CLOSED),
    )
