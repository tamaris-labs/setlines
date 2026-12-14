"""Favoris de la barre de navigation (lot CC) : propres à chaque personne.

Un favori désigne une vue d'un projet (synthèse, planning, travail, budget, gouvernance,
échanges) ou un écran global. Le nom du projet est relu à chaque fois : un projet renommé suit,
un projet devenu invisible disparaît de la liste sans que son nom soit révélé.
"""

from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.auth import Context, Ctx
from app.core.refusals import Refusal
from app.models import Favorite, Project
from app.projects.projects import project_for

router = APIRouter(prefix="/api/favorites", tags=["favoris"])

PROJECT_VIEWS = {"synthese", "planning", "travail", "budget", "gouvernance", "echanges"}
GLOBAL_VIEW = re.compile(r"^[a-z][a-z-]{1,29}$")
MAX = 20


class FavoriteOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID | None
    project: str | None
    method: str | None
    view: str
    #: Vue enregistrée (lot CM) : nom choisi et réglages de l'écran
    name: str | None = None
    query: str | None = None


class FavoriteIn(BaseModel):
    project_id: uuid.UUID | None = None
    view: str = Field(min_length=2, max_length=30)
    name: str | None = Field(default=None, min_length=1, max_length=80)
    #: Réglages d'un écran global, sans « # » ni « ? » (« l=org&e=theme,method »)
    query: str | None = Field(default=None, max_length=400, pattern=r"^[A-Za-z0-9=&,:%._-]*$")


class OrderIn(BaseModel):
    ids: list[uuid.UUID]


def _mine(ctx: Context) -> list[Favorite]:
    return list(
        ctx.session.scalars(
            select(Favorite)
            .where(Favorite.tenant_id == ctx.tenant.id, Favorite.user_id == ctx.user.id)
            .order_by(Favorite.position, Favorite.created_at)
        )
    )


def favorites_out(ctx: Context) -> list[FavoriteOut]:
    out = []
    for f in _mine(ctx):
        if f.project_id is None:
            out.append(
                FavoriteOut(
                    id=f.id,
                    project_id=None,
                    project=None,
                    method=None,
                    view=f.view,
                    name=f.name,
                    query=f.query,
                )
            )
            continue
        if not ctx.access(f.project_id).can_read:
            continue  # projet devenu invisible : ni montré, ni nommé
        p = ctx.session.get(Project, f.project_id)
        if p is None:
            continue
        out.append(
            FavoriteOut(
                id=f.id,
                project_id=p.id,
                project=p.name,
                method=p.method.value if p.method else None,
                view=f.view,
            )
        )
    return out


@router.get("", response_model=list[FavoriteOut])
def list_favorites(ctx: Ctx) -> list[FavoriteOut]:
    return favorites_out(ctx)


@router.post("", response_model=list[FavoriteOut], status_code=201)
def add_favorite(body: FavoriteIn, ctx: Ctx) -> list[FavoriteOut]:
    if body.project_id is not None:
        if body.view not in PROJECT_VIEWS:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Vue de projet inconnue")
        project_for(ctx, body.project_id, "read")  # introuvable si la personne ne le voit pas
        if body.query:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Réglages inattendus")
    elif not GLOBAL_VIEW.match(body.view):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Écran inconnu")
    query = body.query or None
    mine = _mine(ctx)
    same = next(
        (
            f
            for f in mine
            if f.project_id == body.project_id and f.view == body.view and f.query == query
        ),
        None,
    )
    if same is not None:
        if body.name and same.name != body.name.strip():
            same.name = body.name.strip()
            ctx.session.flush()
        return favorites_out(ctx)
    if len(mine) >= MAX:
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "favorite.too_many",
            "{max} favoris au plus : retirez-en un",
            {"max": MAX},
        )
    ctx.session.add(
        Favorite(
            tenant_id=ctx.tenant.id,
            user_id=ctx.user.id,
            project_id=body.project_id,
            view=body.view,
            name=body.name.strip() if body.name else None,
            query=query,
            position=max((f.position for f in mine), default=-1) + 1,
        )
    )
    ctx.session.flush()
    return favorites_out(ctx)


@router.delete("/{favorite_id}", response_model=list[FavoriteOut])
def remove_favorite(favorite_id: uuid.UUID, ctx: Ctx) -> list[FavoriteOut]:
    f = ctx.session.get(Favorite, favorite_id)
    if f is None or f.user_id != ctx.user.id or f.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Favori introuvable")
    ctx.session.delete(f)
    ctx.session.flush()
    return favorites_out(ctx)


@router.put("/order", response_model=list[FavoriteOut])
def reorder(body: OrderIn, ctx: Ctx) -> list[FavoriteOut]:
    """Nouvel ordre ; les favoris absents de la liste (invisibles) gardent leur place à la fin."""
    mine = {f.id: f for f in _mine(ctx)}
    rank = {fid: i for i, fid in enumerate(body.ids)}
    for f in mine.values():
        f.position = rank.get(f.id, len(rank) + f.position)
    ctx.session.flush()
    return favorites_out(ctx)
