"""Drapeaux du menu dans `/me` (P7, 0.6.5) : ils décident seulement de ce que le menu montre.
Les écrans restent ouverts selon les droits, et le serveur reste l'arbitre."""

from __future__ import annotations

from sqlalchemy import select

from app.arbitrage.arbitrage import can_simulate
from app.core.auth import Context
from app.models import Contract, PersonSkill, PurchaseOrder, Role, Scope


def reads_procurement(ctx: Context) -> bool:
    """Achats et marchés au menu (P7, 0.6.5) : qui gère les marchés ou les lit en entier
    (administration, pilotes, lecture de direction), sinon qui lit un projet passé sur un
    marché. Le menu seulement : l'écran reste ouvert aux membres, le serveur arbitre."""
    if not ctx.actor.is_member:
        return False
    if ctx.actor.is_admin or can_simulate(ctx):
        return True
    if any(g.role == Role.reader and g.scope != Scope.project for g in ctx.actor.grants):
        return True
    # Évalué pour les seuls autres profils : projets qui ont une commande sur un marché
    projects = ctx.session.scalars(
        select(PurchaseOrder.project_id)
        .join(Contract, Contract.id == PurchaseOrder.contract_id)
        .where(Contract.tenant_id == ctx.tenant.id)
        .distinct()
    ).all()
    return any(ctx.access(pid).can_read for pid in projects)


def has_skills(ctx: Context) -> bool:
    """Compétences saisies pour la personne (P7, 0.6.5) : la page lui reste au menu."""
    return ctx.actor.is_member and (
        ctx.session.scalar(
            select(PersonSkill.id)
            .where(PersonSkill.tenant_id == ctx.tenant.id, PersonSkill.user_id == ctx.user.id)
            .limit(1)
        )
        is not None
    )
