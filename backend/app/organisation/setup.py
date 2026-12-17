"""Paramétrage de l'organisation (lot L10) : directions, portefeuilles, équipes, types, thèmes.

Réservé à l'administration. Un élément utilisé ne se supprime pas (on le renomme) ; l'usage est
compté sur toutes les tables qui le citent. Une proposition de l'assistant (à partir d'une
description de l'organisation) passe par `apply` après validation par l'administrateur : c'est
la même route que la saisie à la main.
"""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.auth import Context, Ctx
from app.core.db import Base
from app.core.i18n import plural
from app.core.refusals import Refusal
from app.models import OrgUnit, Portfolio, ProjectType, Team, Theme

router = APIRouter(prefix="/api/admin/setup")

Kind = Literal["org_units", "portfolios", "teams", "types", "themes"]
MODELS = {
    "org_units": OrgUnit,
    "portfolios": Portfolio,
    "teams": Team,
    "types": ProjectType,
    "themes": Theme,
}
LABELS = {
    "org_units": "direction",
    "portfolios": "portefeuille",
    "teams": "équipe",
    "types": "type de projet",
    "themes": "thème",
}


class Item(BaseModel):
    id: uuid.UUID
    #: Code lisible (PF-3) : portefeuille seulement (1.2.1)
    code: str | None = None
    name: str
    parent_id: uuid.UUID | None = None  # direction parente, thème parent
    org_unit_id: uuid.UUID | None = None  # portefeuille et équipe
    fiscal_year: int | None = None
    monthly_capacity_days: int | None = None
    reserve_pct: int | None = None
    capacity_source: Literal["flat", "people"] | None = None
    recurring_days: int | None = None
    color: str | None = None
    icon: str | None = None
    #: Entité (org_units) : filiale, business unit ou vide (direction)
    kind: str | None = None
    used: int = 0


class SetupOut(BaseModel):
    org_units: list[Item]
    portfolios: list[Item]
    teams: list[Item]
    types: list[Item]
    themes: list[Item]


class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    parent_id: uuid.UUID | None = None
    org_unit_id: uuid.UUID | None = None
    fiscal_year: int | None = Field(default=None, ge=2000, le=2100)
    monthly_capacity_days: int | None = Field(default=None, ge=0, le=10_000)
    reserve_pct: int | None = Field(default=None, ge=0, le=90)
    capacity_source: Literal["flat", "people"] | None = None
    recurring_days: int | None = Field(default=None, ge=0, le=10_000)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    icon: str | None = Field(default=None, pattern=r"^[a-z0-9-]{1,40}$")
    #: Entité du privé (lot PB) : filiale ou business unit ; vide : direction ou service
    kind: Literal["subsidiary", "business_unit"] | None = None


class ItemPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    parent_id: uuid.UUID | None = None
    org_unit_id: uuid.UUID | None = None
    fiscal_year: int | None = Field(default=None, ge=2000, le=2100)
    monthly_capacity_days: int | None = Field(default=None, ge=0, le=10_000)
    reserve_pct: int | None = Field(default=None, ge=0, le=90)
    capacity_source: Literal["flat", "people"] | None = None
    recurring_days: int | None = Field(default=None, ge=0, le=10_000)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    icon: str | None = Field(default=None, pattern=r"^[a-z0-9-]{1,40}$")
    #: Entité du privé (lot PB) : filiale ou business unit ; vide : direction ou service
    kind: Literal["subsidiary", "business_unit"] | None = None


def usage(ctx: Context, model, item_id: uuid.UUID) -> int:
    """Nombre de lignes qui citent cet élément, toutes tables confondues."""
    table = model.__table__
    total = 0
    for other in Base.metadata.sorted_tables:
        for column in other.columns:
            for fk in column.foreign_keys:
                if fk.column.table is table:
                    total += ctx.session.scalar(
                        select(func.count()).select_from(other).where(column == item_id)
                    )
    return total


def item_of(ctx: Context, kind: str, row) -> Item:
    return Item(
        id=row.id,
        code=getattr(row, "code", None),
        name=row.name,
        parent_id=getattr(row, "parent_id", None),
        org_unit_id=getattr(row, "org_unit_id", None),
        fiscal_year=getattr(row, "fiscal_year", None),
        monthly_capacity_days=getattr(row, "monthly_capacity_days", None),
        reserve_pct=getattr(row, "reserve_pct", None),
        capacity_source=getattr(row, "capacity_source", None),
        recurring_days=getattr(row, "recurring_days", None),
        color=getattr(row, "color", None),
        icon=getattr(row, "icon", None),
        kind=getattr(row, "kind", None) if kind == "org_units" else None,
        used=usage(ctx, MODELS[kind], row.id),
    )


def setup_out(ctx: Context) -> SetupOut:
    out = {}
    for kind, model in MODELS.items():
        rows = ctx.session.scalars(
            select(model).where(model.tenant_id == ctx.tenant.id).order_by(model.name)
        )
        out[kind] = [item_of(ctx, kind, r) for r in rows]
    return SetupOut(**out)


def _get(ctx: Context, kind: str, item_id: uuid.UUID):
    row = ctx.session.get(MODELS[kind], item_id)
    if row is None or row.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément introuvable")
    return row


def _check_ref(ctx: Context, kind: str, item_id: uuid.UUID | None, self_id=None) -> None:
    if item_id is None:
        return
    _get(ctx, kind, item_id)
    if self_id is not None and item_id == self_id:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Un élément ne peut pas être son parent"
        )


def _apply_fields(ctx: Context, kind: str, row, fields: dict) -> None:
    if "name" in fields and fields["name"]:
        row.name = fields["name"].strip()
    if kind in ("org_units", "themes") and "parent_id" in fields:
        _check_ref(ctx, kind, fields["parent_id"], getattr(row, "id", None))
        row.parent_id = fields["parent_id"]
    if kind in ("portfolios", "teams") and "org_unit_id" in fields:
        _check_ref(ctx, "org_units", fields["org_unit_id"])
        row.org_unit_id = fields["org_unit_id"]
    if kind == "portfolios" and fields.get("fiscal_year"):
        row.fiscal_year = fields["fiscal_year"]
    if kind == "teams":
        if fields.get("monthly_capacity_days") is not None:
            row.monthly_capacity_days = fields["monthly_capacity_days"]
        if fields.get("reserve_pct") is not None:
            row.reserve_pct = fields["reserve_pct"]
        if fields.get("recurring_days") is not None:
            row.recurring_days = fields["recurring_days"]
        if fields.get("capacity_source"):
            row.capacity_source = fields["capacity_source"]
    if kind in ("types", "themes") and "color" in fields:
        row.color = fields["color"]
    if kind in ("org_units", "themes") and "icon" in fields:
        row.icon = fields["icon"]
    if kind == "org_units" and "kind" in fields:
        row.kind = fields["kind"]


def _create(ctx: Context, kind: str, body: ItemIn):
    model = MODELS[kind]
    name = body.name.strip()
    exists = ctx.session.scalar(
        select(model).where(
            model.tenant_id == ctx.tenant.id, func.lower(model.name) == name.lower()
        )
    )
    if exists:
        raise Refusal(
            status.HTTP_409_CONFLICT, "setup.name_exists", "« {name} » existe déjà", {"name": name}
        )
    row = model(tenant_id=ctx.tenant.id, name=name)
    if kind == "portfolios":
        row.fiscal_year = body.fiscal_year or ctx.today.year
    if kind == "teams":
        row.monthly_capacity_days = 40
        row.reserve_pct = 30
    _apply_fields(ctx, kind, row, body.model_dump(exclude_unset=True))
    ctx.session.add(row)
    ctx.session.flush()
    return row


# --- Proposition validée (saisie en lot, ou proposition de l'assistant) ---


class ProposedItem(BaseModel):
    kind: Kind
    name: str = Field(min_length=1, max_length=200)
    #: nom de la direction (portefeuille, équipe) ou du parent (direction, thème)
    parent: str | None = Field(default=None, max_length=200)
    fiscal_year: int | None = Field(default=None, ge=2000, le=2100)
    monthly_capacity_days: int | None = Field(default=None, ge=0, le=10_000)
    reserve_pct: int | None = Field(default=None, ge=0, le=90)


class ApplyIn(BaseModel):
    items: list[ProposedItem] = Field(max_length=200)


class ApplyOut(BaseModel):
    created: int
    skipped: list[str]
    setup: SetupOut


ORDER = ["org_units", "portfolios", "teams", "types", "themes"]


@router.post("/apply", response_model=ApplyOut)
def apply(body: ApplyIn, ctx: Ctx) -> ApplyOut:
    """Crée en une fois ce que l'administrateur a retenu ; l'existant n'est pas touché."""
    ctx.require_admin()
    created, skipped = 0, []

    def find(kind: str, name: str | None):
        if not name:
            return None
        model = MODELS[kind]
        return ctx.session.scalar(
            select(model).where(
                model.tenant_id == ctx.tenant.id, func.lower(model.name) == name.strip().lower()
            )
        )

    items = sorted(body.items, key=lambda i: ORDER.index(i.kind))
    # Les directions parentes d'abord : une direction citée comme parent est créée avant
    items.sort(key=lambda i: (ORDER.index(i.kind), i.kind == "org_units" and bool(i.parent)))
    for it in items:
        if find(it.kind, it.name):
            skipped.append(f"{it.name} (existe déjà)")
            continue
        fields = ItemIn(
            name=it.name,
            fiscal_year=it.fiscal_year,
            monthly_capacity_days=it.monthly_capacity_days,
            reserve_pct=it.reserve_pct,
        )
        parent_kind = "org_units" if it.kind in ("org_units", "portfolios", "teams") else "themes"
        parent = find(parent_kind, it.parent) if it.parent and it.kind != "types" else None
        if it.parent and it.kind != "types" and parent is None:
            skipped.append(f"{it.name} (« {it.parent} » introuvable)")
            continue
        if parent is not None:
            key = "parent_id" if it.kind in ("org_units", "themes") else "org_unit_id"
            fields = fields.model_copy(update={key: parent.id})
        _create(ctx, it.kind, fields)
        created += 1
    ctx.log(
        "setup", f"Paramétrage en lot : {created} élément{plural(created)} créé{plural(created)}"
    )
    ctx.session.commit()
    return ApplyOut(created=created, skipped=skipped, setup=setup_out(ctx))


@router.get("", response_model=SetupOut)
def read_setup(ctx: Ctx) -> SetupOut:
    ctx.require_admin()
    return setup_out(ctx)


@router.post("/{kind}", response_model=SetupOut, status_code=201)
def create_item(kind: Kind, body: ItemIn, ctx: Ctx) -> SetupOut:
    ctx.require_admin()
    row = _create(ctx, kind, body)
    ctx.log("setup", f"Paramétrage, ajout : {LABELS[kind]} « {row.name} »")
    ctx.session.commit()
    return setup_out(ctx)


@router.patch("/{kind}/{item_id}", response_model=SetupOut)
def update_item(kind: Kind, item_id: uuid.UUID, body: ItemPatch, ctx: Ctx) -> SetupOut:
    ctx.require_admin()
    row = _get(ctx, kind, item_id)
    before = row.name
    _apply_fields(ctx, kind, row, body.model_dump(exclude_unset=True))
    summary = f"Paramétrage : {LABELS[kind]} « {before} »"
    ctx.log(
        "setup", summary + (f" renommé(e) « {row.name} »" if row.name != before else " modifié(e)")
    )
    ctx.session.commit()
    return setup_out(ctx)


@router.delete("/{kind}/{item_id}", response_model=SetupOut)
def delete_item(kind: Kind, item_id: uuid.UUID, ctx: Ctx) -> SetupOut:
    ctx.require_admin()
    row = _get(ctx, kind, item_id)
    used = usage(ctx, MODELS[kind], row.id)
    if used:
        raise Refusal(
            status.HTTP_409_CONFLICT,
            "setup.value_in_use",
            "« {name} » est utilisé(e) {used} fois : renommez-le plutôt que de le supprimer",
            {"name": row.name, "used": used},
        )
    ctx.log("setup", f"Paramétrage : {LABELS[kind]} « {row.name} » supprimé(e)")
    ctx.session.delete(row)
    ctx.session.commit()
    return setup_out(ctx)


# --- Démarrage (0.1.20) ---


def first_portfolio(session, tenant) -> None:
    """D3 : une organisation neuve a son portefeuille, pour créer un projet sans paramétrage."""
    from datetime import date

    if session.scalar(select(Portfolio.id).where(Portfolio.tenant_id == tenant.id).limit(1)):
        return
    year = date.today().year
    session.add(
        Portfolio(
            id=uuid.uuid4(), tenant_id=tenant.id, name=f"Portefeuille {year}", fiscal_year=year
        )
    )


class OrganisationIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)


class OrganisationOut(BaseModel):
    name: str


@router.put("/organisation", response_model=OrganisationOut)
def rename_organisation(body: OrganisationIn, ctx: Ctx) -> OrganisationOut:
    """D17 : l'administration renomme son organisation depuis Réglages."""
    from app.models import Tenant

    ctx.require_admin()
    name = body.name.strip()
    if len(name) < 2:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Donnez un nom à l'organisation")
    taken = ctx.session.scalar(
        select(Tenant.id).where(func.lower(Tenant.name) == name.lower(), Tenant.id != ctx.tenant.id)
    )
    if taken:
        raise HTTPException(status.HTTP_409_CONFLICT, "Une organisation porte déjà ce nom")
    if name != ctx.tenant.name:
        ctx.log("setup", f"Organisation renommée : « {ctx.tenant.name} » devient « {name} »")
        ctx.tenant.name = name
        ctx.session.flush()
    return OrganisationOut(name=ctx.tenant.name)
