"""Score sur 100 d'une notation (demandes et projets en cours, 0.5.2) : module pur.

Une notation est une liste de couples (poids, note de 0 à 5) ; le score est la moyenne des notes
pondérée par les poids, ramenée à 100. Les demandes la calculent sur leurs critères actifs, les
projets sur le nom et le poids gardés le jour de la notation (note figée).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime


def weighted(pairs: list[tuple[int, int]]) -> int | None:
    """Score sur 100 de couples (poids, note) ; sans note ou sans poids, pas de score."""
    total = sum(w for w, _ in pairs)
    if not pairs or not total:
        return None
    return round(100 * sum(w * v for w, v in pairs) / (5 * total))


@dataclass
class Notation:
    """Une notation d'un projet : toutes les lignes enregistrées d'un même geste."""

    scored_on: date
    created_at: datetime
    author: str | None
    #: (identifiant du critère, nom, poids, note), tels que ce jour-là
    items: list[tuple[uuid.UUID | None, str, int, int]] = field(default_factory=list)

    @property
    def score(self) -> int | None:
        return weighted([(w, v) for _, _, w, v in self.items])


def notations(rows: list) -> list[Notation]:
    """Les notations d'un projet, de la plus récente à la plus ancienne. Les lignes d'un même
    enregistrement partagent leur instant de création."""
    by: dict[datetime, Notation] = {}
    for r in rows:
        n = by.setdefault(r.created_at, Notation(r.scored_on, r.created_at, r.author))
        n.items.append((r.criterion_id, r.criterion_name, r.weight, r.value))
    return sorted(by.values(), key=lambda n: (n.scored_on, n.created_at), reverse=True)


def trend(history: list[Notation]) -> dict:
    """Dernière note, date, et l'évolution depuis la précédente (« en baisse de 8 depuis le 3
    octobre ») ; rien ne bouge sans nouvelle notation."""
    if not history:
        return {"score": None, "scored_on": None, "previous": None, "previous_on": None}
    last, before = history[0], history[1] if len(history) > 1 else None
    return {
        "score": last.score,
        "scored_on": last.scored_on,
        "previous": before.score if before else None,
        "previous_on": before.scored_on if before else None,
    }


#: Critères de notation des demandes, dits pour une collectivité
DEFAULT_CRITERIA = [
    ("Valeur pour les usagers", "Bénéfice pour les habitants, les agents ou les élus", 3),
    ("Obligation ou urgence", "Échéance légale, sécurité, continuité de service", 3),
    ("Alignement stratégique", "Cohérence avec le projet de mandat et les schémas directeurs", 2),
    ("Risque à ne rien faire", "Conséquences si le besoin n'est pas traité", 2),
    ("Facilité de mise en œuvre", "5 : simple et peu coûteux ; 0 : lourd et incertain", 1),
]
#: Les mêmes critères, dits pour une entreprise (0.1.14) : ni habitants, ni élus, ni mandat
PRIVATE_CRITERIA = [
    ("Valeur pour les clients", "Bénéfice pour les clients, les équipes ou la direction", 3),
    DEFAULT_CRITERIA[1],
    ("Alignement stratégique", "Cohérence avec le plan stratégique et les schémas directeurs", 2),
    DEFAULT_CRITERIA[3],
    DEFAULT_CRITERIA[4],
]
