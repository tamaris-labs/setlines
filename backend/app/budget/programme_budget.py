"""Onglet Budget d'un programme (0.5.0, lot 5) : le cumul de ses sous-projets, en lecture.

Règle d'un programme (décision 1 du 27/11, `governance/programme.py`) : tout le programme,
sous-projets terminés compris ; un sous-projet en préparation n'entre pas dans le cumul d'un
programme lancé. Le budget se saisit sur les sous-projets.

Droits : la personne doit lire les montants du programme. Un sous-projet dont elle lit les
montants est nommé, avec son budget tel qu'elle le lit dans son onglet. Un sous-projet
confidentiel (ligne masquée) apporte ses montants sans son nom, comme dans la liste des
projets ; un sous-projet qu'elle ne lit pas n'apporte rien, et l'écran dit que le cumul est
partiel (« 2 sous-projets non lus »).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.budget.budget import budget_out, budget_project
from app.budget.workbook import summary_rows
from app.core.auth import Context, Ctx
from app.projects.models import Project, ProjectStatus

router = APIRouter(prefix="/api", tags=["budget"])

KEYS = ("planned", "committed", "spent", "paid")


class SubBudget(BaseModel):
    id: uuid.UUID
    code: str | None = None
    name: str
    status: ProjectStatus
    planned: float
    committed: float
    spent: float
    paid: float


class Confidential(BaseModel):
    """Sous-projets confidentiels : comptés, jamais nommés."""

    count: int
    planned: float
    committed: float
    spent: float


class ProgrammeBudgetOut(BaseModel):
    project_id: uuid.UUID
    unit: str
    labels: dict[str, str]
    projects: list[SubBudget]
    confidential: Confidential | None
    #: Sous-projets que la personne ne lit pas : hors du cumul, qui est alors partiel
    unread: int
    #: Sous-projets en brouillon, hors du cumul une fois le programme lancé (règle du programme)
    drafts: int = 0
    planned: float
    committed: float
    spent: float
    paid: float
    #: Synthèse par exercice et section des sous-projets nommés
    rows: list[dict]


def leaves_of(project: Project) -> list[Project]:
    out: list[Project] = []
    for c in project.children:
        out.extend(leaves_of(c) if c.children else [c] * c.is_leaf)
    return out


def programme_budget(ctx: Context, programme: Project) -> ProgrammeBudgetOut:
    leaves = leaves_of(programme)
    drafts = 0
    if programme.status != ProjectStatus.draft:
        drafts = sum(1 for x in leaves if x.status == ProjectStatus.draft)
        leaves = [x for x in leaves if x.status != ProjectStatus.draft]
    named, budgets, hidden, unread = [], [], [], 0
    for p in sorted(leaves, key=lambda x: x.name):
        a = ctx.access(p.id)
        if a.masked:
            hidden.append(p)
        elif not a.can_read or a.vendor_view or not a.can_see_amounts:
            unread += 1
        else:
            b = budget_out(ctx, p, a)
            budgets.append(b)
            named.append(
                SubBudget(
                    id=p.id,
                    code=p.code,
                    name=p.name,
                    status=p.status,
                    **{k: getattr(b, k) for k in KEYS},
                )
            )
    confidential = None
    if hidden:
        confidential = Confidential(
            count=len(hidden),
            planned=sum(float(p.budget_planned or 0) for p in hidden),
            committed=sum(float(p.budget_committed or 0) for p in hidden),
            spent=sum(float(p.budget_spent or 0) for p in hidden),
        )

    def total(key: str) -> float:
        own = sum(getattr(x, key) for x in named)
        return round(own + (getattr(confidential, key, 0) if confidential else 0), 2)

    own = budget_out(ctx, programme, ctx.access(programme.id))
    return ProgrammeBudgetOut(
        project_id=programme.id,
        unit=own.unit,
        labels=own.labels,
        projects=named,
        confidential=confidential,
        unread=unread,
        drafts=drafts,
        planned=total("planned"),
        committed=total("committed"),
        spent=total("spent"),
        paid=round(sum(x.paid for x in named), 2),
        rows=summary_rows(budgets),
    )


@router.get("/projects/{project_id}/budget/programme", response_model=ProgrammeBudgetOut)
def read_programme_budget(project_id: uuid.UUID, ctx: Ctx) -> ProgrammeBudgetOut:
    """Le budget d'un programme, cumulé depuis ses sous-projets selon les droits du moment."""
    ctx.require_member()
    project, _ = budget_project(ctx, project_id)
    if project.is_leaf:  # un programme vide (0.8.2) se lit, à zéro
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ce projet n'est pas un programme")
    return programme_budget(ctx, project)
