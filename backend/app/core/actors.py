"""Droits d'une ou de plusieurs personnes de l'organisation, lus à chaque requête (1.1.1, sorti de
`auth.py`) : rôles reçus en propre ou par les équipes, en une requête. Rien n'est gardé d'une
requête à l'autre ni d'une personne à l'autre (règle « Droits : aucune exception »)."""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import Actor, Grant
from app.models import Membership, RoleAssignment, Team, TeamMember


def _grants(
    session: Session, tenant_id: uuid.UUID, user_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[Grant]]:
    """Rôles de ces personnes, reçus en propre ou par leurs équipes, en une requête (1.1.1,
    profilage : équipes et rôles étaient lus en deux requêtes, et une fois par personne). Des
    colonnes seulement : aucun rôle n'entre dans la session, où il resterait sans sa personne
    pour la suite de la requête (onglet Équipe, relecture de la 1.1.1)."""
    ids = set(user_ids)
    member = TeamMember.user_id.in_(ids)
    query = (
        select(
            RoleAssignment.id,
            RoleAssignment.scope,
            RoleAssignment.scope_id,
            RoleAssignment.role,
            RoleAssignment.user_id,
            Team.name,
            TeamMember.user_id,
        )
        .outerjoin(Team, Team.id == RoleAssignment.team_id)
        .outerjoin(TeamMember, (TeamMember.team_id == RoleAssignment.team_id) & member)
        .where(
            RoleAssignment.tenant_id == tenant_id,
            RoleAssignment.user_id.in_(ids) | TeamMember.user_id.is_not(None),
        )
        # Ordre fixe (1.2.1) : sans lui, une personne lue seule ou avec d'autres recevait ses rôles
        # dans un ordre différent, et le résumé de son profil nommait un autre périmètre
        .order_by(RoleAssignment.id)
    )
    out: dict[uuid.UUID, list[Grant]] = {i: [] for i in ids}
    seen: set[tuple[uuid.UUID, uuid.UUID]] = set()
    for rid, scope, scope_id, role, user_id, team, via in session.execute(query):
        # Un rôle va à sa personne et aux membres de son équipe, comme avant la 1.1.1
        for owner in ids & {user_id, via}:
            if (owner, rid) not in seen:
                seen.add((owner, rid))
                out[owner].append(Grant(scope=scope, scope_id=scope_id, role=role, via_team=team))
    return out


def _actor(membership: Membership, grants: list[Grant]) -> Actor:
    return Actor(
        user_id=membership.user_id,
        name=membership.user.name,
        account_type=membership.account_type,
        company_id=membership.company_id,
        grants=tuple(grants),
        active=membership.active,
        expires_on=membership.expires_on,
    )


def load_actor(session: Session, membership: Membership) -> Actor:
    grants = _grants(session, membership.tenant_id, [membership.user_id])
    return _actor(membership, grants[membership.user_id])


def load_actors(session: Session, tenant_id: uuid.UUID, user_ids) -> dict[uuid.UUID, Actor | None]:
    """Droits de plusieurs personnes de l'organisation en deux requêtes (1.1.1), au lieu de trois
    par personne : None pour qui n'y a pas d'accès actif."""
    ids = list(dict.fromkeys(user_ids))
    if not ids:
        return {}
    memberships = session.scalars(
        select(Membership).where(
            Membership.tenant_id == tenant_id,
            Membership.user_id.in_(ids),
            Membership.active.is_(True),
        )
    ).all()
    grants = _grants(session, tenant_id, [m.user_id for m in memberships]) if memberships else {}
    out: dict[uuid.UUID, Actor | None] = dict.fromkeys(ids)
    for m in memberships:
        out[m.user_id] = _actor(m, grants[m.user_id])
    return out


def membership_valid(membership: Membership, today: date) -> bool:
    """Accès en cours : la même règle qu'`Actor.valid`, sans lire les rôles."""
    ends = membership.expires_on
    return bool(membership.active) and (ends is None or ends >= today)
