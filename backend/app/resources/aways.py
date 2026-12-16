"""Absences des personnes, prêtes pour le calcul de leur capacité (sorti de `teams.py` à la
1.1.7) : celles qui finissent à partir du mois en cours, par personne."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.arbitrage.months import month_start
from app.core.auth import Context
from app.models import Absence
from app.resources import workload


def aways_of(ctx: Context, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[workload.Away]]:
    out: dict[uuid.UUID, list[workload.Away]] = {u: [] for u in user_ids}
    if not user_ids:
        return out
    rows = ctx.session.scalars(
        select(Absence).where(
            Absence.tenant_id == ctx.tenant.id,
            Absence.user_id.in_(user_ids),
            Absence.end_date >= month_start(ctx.today),
        )
    )
    for a in rows:
        out[a.user_id].append(workload.Away(a.start_date, a.end_date, a.half_day))
    return out
