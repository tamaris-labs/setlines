"""Planning poker (lot L9) : un tour par story, cartes cachées jusqu'à leur retournement.

Droits : lire avec le projet ; voter : contributeur et plus ; retourner et relancer : l'animateur
(qui a lancé le tour) ou le responsable ; retenir l'estimation : le responsable.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.agile.agile import POKER_DECK
from app.agile.sprints import AgileOut, _contribute, _project, _story, agile_out
from app.core.access import Access
from app.core.auth import Context, Ctx
from app.models import PokerRound, Story
from app.projects.projects import forbidden, log

router = APIRouter(prefix="/api", tags=["agilité"])


class VoteIn(BaseModel):
    value: int


class AcceptIn(BaseModel):
    value: int = Field(ge=0, le=100)


class PokerOut(BaseModel):
    id: uuid.UUID
    story_id: uuid.UUID
    story: str
    status: str
    voters: list[dict]
    my_vote: int | None
    result: int | None
    can_reveal: bool


def poker_out(ctx: Context, p: PokerRound, access: Access) -> PokerOut:
    story = ctx.session.get(Story, p.story_id)
    revealed = p.status != "open"
    me = (p.votes or {}).get(str(ctx.user.id))
    return PokerOut(
        id=p.id,
        story_id=p.story_id,
        story=story.title if story else "",
        status=p.status,
        voters=[
            {"name": v["name"], "voted": True, "value": v["value"] if revealed else None}
            for v in (p.votes or {}).values()
        ],
        my_vote=me["value"] if me else None,
        result=p.result,
        can_reveal=access.can_edit or p.created_by == ctx.user.id,
    )


@router.get("/projects/{project_id}/poker", response_model=PokerOut | None)
def current_poker(project_id: uuid.UUID, ctx: Ctx):
    """Tour en cours (interrogé régulièrement par les participants : séance partagée)."""
    project, access = _project(ctx, project_id)
    p = ctx.session.scalars(
        select(PokerRound)
        .where(PokerRound.project_id == project.id, PokerRound.status != "closed")
        .order_by(PokerRound.created_at.desc())
    ).first()
    return poker_out(ctx, p, access) if p else None


@router.post("/stories/{story_id}/poker", response_model=PokerOut, status_code=201)
def start_poker(story_id: uuid.UUID, ctx: Ctx) -> PokerOut:
    s, project, access = _story(ctx, story_id)
    _contribute(access)
    for old in ctx.session.scalars(
        select(PokerRound).where(PokerRound.project_id == project.id, PokerRound.status != "closed")
    ):
        old.status = "closed"
    p = PokerRound(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        project_id=project.id,
        story_id=s.id,
        votes={},
        created_by=ctx.user.id,
    )
    ctx.session.add(p)
    ctx.session.flush()
    return poker_out(ctx, p, access)


def _round(ctx: Context, round_id: uuid.UUID) -> tuple[PokerRound, Access]:
    p = ctx.session.get(PokerRound, round_id)
    if p is None or p.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tour introuvable")
    _, access = _project(ctx, p.project_id)
    return p, access


@router.post("/poker/{round_id}/vote", response_model=PokerOut)
def poker_vote(round_id: uuid.UUID, body: VoteIn, ctx: Ctx) -> PokerOut:
    p, access = _round(ctx, round_id)
    _contribute(access)
    if p.status != "open":
        raise HTTPException(status.HTTP_409_CONFLICT, "Les cartes sont déjà retournées")
    if body.value not in POKER_DECK:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Carte inconnue")
    p.votes = {**(p.votes or {}), str(ctx.user.id): {"name": ctx.user.name, "value": body.value}}
    ctx.session.flush()
    return poker_out(ctx, p, access)


@router.post("/poker/{round_id}/reveal", response_model=PokerOut)
def poker_reveal(round_id: uuid.UUID, ctx: Ctx) -> PokerOut:
    p, access = _round(ctx, round_id)
    if not (access.can_edit or p.created_by == ctx.user.id):
        raise forbidden("L'animateur retourne les cartes")
    if not p.votes:
        raise HTTPException(status.HTTP_409_CONFLICT, "Personne n'a encore voté")
    p.status = "revealed"
    ctx.session.flush()
    return poker_out(ctx, p, access)


@router.post("/poker/{round_id}/restart", response_model=PokerOut)
def poker_restart(round_id: uuid.UUID, ctx: Ctx) -> PokerOut:
    p, access = _round(ctx, round_id)
    if not (access.can_edit or p.created_by == ctx.user.id):
        raise forbidden("L'animateur relance le tour")
    p.votes, p.status = {}, "open"
    ctx.session.flush()
    return poker_out(ctx, p, access)


@router.post("/poker/{round_id}/accept", response_model=AgileOut)
def poker_accept(round_id: uuid.UUID, body: AcceptIn, ctx: Ctx) -> AgileOut:
    p, access = _round(ctx, round_id)
    project, access = _project(ctx, p.project_id, "edit")
    story = ctx.session.get(Story, p.story_id)
    if story:
        story.points = body.value
    p.result, p.status = body.value, "closed"
    log(ctx, project, "poker", f"« {story.title if story else ''} » estimée à {body.value} points")
    ctx.session.flush()
    return agile_out(ctx, project, access)
