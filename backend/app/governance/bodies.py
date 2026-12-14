"""Instances de décision (0.5.3, décision du propriétaire du 29/11).

Une instance est un organe permanent (« Bureau municipal », « Comité de direction ») dont un
comité est une séance. Un arbitrage peut lui être adressé au lieu d'une personne : il se rend en
séance d'un comité de cette instance, par qui tient le comité et fait avancer le projet, et le
registre du projet porte « Décision du <instance> du <date> », sans nom de personne. Le journal
garde, comme pour toute écriture, qui a saisi.

Option coupée par défaut quelle que soit la taille (`tenant.bodies_enabled`), activée par
l'administration en Paramétrage › Fonctions ; coupée, rien ne change.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.auth import Context, Ctx, SettingsDep
from app.core.richtext import plain
from app.governance.committee import (
    CommitteeOut,
    _get,
    _require_change,
    _require_prepare,
    committee_out,
)
from app.models import ArbitrationRequest, ArbitrationStatus, Committee, GoverningBody

router = APIRouter(prefix="/api", tags=["instances de décision"])

OFF = "Les arbitrages adressés à une instance ne sont pas activés dans cette organisation"
MAX_BODIES = 30
WAITING = (
    "Des arbitrages attendent la séance de cette instance : rendez-les avant de la retirer ou "
    "de couper l'option"
)


class BodyOut(BaseModel):
    id: uuid.UUID
    name: str
    active: bool


class BodiesOut(BaseModel):
    enabled: bool
    bodies: list[BodyOut]
    #: Instances proposées selon le secteur (0.8.2), hors celles qui existent déjà
    suggestions: list[str] = []


#: Gouvernance d'entreprise (0.8.2) : comité de direction et comité d'investissement dans le
#: privé ; bureau et conseil dans le public
SUGGESTED = {
    "private": ["Comité de direction", "Comité d'investissement"],
    "public": ["Bureau municipal", "Conseil municipal"],
}


class BodyIn(BaseModel):
    id: uuid.UUID | None = None
    name: str = Field(max_length=120)  # vide : « Nommez l'instance »
    active: bool = True


class BodiesIn(BaseModel):
    enabled: bool
    #: La liste entière, dans l'ordre ; une instance absente est désactivée, jamais supprimée
    #: (un arbitrage qui lui est adressé garde son nom)
    bodies: list[BodyIn] = Field(default=[], max_length=MAX_BODIES)


class SessionAnswerIn(BaseModel):
    option: int = Field(ge=0, le=3)
    answer: str | None = Field(default=None, max_length=2000)  # comme la route personnelle


def _all(ctx: Context) -> list[GoverningBody]:
    return list(
        ctx.session.scalars(
            select(GoverningBody)
            .where(GoverningBody.tenant_id == ctx.tenant.id)
            .order_by(GoverningBody.position, GoverningBody.name)
        )
    )


def _out(ctx: Context) -> BodiesOut:
    bodies = _all(ctx)
    known = {b.name.strip().casefold() for b in bodies}
    sector = "private" if ctx.tenant.sector == "private" else "public"
    return BodiesOut(
        enabled=bool(ctx.tenant.bodies_enabled),
        bodies=[BodyOut(id=b.id, name=b.name, active=b.active) for b in bodies],
        suggestions=[s for s in SUGGESTED[sector] if s.casefold() not in known],
    )


def active_body(ctx: Context, body_id: uuid.UUID) -> GoverningBody:
    """Une instance active de l'organisation, l'option activée ; sinon refus."""
    if not ctx.tenant.bodies_enabled:
        raise HTTPException(status.HTTP_403_FORBIDDEN, OFF)
    body = ctx.session.get(GoverningBody, body_id)
    if body is None or body.tenant_id != ctx.tenant.id or not body.active:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Instance inconnue")
    return body


def set_committee_body(ctx: Context, row: Committee, body_id: uuid.UUID | None) -> None:
    """Rattache un comité à l'instance dont il est une séance, ou l'en détache."""
    row.body_id = active_body(ctx, body_id).id if body_id else None


def body_name(ctx: Context, row: Committee) -> str | None:
    body = ctx.session.get(GoverningBody, row.body_id) if row.body_id else None
    return body.name if body else None


@router.get("/bodies", response_model=list[BodyOut])
def list_bodies(ctx: Ctx) -> list[BodyOut]:
    """Instances actives, pour choisir le destinataire d'un arbitrage ou l'instance d'un comité ;
    vide quand l'option est coupée."""
    ctx.require_member()
    if not ctx.tenant.bodies_enabled:
        return []
    return [BodyOut(id=b.id, name=b.name, active=True) for b in _all(ctx) if b.active]


@router.get("/admin/bodies", response_model=BodiesOut)
def read_bodies(ctx: Ctx) -> BodiesOut:
    ctx.require_admin()
    return _out(ctx)


@router.put("/admin/bodies", response_model=BodiesOut)
def set_bodies(payload: BodiesIn, ctx: Ctx) -> BodiesOut:
    """L'option et la liste des instances (administration)."""
    ctx.require_admin()
    known = {b.id: b for b in _all(ctx)}
    if any(b.id and b.id not in known for b in payload.bodies):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Instance inconnue")
    names = [b.name.strip().casefold() for b in payload.bodies]
    if len(set(names)) != len(names):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Deux instances ont le même nom")
    kept: set[uuid.UUID] = set()
    for position, item in enumerate(payload.bodies):
        name = item.name.strip()
        if not name:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Nommez l'instance")
        body = known.get(item.id) if item.id else None
        if body is None:
            body = GoverningBody(tenant_id=ctx.tenant.id)
            ctx.session.add(body)
        body.name, body.active, body.position = name, item.active, position
        if item.id:
            kept.add(item.id)
    for body_id, body in known.items():
        if body_id not in kept:
            body.active = False
    # Un arbitrage en attente se rend en séance de son instance : elle reste active, et l'option
    # aussi, tant qu'il en reste (sinon il n'aurait plus d'issue)
    waiting = set(
        ctx.session.scalars(
            select(ArbitrationRequest.body_id).where(
                ArbitrationRequest.tenant_id == ctx.tenant.id,
                ArbitrationRequest.body_id.is_not(None),
                ArbitrationRequest.status == ArbitrationStatus.pending,
            )
        )
    )
    dropped = any(b.id in waiting and not b.active for b in known.values())
    if waiting and (dropped or not payload.enabled):
        raise HTTPException(status.HTTP_409_CONFLICT, WAITING)
    if payload.enabled != bool(ctx.tenant.bodies_enabled):
        ctx.tenant.bodies_enabled = payload.enabled
        word = "activés" if payload.enabled else "coupés"
        ctx.log("setup", f"Arbitrages adressés à une instance {word}")
    ctx.log("setup", "Instances de décision modifiées")
    ctx.session.flush()
    return _out(ctx)


def ask_body(ctx: Context, project, access, body):
    """Arbitrage adressé à une instance (appelé par `create_arbitration`, mêmes droits : qui fait
    avancer le projet). Personne n'est prévenu : il attend la séance de l'instance."""
    from app.arbitrage.escalation import arbitration_out, new_request
    from app.arbitrage.investment import asked
    from app.projects.projects import log

    target = active_body(ctx, body.body_id)
    r = new_request(ctx, project, body, None, target.name, body_id=target.id)
    log(
        ctx,
        project,
        "arbitration",
        f"{asked(r) if r.kind == 'investment' else 'Arbitrage adressé'} à {target.name} : "
        f"{plain(r.question)[:150]}",
    )
    ctx.session.flush()
    return arbitration_out(ctx, r, project, access)


@router.post(
    "/committees/{committee_id}/arbitrations/{request_id}/answer",
    response_model=CommitteeOut,
)
def answer_in_session(
    committee_id: uuid.UUID, request_id: uuid.UUID, payload: SessionAnswerIn, ctx: Ctx,
    settings: SettingsDep,
):  # fmt: skip
    """Rendre en séance un arbitrage adressé à l'instance du comité : qui tient le comité, encore
    ouvert, et fait avancer le projet inscrit (même règle que « Noter une décision »). Au registre :
    « Décision du <instance> du <date> », sans nom de personne ; le journal garde qui a saisi."""
    from app.arbitrage.escalation import _link, request_for, settle
    from app.collaboration.notify import notify
    from app.governance.committee_session import CLOSED

    _require_prepare(ctx)
    row = _get(ctx, committee_id)
    _require_change(ctx, row)
    r, project, _ = request_for(ctx, request_id)
    if row.closed_at is not None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, CLOSED)
    listed = str(project.id) in {str(i) for i in row.project_ids or []}
    if r.body_id is None or r.body_id != row.body_id or not listed:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Cet arbitrage se rend en séance d'un comité de son instance où le projet est inscrit",
        )
    if not ctx.access(project.id).can_edit:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Seul qui tient le comité et fait avancer le projet le rend"
        )
    if r.status != ArbitrationStatus.pending:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cet arbitrage n'est plus en attente")
    note = (payload.answer or "").strip() or None
    prefix = f"Décision du {r.recipient_name} du {ctx.today:%d/%m/%Y} : "
    r.answer, r.answered_at = note, datetime.now(UTC)
    decision = settle(ctx, r, project, payload.option, note, prefix=prefix)
    decision.author, decision.committee_id = r.recipient_name, row.id
    ctx.log("committee", f"Arbitrage rendu en séance au nom de {r.recipient_name}", project=project)
    if r.requester_id and r.requester_id != ctx.user.id:
        notify(
            ctx.session,
            settings,
            ctx.tenant.id,
            r.requester_id,
            key=f"arbitration:{r.id}:answer",
            kind="arbitration",
            title=f"Arbitrage rendu : {r.options[payload.option]['label'][:120]}",
            body=f"{project.name} · {r.recipient_name}" + (f" · {note[:200]}" if note else ""),
            link=_link(project.id, r.id),
            project_id=project.id,
        )
    ctx.session.flush()
    return committee_out(ctx, row)
