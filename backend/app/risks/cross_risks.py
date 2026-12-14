"""Risques transverses (rc.10, lot R4 de l'étude docs/etudes/risques.md).

Un risque rattaché à une direction ou à un portefeuille plutôt qu'à un projet : fournisseur
unique, réglementation, compétences rares. Table à part (`cross_risk`) : le risque de projet et
ses invariants (projet obligatoire, droits du projet, corbeille, supports figés) restent tels
quels.

Droits (choix prudent, à confirmer par le propriétaire) :
- voir : un membre qui a un rôle sur toute l'organisation, sur la direction visée (ou une
  direction au-dessus) ou, pour un portefeuille, sur ce portefeuille ou sa direction. Un rôle
  donné projet par projet ne suffit pas ; invités et prestataires : jamais (ils n'ont de droits
  que projet par projet, et un prestataire ne voit aucun risque) ;
- écrire : pilote ou administrateur sur ce même périmètre ;
- un risque transverse invisible est « introuvable » (404) ;
- pas de suppression : on le clôt (réversible).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.core.access import LEVEL
from app.core.auth import Context, Ctx, load_actor
from app.core.refusals import invalid
from app.models import (
    CrossRisk,
    CrossRiskScope,
    Membership,
    OrgUnit,
    Portfolio,
    Role,
    Scope,
)
from app.schemas import (
    CrossRiskIn,
    CrossRiskOut,
    CrossRiskPatch,
    CrossRiskTarget,
    NamedRef,
    RiskOwner,
)

router = APIRouter(prefix="/api/cross-risks", tags=["risques transverses"])

#: Champs obligatoires : un `null` envoyé ne les efface pas
REQUIRED = ("label", "probability", "impact", "state", "closed")


# --- Périmètre ---


def _units_above(ctx: Context, unit_id: uuid.UUID | None) -> set[uuid.UUID]:
    """La direction et celles au-dessus."""
    out: set[uuid.UUID] = set()
    while unit_id is not None and unit_id not in out:
        out.add(unit_id)
        unit_id = ctx.directory.unit_parent.get(unit_id)
    return out


def _covering(ctx: Context, scope: CrossRiskScope, target_id: uuid.UUID):
    """Ce qui couvre la cible : (portefeuille ou None, directions au-dessus)."""
    if scope == CrossRiskScope.portfolio:
        units = _units_above(ctx, ctx.directory.portfolio_unit.get(target_id))
        return target_id, units
    return None, _units_above(ctx, target_id)


def _role_on(actor, ctx: Context, scope: CrossRiskScope, target_id: uuid.UUID) -> Role | None:
    """Plus haut rôle d'une personne (membre) sur la cible, reçu d'en haut ou sur la cible."""
    if not actor.is_member or not actor.valid(ctx.today):
        return None
    portfolio, units = _covering(ctx, scope, target_id)
    roles = [
        g.role
        for g in actor.grants
        if g.scope == Scope.tenant
        or (g.scope == Scope.org_unit and g.scope_id in units)
        or (g.scope == Scope.portfolio and portfolio is not None and g.scope_id == portfolio)
    ]
    return max(roles, key=LEVEL.__getitem__) if roles else None


def can_see(ctx: Context, risk: CrossRisk) -> bool:
    return _role_on(ctx.actor, ctx, risk.scope, risk.target_id) is not None


def can_write(ctx: Context, scope: CrossRiskScope, target_id: uuid.UUID) -> bool:
    role = _role_on(ctx.actor, ctx, scope, target_id)
    return role is not None and LEVEL[role] >= LEVEL[Role.pilot]


def _target_name(ctx: Context, scope: CrossRiskScope, target_id: uuid.UUID) -> str:
    model = Portfolio if scope == CrossRiskScope.portfolio else OrgUnit
    row = ctx.session.get(model, target_id)
    return row.name if row is not None else ""


def _check_target(ctx: Context, scope: CrossRiskScope, target_id: uuid.UUID) -> None:
    model = Portfolio if scope == CrossRiskScope.portfolio else OrgUnit
    row = ctx.session.get(model, target_id)
    if row is None or row.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Direction ou portefeuille introuvable")
    if not can_write(ctx, scope, target_id):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Réservé au pilotage de la direction ou du portefeuille, et à l'administration",
        )


def targets(ctx: Context) -> list[CrossRiskTarget]:
    """Directions et portefeuilles où la personne peut poser un risque transverse."""
    if not ctx.actor.is_member:
        return []
    t = ctx.tenant.id
    out = []
    for unit in ctx.session.scalars(
        select(OrgUnit).where(OrgUnit.tenant_id == t).order_by(OrgUnit.name)
    ):
        if can_write(ctx, CrossRiskScope.direction, unit.id):
            out.append(CrossRiskTarget(scope="direction", id=unit.id, name=unit.name))
    for pf in ctx.session.scalars(
        select(Portfolio).where(Portfolio.tenant_id == t).order_by(Portfolio.name)
    ):
        if can_write(ctx, CrossRiskScope.portfolio, pf.id):
            out.append(CrossRiskTarget(scope="portfolio", id=pf.id, name=pf.name))
    return out


def visible(ctx: Context, include_closed: bool = False) -> list[CrossRisk]:
    if not ctx.actor.is_member:
        return []
    query = select(CrossRisk).where(CrossRisk.tenant_id == ctx.tenant.id)
    if not include_closed:
        query = query.where(CrossRisk.closed.is_(False))
    rows = ctx.session.scalars(query.order_by(CrossRisk.created_at)).all()
    return [r for r in rows if can_see(ctx, r)]


def out(ctx: Context, r: CrossRisk) -> CrossRiskOut:
    return CrossRiskOut(
        id=r.id,
        code=r.code,
        scope=r.scope.value,
        target_id=r.target_id,
        target=_target_name(ctx, r.scope, r.target_id),
        label=r.label,
        severity=r.severity,
        probability=r.probability,
        impact=r.impact,
        criticality=r.criticality,
        zone=r.zone,
        residual_probability=r.residual_probability,
        residual_impact=r.residual_impact,
        residual_criticality=r.residual_criticality,
        residual_zone=r.residual_zone,
        owner=RiskOwner(id=r.owner.id, name=r.owner.name) if r.owner else None,
        category=r.category,
        strategy=r.strategy,
        state=r.state,
        action=r.action,
        due_date=r.due_date,
        closed=r.closed,
        can_edit=can_write(ctx, r.scope, r.target_id),
    )


def matrix_row(ctx: Context, r: CrossRisk) -> dict:
    """Une ligne de la matrice du portefeuille, distinguée des risques de projet."""
    return {
        "id": r.id,
        "code": r.code,
        "label": r.label,
        "project_id": None,
        "project": None,
        "scope": r.scope.value,
        "target": _target_name(ctx, r.scope, r.target_id),
        "owner": r.owner.name if r.owner else None,
        "action": r.action,
        "due_date": r.due_date,
        "probability": r.probability,
        "impact": r.impact,
        "criticality": r.criticality,
        "zone": r.zone,
        "category": r.category,
        "state": r.state,
    }


def _owners(ctx: Context, scope: CrossRiskScope, target_id: uuid.UUID) -> list[NamedRef]:
    """Porteurs possibles : les membres actifs qui voient ce risque transverse."""
    people = ctx.session.scalars(
        select(Membership).where(Membership.tenant_id == ctx.tenant.id, Membership.active.is_(True))
    ).all()
    rows = []
    for m in people:
        if _role_on(load_actor(ctx.session, m), ctx, scope, target_id) is not None:
            rows.append(NamedRef(id=m.user_id, name=m.user.name))
    return sorted(rows, key=lambda r: r.name)


def _check_owner(ctx: Context, scope, target_id, user_id: uuid.UUID) -> None:
    if not any(o.id == user_id for o in _owners(ctx, scope, target_id)):
        raise invalid("Le porteur ne voit pas ce risque transverse", field="owner_id")


def _get(ctx: Context, risk_id: uuid.UUID) -> CrossRisk:
    ctx.require_member()
    r = ctx.session.get(CrossRisk, risk_id)
    if r is None or r.tenant_id != ctx.tenant.id or not can_see(ctx, r):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Risque introuvable")
    return r


def _log(ctx: Context, r: CrossRisk, summary: str) -> None:
    where = "portefeuille" if r.scope == CrossRiskScope.portfolio else "direction"
    ctx.log(
        "cross_risk",
        f"{summary} ({where} {_target_name(ctx, r.scope, r.target_id)})",
    )


# --- Routes ---


@router.get("", response_model=list[CrossRiskOut])
def list_cross_risks(ctx: Ctx, closed: bool = False) -> list[CrossRiskOut]:
    ctx.require_member()
    return [out(ctx, r) for r in visible(ctx, include_closed=closed)]


@router.get("/targets", response_model=list[CrossRiskTarget])
def list_targets(ctx: Ctx) -> list[CrossRiskTarget]:
    ctx.require_member()
    return targets(ctx)


@router.get("/owners", response_model=list[NamedRef])
def list_owners(scope: CrossRiskScope, target_id: uuid.UUID, ctx: Ctx) -> list[NamedRef]:
    ctx.require_member()
    _check_target(ctx, scope, target_id)
    return _owners(ctx, scope, target_id)


@router.post("", response_model=CrossRiskOut, status_code=status.HTTP_201_CREATED)
def add_cross_risk(body: CrossRiskIn, ctx: Ctx) -> CrossRiskOut:
    ctx.require_member()
    scope = CrossRiskScope(body.scope)
    _check_target(ctx, scope, body.target_id)
    if body.owner_id is not None:
        _check_owner(ctx, scope, body.target_id, body.owner_id)
    values = body.model_dump(exclude={"scope", "target_id"})
    r = CrossRisk(
        tenant_id=ctx.tenant.id,
        scope=scope,
        org_unit_id=body.target_id if scope == CrossRiskScope.direction else None,
        portfolio_id=body.target_id if scope == CrossRiskScope.portfolio else None,
        **values,
    )
    ctx.session.add(r)
    ctx.session.flush()
    _log(ctx, r, f"Risque transverse ajouté : {r.label}")
    ctx.session.flush()
    ctx.session.refresh(r)
    return out(ctx, r)


@router.patch("/{risk_id}", response_model=CrossRiskOut)
def update_cross_risk(risk_id: uuid.UUID, body: CrossRiskPatch, ctx: Ctx) -> CrossRiskOut:
    r = _get(ctx, risk_id)
    if not can_write(ctx, r.scope, r.target_id):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Réservé au pilotage de la direction ou du portefeuille, et à l'administration",
        )
    changes = body.model_dump(exclude_unset=True)
    if changes.get("owner_id") is not None and changes["owner_id"] != r.owner_id:
        _check_owner(ctx, r.scope, r.target_id, changes["owner_id"])
    for field, value in changes.items():
        if value is not None or field not in REQUIRED:
            setattr(r, field, value)
    ctx.session.flush()
    if "owner_id" in changes:
        ctx.session.expire(r, ["owner"])
    if changes.get("closed") is True:
        summary = f"Risque transverse clos : {r.label}"
    elif changes.get("closed") is False:
        summary = f"Risque transverse rouvert : {r.label}"
    else:
        summary = f"Risque transverse modifié : {r.label}"
    _log(ctx, r, summary)
    ctx.session.flush()
    ctx.session.refresh(r)
    return out(ctx, r)
