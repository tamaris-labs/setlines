"""Réglage des gestes de l'assistant (rc.23, puis 0.6.0) : modules où l'organisation laisse
l'assistant proposer des écritures. Au socle : le réglage se garde et se relit ; les gestes
eux-mêmes sont de la version Pro (`app/pro/ai/actions.py`), branchés par le registre
d'extensions (`core/extensions.proposal_tools`)."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError

from app.core.auth import Context

MODULES: dict[str, str] = {
    "planning": "Planning (tâches, jalons, dates, liens)",
    "instances": "Instances (séances, ordre du jour, compte rendu, décisions)",
    "actions": "Actions (RIDA)",
    "risks": "Risques et opportunités",
    "project": "Projet (fiche et météo)",
    "arbitrations": "Arbitrages",
    "exchanges": "Échanges (messages)",
    # 0.1.2 (suite de #198)
    "budget": "Budget (lignes prévues)",
    "team": "Équipe du projet (rôles)",
    "portfolio": "Portefeuille (rang des projets)",
}
MAX_BATCH = 20


def enabled_modules(ctx: Context) -> list[str]:
    """Modules où l'assistant peut proposer des écritures ; vide : lecture seule."""
    chosen = ctx.tenant.ai_actions or []
    return [m for m in MODULES if m in chosen]


def reason_of(error: Exception) -> str:
    if isinstance(error, HTTPException):
        return str(error.detail)
    if isinstance(error, ValidationError):
        first: dict[str, Any] = dict(error.errors()[0]) if error.errors() else {}
        where = ".".join(str(x) for x in first.get("loc", ()))
        return f"Argument invalide{f' ({where})' if where else ''} : {first.get('msg', error)}"
    if isinstance(error, KeyError | TypeError):
        return "Argument invalide"
    return str(error)
