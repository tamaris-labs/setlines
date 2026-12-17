"""Changer de destinataire d'un arbitrage en attente (0.6.1, étude personnes défaillantes § 5 C1).

Le fil, l'échéance et l'historique restent ; le journal du projet dit l'ancien et le nouveau
destinataire, et les deux sont prévenus. Le demandeur ou le responsable du projet (comme pour
retirer) ; le nouveau destinataire est revérifié (`can_arbitrate` : il lit le projet et ses
arbitrages, n'est ni prestataire ni le demandeur). Une fonction commune, `reassign`, sert aussi
la reprise « Confier à… » de `collaboration/handover.py`.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select

from app.arbitrage.escalation import (
    ArbitrationOut,
    _link,
    _reader,
    arbitration_out,
    can_arbitrate,
    request_for,
)
from app.collaboration.notify import notify
from app.core.auth import Context, Ctx, SettingsDep
from app.core.richtext import plain
from app.models import ArbitrationRequest, ArbitrationStatus, Membership, Project
from app.projects.projects import forbidden, log

router = APIRouter(prefix="/api", tags=["arbitrages"])


class RecipientChangeIn(BaseModel):
    recipient_id: uuid.UUID


@router.post("/arbitrations/{request_id}/recipient", response_model=ArbitrationOut)
def change_recipient(
    request_id: uuid.UUID, body: RecipientChangeIn, ctx: Ctx, settings: SettingsDep
) -> ArbitrationOut:
    """Changer de destinataire (0.6.1, étude personnes défaillantes § 5 C1) : le fil, l'échéance
    et l'historique restent ; le journal dit l'ancien et le nouveau. Le demandeur ou le
    responsable du projet, comme pour retirer ; le nouveau destinataire est revérifié."""
    r, project, access = request_for(ctx, request_id)
    if r.status != ArbitrationStatus.pending:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cet arbitrage n'est plus en attente")
    if r.body_id is not None:
        raise forbidden("Cet arbitrage est adressé à une instance : il se rend en séance")
    if not arbitration_out(ctx, r, project, access).can_reassign:
        raise forbidden("Le demandeur ou le responsable du projet change le destinataire")
    if body.recipient_id == r.recipient_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "C'est déjà le destinataire")
    recipient = ctx.session.scalar(
        select(Membership).where(
            Membership.tenant_id == ctx.tenant.id,
            Membership.user_id == body.recipient_id,
            Membership.active.is_(True),
        )
    )
    if (
        recipient is None
        or body.recipient_id == r.requester_id
        or not can_arbitrate(ctx, recipient.user_id, project.id)
    ):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Le destinataire n'a pas accès au projet"
        )
    reassign(ctx, settings, r, project, recipient)
    return arbitration_out(ctx, r, project, access)


def reassign(
    ctx: Context, settings, r: ArbitrationRequest, project: Project, recipient: Membership
) -> None:
    """Le nouveau destinataire d'un arbitrage en attente : journal de l'ancien et du nouveau, les
    deux sont prévenus. Droits et destinataire sont revérifiés par l'appelant."""
    old_id, old_name = r.recipient_id, r.recipient_name
    r.recipient_id, r.recipient_name = recipient.user_id, recipient.user.name
    log(
        ctx,
        project,
        "arbitration",
        f"Arbitrage réadressé de {old_name} à {r.recipient_name} : {plain(r.question)[:150]}",
        before={"recipient": old_name},
        after={"recipient": r.recipient_name},
    )
    ctx.session.flush()
    notify(
        ctx.session,
        settings,
        ctx.tenant.id,
        recipient.user_id,
        key=f"arbitration:{r.id}:to:{recipient.user_id}",
        kind="arbitration",
        title=f"Arbitrage à rendre : {plain(r.question)[:150]}",
        body=f"{project.name} · demandé par {r.requester_name} · pour le {r.due_date:%d/%m/%Y}"
        f" · repris de {old_name}",
        link=_link(project.id, r.id),
        urgent=True,
        project_id=project.id,
    )
    if (
        old_id
        and old_id != ctx.user.id
        and _reader(ctx.session, ctx.tenant.id, old_id, ctx.directory.place(project.id), ctx.today)
    ):
        notify(
            ctx.session,
            settings,
            ctx.tenant.id,
            old_id,
            key=f"arbitration:{r.id}:from:{old_id}",
            kind="arbitration",
            title=f"Arbitrage confié à {r.recipient_name} : {plain(r.question)[:120]}",
            body=f"{project.name} · par {ctx.user.name}",
            link=_link(project.id, r.id),
            project_id=project.id,
        )
    ctx.session.flush()
