"""Espace de travail continu, étape 2 (lot CS) : le fil du travail d'un projet ou d'une demande.

Un objet ouvert garde son contexte : la demande d'où il vient, le programme qui le porte, le
projet, le jalon suivant, et les décisions et arbitrages qui l'ont façonné. Étape 1 (lot L-T) :
la fiche de tâche (app/collaboration/thread.py). Étape 2 (ici) : la synthèse du projet et la fiche
de la
demande, pour que les trois points d'entrée racontent le même fil.

Droits : aucun accès propre. Chaque maillon est lu par les mêmes fonctions que les écrans
(demande visible, projet lisible, registre des décisions et arbitrages selon le rôle) ; un
maillon invisible est simplement absent, sans être nommé.
"""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.core import links
from app.core.auth import Context, Ctx
from app.models import ArbitrationStatus, Project, Request
from app.projects.projects import project_for

router = APIRouter(prefix="/api/context", tags=["contexte"])


class Step(BaseModel):
    #: request, program, project, lot, task, milestone
    kind: str
    #: Code court (1.2.0) : programme et projet (P-), jalon (T-) ; la demande l'a dans `label`
    code: str | None = None
    label: str
    detail: str | None = None
    link: str | None = None
    weather: str | None = None


class Mark(BaseModel):
    """Ce qui a façonné l'objet : décision au registre ou arbitrage."""

    kind: str  # decision, arbitration
    #: Code court de la décision (1.2.0) : « DC-12 »
    code: str | None = None
    text: str
    on: date | None
    status: str | None = None
    link: str | None = None


class ContextOut(BaseModel):
    trail: list[Step]
    next_milestone: Step | None = None
    marks: list[Mark] = []


def _origin(ctx: Context, project: Project) -> Step | None:
    """Demande Lineup d'où vient le projet, si la personne peut la lire."""
    if not ctx.actor.is_member:
        return None
    from app.requests.lineup import read_request

    r = ctx.session.scalar(
        select(Request).where(Request.tenant_id == ctx.tenant.id, Request.project_id == project.id)
    )
    if r is None:
        return None
    try:
        read_request(r.id, ctx)
    except HTTPException:
        return None
    return Step(
        kind="request",
        label=f"{r.code} · {r.title}",
        detail="demande d'origine",
        link=f"#/demandes/{r.id}",
    )


def project_trail(ctx: Context, project: Project) -> list[Step]:
    trail: list[Step] = []
    origin = _origin(ctx, project)
    if origin:
        trail.append(origin)
    parents = []
    current = ctx.session.get(Project, project.parent_id) if project.parent_id else None
    while current is not None and len(parents) < 10:
        a = ctx.access(current.id)
        if a.can_read and not a.masked:
            parents.insert(0, current)
        current = ctx.session.get(Project, current.parent_id) if current.parent_id else None
    for p in parents:
        trail.append(
            Step(
                kind="program",
                code=p.code,
                label=p.name,
                detail="programme",
                link=f"#/projets/{p.id}",
            )
        )
    trail.append(
        Step(
            kind="project",
            code=project.code,
            label=project.name,
            detail=project.method.value if project.method else None,
            link=f"#/projets/{project.id}",
            weather=project.weather.value,
        )
    )
    return trail


def next_milestone(project: Project, after: date) -> Step | None:
    upcoming = sorted(
        (m for m in project.milestones if not m.done and m.start_date >= after),
        key=lambda m: m.start_date,
    )
    if not upcoming:
        return None
    m = upcoming[0]
    return Step(
        kind="milestone",
        code=m.code,
        label=m.name,
        detail=("date protégée · " if m.protected else "") + m.start_date.isoformat(),
        link=f"#/projets/{project.id}/planning?tache={m.id}",
    )


def marks_of(ctx: Context, project: Project, limit: int = 4) -> list[Mark]:
    """Décisions récentes et arbitrages, lus comme à l'écran (refus = rien)."""
    from app.arbitrage.escalation import list_arbitrations
    from app.governance.instances import register

    out: list[Mark] = []
    try:
        decisions = [d for d in register(project.id, ctx) if not d.replaced]
    except HTTPException:
        decisions = []
    for d in sorted(decisions, key=lambda d: d.decided_on, reverse=True)[:limit]:
        out.append(
            Mark(
                kind="decision",
                code=d.code,
                text=d.text,
                on=d.decided_on,
                status=d.meeting,
                link=links.decision(project.id, d.id),
            )
        )
    try:
        arbitrations = list_arbitrations(project.id, ctx)
    except HTTPException:
        arbitrations = []
    for a in arbitrations:
        if a.status in (ArbitrationStatus.pending, ArbitrationStatus.deferred) or len(out) < limit:
            out.append(
                Mark(
                    kind="arbitration",
                    text=a.question,
                    on=a.due_date,
                    status=a.status.value,
                    link=links.arbitration(project.id, a.id),
                )
            )
    return out[: limit + 2]


@router.get("/project/{project_id}", response_model=ContextOut)
def project_context(project_id: uuid.UUID, ctx: Ctx) -> ContextOut:
    project, access = project_for(ctx, project_id, "read")
    return ContextOut(
        trail=project_trail(ctx, project),
        next_milestone=next_milestone(project, ctx.today),
        marks=[] if access.vendor_view else marks_of(ctx, project),
    )


@router.get("/request/{request_id}", response_model=ContextOut)
def request_context(request_id: uuid.UUID, ctx: Ctx) -> ContextOut:
    """La demande, et ce qu'elle est devenue : son projet, son jalon suivant, ses décisions."""
    from app.requests.lineup import read_request

    ctx.require_member()
    detail = read_request(request_id, ctx)
    r = ctx.session.get(Request, request_id)
    here = Step(kind="request", label=f"{r.code} · {r.title}", detail=detail.status.value)
    if r.project_id is None:
        return ContextOut(trail=[here])
    a = ctx.access(r.project_id)
    if not a.can_read or a.masked:
        return ContextOut(trail=[here])
    project = ctx.session.get(Project, r.project_id)
    return ContextOut(
        trail=project_trail(ctx, project),
        next_milestone=next_milestone(project, ctx.today),
        marks=marks_of(ctx, project),
    )
