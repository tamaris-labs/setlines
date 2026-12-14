"""Quotas d'une organisation, réglés depuis la console de la plateforme (lot CK)."""

from __future__ import annotations

from fastapi import status
from sqlalchemy import func, select

from app.core.auth import Context
from app.core.refusals import Refusal
from app.models import Attachment, Membership


def check_members(ctx: Context, adding: int = 1) -> None:
    limit = ctx.tenant.max_members
    if not limit:
        return
    count = ctx.session.scalar(
        select(func.count()).select_from(Membership).where(Membership.tenant_id == ctx.tenant.id)
    )
    if (count or 0) + adding > limit:
        raise Refusal(
            status.HTTP_409_CONFLICT,
            "quota.people_reached",
            "Quota atteint : {limit} personnes au plus pour votre organisation. Contactez votre "
            "fournisseur pour l'augmenter.",
            {"limit": limit},
        )


def check_storage(ctx: Context, size: int) -> None:
    limit = ctx.tenant.max_storage_mb
    if not limit:
        return
    used = ctx.session.scalar(
        select(func.coalesce(func.sum(Attachment.size), 0)).where(
            Attachment.tenant_id == ctx.tenant.id,
            Attachment.purged_at.is_(None),
            # Rangé chez la source (1.0.2) : rien sur le disque de Setlines
            Attachment.source_ref.is_(None),
        )
    )
    if (used or 0) + size > limit * 1_048_576:
        raise Refusal(
            status.HTTP_409_CONFLICT,
            "quota.storage_full",
            "Espace de stockage plein ({limit} Mo) : videz la corbeille des documents ou demandez "
            "à votre fournisseur d'augmenter le quota.",
            {"limit": limit},
        )
