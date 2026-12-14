"""Demande « à compléter » (P2, 0.6.5, décision § 12.35 du découpage) : module sans interface.

Trois champs se déposent vides mais servent à instruire : la Direction qui porte le besoin,
l'échéance souhaitée et le bénéfice attendu (texte, ou bénéfice chiffré sur la demande). Tant
qu'un manque, la demande porte la pastille « à compléter », vue du déposant et de l'instructeur,
et ne passe ni en instruction, ni en arbitrage, ni acceptée. Le portefeuille visé n'en fait pas
partie : « Je ne sais pas » est une réponse.
"""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select

from app.core.auth import Context
from app.models import Benefit, Request, RequestStatus

#: Statuts qui demandent une demande complète
NEEDS_COMPLETE = {RequestStatus.review, RequestStatus.arbitration, RequestStatus.accepted}
INCOMPLETE = (
    "Complétez d'abord la demande : la pastille « à compléter » nomme ce qui manque "
    "(Direction, échéance souhaitée ou bénéfice attendu)"
)


def missing_fields(org_unit: bool, desired_date: bool, benefits: bool) -> list[str]:
    """Libellés des champs manquants, dans l'ordre du formulaire (pur)."""
    return [
        label
        for label, filled in (
            ("Direction", org_unit),
            ("Échéance", desired_date),
            ("Bénéfice attendu", benefits),
        )
        if not filled
    ]


def missing(ctx: Context, r: Request) -> list[str]:
    """Champs manquants d'une demande ; une demande décidée ou en attente n'affiche rien."""
    if r.status not in {RequestStatus.submitted, RequestStatus.review, RequestStatus.arbitration}:
        return []
    return gaps(ctx, r)


def gaps(ctx: Context, r: Request) -> list[str]:
    """Champs manquants, quel que soit le statut (une demande en attente reprise compte)."""
    has_benefits = bool((r.benefits or "").strip()) or (
        ctx.session.scalar(
            select(Benefit.id)
            .where(Benefit.tenant_id == ctx.tenant.id, Benefit.request_id == r.id)
            .limit(1)
        )
        is not None
    )
    return missing_fields(r.org_unit_id is not None, r.desired_date is not None, has_benefits)


def require_complete(ctx: Context, r: Request, target: RequestStatus) -> None:
    """Refuse d'instruire, d'arbitrer ou d'accepter une demande incomplète."""
    if target not in NEEDS_COMPLETE:
        return
    if gaps(ctx, r):  # message fixe, traduit ; la pastille nomme les champs manquants
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, INCOMPLETE)
