"""Bénéfices consolidés d'un programme (0.6.6, programme à bénéfices) : lecture seule."""

from __future__ import annotations

import uuid

from fastapi import APIRouter
from pydantic import BaseModel

from app.collaboration.work import LIGHT
from app.core.auth import Ctx
from app.core.schemas import CodedRef
from app.portfolio.benefits import BenefitOut, _of_project, _readable_project, benefit_out

router = APIRouter(prefix="/api", tags=["bénéfices"])


class ProgrammeBenefit(BaseModel):
    project: CodedRef
    benefit: BenefitOut


class ProgrammeBenefits(BaseModel):
    """Bénéfices consolidés d'un programme (0.6.6, programme à bénéfices) : ceux du programme et
    de ses projets que la personne lit, en lecture, sans champ nouveau."""

    rows: list[ProgrammeBenefit]
    #: Mesurés (une valeur relevée) et atteints, parmi ceux qui ont une cible
    measured: int
    reached: int


@router.get("/projects/{project_id}/benefits/programme", response_model=ProgrammeBenefits)
def programme_benefits(project_id: uuid.UUID, ctx: Ctx) -> ProgrammeBenefits:
    from app.portfolio.api import visible_children

    project, a = _readable_project(ctx, project_id, options=LIGHT)
    rows = []
    for p in [project, *visible_children(ctx, project)]:
        access = a if p is project else ctx.access(p.id)
        if not access.can_read:
            continue  # ligne masquée d'un projet confidentiel : ses bénéfices restent à part
        rows += [
            ProgrammeBenefit(
                project=CodedRef(id=p.id, name=p.name, code=p.code), benefit=benefit_out(b, access)
            )
            for b in _of_project(ctx, p.id)
        ]
    return ProgrammeBenefits(
        rows=rows,
        measured=sum(1 for r in rows if r.benefit.actual is not None),
        reached=sum(1 for r in rows if r.benefit.reached),
    )
