"""Invitations reçues (1.0.4, test d'intrusion 0.8.1, C1 bis).

Une personne déjà inscrite sur le serveur, ajoutée par une autre organisation, voit ici
l'invitation et l'accepte ou la refuse depuis la session de son organisation. Lecture système
(`SYSTEM_USES`) : l'invitation vit dans l'organisation qui invite, que la session courante ne voit
pas ; chaque lecture et chaque écriture se limitent à ses propres appartenances (`user_id`).

Accepter ouvre l'accès préparé par l'organisation (rôles, projets) ; refuser retire
l'appartenance et ses rôles, sans rien dire à l'organisation que ce que montre sa liste.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import delete, select

from app.core.auth import Ctx
from app.core.db import system_scope
from app.core.refusals import not_found
from app.models import ActivityLog, Membership, RoleAssignment, Team, TeamMember, Tenant

router = APIRouter(prefix="/api/me/invitations", tags=["compte"])


class ReceivedOut(BaseModel):
    id: uuid.UUID
    organisation: str
    account_type: str
    invited_at: datetime | None


def _waiting(ctx) -> list[tuple[Membership, Tenant]]:
    return list(
        ctx.session.execute(
            select(Membership, Tenant)
            .join(Tenant, Tenant.id == Membership.tenant_id)
            .where(
                Membership.user_id == ctx.user.id,
                Membership.active.is_(False),
                Membership.awaiting_consent.is_(True),
                Tenant.suspended_at.is_(None),
            )
            .order_by(Membership.invited_at)
        ).all()
    )


def _list(ctx) -> list[ReceivedOut]:
    return [
        ReceivedOut(
            id=m.id,
            organisation=t.name,
            account_type=m.account_type.value,
            invited_at=m.invited_at,
        )
        for m, t in _waiting(ctx)
    ]


@router.get("", response_model=list[ReceivedOut])
def received(ctx: Ctx) -> list[ReceivedOut]:
    with system_scope(ctx.session):
        return _list(ctx)


def _mine(ctx, invitation_id: uuid.UUID) -> tuple[Membership, Tenant]:
    for m, t in _waiting(ctx):
        if m.id == invitation_id:
            return m, t
    raise not_found("Invitation")


def _journal(ctx, membership: Membership, summary: str, author: str, user_id) -> None:
    ctx.session.add(
        ActivityLog(
            tenant_id=membership.tenant_id,
            action="people",
            summary=summary,
            before={},
            after={},
            author=author,
            user_id=user_id,
            account_type=membership.account_type.value,
        )
    )


@router.post("/{invitation_id}/accept", response_model=list[ReceivedOut])
def accept(invitation_id: uuid.UUID, ctx: Ctx) -> list[ReceivedOut]:
    with system_scope(ctx.session):
        membership, _ = _mine(ctx, invitation_id)
        membership.active = True
        membership.awaiting_consent = False
        membership.invited_at = None
        _journal(
            ctx, membership, f"Invitation acceptée : {ctx.user.name}", ctx.user.name, ctx.user.id
        )
        ctx.session.flush()
        return _list(ctx)


@router.post("/{invitation_id}/decline", response_model=list[ReceivedOut])
def decline(invitation_id: uuid.UUID, ctx: Ctx) -> list[ReceivedOut]:
    with system_scope(ctx.session):
        membership, _ = _mine(ctx, invitation_id)
        name = membership.invited_name or "une personne invitée"
        ctx.session.execute(
            delete(RoleAssignment).where(
                RoleAssignment.tenant_id == membership.tenant_id,
                RoleAssignment.user_id == ctx.user.id,
            )
        )
        # Équipes préparées par un import : rien de la personne ne reste chez l'organisation
        teams = select(Team.id).where(Team.tenant_id == membership.tenant_id)
        ctx.session.execute(
            delete(TeamMember).where(
                TeamMember.user_id == ctx.user.id, TeamMember.team_id.in_(teams)
            )
        )
        # Refus : rien du compte de la personne dans le journal de l'organisation
        _journal(ctx, membership, f"Invitation refusée : {name}", name, None)
        ctx.session.delete(membership)
        ctx.session.flush()
        return _list(ctx)
