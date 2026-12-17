"""Carte des sites (lot CO) : les lieux de l'organisation et les projets qui les touchent.

Un site se place par ses coordonnées (latitude, longitude). Seuls les projets que la personne
peut lire apparaissent sur un site ; un projet confidentiel vu d'au-dessus n'y figure pas (son
lieu en dirait trop). Créer ou modifier un site : responsables (comme les étiquettes) ; relier
un projet à des sites : qui peut modifier le projet.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.auth import Context, Ctx, SettingsDep
from app.core.described import WeatherName
from app.core.refusals import Refusal
from app.models import Location, Project, ProjectLocation
from app.organisation.labels import can_manage
from app.projects.projects import log, project_for

router = APIRouter(prefix="/api", tags=["sites"])


class SiteProject(BaseModel):
    id: uuid.UUID
    code: str | None = None
    name: str
    weather: WeatherName
    progress: int
    status: str
    icon: str | None = None


class SiteOut(BaseModel):
    id: uuid.UUID
    name: str
    address: str | None
    latitude: float
    longitude: float
    icon: str | None
    projects: list[SiteProject]


class SitesOut(BaseModel):
    sites: list[SiteOut]
    can_manage: bool
    tiles: str
    attribution: str


class SiteIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    address: str | None = Field(default=None, max_length=250)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    icon: str | None = Field(default=None, pattern=r"^[a-z0-9-]{1,40}$")


class SitePatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    address: str | None = Field(default=None, max_length=250)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    icon: str | None = Field(default=None, pattern=r"^[a-z0-9-]{1,40}$")


class LinksIn(BaseModel):
    ids: list[uuid.UUID] = Field(max_length=50)


IGN_PLAN = (
    "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0"
    "&LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2&STYLE=normal&TILEMATRIXSET=PM"
    "&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&FORMAT=image/png"
)
#: Serveurs de tuiles connus : mot-clé → (adresse, mention). Même liste que frontend/csp.ts.
TILES = {
    "ign": (IGN_PLAN, "© IGN – Plan IGN (Géoplateforme)"),
    "osm": ("https://tile.openstreetmap.org/{z}/{x}/{y}.png", "© contributeurs OpenStreetMap"),
}


def tiles_of(settings) -> tuple[str, str]:
    """Adresse des tuiles et mention, d'après le réglage ; une adresse non https est ignorée
    (nginx ne l'autoriserait pas dans la CSP)."""
    value = (settings.map_tiles or "").strip()
    if value in TILES:
        url, credit = TILES[value]
        return url, settings.map_attribution or credit
    if value.startswith("https://"):
        return value, settings.map_attribution
    return "", ""


def sites_out(ctx: Context, settings) -> SitesOut:
    t = ctx.tenant.id
    links: dict[uuid.UUID, list[uuid.UUID]] = {}
    for link in ctx.session.scalars(select(ProjectLocation).where(ProjectLocation.tenant_id == t)):
        links.setdefault(link.location_id, []).append(link.project_id)
    projects = {p.id: p for p in ctx.session.scalars(select(Project).where(Project.tenant_id == t))}
    out = []
    for loc in ctx.session.scalars(
        select(Location).where(Location.tenant_id == t).order_by(func.lower(Location.name))
    ):
        seen = []
        for pid in links.get(loc.id, []):
            p = projects.get(pid)
            a = ctx.access(pid)
            if p is None or not a.can_read or a.masked:
                continue
            seen.append(
                SiteProject(
                    id=p.id,
                    code=p.code,
                    name=p.name,
                    weather=p.weather.value,
                    progress=p.progress or 0,
                    status=p.status.value,
                    icon=p.icon,
                )
            )
        out.append(
            SiteOut(
                id=loc.id,
                name=loc.name,
                address=loc.address,
                latitude=loc.latitude,
                longitude=loc.longitude,
                icon=loc.icon,
                projects=sorted(seen, key=lambda x: x.name),
            )
        )
    return SitesOut(
        sites=out,
        can_manage=can_manage(ctx),
        tiles=tiles_of(settings)[0],
        attribution=tiles_of(settings)[1],
    )


def _manager(ctx: Context) -> None:
    if not can_manage(ctx):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Les sites sont gérés par les responsables")


def _site(ctx: Context, site_id: uuid.UUID) -> Location:
    row = ctx.session.get(Location, site_id)
    if row is None or row.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Site introuvable")
    return row


def _unique(ctx: Context, name: str, other: uuid.UUID | None = None) -> None:
    found = ctx.session.scalar(
        select(Location).where(
            Location.tenant_id == ctx.tenant.id, func.lower(Location.name) == name.lower()
        )
    )
    if found is not None and found.id != other:
        raise Refusal(
            status.HTTP_409_CONFLICT,
            "site.exists",
            "Le site « {name} » existe déjà",
            {"name": name},
        )


@router.get("/sites", response_model=SitesOut)
def list_sites(ctx: Ctx, settings: SettingsDep) -> SitesOut:
    ctx.require_member()
    return sites_out(ctx, settings)


@router.post("/sites", response_model=SitesOut, status_code=201)
def create_site(body: SiteIn, ctx: Ctx, settings: SettingsDep) -> SitesOut:
    _manager(ctx)
    name = body.name.strip()
    _unique(ctx, name)
    ctx.session.add(Location(tenant_id=ctx.tenant.id, **{**body.model_dump(), "name": name}))
    ctx.log("setup", f"Site « {name} » créé")
    ctx.session.flush()
    return sites_out(ctx, settings)


@router.patch("/sites/{site_id}", response_model=SitesOut)
def update_site(site_id: uuid.UUID, body: SitePatch, ctx: Ctx, settings: SettingsDep) -> SitesOut:
    _manager(ctx)
    row = _site(ctx, site_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("name"):
        _unique(ctx, changes["name"].strip(), row.id)
        changes["name"] = changes["name"].strip()
    for key, value in changes.items():
        if value is None and key in ("name", "latitude", "longitude"):
            continue
        setattr(row, key, value)
    ctx.session.flush()
    return sites_out(ctx, settings)


@router.delete("/sites/{site_id}", response_model=SitesOut)
def delete_site(site_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> SitesOut:
    _manager(ctx)
    row = _site(ctx, site_id)
    ctx.log("setup", f"Site « {row.name} » supprimé")
    ctx.session.delete(row)
    ctx.session.flush()
    return sites_out(ctx, settings)


@router.get("/projects/{project_id}/sites", response_model=list[uuid.UUID])
def project_sites(project_id: uuid.UUID, ctx: Ctx) -> list[uuid.UUID]:
    project, _ = project_for(ctx, project_id, "read")
    return list(
        ctx.session.scalars(
            select(ProjectLocation.location_id).where(ProjectLocation.project_id == project.id)
        )
    )


@router.put("/projects/{project_id}/sites", response_model=list[uuid.UUID])
def set_project_sites(project_id: uuid.UUID, body: LinksIn, ctx: Ctx) -> list[uuid.UUID]:
    project, _ = project_for(ctx, project_id, "edit")
    wanted = list(dict.fromkeys(body.ids))
    known = set(
        ctx.session.scalars(
            select(Location.id).where(Location.tenant_id == ctx.tenant.id, Location.id.in_(wanted))
        )
    )
    if len(known) != len(wanted):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Site inconnu")
    current = {
        link.location_id: link
        for link in ctx.session.scalars(
            select(ProjectLocation).where(ProjectLocation.project_id == project.id)
        )
    }
    for lid, link in current.items():
        if lid not in known:
            ctx.session.delete(link)
    for lid in wanted:
        if lid not in current:
            ctx.session.add(
                ProjectLocation(tenant_id=ctx.tenant.id, project_id=project.id, location_id=lid)
            )
    log(ctx, project, "update", f"Sites du projet : {len(wanted)}")
    ctx.session.flush()
    return wanted
