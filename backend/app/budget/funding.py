"""Recettes et subventions d'un projet (0.3.0), à côté des dépenses.

Ce qui vient en face de la dépense : subventions (État, région, Europe ; aide ou crédit d'impôt
en entreprise), recettes attendues (redevance, cession, chiffre d'affaires), participations. Le
« reste à charge » est le budget prévu moins ce qui est acquis ou encaissé. Mêmes droits que le
budget : lu par qui voit les montants du projet, saisi par qui le modifie ; un programme porte
aussi ses propres financements (une subvention couvre souvent tout le programme).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.budget.budget import _euros, budget_out, budget_project
from app.core.auth import Context, Ctx
from app.models import Funding, FundingKind, FundingStatus, Project
from app.projects.projects import forbidden, log, project_for

router = APIRouter(prefix="/api", tags=["budget"])

KIND_LABELS = {
    "public": {"grant": "Subvention", "revenue": "Recette", "other": "Participation"},
    "private": {"grant": "Aide", "revenue": "Recette", "other": "Participation"},
}


class FundingIn(BaseModel):
    kind: FundingKind = FundingKind.grant
    status: FundingStatus = FundingStatus.expected
    label: str = Field(min_length=1, max_length=200)
    source: str | None = Field(default=None, max_length=200)
    fiscal_year: int | None = Field(default=None, ge=2000, le=2100)
    amount: float = Field(gt=0, le=1e12)


class FundingPatch(BaseModel):
    status: FundingStatus | None = None
    amount: float | None = Field(default=None, gt=0, le=1e12)


class FundingItem(BaseModel):
    id: uuid.UUID
    kind: FundingKind
    status: FundingStatus
    label: str
    source: str | None
    fiscal_year: int | None
    amount: float
    created_by: str
    created_at: datetime


class FundingOut(BaseModel):
    items: list[FundingItem]
    #: Libellés des sortes, selon le secteur (subvention en public, aide en entreprise)
    kinds: dict[str, str]
    expected: float
    granted: float
    received: float
    #: Budget prévu du projet (somme des lignes), pour lire le reste à charge
    planned: float
    #: Reste à charge : prévu moins acquis et encaissé
    remaining: float
    can_edit: bool


def _out(ctx: Context, project: Project, access) -> FundingOut:
    rows = ctx.session.scalars(
        select(Funding)
        .where(Funding.tenant_id == ctx.tenant.id, Funding.project_id == project.id)
        .order_by(Funding.fiscal_year, Funding.created_at)
    ).all()
    sums = {s: 0.0 for s in FundingStatus}
    for f in rows:
        sums[f.status] += float(f.amount)
    planned = float(budget_out(ctx, project, access).planned)
    secured = sums[FundingStatus.granted] + sums[FundingStatus.received]
    sector = ctx.tenant.sector if ctx.tenant.sector in KIND_LABELS else "public"
    return FundingOut(
        items=[
            FundingItem(
                id=f.id,
                kind=f.kind,
                status=f.status,
                label=f.label,
                source=f.source,
                fiscal_year=f.fiscal_year,
                amount=float(f.amount),
                created_by=f.created_by,
                created_at=f.created_at,
            )
            for f in rows
        ],
        kinds=KIND_LABELS[sector],
        expected=round(sums[FundingStatus.expected], 2),
        granted=round(sums[FundingStatus.granted], 2),
        received=round(sums[FundingStatus.received], 2),
        planned=round(planned, 2),
        remaining=round(planned - secured, 2),
        can_edit=bool(access.can_edit),
    )


def _editable(ctx: Context, project_id: uuid.UUID):
    """Saisir un financement : modifier le projet et en voir les montants."""
    project, access = project_for(ctx, project_id, "edit")
    if access.vendor_view or not access.can_see_amounts:
        raise forbidden("Les montants de ce projet ne sont pas visibles pour votre rôle")
    return project, access


def _item(ctx: Context, funding_id: uuid.UUID) -> tuple[Funding, Project, object]:
    f = ctx.session.get(Funding, funding_id)
    if f is None or f.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Financement introuvable")
    project, access = _editable(ctx, f.project_id)
    return f, project, access


@router.get("/projects/{project_id}/funding", response_model=FundingOut)
def read_funding(project_id: uuid.UUID, ctx: Ctx) -> FundingOut:
    project, access = budget_project(ctx, project_id)
    return _out(ctx, project, access)


@router.post("/projects/{project_id}/funding", response_model=FundingOut, status_code=201)
def add_funding(project_id: uuid.UUID, body: FundingIn, ctx: Ctx) -> FundingOut:
    project, access = _editable(ctx, project_id)
    if not body.label.strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Libellé du financement vide")
    f = Funding(
        tenant_id=ctx.tenant.id,
        project_id=project.id,
        kind=body.kind,
        status=body.status,
        label=body.label.strip(),
        source=(body.source or "").strip() or None,
        fiscal_year=body.fiscal_year,
        amount=round(body.amount, 2),
        created_by=ctx.user.name,
    )
    ctx.session.add(f)
    log(ctx, project, "budget", f"Financement ajouté : {f.label}, {_euros(body.amount)}")
    ctx.session.flush()
    return _out(ctx, project, access)


@router.patch("/funding/{funding_id}", response_model=FundingOut)
def update_funding(funding_id: uuid.UUID, body: FundingPatch, ctx: Ctx) -> FundingOut:
    f, project, access = _item(ctx, funding_id)
    if body.status is not None:
        f.status = body.status
    if body.amount is not None and round(body.amount, 2) != float(f.amount):
        log(
            ctx,
            project,
            "budget",
            f"Financement « {f.label} » : {_euros(float(f.amount))} → {_euros(body.amount)}",
        )
        f.amount = round(body.amount, 2)
    ctx.session.flush()
    return _out(ctx, project, access)


@router.delete("/funding/{funding_id}", response_model=FundingOut)
def delete_funding(funding_id: uuid.UUID, ctx: Ctx) -> FundingOut:
    f, project, access = _item(ctx, funding_id)
    log(ctx, project, "budget", f"Financement retiré : {f.label}")
    ctx.session.delete(f)
    ctx.session.flush()
    return _out(ctx, project, access)
