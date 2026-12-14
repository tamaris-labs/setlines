"""Compteurs d'erreurs de l'instance pour l'agent de la machine (0.8.1, Solidité serveur, lot 4d).

Route de `/api/management`, à part de `management.py` pour la taille du fichier : même jeton
d'instance, portée « observer ». Les nombres viennent de `app/core/observability.py`.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.identity.management import AgentDep

router = APIRouter(prefix="/api/management", tags=["management"])


class ErrorCountOut(BaseModel):
    day: date
    status: int
    #: Code stable du refus (« project.not_found », « validation.failed », « server_error »)
    code: str
    count: int


@router.get("/errors", response_model=list[ErrorCountOut])
def instance_errors(
    agent: AgentDep, days: Annotated[int, Query(ge=1, le=30)] = 7
) -> list[ErrorCountOut]:
    """Réponses en erreur par jour, statut et code (0.8.1, Solidité serveur, lot 4d) : des
    nombres, ni organisation, ni personne, ni adresse. Ce processus verse d'abord les siens ; les
    autres versent les leurs chaque minute (`app/core/observability.py`)."""
    agent.need("observer")
    from app.core.models import ErrorTally
    from app.core.observability import flush

    # Un versement en échec ne cache pas ce qui est déjà versé (1.0.0) : les compteurs de ce
    # processus restent en mémoire pour le prochain versement
    try:
        flush(agent.session)
    except Exception:
        agent.session.rollback()
        logging.getLogger(__name__).warning("Compteurs d'erreurs non versés", exc_info=True)
    since = datetime.now(UTC).date() - timedelta(days=days - 1)  # jour UTC, comme le compte
    rows = agent.session.scalars(
        select(ErrorTally)
        .where(ErrorTally.day >= since)
        .order_by(ErrorTally.day.desc(), ErrorTally.count.desc(), ErrorTally.code)
    )
    return [ErrorCountOut(day=r.day, status=r.status, code=r.code, count=r.count) for r in rows]
