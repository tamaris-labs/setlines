"""Rétrospective d'un sprint (lot L9, étendue en 0.3.1, E28) : ce qui a marché, ce qui est à
améliorer, ce qu'on essaie, les actions décidées, et la conclusion enregistrée avec le sprint.

Droits : lire avec le projet ; écrire et voter : contributeur et plus ; retirer : l'auteur ou le
responsable du projet.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.agile.sprints import _contribute, _sprint
from app.core.auth import Context, Ctx
from app.models import RetroItem, Sprint
from app.projects.projects import forbidden

router = APIRouter(prefix="/api", tags=["agilité"])

#: Colonnes : à garder (ce qui a marché), à arrêter (à améliorer), à essayer, actions décidées
COLUMNS = "keep|stop|start|action"


class RetroIn(BaseModel):
    column: str = Field(pattern=f"^({COLUMNS})$")
    text: str = Field(min_length=2, max_length=500)


class RetroOut(BaseModel):
    id: uuid.UUID
    column: str
    text: str
    author: str | None
    votes: int
    voted: bool
    mine: bool


def _retro(ctx: Context, sp: Sprint) -> list[RetroOut]:
    rows = ctx.session.scalars(
        select(RetroItem).where(RetroItem.sprint_id == sp.id).order_by(RetroItem.created_at)
    )
    me = str(ctx.user.id)
    return [
        RetroOut(
            id=r.id,
            column=r.column,
            text=r.text,
            author=r.author,
            votes=len(r.voters or []),
            voted=me in (r.voters or []),
            mine=r.author_id == ctx.user.id,
        )
        for r in rows
    ]


@router.get("/sprints/{sprint_id}/retro", response_model=list[RetroOut])
def read_retro(sprint_id: uuid.UUID, ctx: Ctx) -> list[RetroOut]:
    sp, _, _ = _sprint(ctx, sprint_id)
    return _retro(ctx, sp)


@router.post("/sprints/{sprint_id}/retro", response_model=list[RetroOut])
def add_retro(sprint_id: uuid.UUID, body: RetroIn, ctx: Ctx) -> list[RetroOut]:
    sp, _, access = _sprint(ctx, sprint_id)
    _contribute(access)
    ctx.session.add(
        RetroItem(
            id=uuid.uuid4(),
            sprint_id=sp.id,
            column=body.column,
            text=body.text.strip(),
            author_id=ctx.user.id,
            author=ctx.user.name,
            voters=[],
        )
    )
    ctx.session.flush()
    return _retro(ctx, sp)


@router.post("/retro/{item_id}/vote", response_model=list[RetroOut])
def vote_retro(item_id: uuid.UUID, ctx: Ctx) -> list[RetroOut]:
    r = ctx.session.get(RetroItem, item_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément introuvable")
    sp, _, access = _sprint(ctx, r.sprint_id)
    _contribute(access)
    me = str(ctx.user.id)
    voters = list(r.voters or [])
    r.voters = [v for v in voters if v != me] if me in voters else [*voters, me]
    ctx.session.flush()
    return _retro(ctx, sp)


@router.delete("/retro/{item_id}", response_model=list[RetroOut])
def delete_retro(item_id: uuid.UUID, ctx: Ctx) -> list[RetroOut]:
    r = ctx.session.get(RetroItem, item_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément introuvable")
    sp, _, access = _sprint(ctx, r.sprint_id)
    if not (access.can_edit or r.author_id == ctx.user.id):
        raise forbidden("On retire ce qu'on a écrit")
    ctx.session.delete(r)
    ctx.session.flush()
    return _retro(ctx, sp)
