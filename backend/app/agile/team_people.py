"""Personnes d'une équipe, leurs absences et les jours ouvrés d'une période (0.6.6) : en lot,
pour la capacité du programme à l'échelle et de la Planification des sprints."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select

from app.core.auth import Context
from app.core.availability import Away
from app.core.holidays import is_working_day
from app.models import (
    Absence,
    AccountType,
    Membership,
    Role,
    RoleAssignment,
    Scope,
    TeamMember,
)


def people_of(ctx: Context, ids: list[uuid.UUID]) -> dict[uuid.UUID, set[uuid.UUID]]:
    """Personnes qui contribuent à chaque projet (rôle direct ou par équipe), hors prestataires et
    lecteurs : trois requêtes, quel que soit le nombre de projets."""
    out: dict[uuid.UUID, set[uuid.UUID]] = {i: set() for i in ids}
    if not ids:
        return out
    rows = ctx.session.execute(
        select(RoleAssignment.scope_id, RoleAssignment.user_id, RoleAssignment.team_id).where(
            RoleAssignment.tenant_id == ctx.tenant.id,
            RoleAssignment.scope == Scope.project,
            RoleAssignment.scope_id.in_(ids),
            RoleAssignment.role != Role.reader,
        )
    ).all()
    team_ids = {t for _, _, t in rows if t}
    members: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    if team_ids:
        for team_id, user_id in ctx.session.execute(
            select(TeamMember.team_id, TeamMember.user_id).where(TeamMember.team_id.in_(team_ids))
        ):
            members[team_id].add(user_id)
    for pid, uid, tid in rows:
        if pid is None:
            continue
        if uid:
            out[pid].add(uid)
        if tid:
            out[pid] |= members[tid]
    everyone = set().union(*out.values())
    if everyone:
        vendors = set(
            ctx.session.scalars(
                select(Membership.user_id).where(
                    Membership.tenant_id == ctx.tenant.id,
                    Membership.user_id.in_(everyone),
                    Membership.account_type == AccountType.vendor,
                )
            )
        )
        known = set(
            ctx.session.scalars(
                select(Membership.user_id).where(
                    Membership.tenant_id == ctx.tenant.id, Membership.user_id.in_(everyone)
                )
            )
        )
        out = {k: (v & known) - vendors for k, v in out.items()}
    return out


def absences_of(ctx: Context, people: set, a: date, b: date) -> list[Away]:
    if not people:
        return []
    return [
        Away(x.user_id, x.start_date, x.end_date, x.half_day)
        for x in ctx.session.scalars(
            select(Absence).where(
                Absence.tenant_id == ctx.tenant.id,
                Absence.user_id.in_(people),
                Absence.start_date <= b,
                Absence.end_date >= a,
            )
        )
    ]


def working_days(a: date, b: date) -> list[date]:
    return [
        a + timedelta(days=n)
        for n in range((b - a).days + 1)
        if is_working_day(a + timedelta(days=n))
    ]
