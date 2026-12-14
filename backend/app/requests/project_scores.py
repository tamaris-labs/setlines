"""Notation des projets en cours (0.5.2, P27) : mêmes critères, même échelle et même score que les
demandes (décision du propriétaire du 28/11, question 4).

Chaque notation ajoute une ligne par critère, avec le nom et le poids du critère ce jour-là : la
note est datée et figée. Lire : les membres de l'organisation qui lisent le projet (jamais un
prestataire ni un invité) ; noter : qui pilote le projet (`can_rank`) et l'administration.
L'auteur ne se lit que sur la fiche, jamais par l'assistant.
"""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.auth import Context, Ctx, now
from app.core.switches import module_off, require_module
from app.models import Project, ProjectKind, ProjectScore, ProjectStatus, RequestCriterion
from app.requests.scoring import Notation, notations, trend

router = APIRouter(prefix="/api/projects", tags=["notation"])

#: Notations rendues sur la fiche, de la plus récente à la plus ancienne
HISTORY = 12
#: Seul un projet en cours se note (lancé ou suspendu) ; ni brouillon, ni clos
RATED = (ProjectStatus.active, ProjectStatus.suspended)


class ScoreItem(BaseModel):
    criterion_id: uuid.UUID | None
    name: str
    weight: int
    value: int


class ScoreNotation(BaseModel):
    scored_on: date
    author: str | None
    score: int | None
    items: list[ScoreItem]


class ScoreCriterion(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    weight: int


class ProjectScoresOut(BaseModel):
    #: Critères actifs de l'organisation, pour noter (réglés dans Réglages, Notation)
    criteria: list[ScoreCriterion]
    notations: list[ScoreNotation]
    score: int | None
    scored_on: date | None
    previous: int | None
    previous_on: date | None
    can_rate: bool


class ProjectScoresIn(BaseModel):
    #: Une note de 0 à 5 par critère actif ; un critère absent n'est pas noté cette fois
    scores: dict[uuid.UUID, int] = Field(min_length=1, max_length=50)


def _project(ctx: Context, project_id: uuid.UUID) -> Project:
    """Le projet, s'il est lisible ; la note n'est jamais rendue à un prestataire ni un invité."""
    project = ctx.session.get(Project, project_id)
    access = ctx.access(project_id)
    if project is None or project.tenant_id != ctx.tenant.id or not access.can_read:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Projet introuvable")
    if not ctx.actor.is_member or access.vendor_view:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "La notation des projets est réservée à l'organisation"
        )
    return project


def history_of(ctx: Context, project_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[Notation]]:
    """Notations de chaque projet ; l'appelant ne passe que des projets que la personne lit.
    Notation coupée (0.5.3, lot 4) : rien, les notes restent en base."""
    if not project_ids or module_off(ctx.tenant, "scoring"):
        return {}
    rows: dict[uuid.UUID, list] = {}
    for r in ctx.session.scalars(
        select(ProjectScore).where(
            ProjectScore.tenant_id == ctx.tenant.id, ProjectScore.project_id.in_(project_ids)
        )
    ):
        rows.setdefault(r.project_id, []).append(r)
    return {pid: notations(found) for pid, found in rows.items()}


def latest(ctx: Context, project_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
    """Dernière note de chaque projet noté, sa date et la précédente (grille, Panorama)."""
    return {pid: trend(h) for pid, h in history_of(ctx, project_ids).items()}


def _criteria(ctx: Context) -> list[RequestCriterion]:
    return list(
        ctx.session.scalars(
            select(RequestCriterion)
            .where(RequestCriterion.tenant_id == ctx.tenant.id, RequestCriterion.active.is_(True))
            .order_by(RequestCriterion.sort_order, RequestCriterion.name)
        )
    )


def _out(ctx: Context, project: Project) -> ProjectScoresOut:
    history = history_of(ctx, [project.id]).get(project.id, [])
    t = trend(history)
    return ProjectScoresOut(
        criteria=[
            ScoreCriterion(id=c.id, name=c.name, description=c.description, weight=c.weight)
            for c in _criteria(ctx)
        ],
        notations=[
            ScoreNotation(
                scored_on=n.scored_on,
                author=n.author,
                score=n.score,
                items=[
                    ScoreItem(criterion_id=cid, name=name, weight=w, value=v)
                    for cid, name, w, v in n.items
                ],
            )
            for n in history[:HISTORY]
        ],
        score=t["score"],
        scored_on=t["scored_on"],
        previous=t["previous"],
        previous_on=t["previous_on"],
        can_rate=ctx.access(project.id).can_rank
        and project.status in RATED
        and project.kind != ProjectKind.program,
    )


@router.get("/{project_id}/scores", response_model=ProjectScoresOut)
def read_scores(project_id: uuid.UUID, ctx: Ctx) -> ProjectScoresOut:
    require_module(ctx.tenant, "scoring")
    return _out(ctx, _project(ctx, project_id))


@router.post("/{project_id}/scores", response_model=ProjectScoresOut, status_code=201)
def rate_project(project_id: uuid.UUID, body: ProjectScoresIn, ctx: Ctx) -> ProjectScoresOut:
    """Une notation : une ligne par critère noté, nom et poids du jour, datée du jour."""
    project = _project(ctx, project_id)
    require_module(ctx.tenant, "scoring")
    if not ctx.access(project.id).can_rank:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Un projet se note par qui le pilote ou l'administration"
        )
    if project.kind == ProjectKind.program:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Un programme se lit par ses projets, il ne se note pas",
        )
    if project.status not in RATED:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Seul un projet en cours se note"
        )
    criteria = {c.id: c for c in _criteria(ctx)}
    if any(cid not in criteria for cid in body.scores):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Critère inconnu")
    if any(not 0 <= v <= 5 for v in body.scores.values()):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Les notes vont de 0 à 5")
    moment = now()
    for cid, value in body.scores.items():
        c = criteria[cid]
        ctx.session.add(
            ProjectScore(
                tenant_id=ctx.tenant.id,
                project_id=project.id,
                criterion_id=c.id,
                criterion_name=c.name,
                weight=c.weight,
                value=value,
                scored_on=ctx.today,
                user_id=ctx.user.id,
                author=ctx.user.name,
                created_at=moment,
            )
        )
    ctx.log("score", f"Projet noté : {project.name}", project)
    ctx.session.flush()
    return _out(ctx, project)
