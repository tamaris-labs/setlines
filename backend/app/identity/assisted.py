"""Accès accompagné temporaire (0.2.6, G13 ; étude `docs/etudes/acces-accompagne.md`).

L'administrateur de l'organisation accorde, à une personne nommée de l'assistance, un compte
ordinaire de l'organisation : rôle lecteur ou contributeur sur toute l'organisation, fin à l'heure
près (une heure à sept jours). Jamais par défaut, jamais administrateur. Il passe par les droits
comme tout le monde : confidentiel masqué selon le rôle, double facteur de l'organisation, journal.
À la fin, ou au retrait, ses sessions ne valent plus. L'octroi et le retrait entrent au journal.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from app.core.auth import Ctx, now
from app.models import AccountType, Membership, Role, RoleAssignment, Scope, User, UserSession

router = APIRouter(prefix="/api/admin/assisted-access", tags=["assistance"])

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_HOURS = 7 * 24
ROLES = {"reader": Role.reader, "contributor": Role.contributor}


def aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def over(membership: Membership) -> bool:
    """Accès accompagné arrivé à sa fin (ou retiré)."""
    return membership.assisted_until is not None and aware(membership.assisted_until) <= now()


class AssistedIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=254)
    hours: int = Field(default=24, ge=1, le=MAX_HOURS)
    role: str = "reader"


class AssistedOut(BaseModel):
    membership_id: uuid.UUID
    name: str
    email: str
    role: str
    until: datetime
    #: En cours (pas encore à sa fin, pas retiré)
    open: bool


def _list(ctx) -> list[AssistedOut]:
    rows = ctx.session.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.tenant_id == ctx.tenant.id, Membership.assisted_until.is_not(None))
        .order_by(Membership.assisted_until.desc())
    ).all()
    out = []
    for m, u in rows:
        role = ctx.session.scalar(
            select(RoleAssignment.role).where(
                RoleAssignment.tenant_id == ctx.tenant.id,
                RoleAssignment.user_id == u.id,
                RoleAssignment.scope == Scope.tenant,
            )
        )
        out.append(
            AssistedOut(
                membership_id=m.id,
                name=u.name,
                email=u.email,
                role=role.value if role else "",
                until=aware(m.assisted_until),
                open=m.active and not over(m),
            )
        )
    return out


def open_grants(session, tenant_id) -> list[tuple[str, datetime]]:
    """Accès accompagnés en cours : nom et fin (bandeau des administrateurs)."""
    rows = session.execute(
        select(User.name, Membership.assisted_until)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.tenant_id == tenant_id,
            Membership.active.is_(True),
            Membership.assisted_until > now(),
        )
    ).all()
    return [(name, aware(until)) for name, until in rows]


@router.get("", response_model=list[AssistedOut])
def list_access(ctx: Ctx) -> list[AssistedOut]:
    ctx.require_admin()
    return _list(ctx)


@router.post("", response_model=list[AssistedOut], status_code=status.HTTP_201_CREATED)
def grant(body: AssistedIn, ctx: Ctx) -> list[AssistedOut]:
    """Accorde un accès accompagné. Aucun courriel n'est envoyé : la personne demande son lien
    de connexion avec l'adresse saisie ici."""
    ctx.require_admin()
    email = body.email.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Courriel invalide")
    role = ROLES.get(body.role)
    if role is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Rôle d'un accès accompagné : lecteur ou contributeur",
        )
    session = ctx.session
    user = session.scalar(select(User).where(func.lower(User.email) == email))
    if user is None:
        user = User(email=email, name=body.name.strip())
        session.add(user)
        session.flush()
    membership = session.scalar(
        select(Membership).where(
            Membership.tenant_id == ctx.tenant.id, Membership.user_id == user.id
        )
    )
    if membership is not None and membership.assisted_until is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cette personne fait déjà partie de l'organisation : "
            "un accès accompagné reste distinct",
        )
    until = now() + timedelta(hours=body.hours)
    if membership is None:
        from app.platform.quotas import check_members

        check_members(ctx, 1)
        membership = Membership(
            tenant_id=ctx.tenant.id, user_id=user.id, account_type=AccountType.member
        )
        session.add(membership)
    membership.active = True
    membership.assisted_until = until
    membership.expires_on = until.date()
    session.execute(
        delete(RoleAssignment).where(
            RoleAssignment.tenant_id == ctx.tenant.id, RoleAssignment.user_id == user.id
        )
    )
    session.add(
        RoleAssignment(tenant_id=ctx.tenant.id, user_id=user.id, scope=Scope.tenant, role=role)
    )
    label = "lecteur" if role == Role.reader else "contributeur"
    ctx.log(
        "assisted_access",
        f"Accès accompagné accordé à {user.name} ({email}), {label}, "
        f"jusqu'au {until:%d/%m/%Y %H:%M} UTC",
        after={"user": str(user.id), "until": until.isoformat(), "role": role.value},
    )
    return _list(ctx)


@router.delete("/{membership_id}", response_model=list[AssistedOut])
def revoke(membership_id: uuid.UUID, ctx: Ctx) -> list[AssistedOut]:
    """Retire l'accès sur-le-champ : sessions fermées, rôle retiré."""
    ctx.require_admin()
    session = ctx.session
    m = session.get(Membership, membership_id)
    if m is None or m.tenant_id != ctx.tenant.id or m.assisted_until is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Accès accompagné introuvable")
    m.active = False
    if not over(m):
        m.assisted_until = now()
    session.execute(
        delete(UserSession).where(
            UserSession.tenant_id == ctx.tenant.id, UserSession.user_id == m.user_id
        )
    )
    session.execute(
        delete(RoleAssignment).where(
            RoleAssignment.tenant_id == ctx.tenant.id, RoleAssignment.user_id == m.user_id
        )
    )
    ctx.log("assisted_access", f"Accès accompagné retiré : {m.user.name}")
    return _list(ctx)
