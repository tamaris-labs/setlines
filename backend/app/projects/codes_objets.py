"""Recherche par code des objets numérotés en 1.2.1 : PF, B, CO, SE, DA, SP, PI, M, BC, FA.

Chaque type reprend le contrôle de lecture de son propre écran, sans rien de plus large : un
objet que la personne ne lit pas donne la même liste vide qu'un code qui n'existe pas
(`app/projects/codes.py`). Commandes et factures : le budget du projet, montants compris ;
marchés : les membres de l'organisation (page Achats et marchés) ; comités : la direction et les
pilotes, et seulement ceux qui leur sont visibles ; demandes d'arbitrage : comme les risques.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select

from app.core import links
from app.core.auth import Context
from app.models import (
    ArbitrationRequest,
    Benefit,
    Committee,
    Contract,
    Invoice,
    Meeting,
    Portfolio,
    ProgramIncrement,
    Project,
    PurchaseOrder,
    Request,
    Sprint,
)

MODELS = {
    "portfolio": Portfolio,
    "benefit": Benefit,
    "committee": Committee,
    "meeting": Meeting,
    "arbitration": ArbitrationRequest,
    "sprint": Sprint,
    "increment": ProgramIncrement,
    "contract": Contract,
    "purchase_order": PurchaseOrder,
    "invoice": Invoice,
}


def _project(
    ctx: Context, project_id: uuid.UUID | None, risks: bool = False, amounts: bool = False
):
    """Le projet, s'il est lu par la personne avec ce qu'il faut de droits ; sinon rien."""
    if project_id is None:
        return None
    a = ctx.access(project_id)
    if not a.can_read or a.vendor_view or a.masked:
        return None
    if (risks and not a.can_see_risks) or (amounts and not a.can_see_amounts):
        return None
    return ctx.session.get(Project, project_id)


def _benefit(ctx: Context, b: Benefit):
    if b.project_id is not None:
        p = _project(ctx, b.project_id)
        return (b.label, p, links.project(p.id)) if p else None
    if b.request_id is None:
        return None
    from app.requests.lineup import can_see

    r = ctx.session.get(Request, b.request_id)
    if r is None or r.tenant_id != ctx.tenant.id or not can_see(ctx, r):
        return None
    return b.label, None, links.request(r.id)


def found(ctx: Context, kind: str, obj) -> tuple[str, Project | None, str] | None:
    """Titre, projet (lu par la personne) et adresse de l'objet tel qu'elle le lit ; rien sinon."""
    if kind == "portfolio":
        return (obj.name, None, "#/") if ctx.actor.is_member else None
    if kind == "benefit":
        return _benefit(ctx, obj)
    if kind == "committee":
        from app.governance.committee import can_read, visible_to

        if not can_read(ctx) or not visible_to(ctx, obj):
            return None
        return obj.title, None, f"#/comites/{obj.id}"
    if kind == "contract":
        return (obj.title, None, "#/achats") if ctx.actor.is_member else None
    if kind == "invoice":
        order = ctx.session.get(PurchaseOrder, obj.order_id)
        p = _project(ctx, order.project_id if order else None, amounts=True)
        title = f"{obj.number} · {order.label}" if order else obj.number
        return (title, p, f"{links.project(p.id)}?onglet=budget") if p else None
    if kind == "purchase_order":
        p = _project(ctx, obj.project_id, amounts=True)
        return (obj.label, p, f"{links.project(p.id)}?onglet=budget") if p else None
    p = _project(ctx, obj.project_id, risks=kind == "arbitration")
    if p is None:
        return None
    if kind == "meeting":
        return obj.title, p, links.meeting(obj.id)
    if kind == "arbitration":
        return obj.question, p, links.arbitration(p.id, obj.id)
    if kind == "sprint":
        return obj.name, p, links.sprint(p.id, obj.id)
    return obj.name, p, f"{links.project(p.id)}?onglet=increments"


def by_number(ctx: Context, kind: str, number: int):
    model: Any = MODELS[kind]
    column = getattr(model, getattr(model, "__code_attr__", "number"))
    return ctx.session.scalar(
        select(model).where(model.tenant_id == ctx.tenant.id, column == number)
    )
