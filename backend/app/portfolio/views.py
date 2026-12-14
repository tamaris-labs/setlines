"""Vues de la grille des projets (0.4.3, lot 6) : colonnes, tri et filtres enregistrés.

- Vue **personnelle** : la sienne, lue et modifiée par elle seule.
- Vue **partagée** (décision du 27/11) : créée, modifiée et retirée par le PMO ou
  l'administration ; lue par tous les membres, qui peuvent en garder une copie personnelle.
- Une vue ne donne accès à rien : l'écran n'applique ses colonnes, son tri et ses filtres qu'aux
  projets et montants que la personne lit déjà (`/api/projects`).
- Export Excel de la vue : le serveur met en forme le tableau que l'écran lui envoie (ce que la
  personne voit déjà), sans rien relire en base.

Invités et prestataires n'ont pas de vues (la grille des projets est celle des membres).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Response, status
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from pydantic import BaseModel, Field
from sqlalchemy import or_, select

from app.arbitrage.arbitrage import can_validate
from app.core.auth import Context, Ctx
from app.core.cells import workbook_bytes
from app.models import SavedView

router = APIRouter(prefix="/api", tags=["vues"])

SCREENS = ("portfolio",)
MAX_PER_PERSON = 30


def can_share(ctx: Context) -> bool:
    return ctx.actor.is_admin or can_validate(ctx)


class ViewSort(BaseModel):
    key: str = Field(max_length=40)
    dir: Literal["asc", "desc"] = "asc"


class ViewConfig(BaseModel):
    #: Colonnes montrées, dans l'ordre (clés de l'écran)
    columns: list[str] = Field(default_factory=list, max_length=30)
    #: Tri : {"key": …, "dir": "asc" | "desc"}
    sort: ViewSort | None = None
    #: Filtres de l'écran (direction, thème, type, météo, dates menacées, archivés)
    filters: dict[str, str | bool | None] = Field(default_factory=dict)


class ViewOut(BaseModel):
    id: uuid.UUID
    name: str
    shared: bool
    #: Vue que la personne peut modifier ou retirer
    editable: bool
    config: ViewConfig
    created_by: str | None = None


class ViewsOut(BaseModel):
    views: list[ViewOut]
    can_share: bool


class ViewIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    config: ViewConfig
    shared: bool = False
    screen: str = "portfolio"


class ViewPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    config: ViewConfig | None = None


def _editable(ctx: Context, v: SavedView) -> bool:
    return can_share(ctx) if v.shared else v.owner_id == ctx.user.id


def _out(ctx: Context, v: SavedView) -> ViewOut:
    return ViewOut(
        id=v.id,
        name=v.name,
        shared=v.shared,
        editable=_editable(ctx, v),
        config=ViewConfig.model_validate(v.config or {}),
        created_by=v.created_by if v.shared else None,
    )


def _list(ctx: Context, screen: str = "portfolio") -> ViewsOut:
    rows = ctx.session.scalars(
        select(SavedView)
        .where(
            SavedView.tenant_id == ctx.tenant.id,
            SavedView.screen == screen,
            or_(SavedView.shared.is_(True), SavedView.owner_id == ctx.user.id),
        )
        .order_by(SavedView.shared.desc(), SavedView.name)
    )
    return ViewsOut(views=[_out(ctx, v) for v in rows], can_share=can_share(ctx))


def _view(ctx: Context, view_id: uuid.UUID) -> SavedView:
    v = ctx.session.get(SavedView, view_id)
    if v is None or v.tenant_id != ctx.tenant.id or (not v.shared and v.owner_id != ctx.user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vue introuvable")
    return v


def _require_edit(ctx: Context, v: SavedView) -> None:
    if not _editable(ctx, v):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Une vue partagée se modifie par le PMO ou l'administration ; gardez-en une copie",
        )


@router.get("/views", response_model=ViewsOut)
def read_views(ctx: Ctx, screen: str = "portfolio") -> ViewsOut:
    ctx.require_member()
    return _list(ctx, screen if screen in SCREENS else "portfolio")


def _add(ctx: Context, name: str, config: ViewConfig, shared: bool, screen: str) -> SavedView:
    if screen not in SCREENS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Écran inconnu")
    mine = ctx.session.scalars(
        select(SavedView.id).where(
            SavedView.tenant_id == ctx.tenant.id, SavedView.owner_id == ctx.user.id
        )
    ).all()
    if not shared and len(mine) >= MAX_PER_PERSON:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Trente vues au plus")
    v = SavedView(
        tenant_id=ctx.tenant.id,
        owner_id=None if shared else ctx.user.id,
        shared=shared,
        name=name.strip(),
        screen=screen,
        config=config.model_dump(),
        created_by=ctx.user.name,
    )
    ctx.session.add(v)
    ctx.session.flush()
    return v


@router.post("/views", response_model=ViewsOut, status_code=201)
def add_view(body: ViewIn, ctx: Ctx) -> ViewsOut:
    ctx.require_member()
    if body.shared and not can_share(ctx):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Les vues partagées sont créées par le PMO ou l'administration",
        )
    v = _add(ctx, body.name, body.config, body.shared, body.screen)
    if v.shared:
        ctx.log("views", f"Vue partagée créée : {v.name}")
    return _list(ctx, v.screen)


@router.post("/views/{view_id}/copy", response_model=ViewsOut, status_code=201)
def copy_view(view_id: uuid.UUID, ctx: Ctx) -> ViewsOut:
    """Copie personnelle d'une vue (partagée ou à soi), que l'on modifie ensuite à son goût."""
    ctx.require_member()
    v = _view(ctx, view_id)
    copy = _add(
        ctx, f"{v.name} (copie)"[:80], ViewConfig.model_validate(v.config or {}), False, v.screen
    )
    return _list(ctx, copy.screen)


@router.patch("/views/{view_id}", response_model=ViewsOut)
def edit_view(view_id: uuid.UUID, body: ViewPatch, ctx: Ctx) -> ViewsOut:
    ctx.require_member()
    v = _view(ctx, view_id)
    _require_edit(ctx, v)
    if body.name:
        v.name = body.name.strip()
    if body.config is not None:
        v.config = body.config.model_dump()
    if v.shared:
        ctx.log("views", f"Vue partagée modifiée : {v.name}")
    ctx.session.flush()
    return _list(ctx, v.screen)


@router.delete("/views/{view_id}", response_model=ViewsOut)
def delete_view(view_id: uuid.UUID, ctx: Ctx) -> ViewsOut:
    ctx.require_member()
    v = _view(ctx, view_id)
    _require_edit(ctx, v)
    if v.shared:
        ctx.log("views", f"Vue partagée retirée : {v.name}")
    screen = v.screen
    ctx.session.delete(v)
    ctx.session.flush()
    return _list(ctx, screen)


# --- Export Excel de la vue ---


class TableIn(BaseModel):
    title: str = Field(default="Projets", max_length=120)
    columns: list[str] = Field(min_length=1, max_length=40)
    rows: list[list[str | float | int | None]] = Field(default_factory=list, max_length=5000)


@router.post("/views/export")
def export_view(body: TableIn, ctx: Ctx) -> Response:
    """Classeur Excel du tableau affiché ; le serveur ne relit rien en base."""
    ctx.require_member()
    book = Workbook()
    sheet = book.active
    sheet.title = "Projets"
    sheet.append([body.title])
    sheet["A1"].font = Font(bold=True, size=13)
    sheet.append([f"Exporté le {datetime.now():%d/%m/%Y}"])
    sheet.append([])
    sheet.append(body.columns)
    for cell in sheet[4]:
        cell.font = Font(bold=True)
    for row in body.rows:
        sheet.append(row[: len(body.columns)])
    for i, name in enumerate(body.columns, start=1):
        width = max([len(str(name))] + [len(str(r[i - 1] or "")) for r in body.rows if len(r) >= i])
        sheet.column_dimensions[get_column_letter(i)].width = min(max(10, width + 2), 50)
    sheet.freeze_panes = "A5"
    # Aucune formule ne s'exécute, titre et en-têtes compris : point d'écriture commun (0.5.3)
    return Response(
        workbook_bytes(book),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="projets.xlsx"'},
    )
