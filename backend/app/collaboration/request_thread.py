"""Fil d'une demande (0.5.3, A10) : ses événements et ses messages au même endroit.

Les événements (dépôt, statuts, décisions, création du projet) restent des `RequestEvent` ; les
messages sont des `Comment` du fil, comme pour un projet. La lecture du fil d'une demande rend les
deux, avec les droits du fil (`target_of` : demandeur et instructeurs, « introuvable » sinon), sans
l'identifiant des personnes. L'ancienne route `POST /api/requests/{id}/comments` écrit désormais un
message du fil.

Ce module n'importe `discussion` que dans ses fonctions : `discussion` l'importe à son chargement.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import select

from app.collaboration.notify import notify
from app.core import links
from app.core.auth import Context
from app.core.richtext import plain, text_to_html
from app.models import Comment, Request, RequestEvent, RequestEventMoved, RequestStatus


class ThreadEventOut(BaseModel):
    """Un événement du fil d'une demande : une ligne courte, avec son explication s'il en a une."""

    id: uuid.UUID
    created_at: datetime
    author: str | None
    status: RequestStatus | None
    comment: str | None


def request_events(ctx: Context, request_id: uuid.UUID) -> list[ThreadEventOut]:
    """Les événements d'une demande déjà lue avec ses droits, dans l'ordre du fil (date, puis
    identifiant)."""
    rows = ctx.session.scalars(
        select(RequestEvent)
        .where(RequestEvent.request_id == request_id)
        .order_by(RequestEvent.created_at, RequestEvent.id)
    )
    return [
        ThreadEventOut(
            id=e.id,
            created_at=e.created_at,
            author=e.author,
            status=e.status,
            comment=e.comment,
        )
        for e in rows
    ]


def moved_ids(ctx: Context, request_id: uuid.UUID) -> list[uuid.UUID]:
    """Les messages repris de l'ancien historique (même identifiant que leur trace)."""
    rows = select(RequestEventMoved.id).where(RequestEventMoved.request_id == request_id)
    return list(ctx.session.scalars(rows))


def tell_other_side(ctx: Context, settings, t, c: Comment, done: set) -> None:
    """Fil d'une demande : le demandeur et l'instructeur sont prévenus sans mention, comme le
    promet l'écran (audit demandeur du 12 novembre)."""
    from app.requests.lineup import instructors

    r = ctx.session.get_one(Request, t.id)
    others = set(instructors(ctx, r)) if r.requester_id == ctx.user.id else {r.requester_id}
    for uid in others - done - {None, ctx.user.id}:
        if uid is None:  # écarté ci-dessus ; dit pour le typage
            continue
        notify(
            ctx.session,
            settings,
            ctx.tenant.id,
            uid,
            key=f"request-message:{c.id}:{uid}",
            kind="request",
            title=f"{r.code} : message de {ctx.user.name}",
            body=plain(c.body)[:160],
            link=links.message(t.kind, t.link, c.id),
            thread=(t.kind, t.id),
        )


def post_message(ctx: Context, settings, request_id: uuid.UUID, text: str) -> Comment:
    """Un message dans le fil d'une demande, depuis l'ancienne route de l'API : texte brut mis en
    paragraphes, jamais lu comme du HTML ; mêmes droits et mêmes personnes prévenues que l'écran."""
    from app.collaboration.discussion import need_write, target_of

    t = target_of(ctx, "request", request_id)
    need_write(t)
    c = Comment(
        tenant_id=ctx.tenant.id,
        project_id=None,
        target_type="request",
        target_id=t.id,
        user_id=ctx.user.id,
        author=ctx.user.name,
        body=text_to_html(text),
        mentions=[],
    )
    ctx.session.add(c)
    ctx.session.flush()
    tell_other_side(ctx, settings, t, c, set())
    return c


#: Messages d'une demande rendus aux assistants au plus (plan 0.5.3, § 8)
ASSISTANT_MESSAGES = 20


def thread_for_assistant(ctx: Context, request_id: uuid.UUID) -> dict:
    """Fil d'une demande pour un assistant : ses événements et ses derniers messages avec leur
    auteur, mêmes droits que l'écran (« introuvable » sinon) ; texte brut, sans les pièces."""
    from app.collaboration.discussion import target_of

    t = target_of(ctx, "request", request_id)
    rows = list(
        ctx.session.scalars(
            select(Comment)
            .where(
                Comment.target_type == "request",
                Comment.target_id == t.id,
                Comment.deleted_at.is_(None),
            )
            .order_by(Comment.created_at.desc(), Comment.id.desc())
            .limit(ASSISTANT_MESSAGES)
        )
    )
    return {
        "events": [
            {"on": e.created_at.date().isoformat(), "author": e.author, "status": e.status,
             "comment": e.comment}
            for e in request_events(ctx, t.id)
        ],
        "messages": [
            {"on": c.created_at.isoformat(timespec="minutes"), "author": c.author,
             "text": plain(c.body)}
            for c in reversed(rows)
        ],
    }  # fmt: skip
