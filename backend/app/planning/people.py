"""Qui proposer sur un planning (sorti de `plan.py`, 1.1.1) : à qui un responsable d'équipe ou de
projet confie une tâche, et à qui un contributeur passe la sienne. Les droits de ces personnes se
lisent en une fois par appel (`notify.accesses_of`), jamais gardés d'une requête à l'autre."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.core.auth import Context
from app.models import Project, RoleAssignment, Scope, Team, TeamMember, User
from app.schemas import NamedRef


def project_teams(ctx: Context, project_id: uuid.UUID) -> set[uuid.UUID]:
    """Équipes qui ont un rôle sur le projet (son équipe, au sens de l'onglet Équipe)."""
    rows = ctx.session.scalars(
        select(RoleAssignment.team_id).where(
            RoleAssignment.tenant_id == ctx.tenant.id,
            RoleAssignment.scope == Scope.project,
            RoleAssignment.scope_id == project_id,
            RoleAssignment.team_id.is_not(None),
        )
    )
    return {r for r in rows if r is not None}


def led_teams(ctx: Context) -> set[uuid.UUID]:
    """Équipes dont la personne est responsable (D3)."""
    rows = ctx.session.scalars(
        select(TeamMember.team_id)
        .join(Team, Team.id == TeamMember.team_id)
        .where(
            Team.tenant_id == ctx.tenant.id,
            TeamMember.user_id == ctx.user.id,
            TeamMember.lead.is_(True),
        )
    )
    return set(rows)


def assignable(
    ctx: Context, team_ids: set[uuid.UUID], edited: Project | None = None
) -> dict[str, list[NamedRef]]:
    """Membres des équipes que la personne dirige, parmi celles du planning : le responsable
    d'équipe répartit les tâches confiées à son équipe (D3, audit responsable d'équipe). Qui
    modifie le projet (`edited`) confie le travail à tout membre de ses équipes : celles du planning
    et celles qui ont un rôle sur le projet (audit 0.1.18, P3 et D2)."""
    if not ctx.actor.is_member:
        return {}
    led = led_teams(ctx) & team_ids
    if edited is not None:
        led = team_ids | project_teams(ctx, edited.id)
    project_id = edited.id if edited is not None else None
    # Membres de toutes ces équipes en une requête, et leurs droits en une fois (1.1.1, profilage :
    # une requête par équipe, trois par personne)
    members: dict[uuid.UUID, list[User]] = {t: [] for t in led}
    if led:
        for team_id, user in ctx.session.execute(
            select(TeamMember.team_id, User)
            .join(User, User.id == TeamMember.user_id)
            .where(TeamMember.team_id.in_(led))
            .order_by(User.name)
        ):
            members[team_id].append(user)
    able: dict[uuid.UUID, bool] = {}
    if project_id is not None:
        from app.collaboration.notify import accesses_of

        people = {u.id for users in members.values() for u in users}
        # Un simple lecteur du projet n'est pas proposé : il ne ferait pas avancer la tâche
        # (rejeu du 18/11, Hélène Vidal proposée dans Lots et la fiche de tâche)
        able = {
            u: a is not None and a.can_update_progress
            for u, a in accesses_of(ctx, people, project_id).items()
        }
    return {
        str(team_id): [
            NamedRef(id=u.id, name=u.name)
            for u in members[team_id]
            if project_id is None or able.get(u.id)
        ]
        for team_id in sorted(led, key=str)
    }


def colleagues(ctx: Context, project: Project) -> list[NamedRef]:
    """Qui peut faire avancer une tâche du projet : à qui un contributeur confie la sienne, et
    lui-même pour en prendre une libre. Le rôle vient de la personne ou de son équipe ; le
    serveur décide avec la même règle qu'à l'enregistrement (contre-vérification 0.2.1)."""
    if not ctx.actor.is_member:
        return []
    from app.collaboration.notify import accesses_of

    direct = ctx.session.scalars(
        select(RoleAssignment.user_id).where(
            RoleAssignment.tenant_id == ctx.tenant.id,
            RoleAssignment.scope == Scope.project,
            RoleAssignment.scope_id == project.id,
            RoleAssignment.user_id.is_not(None),
        )
    )
    teams = project_teams(ctx, project.id)
    by_team: list[uuid.UUID | None] = (
        list(ctx.session.scalars(select(TeamMember.user_id).where(TeamMember.team_id.in_(teams))))
        if teams
        else []
    )
    people = {*direct, *by_team, ctx.user.id} - {None}
    # Droits et noms de ces personnes lus en une fois (1.1.1, profilage : quatre requêtes par
    # personne)
    others = accesses_of(ctx, people, project.id)
    names = dict(ctx.session.execute(select(User.id, User.name).where(User.id.in_(people))).all())
    out = [
        NamedRef(id=user_id, name=names[user_id])
        for user_id, other in others.items()
        if user_id in names
        and other is not None
        and other.can_update_progress
        and not other.vendor_view
    ]
    return sorted(out, key=lambda r: r.name)
