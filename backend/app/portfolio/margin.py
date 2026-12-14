"""Marge calculée et jours vendus d'un projet client (0.5.0, lot 6).

`project.margin_mode` : `entered` (par défaut, la marge réalisée est saisie, comme avant) ou
`computed` (choisi par le chef de projet) : marge réalisée = chiffre d'affaires réalisé − achats
réalisés (factures du projet, `budget_spent`) − temps valorisés (temps qui coûtent,
`resources/validated.py` : sur un projet à temps validés, les semaines validées seules ; au taux
de l'équipe). Les jours sans taux ne sont pas valorisés : l'écran les dit (« jours non
valorisés ») plutôt que de les compter à zéro sans le dire.

`project.sold_days` (jours vendus, facultatif) se compare aux jours facturables consommés
(temps saisis marqués facturables). Rien n'en sort par personne ; tout est retiré à qui ne voit
pas les montants (`_client_amounts`).
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select

from app.projects.models import Project
from app.resources.models import TimeEntry
from app.resources.validated import pending_days, time_costs

MODES = ("entered", "computed")


def computed_margin(
    revenue: float | None, purchases: float | None, time_cost: float | None
) -> float | None:
    """Marge réalisée calculée (pur) ; vide sans chiffre d'affaires réalisé."""
    if revenue is None:
        return None
    return round(revenue - (purchases or 0) - (time_cost or 0), 2)


def _money(value) -> float | None:
    return float(value) if value is not None else None


def margin_figures(session, tenant_id: uuid.UUID, projects: list[Project]) -> dict:
    """Par projet client à marge calculée ou à jours vendus : marge, coût des temps, jours non
    valorisés, jours facturables consommés. En trois requêtes pour toute la liste."""
    computed = [p for p in projects if p.margin_mode == "computed"]
    sold = [p for p in projects if p.sold_days is not None]
    costs = time_costs(session, tenant_id, [p.id for p in computed]) if computed else {}
    pending = pending_days(session, [p.id for p in computed]) if computed else {}
    consumed: dict = {}
    if sold:
        consumed = dict(
            session.execute(
                select(TimeEntry.project_id, func.sum(TimeEntry.half_days))
                .where(
                    TimeEntry.project_id.in_([p.id for p in sold]),
                    TimeEntry.billable.is_(True),
                )
                .group_by(TimeEntry.project_id)
            ).all()
        )
    out: dict = {}
    for p in computed:
        cost, unrated = costs.get(p.id, (0.0, 0.0))
        out[p.id] = {
            "margin_actual": computed_margin(
                _money(p.revenue_actual), float(p.budget_spent or 0), cost
            ),
            "time_cost": round(cost, 2),
            "unrated_days": unrated,
            "pending_days": pending.get(p.id, 0.0),
        }
    for p in sold:
        out.setdefault(p.id, {})["consumed_days"] = (consumed.get(p.id) or 0) / 2
    return out
