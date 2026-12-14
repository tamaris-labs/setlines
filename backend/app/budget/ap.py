"""AP/CP et enveloppes pluriannuelles (0.5.1, lots 2 et 3) : calculs sans base ni interface.

- **CP en vigueur** d'un exercice = CP voté − reports qui en partent + reports qui y arrivent.
  Les reports ne changent ni l'AP ni le total des CP.
- **Consommé** d'un CP = le **mandaté** (factures payées dans l'exercice, décision 5 du 28/11) :
  un report porte au plus sur « CP en vigueur − mandaté » de l'exercice qu'il quitte, et va à
  l'exercice suivant.
- **Engagé** à l'exercice de la commande, **réalisé** à la date de facture, **mandaté** à la date
  de paiement ; investissement (CAPEX) seul, commandes annulées exclues.
- **Couverture d'un programme** : l'AP d'un programme couvre ses sous-projets (règle du
  programme de la 0.5.0 : brouillons exclus d'un programme lancé), hors ceux qui gardent leur AP
  propre, avec tout ce qu'ils contiennent (décision 4 : elles coexistent).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

KEYS = ("committed", "spent", "paid")


@dataclass
class Carry:
    from_year: int
    to_year: int
    amount: float


@dataclass
class Node:
    """Un projet de l'arbre d'un programme : a-t-il son AP, est-il en brouillon, ses enfants."""

    id: Any
    has_ap: bool = False
    draft: bool = False
    children: list[Node] = field(default_factory=list)


def coverage(root: Node, launched: bool) -> tuple[list[Node], list[Node]]:
    """Sous-projets (feuilles) couverts par l'AP de `root`, et sous-projets qui ont leur AP
    propre (suivis à part, avec ce qu'ils contiennent). Un brouillon d'un programme lancé n'est
    ni couvert ni compté (règle du programme)."""
    covered: list[Node] = []
    own: list[Node] = []

    def walk(n: Node) -> None:
        for c in n.children:
            if launched and c.draft:
                continue
            if c.has_ap:
                own.append(c)
            elif c.children:
                walk(c)
            else:
                covered.append(c)

    walk(root)
    return covered, own


def in_force(voted: dict[int, float], carries: list[Carry]) -> dict[int, float]:
    """CP en vigueur par exercice."""
    out: dict[int, float] = defaultdict(float)
    for y, v in voted.items():
        out[y] += v
    for c in carries:
        out[c.from_year] -= c.amount
        out[c.to_year] += c.amount
    return {y: round(v, 2) for y, v in out.items()}


def carry_room(
    voted: dict[int, float], carries: list[Carry], paid: dict[int, float], year: int
) -> float:
    """Ce qu'on peut encore reporter de `year` : CP en vigueur − mandaté, jamais négatif."""
    left = in_force(voted, carries).get(year, 0.0) - paid.get(year, 0.0)
    return round(max(0.0, left), 2)


def check_carry(
    voted: dict[int, float],
    carries: list[Carry],
    paid: dict[int, float],
    from_year: int,
    to_year: int,
    amount: float,
) -> str | None:
    """Motif du refus d'un report, ou None s'il est possible."""
    if to_year != from_year + 1:
        return "Un report va d'un exercice au suivant"
    if amount <= 0:
        return "Le montant d'un report est positif"
    room = carry_room(voted, carries, paid, from_year)
    if amount > room + 0.005:
        left = f"{room:,.2f} €".replace(",", " ").replace(".", ",")
        return f"Non consommé en {from_year} : {left} au plus à reporter"
    return None


def check_cancel(
    voted: dict[int, float], carries: list[Carry], paid: dict[int, float], carry: Carry
) -> int | None:
    """Annuler un report : l'exercice d'arrivée doit garder de quoi couvrir son mandaté et ses
    propres reports. Rend l'exercice qui ne le pourrait plus, ou None."""
    rest = [c for c in carries if c is not carry]
    force = in_force(voted, rest)
    year = carry.to_year
    if force.get(year, 0.0) + 0.005 < paid.get(year, 0.0):
        return year
    return None


def check_revision(
    voted: dict[int, float], carries: list[Carry], paid: dict[int, float]
) -> int | None:
    """Réviser l'AP garde les reports : un CP voté revu à la baisse doit encore couvrir ce qui
    en a été reporté. Rend le premier exercice dont le CP en vigueur deviendrait négatif."""
    for y, v in sorted(in_force(voted, carries).items()):
        if v < -0.005:
            return y
    return None


def schedule(
    amount: float,
    voted: dict[int, float],
    carries: list[Carry],
    facts: dict[int, dict[str, float]],
) -> dict:
    """Échéancier d'une AP : une ligne par exercice (voté, reports, CP en vigueur, engagé,
    réalisé, mandaté, CP restants), totaux et signaux."""
    force = in_force(voted, carries)
    years = sorted(set(force) | set(facts))
    came: dict[int, list[tuple[int, float]]] = defaultdict(list)
    went: dict[int, list[tuple[int, float]]] = defaultdict(list)
    for c in carries:
        went[c.from_year].append((c.to_year, c.amount))
        came[c.to_year].append((c.from_year, c.amount))
    rows = []
    for y in years:
        done = facts.get(y, {})
        cp = force.get(y, 0.0)
        row = {
            "fiscal_year": y,
            "voted": round(voted.get(y, 0.0), 2),
            "carried_in": round(sum(a for _, a in came[y]), 2),
            "carried_out": round(sum(a for _, a in went[y]), 2),
            "amount": round(cp, 2),
            **{k: round(done.get(k, 0.0), 2) for k in KEYS},
        }
        row["remaining"] = round(cp - row["paid"], 2)
        row["carry_room"] = round(max(0.0, row["remaining"]), 2)
        #: Engagé de l'exercice au-delà de son CP en vigueur
        row["over"] = round(max(0.0, row["committed"] - cp), 2)
        rows.append(row)
    total = round(sum(voted.values()), 2)
    totals = {k: round(sum(r[k] for r in rows), 2) for k in KEYS}
    return {
        "credits": rows,
        "credits_total": total,
        #: CP non répartis (AP − somme des CP) : positif, il en reste à échelonner
        "unscheduled": round(amount - total, 2),
        **totals,
        "remaining": round(amount - totals["paid"], 2),
        #: Engagé au-delà de l'AP
        "over_ap": round(max(0.0, totals["committed"] - amount), 2),
    }
