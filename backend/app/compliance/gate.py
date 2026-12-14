"""Portes de conformité (0.5.3, L12) : module pur, sans base ni import de `projects`.

Des points en entrée (ceux des check-lists actives de la porte, projet par projet), les manques en
sortie. Un point obligatoire manque tant qu'il n'est ni « fait » ni « sans objet ». Mode
« avertir » : le geste se fait, le journal garde les manques ; mode « bloquer » : le geste est
refusé tant qu'un point obligatoire d'une check-list bloquante manque. Personne ne passe outre,
administration comprise (décision du 29/11, question 5).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

CLOSED_STATES = ("done", "not_applicable")


@dataclass(frozen=True)
class GatePoint:
    project_id: uuid.UUID
    project_name: str
    template: str
    label: str
    required: bool
    state: str
    mode: str


@dataclass
class GateResult:
    #: Points obligatoires manquants, dans l'ordre des projets puis des check-lists
    missing: list[GatePoint] = field(default_factory=list)
    #: Projets passés à la porte ensemble (un projet et ses sous-projets) : nommés s'ils sont
    #: plusieurs
    checked: int = 1

    @property
    def blocking(self) -> list[GatePoint]:
        return [p for p in self.missing if p.mode == "block"]

    @property
    def blocked(self) -> bool:
        return bool(self.blocking)

    def by_project(self, blocking_only: bool = False) -> dict[uuid.UUID, list[GatePoint]]:
        out: dict[uuid.UUID, list[GatePoint]] = {}
        for p in self.blocking if blocking_only else self.missing:
            out.setdefault(p.project_id, []).append(p)
        return out

    def lines(self, blocking_only: bool = False) -> list[str]:
        """« Projet : AIPD : point », une ligne par manque (le nom du projet si plusieurs)."""
        points = self.blocking if blocking_only else self.missing
        several = self.checked > 1 or len({p.project_id for p in points}) > 1
        return [
            f"{p.project_name} : {p.template} : {p.label}"
            if several
            else f"{p.template} : {p.label}"
            for p in points
        ]


def check(points: list[GatePoint], checked: int = 1) -> GateResult:
    """Les manques d'une porte : points obligatoires ni faits ni sans objet."""
    return GateResult([p for p in points if p.required and p.state not in CLOSED_STATES], checked)


def summary(done: int, total: int, missing_required: int) -> str:
    """« 4 sur 6, 2 obligatoires manquants »."""
    text = f"{done} sur {total}"
    if missing_required == 1:
        return f"{text}, 1 obligatoire manquant"
    if missing_required:
        return f"{text}, {missing_required} obligatoires manquants"
    return text
