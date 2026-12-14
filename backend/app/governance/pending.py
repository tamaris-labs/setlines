"""Arbitrages en attente au dossier d'un comité (sortis de `committee.py`, 0.8.2) : ce que le
dossier en montre, et leur texte dans l'Excel et le PDF."""

from __future__ import annotations

import uuid
from datetime import date

from pydantic import BaseModel

from app.core.richtext import plain


class PendingDecision(BaseModel):
    id: uuid.UUID
    question: str
    due_date: date
    recipient: str
    options: list[str] = []
    mine: bool = False  # la personne le rend en séance (0.5.3) : destinataire, ou pour l'instance
    body_id: uuid.UUID | None = None  # adressé à une instance (0.5.3)
    #: Demande d'investissement (0.8.2) : son montant, vide pour qui ne voit pas les montants
    investment: bool = False
    amount: float | None = None


def pending_text(p: PendingDecision) -> str:
    """La question d'un arbitrage au dossier (Excel, PDF), précédée du montant d'une demande
    d'investissement quand la personne le voit."""
    if not p.investment:
        return plain(p.question)
    if p.amount:
        what = f"Investissement de {p.amount:,.0f} €".replace(",", "\u202f")
    else:
        what = "Investissement"
    return f"{what} : {plain(p.question)}"
