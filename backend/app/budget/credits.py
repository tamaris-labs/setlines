"""Contrôle des crédits à la commande (0.5.0, lot 3).

Réglage de l'organisation (`tenant.credit_control`) : `off` (aucun message), `warn` (par défaut,
décision 2 du 27/11 : la commande qui dépasse est enregistrée, avec un message) ou `block`
(refusée, personne ne passe outre en 0.5.0, décision 3). Il ne joue qu'avec le budget détaillé
(module `budget_detail`) : sans lui, ni disponible ni contrôle.

Disponible d'une ligne = prévu de la ligne − engagé des commandes imputées sur elle (une commande
soldée ne compte que pour son facturé, une annulée plus du tout). Le contrôle porte sur le geste
qui augmente l'engagé d'une ligne (commande créée, montant relevé, commande réimputée ou
rouverte) ou baisse son prévu (ligne réduite, à l'écran comme par l'assistant) : un dépassement
qui existait déjà n'est pas reproché à un geste qui ne l'aggrave pas. Une commande sans ligne
n'est pas contrôlée. Écran, API et assistant passent par ces mêmes fonctions.
"""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, status
from pydantic import BaseModel
from sqlalchemy import select

from app.budget.models import BudgetLine, OrderStatus, PurchaseOrder
from app.core.auth import Ctx
from app.core.refusals import Refusal
from app.organisation.modules import hidden_of

MODES = ("off", "warn", "block")


def _euros(v: float) -> str:
    return f"{v:,.2f} €".replace(",", " ").replace(".", ",")


def mode_of(tenant) -> str:
    """Réglage en vigueur : `off` sans le budget détaillé."""
    if "budget_detail" in hidden_of(tenant):
        return "off"
    return tenant.credit_control if tenant.credit_control in MODES else "warn"


def order_committed(o: PurchaseOrder) -> float:
    if o.status == OrderStatus.cancelled:
        return 0.0
    if o.status == OrderStatus.closed:
        return sum(float(i.amount) for i in o.invoices)
    return float(o.amount)


def committed_on(session, line_id: uuid.UUID | None) -> float:
    """Engagé des commandes imputées sur la ligne."""
    if line_id is None:
        return 0.0
    orders = session.scalars(select(PurchaseOrder).where(PurchaseOrder.budget_line_id == line_id))
    return round(sum(order_committed(o) for o in orders), 2)


def overrun(planned: float, committed: float) -> float:
    """Dépassement de la ligne (0 si l'engagé tient dans le prévu)."""
    return round(max(0.0, committed - planned), 2)


def _refuse(message: str) -> None:
    raise Refusal(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "budget.overrun_blocked_order",
        "{message}. Votre organisation bloque les dépassements : augmentez la ligne ou réduisez "
        "la commande.",
        {"message": message},
    )


def check_order(session, tenant, line_id: uuid.UUID | None, before: float) -> str | None:
    """Après une écriture de commande sur `line_id` (engagé de la ligne avant : `before`) :
    message d'avertissement, refus (422, la transaction est annulée) ou rien."""
    mode = mode_of(tenant)
    if mode == "off" or line_id is None:
        return None
    session.flush()
    line = session.get(BudgetLine, line_id)
    now = committed_on(session, line_id)
    over = overrun(float(line.amount), now)
    if over <= 0 or now <= before + 0.005:
        return None
    message = f"La commande dépasse de {_euros(over)} le disponible de la ligne « {line.label} »"
    if mode == "block":
        _refuse(message)
    return message


def check_line(session, tenant, line: BudgetLine, before_amount: float) -> str | None:
    """Après la baisse du prévu d'une ligne : elle ne couvre plus ses commandes."""
    mode = mode_of(tenant)
    if mode == "off" or float(line.amount) >= before_amount:
        return None
    over = overrun(float(line.amount), committed_on(session, line.id))
    if over <= 0:
        return None
    message = f"La ligne « {line.label} » passe de {_euros(over)} sous ses commandes engagées"
    if mode == "block":
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "budget.overrun_blocked_planned",
            "{message}. Votre organisation bloque les dépassements : gardez un prévu au moins "
            "égal à l'engagé.",
            {"message": message},
        )
    return message


# --- Réglage de l'organisation (administration) ---

router = APIRouter(prefix="/api", tags=["budget"])

LABELS = {"off": "aucun", "warn": "avertir", "block": "bloquer"}


class CreditSettings(BaseModel):
    mode: Literal["off", "warn", "block"]
    #: Faux sans le budget détaillé : le réglage ne s'affiche pas
    available: bool


class CreditSettingsIn(BaseModel):
    mode: Literal["off", "warn", "block"]


def _settings(tenant) -> CreditSettings:
    return CreditSettings(
        mode=tenant.credit_control if tenant.credit_control in MODES else "warn",
        available="budget_detail" not in hidden_of(tenant),
    )


@router.get("/admin/credit-control", response_model=CreditSettings)
def read_credit_control(ctx: Ctx) -> CreditSettings:
    ctx.require_admin()
    return _settings(ctx.tenant)


@router.put("/admin/credit-control", response_model=CreditSettings)
def write_credit_control(body: CreditSettingsIn, ctx: Ctx) -> CreditSettings:
    """Contrôle des crédits à la commande : « avertir » par défaut, « bloquer » au choix."""
    ctx.require_admin()
    before = ctx.tenant.credit_control
    ctx.tenant.credit_control = body.mode
    ctx.log(
        "settings",
        f"Contrôle des crédits : {LABELS[body.mode]}",
        before={"credit_control": before},
        after={"credit_control": body.mode},
    )
    ctx.session.flush()
    return _settings(ctx.tenant)
