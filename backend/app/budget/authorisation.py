"""AP/CP d'une opération ou d'un programme, enveloppe pluriannuelle, reports de CP (lot AD ;
0.5.1, lots 2 et 3).

- **Public** : l'AP se porte sur une opération ou sur un programme ; celle d'un programme couvre
  ses sous-projets, hors ceux qui gardent leur AP propre (décision 4 du 28/11).
- **Privé** : le même objet s'appelle « enveloppe pluriannuelle » (CAPEX), sur un programme
  seulement ; ses CP sont les « tranches annuelles » (décision 6 : mêmes reports, même écran).
- **Report** : un CP non consommé (CP en vigueur − mandaté, décision 5) passe de l'exercice N à
  N+1, avec un motif ; l'AP ne change pas ; il s'annule ; réviser l'AP le garde.

Pilotes et administration seulement (`can_manage_procurement`) ; la lecture suit celle des
montants du projet. Chaque geste est inscrit au journal du projet.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.budget import ap as calc
from app.budget.ap_view import ap_of, paid_by_year
from app.budget.budget import (
    BudgetOut,
    _euros,
    _sector,
    ap_allowed,
    budget_out,
    budget_project,
    can_manage_procurement,
)
from app.budget.models import CreditCarryover, PaymentCredit, ProgramAuthorisation
from app.core.auth import Context, Ctx
from app.core.refusals import Refusal
from app.organisation.modules import hidden_of
from app.projects.projects import forbidden, log, project_for

router = APIRouter(prefix="/api", tags=["budget"])


class CreditIn(BaseModel):
    fiscal_year: int = Field(ge=2000, le=2100)
    amount: float = Field(ge=0, le=1e12)


class AuthorisationIn(BaseModel):
    reference: str = Field(min_length=1, max_length=40)
    amount: float = Field(gt=0, le=1e12)
    voted_on: date | None = None
    credits: list[CreditIn] = Field(default_factory=list, max_length=30)


class CarryoverIn(BaseModel):
    from_year: int = Field(ge=2000, le=2099)
    amount: float = Field(gt=0, le=1e12)
    reason: str = Field(min_length=3, max_length=300)


def names(ctx: Context) -> dict[str, str]:
    """« AP » et « CP » dans le public, « enveloppe » et « tranche » dans le privé."""
    if _sector(ctx) == "public":
        return {"ap": "AP", "cp": "CP", "cps": "CP", "the_ap": "l'AP"}
    return {"ap": "Enveloppe", "cp": "tranche", "cps": "tranches", "the_ap": "l'enveloppe"}


def _ap_project(ctx: Context, project_id: uuid.UUID):
    project, access = budget_project(ctx, project_id)
    sector = _sector(ctx)
    if "budget_detail" in hidden_of(ctx.tenant):
        raise forbidden("Le budget détaillé n'est pas activé pour votre organisation")
    if not can_manage_procurement(ctx):
        raise forbidden("Les AP et enveloppes sont tenues par les pilotes et l'administration")
    # Pilote ailleurs ne suffit pas : il faut aussi pouvoir modifier ce projet (revue de sécurité)
    project_for(ctx, project_id, "edit")
    if not ap_allowed(sector, project):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "L'enveloppe pluriannuelle se porte sur un programme",
        )
    return project, access


def _carries(ap: ProgramAuthorisation) -> list[calc.Carry]:
    return [calc.Carry(c.from_year, c.to_year, float(c.amount)) for c in ap.carryovers]


@router.put("/projects/{project_id}/authorisation", response_model=BudgetOut)
def set_authorisation(project_id: uuid.UUID, body: AuthorisationIn, ctx: Ctx) -> BudgetOut:
    """Crée ou révise l'AP (ou l'enveloppe) et son échéancier ; les reports sont gardés."""
    project, access = _ap_project(ctx, project_id)
    n = names(ctx)
    years = [c.fiscal_year for c in body.credits]
    if len(years) != len(set(years)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Un exercice apparaît deux fois")
    total = round(sum(c.amount for c in body.credits), 2)
    if total > body.amount + 0.005:
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "authorisation.payments_exceed",
            "Les {cps} ({amount}) dépassent {the_ap} ({amount2})",
            {
                "cps": n["cps"],
                "amount": _euros(total),
                "the_ap": n["the_ap"],
                "amount2": _euros(body.amount),
            },
        )
    ap = ap_of(ctx.session, project.id)
    before = None
    if ap is None:
        ap = ProgramAuthorisation(tenant_id=ctx.tenant.id, project_id=project.id, amount=0)
        ctx.session.add(ap)
    else:
        voted = {c.fiscal_year: c.amount for c in body.credits}
        year = calc.check_revision(voted, _carries(ap), paid_by_year(ctx, project))
        if year is not None:
            raise Refusal(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "authorisation.carry_over_uncovered",
                "Le {cp} {year} ne couvrirait plus ce qui en a été reporté : annulez d'abord le "
                "report",
                {"cp": n["cp"], "year": year},
            )
        before = {
            "amount": float(ap.amount),
            "credits": {c.fiscal_year: float(c.amount) for c in ap.credits},
        }
        ap.credits.clear()
        ctx.session.flush()
    ap.reference = body.reference.strip()
    ap.amount = round(body.amount, 2)
    ap.voted_on = body.voted_on
    ap.updated_by = ctx.user.name
    ap.updated_at = datetime.now(UTC)
    for c in sorted(body.credits, key=lambda c: c.fiscal_year):
        ap.credits.append(
            PaymentCredit(
                tenant_id=ctx.tenant.id, fiscal_year=c.fiscal_year, amount=round(c.amount, 2)
            )
        )
    verb = "révisée" if before else "créée"
    log(
        ctx,
        project,
        "budget",
        f"{n['ap']} {ap.reference} {verb} : {_euros(body.amount)}, {n['cps']} sur "
        f"{len(body.credits)} exercice(s)",
        before=before,
        after={"amount": body.amount, "credits": {c.fiscal_year: c.amount for c in body.credits}},
    )
    ctx.session.flush()
    return budget_out(ctx, project, access)


@router.delete("/projects/{project_id}/authorisation", response_model=BudgetOut)
def delete_authorisation(project_id: uuid.UUID, ctx: Ctx) -> BudgetOut:
    project, access = _ap_project(ctx, project_id)
    ap = ap_of(ctx.session, project.id)
    if ap is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aucune AP ni enveloppe sur ce projet")
    log(ctx, project, "budget", f"{names(ctx)['ap']} {ap.reference} retirée")
    ctx.session.delete(ap)
    ctx.session.flush()
    return budget_out(ctx, project, access)


@router.post(
    "/projects/{project_id}/authorisation/carryovers", response_model=BudgetOut, status_code=201
)
def add_carryover(project_id: uuid.UUID, body: CarryoverIn, ctx: Ctx) -> BudgetOut:
    """Reporte un CP non consommé de `from_year` à l'exercice suivant, avec un motif."""
    project, access = _ap_project(ctx, project_id)
    ap = ap_of(ctx.session, project.id)
    if ap is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aucune AP ni enveloppe sur ce projet")
    voted = {c.fiscal_year: float(c.amount) for c in ap.credits}
    to_year = body.from_year + 1
    n = names(ctx)
    # Le bouton n'est offert que vers un exercice de l'échéancier : l'API suit l'écran
    if to_year > max(voted, default=0):
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "authorisation.no_payment_year",
            "Aucun {cp} prévu en {to_year} : ajoutez-le d'abord en révisant {the_ap}",
            {"cp": n["cp"], "to_year": to_year, "the_ap": n["the_ap"]},
        )
    refusal = calc.check_carry(
        voted, _carries(ap), paid_by_year(ctx, project), body.from_year, to_year, body.amount
    )
    if refusal:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, refusal)
    reason = body.reason.strip()
    ap.carryovers.append(
        CreditCarryover(
            tenant_id=ctx.tenant.id,
            from_year=body.from_year,
            to_year=to_year,
            amount=round(body.amount, 2),
            reason=reason,
            created_by=ctx.user.name,
        )
    )
    log(
        ctx,
        project,
        "budget",
        f"{n['ap']} {ap.reference} : {_euros(body.amount)} reportés de {body.from_year} à "
        f"{to_year} ({reason})",
    )
    ctx.session.flush()
    return budget_out(ctx, project, access)


@router.delete("/carryovers/{carryover_id}", response_model=BudgetOut)
def cancel_carryover(carryover_id: uuid.UUID, ctx: Ctx) -> BudgetOut:
    """Annule un report : les CP reviennent à l'exercice qu'ils avaient quitté."""
    c = ctx.session.get(CreditCarryover, carryover_id)
    if c is None or c.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report introuvable")
    ap = ctx.session.get_one(ProgramAuthorisation, c.authorisation_id)
    project, access = _ap_project(ctx, ap.project_id)
    carries = _carries(ap)
    mine = carries[ap.carryovers.index(c)]
    voted = {x.fiscal_year: float(x.amount) for x in ap.credits}
    year = calc.check_cancel(voted, carries, paid_by_year(ctx, project), mine)
    if year is not None:
        raise Refusal(
            status.HTTP_409_CONFLICT,
            "authorisation.credits_carried",
            "Ces crédits sont déjà consommés ou reportés depuis {year} : annulez d'abord le "
            "report suivant",
            {"year": year},
        )
    log(
        ctx,
        project,
        "budget",
        f"{names(ctx)['ap']} {ap.reference} : report de {_euros(float(c.amount))} de "
        f"{c.from_year} à {c.to_year} annulé",
    )
    ap.carryovers.remove(c)
    ctx.session.flush()
    return budget_out(ctx, project, access)
