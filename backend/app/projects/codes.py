"""Retrouver un objet par son code lisible (0.8.4, `docs/plan-0.8.4.md` § 5) : « P-12 »,
« t-4 », « DC 7 », « BC-31 » (tous les objets cités depuis la 1.2.1), tapés dans la
palette ou demandés par l'assistant.

Droits : la recherche passe par les mêmes contrôles que la lecture de l'objet (`_resolve` des
liens entre objets, droits du projet, des risques et des demandes). **Un objet invisible donne
exactement la même réponse qu'un code qui n'existe pas** : une liste vide, sans message ni
refus différents ; un code ne sert jamais d'adresse. Le prestataire, qui ne lit que ses tâches,
ne cherche pas par code (même règle que les liens entre objets).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from app.core import links
from app.core.auth import Context, Ctx
from app.core.codes import parse_code
from app.models import AccountType, CrossRisk, Epic, Feature, Project, Request, WorkItem
from app.projects.codes_objets import MODELS as OTHER
from app.projects.codes_objets import by_number, found
from app.projects.relations import MODELS, _resolve

router = APIRouter(prefix="/api/codes", tags=["codes lisibles"])


class CodeHit(BaseModel):
    """Un objet que la personne lit, retrouvé par son code."""

    kind: str
    id: uuid.UUID
    code: str
    title: str
    #: Projet de l'objet, s'il en a un que la personne lit, et son code (1.2.1)
    project: str | None = None
    project_code: str | None = None
    #: Adresse de l'objet dans l'application
    url: str


def _by_number(ctx: Context, model, number: int):
    return ctx.session.scalar(
        select(model).where(model.tenant_id == ctx.tenant.id, model.number == number)
    )


def _readable_project(ctx: Context, project_id: uuid.UUID) -> bool:
    access = ctx.access(project_id)
    return access.can_read and not access.vendor_view and not access.masked


def find_by_code(ctx: Context, text: str) -> list[CodeHit]:
    """L'objet que désigne `text`, s'il existe pour cette personne ; sinon une liste vide."""
    parsed = parse_code(text)
    if parsed is None or ctx.actor.account_type == AccountType.vendor:
        return []
    kind, number = parsed
    if kind in OTHER:
        obj = by_number(ctx, kind, number)
        hit = found(ctx, kind, obj) if obj is not None else None
        if hit is None:
            return []
        name, where, url = hit
        return [
            CodeHit(
                kind=kind,
                id=obj.id,
                code=obj.code,
                title=name[:200],
                project=where.name if where else None,
                project_code=where.code if where else None,
                url=url,
            )
        ]
    if kind in MODELS:
        obj = _by_number(ctx, MODELS[kind], number)
        seen = _resolve(ctx, kind, obj.id) if obj is not None else None
        if seen is not None:
            ref = seen.ref
            title = obj.title if isinstance(obj, Request) else ref.title
            return [
                CodeHit(
                    kind=kind,
                    id=obj.id,
                    code=obj.code,
                    title=title,
                    project=ref.project,
                    project_code=ref.project_code,
                    url=ref.url,
                )
            ]
        if kind == "task":
            # T- : une seule suite pour le planning et les tâches de story (1.2.1)
            return _work_item(ctx, number)
        if kind != "risk":
            return []
        # R- : une seule suite pour les risques de projet et transverses (« A », 06/12)
        return _cross_risk(ctx, number)
    if kind == "project":
        p = _by_number(ctx, Project, number)
        if p is None or not _readable_project(ctx, p.id):
            return []
        return [CodeHit(kind=kind, id=p.id, code=p.code, title=p.name, url=links.project(p.id))]
    model = Epic if kind == "epic" else Feature
    obj = _by_number(ctx, model, number)
    if obj is None or not _readable_project(ctx, obj.project_id):
        return []
    project = ctx.session.get(Project, obj.project_id)
    url = links.epic(obj.project_id) if kind == "epic" else links.feature(obj.project_id)
    return [
        CodeHit(
            kind=kind,
            id=obj.id,
            code=obj.code,
            title=obj.name,
            project=project.name if project else None,
            project_code=project.code if project else None,
            url=url,
        )
    ]


def _work_item(ctx: Context, number: int) -> list[CodeHit]:
    """Tâche de story ou sous-tâche : lue comme la story ou la tâche qui la porte, à son adresse."""
    w = _by_number(ctx, WorkItem, number)
    if w is None:
        return []
    kind, holder = ("story", w.story_id) if w.story_id else ("task", w.task_id)
    seen = _resolve(ctx, kind, holder) if holder is not None else None
    if seen is None:
        return []
    ref = seen.ref
    return [
        CodeHit(
            kind="task",
            id=w.id,
            code=w.code,
            title=w.title[:200],
            project=ref.project,
            project_code=ref.project_code,
            url=ref.url,
        )
    ]


def _cross_risk(ctx: Context, number: int) -> list[CodeHit]:
    from app.risks.cross_risks import can_see

    r = _by_number(ctx, CrossRisk, number)
    # Même règle que la liste des risques transverses : membres seulement
    if r is None or not ctx.actor.is_member or not can_see(ctx, r):
        return []
    return [CodeHit(kind="risk", id=r.id, code=r.code, title=r.label[:200], url=links.CROSS_RISKS)]


@router.get("", response_model=list[CodeHit])
def search_code(ctx: Ctx, q: str = "") -> list[CodeHit]:
    """L'objet d'un code (« P-12 »), sous les droits de la personne ; liste vide sinon."""
    return find_by_code(ctx, q)
