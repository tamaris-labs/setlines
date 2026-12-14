"""Agilité (lot L9) : définitions par défaut et métriques. Module pur : dates et nombres seulement.

- Burndown : points restants jour après jour dans un sprint, face à la droite idéale.
- Burnup : périmètre et points finis cumulés (on voit le périmètre bouger).
- Vélocité : points finis par sprint clos ; le Inter-sprint en est exclu.
- Flux cumulé (Kanban) : nombre de stories par statut, jour après jour.
- Délai de traversée : de la création (lead time) ou du démarrage (cycle time) jusqu'au fini.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

DEFAULT_DOR = [
    ("valeur", "La valeur pour l'usager est écrite (en tant que…, je veux…, afin de…)"),
    ("criteres", "Les critères d'acceptation sont connus"),
    ("estimee", "La story est estimée en points"),
    ("dependances", "Ses dépendances sont levées ou connues"),
]
DEFAULT_DOD = [
    ("code", "Développée et relue"),
    ("tests", "Tests écrits et passés"),
    ("recette", "Recette faite par le responsable du besoin"),
    ("doc", "Documentation et aide à jour"),
]
POKER_DECK = [0, 1, 2, 3, 5, 8, 13, 21, 40, 100]


def default_definitions() -> dict:
    return {
        "dor": [{"id": k, "text": t} for k, t in DEFAULT_DOR],
        "dod": [{"id": k, "text": t} for k, t in DEFAULT_DOD],
    }


def missing(checked: list, items: list[dict]) -> list[str]:
    """Critères non cochés (textes), dans l'ordre de la définition."""
    done = set(checked or [])
    return [i["text"] for i in items if i["id"] not in done]


def days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


@dataclass
class Item:
    points: int
    done_on: date | None = None
    added_on: date | None = None  # ajoutée au sprint après le début (burnup)


def burndown(items: list[Item], start: date, end: date, today: date) -> list[dict]:
    """Une ligne par jour : idéal, et restant tant que le jour est passé."""
    total = sum(i.points for i in items)
    span = max((end - start).days, 1)
    out = []
    for d in days(start, end):
        done = sum(i.points for i in items if i.done_on and i.done_on <= d)
        out.append(
            {
                "date": d,
                "ideal": round(total * (1 - (d - start).days / span), 1),
                "remaining": total - done if d <= today else None,
            }
        )
    return out


def burnup(items: list[Item], start: date, end: date, today: date) -> list[dict]:
    out = []
    for d in days(start, end):
        if d > today:
            out.append({"date": d, "scope": None, "done": None})
            continue
        scope = sum(i.points for i in items if not i.added_on or i.added_on <= d)
        done = sum(i.points for i in items if i.done_on and i.done_on <= d)
        out.append({"date": d, "scope": scope, "done": done})
    return out


@dataclass
class SprintFacts:
    name: str
    kind: str  # sprint, lull
    status: str  # planned, active, closed
    committed: int | None
    done: int | None


def velocity(sprints: list[SprintFacts], window: int = 3) -> dict:
    """Points finis par sprint clos (hors Lull) et moyenne des derniers sprints."""
    closed = [s for s in sprints if s.kind == "sprint" and s.status == "closed"]
    rows = [{"name": s.name, "committed": s.committed or 0, "done": s.done or 0} for s in closed]
    recent = [r["done"] for r in rows[-window:]]
    return {
        "sprints": rows,
        "average": round(sum(recent) / len(recent), 1) if recent else None,
        "excluded": [s.name for s in sprints if s.kind in ("lull", "kickoff")],
    }


@dataclass
class Flow:
    created: date
    changes: list[tuple[date, str]] = field(default_factory=list)  # (jour, statut)


def status_on(flow: Flow, d: date) -> str | None:
    if d < flow.created:
        return None
    current = "todo"
    for day, status in flow.changes:
        if day <= d:
            current = status
    return current


def cumulative_flow(flows: list[Flow], start: date, end: date) -> list[dict]:
    out = []
    for d in days(start, end):
        counts = {"todo": 0, "doing": 0, "done": 0}
        for f in flows:
            s = status_on(f, d)
            if s:
                counts[s] += 1
        out.append({"date": d, **counts})
    return out


def _stats(values: list[int]) -> dict:
    if not values:
        return {"count": 0, "average": None, "p85": None}
    ordered = sorted(values)
    index = max(0, int(round(0.85 * len(ordered) + 0.49)) - 1)
    return {
        "count": len(values),
        "average": round(sum(values) / len(values), 1),
        "p85": ordered[min(index, len(ordered) - 1)],
    }


def flow_times(rows: list[tuple[date, date | None, date | None]]) -> dict:
    """rows : (créée, démarrée, finie). Délais en jours calendaires."""
    lead = [(done - created).days for created, _, done in rows if done]
    cycle = [(done - started).days for _, started, done in rows if done and started]
    return {"lead": _stats(lead), "cycle": _stats(cycle)}
