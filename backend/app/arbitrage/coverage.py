"""Sur quoi reposent les chiffres d'un scénario (0.5.2, lot 2) : couverture de bout en bout.

Pour les projets actifs comptés par l'arbitrage, la part qui a une charge placée, un budget et
des dates ; les projets non visibles comptés à part ; les demandes simulées sans montant dites.
Sous le seuil (décision du propriétaire du 28/11, question 3 : 80 %, fixe), pour la charge ou le
budget, les chiffres sont « partiels ». Module pur, repris par l'atelier, Peak et le rejeu.
"""

from __future__ import annotations

from typing import NamedTuple

#: En dessous, une option est marquée « chiffres partiels » (charge ou budget)
PARTIAL_BELOW = 80


class Facts(NamedTuple):
    """Ce qu'un projet actif apporte aux chiffres."""

    load: bool
    budget: bool
    dates: bool


def share(part: int, whole: int) -> int:
    return round(100 * part / whole) if whole else 100


def coverage(projects: list[Facts], hidden: int = 0) -> dict:
    """Couverture des chiffres : nombres, parts en pour cent, et si elle est partielle."""
    n = len(projects)
    with_load = sum(1 for p in projects if p.load)
    with_budget = sum(1 for p in projects if p.budget)
    with_dates = sum(1 for p in projects if p.dates)
    out = {
        "projects": n,
        "with_load": with_load,
        "share": share(with_load, n),
        "with_budget": with_budget,
        "budget_share": share(with_budget, n),
        "with_dates": with_dates,
        "dates_share": share(with_dates, n),
        "hidden": hidden,
        "threshold": PARTIAL_BELOW,
    }
    out["partial"] = bool(n) and (
        out["share"] < PARTIAL_BELOW or out["budget_share"] < PARTIAL_BELOW
    )
    return out


def with_extras(cov: dict, extras: list, amounts: bool) -> dict:
    """Les demandes simulées du scénario : leur nom, si leur budget est estimé (P14), et ce
    budget à qui voit les montants."""
    return {
        **cov,
        "extras": [
            {
                "name": e.name,
                "budgeted": e.budget is not None,
                "budget": e.budget if amounts else None,
            }
            for e in extras
        ],
    }


def of_leaves(active: list, without: list, hidden: int) -> dict:
    """Couverture des projets actifs de l'arbitrage (`Leaf`) : charge, budget prévu, dates."""
    no_load = {id(x) for x in without}
    return coverage(
        [
            Facts(
                load=id(x) not in no_load,
                budget=bool(x.project.budget_planned),
                dates=x.project.start_date is not None and x.project.end_date is not None,
            )
            for x in active
        ],
        hidden,
    )


def scenario_actions(scenario) -> dict:
    """Gestes du scénario sur ses projets. « Remplacer par… » (0.5.2) : le projet remplacé est
    arrêté, la demande prend sa place (son rang) sur la capacité ainsi libérée."""
    from app.arbitrage.schemas import PeakAction

    actions = dict(scenario.actions) if scenario else {}
    for extra in scenario.extras if scenario else []:
        if extra.replaces is not None:
            actions[extra.replaces] = PeakAction(action="stop")
    return actions
