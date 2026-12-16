"""Calculs purs du budget (sortis de `budget.py`, 0.5.0) : engagé, consolidation par exercice,
TVA, marchés, et la règle d'exercice de la 0.5.0.

Règle d'exercice (plan 0.5.0, lot 2), la même dans la synthèse, l'échéancier AP/CP et le comité :
- une commande est engagée à **son exercice** (`PurchaseOrder.fiscal_year`), celui de sa ligne
  de budget par défaut, à défaut l'année de commande ;
- une facture est réalisée à **l'année de sa date**, quel que soit l'exercice de sa commande ;
- une facture datée dans le futur est signalée (`future_invoice`).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.budget.models import OrderStatus

# --- Calculs (purs) ---


@dataclass
class OrderFacts:
    amount: float
    status: str
    invoiced: float
    year: int  # exercice de l'engagement (`PurchaseOrder.fiscal_year`)
    section: str | None  # section de la ligne de budget, ou None si la commande n'y est pas liée
    #: Factures (année de leur date, montant) : le réalisé compte à l'année de la facture.
    #: Vide alors que `invoiced` ne l'est pas (appel ancien) : le réalisé va à `year`.
    invoices: list[tuple[int, float]] = field(default_factory=list)
    #: Factures payées (année du paiement, montant) : le mandaté, à sa date de paiement
    payments: list[tuple[int, float]] = field(default_factory=list)


def committed(o: OrderFacts) -> float:
    if o.status == OrderStatus.cancelled:
        return 0.0
    if o.status == OrderStatus.closed:
        return o.invoiced
    return o.amount


def paid(orders: list[OrderFacts]) -> float:
    """Mandaté : factures payées des commandes non annulées."""
    return round(
        sum(a for o in orders if o.status != OrderStatus.cancelled for _, a in o.payments), 2
    )


def consolidate(lines: list[tuple[int, str, float]], orders: list[OrderFacts]) -> list[dict]:
    """Une ligne par exercice et par section : prévu, engagé (à l'exercice de la commande), réalisé
    (à l'année de chaque facture), mandaté (à l'année du paiement), reste à engager."""
    rows: dict[tuple[int, str], dict] = defaultdict(
        lambda: {"planned": 0.0, "committed": 0.0, "spent": 0.0, "paid": 0.0}
    )
    for year, section, amount in lines:
        rows[(year, section)]["planned"] += amount
    for o in orders:
        key = (o.year, o.section or "unassigned")
        rows[key]["committed"] += committed(o)
        if o.status == OrderStatus.cancelled:
            continue
        for year, amount in o.payments:
            rows[(year, o.section or "unassigned")]["paid"] += amount
        if o.invoices:
            for year, amount in o.invoices:
                rows[(year, o.section or "unassigned")]["spent"] += amount
        else:
            rows[key]["spent"] += o.invoiced
    out = []
    for (year, section), r in sorted(rows.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        out.append(
            {
                "fiscal_year": year,
                "section": section,
                "planned": round(r["planned"], 2),
                "committed": round(r["committed"], 2),
                "spent": round(r["spent"], 2),
                "paid": round(r["paid"], 2),
                "available": round(r["planned"] - r["committed"], 2),
            }
        )
    return out


def contract_state(amount_max: float | None, consumed: float) -> str:
    """Disponible, bientôt atteint (80 %), atteint."""
    if not amount_max:
        return "open"
    if consumed >= amount_max:
        return "reached"
    if consumed >= 0.8 * amount_max:
        return "near"
    return "open"


def vat_exact(amount: float, rate: float, unit: str) -> tuple[float, float]:
    """HT et TTC, non arrondis (pour les totaux)."""
    rate = float(rate or 0)
    if unit == "TTC":
        return amount / (1 + rate / 100), amount
    return amount, amount * (1 + rate / 100)


CENT = Decimal("0.01")


def _cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def vat_split(amount: float, rate: float, unit: str) -> dict:
    """HT, TVA et TTC d'un montant saisi dans l'unité de l'organisation, au centime.

    Le montant saisi fait référence ; l'autre se calcule en décimal, au centime le plus proche
    (demi vers le haut) ; la TVA est leur différence : HT + TVA = TTC au centime (B06, 1.1.7).
    """
    entered = _cents(Decimal(str(amount or 0)))
    factor = 1 + Decimal(str(rate or 0)) / 100
    if unit == "TTC":
        ttc, ht = entered, _cents(entered / factor)
    else:
        ht, ttc = entered, _cents(entered * factor)
    return {"ht": float(ht), "vat": float(ttc - ht), "ttc": float(ttc)}


Change = tuple[float | None, date | None]  # variation du maximum, nouvelle fin


def contract_terms(
    amount_max: float | None, end_date: date | None, amendments: list[Change]
) -> tuple[float | None, date | None, float]:
    """Maximum et fin en vigueur après avenants, et variation cumulée du montant."""
    delta = round(sum(d or 0.0 for d, _ in amendments), 2)
    ends = [e for _, e in amendments if e] + ([end_date] if end_date else [])
    current = round(amount_max + delta, 2) if amount_max is not None else None
    return current, (max(ends) if ends else None), delta


def order_year(line_year: int | None, ordered_on: date) -> int:
    """Exercice par défaut d'une commande : celui de sa ligne, à défaut l'année de commande."""
    return int(line_year) if line_year else ordered_on.year


def future_invoice(invoice_date: date, today: date) -> bool:
    """Facture datée après aujourd'hui (saisie d'avance ou erreur de date) : signalée."""
    return invoice_date > today
