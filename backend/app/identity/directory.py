"""Annuaire sans SCIM (0.6.1, lot 3) : fin d'accès et groupes lus à la connexion.

- **Fin d'accès** : une session ouverte par un fournisseur d'identité dure `session_hours` (12 h
  par défaut), puis la personne repasse par lui ; un compte que l'annuaire a désactivé est alors
  refusé par le fournisseur lui-même. La désactivation à la main dans Setlines reste inchangée.
- **Groupes** : la revendication `groups` du jeton d'identité, lue à chaque connexion, donne les
  rôles sur l'organisation et les équipes que l'administration a reliés à ces groupes
  (`DirectoryGroupMap`). Seuls les groupes reliés comptent ; aucun nom de groupe n'est gardé.
  Ce qu'un groupe a donné (`from_directory`) est retiré quand il n'est plus transmis ; ce qui a
  été donné à la main n'est jamais touché ; le dernier administrateur n'est jamais retiré.
- Mêmes correspondances pour SCIM (Pro, lot 4), qui pousse les groupes au lieu de les lire.

Les droits ne changent pas de nature : un groupe ne donne que ce qu'un administrateur aurait pu
donner à la main, et le rôle d'administration se dit à l'écran au moment de le relier.
"""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import Ctx, aware, digest, now
from app.core.described import one_of
from app.models import (
    ActivityLog,
    DirectoryGroupMap,
    Membership,
    Role,
    RoleAssignment,
    Scope,
    SsoProvider,
    Team,
    TeamMember,
    UserSession,
)

logger = logging.getLogger("setline.directory")

router = APIRouter(prefix="/api")

#: Bornes de la durée d'une session ouverte par un fournisseur d'identité, en heures
SESSION_HOURS = (1, 24 * 30)


def bound_session(session: Session, provider: SsoProvider, cookie: str) -> None:
    """Ramène la session tout juste ouverte par le fournisseur à sa durée propre."""
    row = session.scalar(select(UserSession).where(UserSession.token_hash == digest(cookie)))
    if row is not None:
        row.expires_at = min(
            aware(row.expires_at), now() + timedelta(hours=provider.session_hours or 12)
        )


def claimed_groups(claims: dict) -> set[str] | None:
    """Groupes transmis, ou None quand le fournisseur ne les a pas mis dans le jeton (revendication
    non réglée, ou Entra ID au-delà de 200 groupes : « _claim_names ») ; rien n'est alors retiré."""
    if "groups" in (claims.get("_claim_names") or {}):
        return None
    if "groups" not in claims:
        # Fournisseur réglé sans la revendication : rien n'est retiré (ni ce que SCIM a donné)
        return None
    groups = claims.get("groups")
    if groups is None:
        return set()
    if isinstance(groups, str):
        groups = [groups]
    return {str(g)[:255] for g in groups if g}


def _admins(session: Session, tenant_id: uuid.UUID) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(RoleAssignment)
            .join(
                Membership,
                (Membership.user_id == RoleAssignment.user_id)
                & (Membership.tenant_id == RoleAssignment.tenant_id),
            )
            .where(
                Membership.active.is_(True),
                RoleAssignment.tenant_id == tenant_id,
                RoleAssignment.scope == Scope.tenant,
                RoleAssignment.role == Role.admin,
                RoleAssignment.user_id.is_not(None),
            )
        )
        or 0
    )


def apply_groups(
    session: Session,
    provider: SsoProvider,
    membership: Membership,
    groups: set[str] | None,
    source: str = "annuaire",
) -> list[str]:
    """Aligne les rôles et équipes donnés par l'annuaire sur les groupes transmis ; rend la liste
    des changements (journalisés). Sans correspondance réglée, ne fait rien."""
    maps = session.scalars(
        select(DirectoryGroupMap).where(DirectoryGroupMap.provider_id == provider.id)
    ).all()
    if not maps or groups is None:
        if maps and groups is None:
            logger.warning("Groupes non transmis dans le jeton de %s : rien retiré", provider.label)
        return []
    tenant_id, user_id = membership.tenant_id, membership.user_id
    hits = [m for m in maps if m.group_id in groups]
    roles = {m.role for m in hits if m.role is not None}
    teams = {m.team_id for m in hits if m.team_id is not None}
    changes: list[str] = []

    mine = session.scalars(
        select(RoleAssignment).where(
            RoleAssignment.tenant_id == tenant_id,
            RoleAssignment.user_id == user_id,
            RoleAssignment.scope == Scope.tenant,
        )
    ).all()
    for ra in mine:
        if ra.from_directory and ra.role not in roles:
            if ra.role == Role.admin and _admins(session, tenant_id) <= 1:
                continue  # jamais le dernier administrateur
            session.delete(ra)
            changes.append(f"rôle {ra.role.value} retiré")
    held = {ra.role for ra in mine}
    for role in roles - held:
        session.add(
            RoleAssignment(
                tenant_id=tenant_id,
                user_id=user_id,
                scope=Scope.tenant,
                role=role,
                from_directory=True,
            )
        )
        changes.append(f"rôle {role.value} donné")

    in_teams = session.scalars(
        select(TeamMember)
        .join(Team, Team.id == TeamMember.team_id)
        .where(Team.tenant_id == tenant_id, TeamMember.user_id == user_id)
    ).all()
    for tm in in_teams:
        if tm.from_directory and tm.team_id not in teams:
            session.delete(tm)
            changes.append("équipe retirée")
    present = {tm.team_id for tm in in_teams}
    for team_id in teams - present:
        session.add(TeamMember(team_id=team_id, user_id=user_id, from_directory=True))
        changes.append("équipe ajoutée")

    if changes:
        session.add(
            ActivityLog(
                tenant_id=tenant_id,
                action="directory",
                summary=f"Groupes de l'annuaire ({provider.label}, {source}) : "
                + ", ".join(changes),
                before={},
                after={"user_id": str(user_id), "changes": changes},
                author=f"Annuaire {provider.label}"[:120],
                user_id=None,
                account_type="member",
            )
        )
    return changes


# --- Réglages (administration) ---


class GroupMapOut(BaseModel):
    id: uuid.UUID
    group_id: str
    label: str
    role: Annotated[str | None, one_of(*[r.value for r in Role])]
    team_id: uuid.UUID | None
    team: str | None


class GroupMapIn(BaseModel):
    group_id: str = Field(min_length=1, max_length=255)
    label: str = Field(min_length=1, max_length=120)
    role: Role | None = None
    team_id: uuid.UUID | None = None
    #: Le rôle d'administration se confirme à l'écran : sans cela, il est refusé
    confirm_admin: bool = False


def _provider(ctx, provider_id: uuid.UUID) -> SsoProvider:
    ctx.require_admin()
    p = ctx.session.get(SsoProvider, provider_id)
    if p is None or p.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fournisseur introuvable")
    return p


def _maps(ctx, p: SsoProvider) -> list[GroupMapOut]:
    rows = ctx.session.scalars(
        select(DirectoryGroupMap)
        .where(DirectoryGroupMap.provider_id == p.id)
        .order_by(DirectoryGroupMap.label)
    ).all()
    names = {
        t.id: t.name
        for t in ctx.session.scalars(select(Team).where(Team.tenant_id == ctx.tenant.id))
    }
    return [
        GroupMapOut(
            id=m.id,
            group_id=m.group_id,
            label=m.label,
            role=m.role.value if m.role else None,
            team_id=m.team_id,
            team=names.get(m.team_id) if m.team_id else None,
        )
        for m in rows
    ]


@router.get("/admin/sso/{provider_id}/groups", response_model=list[GroupMapOut])
def read_group_maps(provider_id: uuid.UUID, ctx: Ctx) -> list[GroupMapOut]:
    return _maps(ctx, _provider(ctx, provider_id))


@router.post("/admin/sso/{provider_id}/groups", response_model=list[GroupMapOut], status_code=201)
def add_group_map(provider_id: uuid.UUID, body: GroupMapIn, ctx: Ctx) -> list[GroupMapOut]:
    p = _provider(ctx, provider_id)
    if body.role is None and body.team_id is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Reliez le groupe à un rôle ou à une équipe"
        )
    if body.role == Role.admin and not body.confirm_admin:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Ce groupe donnerait l'administration de l'organisation : confirmez-le",
        )
    if body.team_id is not None:
        team = ctx.session.get(Team, body.team_id)
        if team is None or team.tenant_id != ctx.tenant.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Équipe introuvable")
    group_id = body.group_id.strip()
    if ctx.session.scalar(
        select(DirectoryGroupMap).where(
            DirectoryGroupMap.provider_id == p.id, DirectoryGroupMap.group_id == group_id
        )
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce groupe est déjà relié")
    ctx.session.add(
        DirectoryGroupMap(
            tenant_id=ctx.tenant.id,
            provider_id=p.id,
            group_id=group_id,
            label=body.label.strip(),
            role=body.role,
            team_id=body.team_id,
        )
    )
    what = ", ".join(
        x for x in (body.role.value if body.role else None, "équipe" if body.team_id else None) if x
    )
    ctx.log("sso", f"Groupe de l'annuaire relié ({p.label}) : {body.label.strip()} → {what}")
    return _maps(ctx, p)


@router.delete("/admin/sso/{provider_id}/groups/{map_id}", response_model=list[GroupMapOut])
def remove_group_map(provider_id: uuid.UUID, map_id: uuid.UUID, ctx: Ctx) -> list[GroupMapOut]:
    p = _provider(ctx, provider_id)
    m = ctx.session.get(DirectoryGroupMap, map_id)
    if m is None or m.provider_id != p.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Correspondance introuvable")
    ctx.log("sso", f"Groupe de l'annuaire détaché ({p.label}) : {m.label}")
    ctx.session.delete(m)
    return _maps(ctx, p)
