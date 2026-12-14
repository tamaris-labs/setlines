"""Budget d'un projet réparti par exercice dans la vue Arbitrage (P14, 0.5.1) : au prorata de
la charge que le scénario place mois par mois."""

from __future__ import annotations

from datetime import date

from app.arbitrage.peak import Result


def spread(placement, amount: float, base: date) -> dict[str, float]:
    """Un montant réparti par exercice au prorata de la charge consommée mois par mois."""
    months: dict[int, float] = {}
    for per_team in placement.consumed.values():
        for month, load in per_team.items():
            months[month] = months.get(month, 0.0) + load
    if not months and placement.start is not None and placement.end is not None:
        span = range(max(placement.start, 0), max(placement.end, 0) + 1)
        months = dict.fromkeys(span, 1.0)
    total = sum(months.values()) or 1.0
    out: dict[str, float] = {}
    for month, part in months.items():
        year = str(base.year + (base.month - 1 + month) // 12)
        out[year] = out.get(year, 0.0) + amount * part / total
    return out


def extra_budget_by_year(extra, result: Result, base: date) -> dict[str, float]:
    """Budget d'une demande simulée, au prorata de sa charge placée."""
    placement = result.placements.get(f"extra:{extra.key}")
    if placement is None or not extra.budget or placement.state in ("unplannable", "stopped"):
        return {}
    return spread(placement, extra.budget, base)
