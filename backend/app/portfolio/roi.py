"""Retour sur investissement (lot RB, rc.21, #161).

Étude : `docs/etudes/retour-sur-investissement.md`.

Un projet met en face de son coût des bénéfices de plusieurs natures. Le retour se calcule en
euros **seulement** pour les bénéfices financiers ; les autres (fonctionnel, qualité de service,
conformité, risque évité, satisfaction…) se lisent à côté, par leur indicateur et leur atteinte.

- Coût prévu : budget prévu. Coût réalisé : budget réalisé (factures) + temps passés valorisés
  (les prestataires sont déjà dans les factures, pas dans les temps valorisés).
- Gain : somme des gains annuels des bénéfices financiers, sur la durée de chacun (5 ans à défaut).
- ROI simple = (gain sur la durée − coût) ÷ coût.
- Délai de retour (1.1.6, revue externe du 15/12) : cumulé sur les flux nets non actualisés de
  `flows()`, chaque flux réparti uniformément dans son année : années complètes + solde restant ÷
  flux de l'année où le cumul couvre le coût. Aucun délai si le cumul ne le couvre pas sur la
  période (« non atteint »), ni sans coût.
- rc.21.1 (lot SH) : le coût de fonctionnement après le projet (maintenance, licences, par an)
  se déduit du gain chaque année ; ROI et délai se calculent sur le gain **net**.
- VAN et TRI (rc.21.1), si l'organisation les active : flux par année (année 0 : − coût ;
  années 1 à N : gains de l'année − fonctionnement), actualisés au taux de l'organisation.

Module pur : les droits (montants masqués) se règlent avant, dans `app/portfolio/benefits.py`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal, get_args

Nature = Literal[
    "financial", "functional", "quality", "compliance", "risk", "satisfaction", "other"
]
NATURES: tuple[str, ...] = get_args(Nature)
NATURE_LABEL = {
    "financial": "Financier",
    "functional": "Fonctionnel",
    "quality": "Qualité de service",
    "compliance": "Conformité",
    "risk": "Risque évité",
    "satisfaction": "Satisfaction",
    "other": "Autre",
}
#: Durée d'un gain quand elle n'est pas dite
DEFAULT_YEARS = 5

_MONEY = re.compile(r"€|\beuros?\b|\beur\b|k€|m€", re.IGNORECASE)


def nature_of(nature: str | None, unit: str | None) -> str | None:
    """Nature d'un bénéfice : celle choisie ; à défaut, financier si l'unité est un montant,
    sinon inconnue (vide) : un bénéfice de la rc.12 reste lisible sans être reclassé."""
    if nature in NATURES:
        return nature
    return "financial" if unit and _MONEY.search(unit) else None


@dataclass
class Gain:
    annual: float | None
    annual_actual: float | None
    years: int | None


def _ratio(gain: float, cost: float) -> float | None:
    return round((gain - cost) / cost, 4) if cost > 0 else None


def horizon(gains: list[Gain]) -> int:
    """Nombre d'années suivies : la plus longue durée des gains (5 ans à défaut)."""
    return max((g.years or DEFAULT_YEARS for g in gains), default=DEFAULT_YEARS)


def flows(
    cost: float, gains: list[Gain], running: float = 0.0, actual: bool = False
) -> list[float]:
    """Flux par année : [−coût, gain net de l'année 1, …, de l'année N]. Un gain compte pendant
    sa durée ; le fonctionnement, chaque année de l'horizon."""
    years = horizon(gains)
    out = [-round(cost, 2)]
    for year in range(1, years + 1):
        value = sum(
            (g.annual_actual if actual else g.annual) or 0
            for g in gains
            if year <= (g.years or DEFAULT_YEARS)
        )
        out.append(round(value - running, 2))
    return out


def payback(cash: list[float]) -> float | None:
    """Délai de retour en années sur des flux `[−coût, flux de l'année 1, …]` non actualisés :
    le premier franchissement du coût par le cumul, le flux de cette année réparti uniformément.
    Aucun sans coût, ni si le cumul ne couvre pas le coût sur la période."""
    remaining = -cash[0] if cash else 0
    if remaining <= 0:
        return None
    for year, value in enumerate(cash[1:], start=1):
        if value > 0 and value >= remaining:
            return round(year - 1 + remaining / value, 2)
        # Au centime, comme les flux : sinon l'erreur flottante manque un cumul exact
        remaining = round(remaining - value, 2)
    return None


def npv(rate: float, cash: list[float]) -> float:
    """Valeur actuelle nette : Σ flux de l'année t ÷ (1 + taux)^t, l'année 0 non actualisée."""
    return round(sum(c / (1 + rate) ** t for t, c in enumerate(cash)), 2)


def irr(cash: list[float]) -> float | None:
    """Taux de rentabilité interne : le taux qui annule la VAN, par dichotomie entre −99 % et
    1000 %. Aucun s'il n'y a pas à la fois une dépense et une recette, ou pas de changement de
    signe de la VAN sur l'intervalle."""
    if not any(c < 0 for c in cash) or not any(c > 0 for c in cash):
        return None
    lo, hi = -0.99, 10.0
    f = lambda r: sum(c / (1 + r) ** t for t, c in enumerate(cash))  # noqa: E731
    flo, fhi = f(lo), f(hi)
    if flo * fhi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        fm = f(mid)
        if abs(fm) < 1e-7:
            break
        if flo * fm < 0:
            hi, fhi = mid, fm
        else:
            lo, flo = mid, fm
    return round((lo + hi) / 2, 4)


def compute(
    cost_planned: float,
    cost_actual: float | None,
    gains: list[Gain],
    running: float = 0.0,
    rate: float | None = None,
) -> dict:
    """ROI prévu (coût prévu, gains prévus) et constaté (coût réalisé, gains mesurés), sur le
    gain net du coût de fonctionnement. `rate` (VAN et TRI activés) : flux, VAN et TRI."""
    running = max(0.0, running or 0.0)
    gross = sum(g.annual or 0 for g in gains)
    annual = gross - running
    over = sum((g.annual or 0) * (g.years or DEFAULT_YEARS) for g in gains) - running * horizon(
        gains
    )
    measured = [g for g in gains if g.annual_actual is not None]
    annual_actual = sum(g.annual_actual for g in measured) - running if measured else None
    over_actual = (
        sum(g.annual_actual * (g.years or DEFAULT_YEARS) for g in measured)
        - running * horizon(measured)
        if measured
        else None
    )
    out = {
        "financial_benefits": len(gains),
        "cost_planned": round(cost_planned, 2),
        "cost_actual": None if cost_actual is None else round(cost_actual, 2),
        "annual_gain": round(gross, 2) if gains else None,
        #: Gain annuel moins le coût de fonctionnement (rc.21.1)
        "net_annual_gain": round(annual, 2) if gains else None,
        "gain_over_period": round(over, 2) if gains else None,
        "roi_planned": _ratio(over, cost_planned) if annual > 0 else None,
        "payback_years_planned": payback(flows(cost_planned, gains, running)) if gains else None,
        "annual_gain_actual": None if annual_actual is None else round(annual_actual, 2),
        "roi_actual": None,
        "payback_years_actual": None,
    }
    if annual_actual is not None and cost_actual:
        out["roi_actual"] = _ratio(over_actual, cost_actual)
        out["payback_years_actual"] = payback(flows(cost_actual, measured, running, actual=True))
    out["running_cost"] = round(running, 2)
    if rate is not None and gains:
        cash = flows(cost_planned, gains, running)
        out["discount_rate"] = rate
        out["cash_flows"] = cash
        out["npv"] = npv(rate, cash)
        out["irr"] = irr(cash)
    return out
