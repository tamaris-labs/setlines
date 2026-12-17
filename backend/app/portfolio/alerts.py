"""Alertes ciblées (P32, 0.3.0) : « prévenez-moi si un projet de ma direction passe en grosse mer ».

Chacun pose ses alertes pour lui-même : une direction (et ce qu'elle contient) ou tout ce qu'il
lit, au seuil « grosse mer » ou « houle ou grosse mer ». Quand la météo d'un projet franchit ce
seuil, chaque alerte qui le couvre prévient sa personne aussitôt (notification et courriel des
alertes), à une condition : qu'elle lise le projet à ce moment, avec ses propres droits. Un projet
confidentiel qu'elle voit masqué ne déclenche rien : l'alerte n'en dirait pas plus que l'écran.
Membres de l'organisation seulement ; une alerte ne se lit ni ne se change par quelqu'un d'autre.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import select

from app.core.auth import Context, Ctx
from app.models import OrgUnit, Project, Weather, WeatherAlert

router = APIRouter(prefix="/api/alerts", tags=["alertes"])

Level = Literal["rough", "swell"]
#: Météos qui déclenchent une alerte, selon son seuil
FIRES = {"rough": {Weather.rough}, "swell": {Weather.swell, Weather.rough}}
MAX_ALERTS = 20
LABEL = {Weather.swell: "houle", Weather.rough: "grosse mer"}


class AlertIn(BaseModel):
    #: Vide : tout ce que la personne lit
    org_unit_id: uuid.UUID | None = None
    level: Level = "rough"


class AlertOut(BaseModel):
    id: uuid.UUID
    org_unit_id: uuid.UUID | None
    org_unit: str | None
    level: Level
    created_at: datetime


def _units(ctx: Context) -> dict[uuid.UUID, str]:
    rows = ctx.session.scalars(select(OrgUnit).where(OrgUnit.tenant_id == ctx.tenant.id))
    return {u.id: u.name for u in rows}


def _mine(ctx: Context) -> list[WeatherAlert]:
    return list(
        ctx.session.scalars(
            select(WeatherAlert)
            .where(WeatherAlert.tenant_id == ctx.tenant.id, WeatherAlert.user_id == ctx.user.id)
            .order_by(WeatherAlert.created_at)
        )
    )


def _out(a: WeatherAlert, units: dict[uuid.UUID, str]) -> AlertOut:
    return AlertOut(
        id=a.id,
        org_unit_id=a.org_unit_id,
        org_unit=units.get(a.org_unit_id) if a.org_unit_id else None,
        level="swell" if a.level == "swell" else "rough",
        created_at=a.created_at,
    )


@router.get("", response_model=list[AlertOut])
def list_alerts(ctx: Ctx) -> list[AlertOut]:
    ctx.require_member()
    units = _units(ctx)
    return [_out(a, units) for a in _mine(ctx)]


@router.post("", response_model=AlertOut, status_code=status.HTTP_201_CREATED)
def set_alert(body: AlertIn, ctx: Ctx) -> AlertOut:
    """Pose une alerte, ou change le seuil de celle qui couvre déjà la même direction."""
    ctx.require_member()
    units = _units(ctx)
    if body.org_unit_id is not None and body.org_unit_id not in units:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Direction introuvable")
    mine = _mine(ctx)
    same = next((a for a in mine if a.org_unit_id == body.org_unit_id), None)
    if same is None:
        if len(mine) >= MAX_ALERTS:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Vingt alertes au plus")
        same = WeatherAlert(
            tenant_id=ctx.tenant.id, user_id=ctx.user.id, org_unit_id=body.org_unit_id
        )
        ctx.session.add(same)
    same.level = body.level
    ctx.session.flush()
    return _out(same, units)


@router.delete("/{alert_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_alert(alert_id: uuid.UUID, ctx: Ctx) -> Response:
    ctx.require_member()
    a = ctx.session.get(WeatherAlert, alert_id)
    if a is None or a.tenant_id != ctx.tenant.id or a.user_id != ctx.user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Alerte introuvable")
    ctx.session.delete(a)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def fire(ctx: Context, settings, project: Project, previous: Weather, weather: Weather) -> int:
    """Prévient les personnes dont une alerte couvre le projet ; rend leur nombre.

    Une alerte part quand la météo franchit son seuil (calme → houle, houle → grosse mer), pas
    quand elle est confirmée ni quand elle reste au-dessus. Chacun est prévenu une fois, même si
    plusieurs de ses alertes couvrent le projet ; l'auteur de la météo ne l'est pas."""
    from app.collaboration.notify import access_of, notify

    if weather == previous or weather not in LABEL:
        return 0
    units = set(ctx.directory.place(project.id).org_unit_ids)
    alerts = ctx.session.scalars(
        select(WeatherAlert).where(WeatherAlert.tenant_id == ctx.tenant.id)
    ).all()
    told: set[uuid.UUID] = set()
    fired = uuid.uuid4().hex
    for a in alerts:
        fires = FIRES.get(a.level, FIRES["rough"])
        if weather not in fires or previous in fires:
            continue
        if a.org_unit_id is not None and a.org_unit_id not in units:
            continue
        if a.user_id in told or a.user_id == ctx.user.id:
            continue
        seen = access_of(ctx, a.user_id, project.id)
        if seen is None or not seen.can_read or seen.masked or seen.vendor_view:
            continue
        told.add(a.user_id)
        notify(
            ctx.session,
            settings,
            ctx.tenant.id,
            a.user_id,
            key=f"alert:{project.id}:{fired}:{a.user_id}",  # chaque franchissement prévient
            kind="weather-alert",
            title=f"{project.name} passe en {LABEL[weather]}",
            body=f"Météo déclarée par {ctx.user.name}.",
            link=f"#/projets/{project.id}",
            urgent=True,
            project_id=project.id,
            code=project.code,
        )
    return len(told)
