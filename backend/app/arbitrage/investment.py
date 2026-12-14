"""Demande d'investissement (0.8.2, gouvernance d'entreprise, choix A du propriétaire du 05/12) :
un arbitrage adressé au comité d'investissement, avec le montant demandé et trois options fixes,
engager, différer, refuser. Le montant suit les droits sur les montants du projet."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from app.arbitrage.models import ArbitrationRequest

#: Les trois options fixes, dans cet ordre ; traduites à l'affichage
INVESTMENT_OPTIONS = ("Engager", "Différer", "Refuser")
Kind = Literal["decision", "investment"]


def investment_terms(kind: str, amount: float | None) -> tuple[tuple[str, ...], float | None]:
    """Options imposées et montant gardé : pour un investissement, les options fixes et le
    montant, obligatoire ; pour une décision, ses propres options et aucun montant."""
    if kind != "investment":
        return (), None
    if amount is None:
        raise ValueError("Indiquez le montant demandé")
    return INVESTMENT_OPTIONS, amount


def asked(r: ArbitrationRequest) -> str:
    """Début de la ligne du journal : le montant d'une demande d'investissement n'y figure pas
    (le journal se lit sans les droits sur les montants)."""
    return "Demande d'investissement adressée" if r.kind == "investment" else "Arbitrage demandé"
