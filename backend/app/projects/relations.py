"""Liens entre objets (E32, demande du propriétaire du 12 novembre) : « relié à » entre une tâche,
un risque, une décision, une action, une demande et une story, visible des deux côtés.

Droits : un lien n'existe pour une personne que si elle lit les deux objets (un risque, seulement
pour qui voit les risques du projet ; rien pour un prestataire). Le créer demande de lire les deux
et de faire avancer l'un d'eux ; le retirer aussi. Chaque objet a son adresse (E33,
`app.core.links`), qui ouvre l'écran sur lui, mis en évidence : c'est elle que « Copier le lien »
donne.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import or_, select

from app.core import links
from app.core.auth import Context, Ctx
from app.core.codes import parse_code
from app.models import (
    AccountType,
    Action,
    Decision,
    ObjectLink,
    Project,
    Request,
    Risk,
    Story,
    Task,
    TaskKind,
)

router = APIRouter(prefix="/api/relations", tags=["liens entre objets"])


def _require_team(ctx: Context) -> None:
    """Membres et invités (un invité responsable relie les objets de son projet, V3 de N27) ;
    pas le prestataire, qui ne lit que ses tâches. Chaque objet reste filtré par les droits."""
    if ctx.actor.account_type == AccountType.vendor:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Réservé à l’équipe du projet")


Kind = Literal["task", "risk", "decision", "action", "request", "story"]
#: Modèles numérotés (mélange Coded) : colonnes et `code` lus sans les déclarer un par un
MODELS: dict[str, Any] = {
    "task": Task,
    "risk": Risk,
    "decision": Decision,
    "action": Action,
    "request": Request,
    "story": Story,
}
TITLES = {
    "task": Task.name,
    "risk": Risk.label,
    "decision": Decision.text,
    "action": Action.text,
    "request": Request.title,
    "story": Story.title,
}


class RelatedRef(BaseModel):
    """Un objet, tel que la personne le lit."""

    #: Identifiant du lien (vide pour un résultat de recherche)
    link_id: uuid.UUID | None = None
    kind: Kind
    id: uuid.UUID
    title: str
    #: Code lisible (0.8.4) : « T-12 », « D-4 »…
    code: str | None = None
    #: Projet de l'objet ; vide pour une demande sans projet
    project: str | None = None
    #: Son code (P-12, 1.2.1), aux mêmes conditions
    project_code: str | None = None
    #: Adresse de l'objet dans l'application (E33)
    url: str
    #: La personne peut retirer ce lien
    can_unlink: bool = False


class RelationsOut(BaseModel):
    links: list[RelatedRef]
    #: La personne peut relier cet objet à un autre
    can_link: bool
    #: Adresse de l'objet lui-même, pour « Copier le lien » (E33)
    url: str


class RelationIn(BaseModel):
    kind: Kind
    id: uuid.UUID
    to_kind: Kind
    to_id: uuid.UUID


@dataclass
class _Seen:
    ref: RelatedRef
    #: La personne fait avancer l'objet (relier, retirer un lien)
    writable: bool


def _project_seen(ctx: Context, project_id: uuid.UUID | None) -> Project | None:
    if project_id is None:
        return None
    # Le nom d'un projet que la personne ne lit pas reste caché (N26, A6 : demande devenue
    # projet avant que son demandeur n'en lise les projets), son code aussi (1.2.1)
    if not ctx.access(project_id).can_read:
        return None
    return ctx.session.get(Project, project_id)


def _project_name(ctx: Context, project_id: uuid.UUID | None) -> str | None:
    p = _project_seen(ctx, project_id)
    return p.name if p else None


def _project_code(ctx: Context, project_id: uuid.UUID | None) -> str | None:
    p = _project_seen(ctx, project_id)
    return p.code if p else None


def _resolve(ctx: Context, kind: str, oid: uuid.UUID) -> _Seen | None:
    """L'objet tel que la personne le lit, ou rien s'il n'existe pas pour elle."""
    model = MODELS.get(kind)
    obj = ctx.session.get(model, oid) if model else None
    if obj is None or obj.tenant_id != ctx.tenant.id:
        return None
    if kind == "request":
        from app.requests.lineup import can_edit_request, can_see

        if not can_see(ctx, obj):
            return None
        ref = RelatedRef(
            kind="request",
            id=obj.id,
            title=f"{obj.code} {obj.title}",
            code=obj.code,
            project=_project_name(ctx, obj.project_id),
            project_code=_project_code(ctx, obj.project_id),
            url=links.request(obj.id),
        )
        return _Seen(ref, can_edit_request(ctx, obj) or obj.requester_id == ctx.user.id)
    access = ctx.access(obj.project_id)
    if not access.can_read or access.vendor_view:
        return None
    if kind == "risk" and not access.can_see_risks:
        return None
    pid = obj.project_id
    if kind == "task":
        title, url = obj.name, links.task(pid, obj.id)
    elif kind == "risk":
        title, url = obj.label, links.risk(pid, obj.id)
    elif kind == "decision":
        title, url = obj.text, links.decision(pid, obj.id)
    elif kind == "action":
        title, url = obj.text, links.action(pid, obj.id)
    else:
        title, url = obj.title, links.story(pid, obj.id)
    ref = RelatedRef(
        kind=kind,
        id=obj.id,
        title=title[:200],
        code=obj.code,
        project=_project_name(ctx, pid),
        project_code=_project_code(ctx, pid),
        url=url,
    )
    return _Seen(ref, access.can_edit or access.can_update_progress)


def _seen_or_404(ctx: Context, kind: str, oid: uuid.UUID) -> _Seen:
    seen = _resolve(ctx, kind, oid)
    if seen is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Objet introuvable")
    return seen


def _links(ctx: Context, kind: str, oid: uuid.UUID, writable: bool) -> list[RelatedRef]:
    rows = ctx.session.scalars(
        select(ObjectLink)
        .where(
            ObjectLink.tenant_id == ctx.tenant.id,
            or_(
                (ObjectLink.a_kind == kind) & (ObjectLink.a_id == oid),
                (ObjectLink.b_kind == kind) & (ObjectLink.b_id == oid),
            ),
        )
        .order_by(ObjectLink.created_at)
    )
    out = []
    for row in rows:
        mine = row.a_kind == kind and row.a_id == oid
        other_kind, other_id = (row.b_kind, row.b_id) if mine else (row.a_kind, row.a_id)
        other = _resolve(ctx, other_kind, other_id)
        if other is None:
            continue  # l'autre objet n'existe pas pour cette personne : le lien non plus
        out.append(
            other.ref.model_copy(
                update={"link_id": row.id, "can_unlink": writable or other.writable}
            )
        )
    return out


def _out(ctx: Context, kind: str, oid: uuid.UUID, seen: _Seen) -> RelationsOut:
    return RelationsOut(
        links=_links(ctx, kind, oid, seen.writable), can_link=seen.writable, url=seen.ref.url
    )


@router.get("/search", response_model=list[RelatedRef])
def search(
    ctx: Ctx, q: str = "", exclude_kind: str | None = None, exclude_id: uuid.UUID | None = None
) -> list[RelatedRef]:
    """Objets que la personne lit et dont le titre contient `q` : de quoi choisir l'autre bout."""
    _require_team(ctx)
    text = q.strip()
    if len(text) < 2:
        return []
    # Un code (« T-12 ») désigne un seul objet, sous les mêmes droits (0.8.4)
    parsed = parse_code(text)
    if parsed is not None and parsed[0] in MODELS:
        kind, number = parsed
        model = MODELS[kind]
        oid = ctx.session.scalar(
            select(model.id).where(model.tenant_id == ctx.tenant.id, model.number == number)
        )
        seen = _resolve(ctx, kind, oid) if oid is not None else None
        if seen is not None and not (kind == exclude_kind and oid == exclude_id):
            return [seen.ref]
    like = f"%{text}%"
    out: list[RelatedRef] = []
    for kind, column in TITLES.items():
        model = MODELS[kind]
        query = select(model.id).where(model.tenant_id == ctx.tenant.id, column.ilike(like))
        if kind == "task":
            query = query.where(Task.kind != TaskKind.phase)
        found = 0
        # Droits filtrés au fil de la lecture, jusqu'à 6 objets lisibles : une personne qui lit peu
        # de projets ne perd plus ceux qui venaient après les 25 premiers titres (N26, A9)
        for oid in ctx.session.scalars(query.limit(500)):
            if kind == exclude_kind and oid == exclude_id:
                continue
            seen = _resolve(ctx, kind, oid)
            if seen is None:
                continue
            out.append(seen.ref)
            found += 1
            if found >= 6:
                break
    return out[:30]


@router.get("/{kind}/{oid}", response_model=RelationsOut)
def relations_of(kind: Kind, oid: uuid.UUID, ctx: Ctx) -> RelationsOut:
    _require_team(ctx)
    return _out(ctx, kind, oid, _seen_or_404(ctx, kind, oid))


@router.post("", response_model=RelationsOut, status_code=201)
def relate(body: RelationIn, ctx: Ctx) -> RelationsOut:
    _require_team(ctx)
    source = _seen_or_404(ctx, body.kind, body.id)
    target = _seen_or_404(ctx, body.to_kind, body.to_id)
    if not (source.writable or target.writable):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Vous ne faites avancer aucun des deux")
    if (body.kind, body.id) == (body.to_kind, body.to_id):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Un objet n'est pas relié à lui-même"
        )
    same = (ObjectLink.a_kind == body.kind) & (ObjectLink.a_id == body.id)
    same &= (ObjectLink.b_kind == body.to_kind) & (ObjectLink.b_id == body.to_id)
    back = (ObjectLink.a_kind == body.to_kind) & (ObjectLink.a_id == body.to_id)
    back &= (ObjectLink.b_kind == body.kind) & (ObjectLink.b_id == body.id)
    exists = ctx.session.scalar(
        select(ObjectLink.id).where(ObjectLink.tenant_id == ctx.tenant.id, or_(same, back))
    )
    if exists is None:
        ctx.session.add(
            ObjectLink(
                id=uuid.uuid4(),
                tenant_id=ctx.tenant.id,
                a_kind=body.kind,
                a_id=body.id,
                b_kind=body.to_kind,
                b_id=body.to_id,
                user_id=ctx.user.id,
                author=ctx.user.name,
            )
        )
        ctx.session.flush()
    return _out(ctx, body.kind, body.id, source)


@router.delete("/{link_id}", status_code=204)
def unrelate(link_id: uuid.UUID, ctx: Ctx) -> Response:
    _require_team(ctx)
    row = ctx.session.get(ObjectLink, link_id)
    if row is None or row.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lien introuvable")
    a = _resolve(ctx, row.a_kind, row.a_id)
    b = _resolve(ctx, row.b_kind, row.b_id)
    if a is None or b is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lien introuvable")
    if not (a.writable or b.writable):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Vous ne faites avancer aucun des deux")
    ctx.session.delete(row)
    ctx.session.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
