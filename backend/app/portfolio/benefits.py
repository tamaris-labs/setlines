"""Bénéfices attendus et bilan de clôture (lot EC, rc.12).

On ne suit pas seulement le coût et le délai d'un projet, mais ce qu'il a rapporté :

- une demande (Lineup) porte des **bénéfices attendus** : libellé, indicateur et unité libres,
  valeur de départ facultative, cible, date d'atteinte prévue ;
- Take-off les fait suivre au projet créé (la ligne garde sa demande d'origine) ;
- à la clôture, le bilan distingue **livré** et **adopté** ; chaque bénéfice reçoit sa **valeur
  obtenue**, sa date de mesure et un commentaire, éventuellement bien après la clôture ;
- le tableau de bord résume les projets clos dont les bénéfices sont mesurés, puis atteints.

Droits : ceux de la demande ou du projet, sans exception. Lire si l'on voit la demande ou le
projet (un prestataire n'a que les tâches confiées : pas les bénéfices) ; écrire si l'on peut
modifier la demande, ou le projet (responsable et au-dessus). Un bénéfice exprimé en euros suit
le masquage des montants : ses valeurs sont retirées pour qui ne voit pas les montants.
"""

from __future__ import annotations

import math
import re
import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from app.collaboration.work import LIGHT
from app.core.access import Access
from app.core.auth import Context, Ctx
from app.core.described import one_of, shaped
from app.core.i18n import plural
from app.core.refusals import Refusal
from app.core.schemas import CodedRef
from app.models import (
    Adoption,
    Benefit,
    Delivery,
    Project,
    ProjectStatus,
    Request,
)
from app.portfolio.roi import NATURES, Gain, Nature, compute, nature_of
from app.projects.projects import forbidden, log, project_for

router = APIRouter(prefix="/api", tags=["bénéfices"])

#: Au-delà, la liste ne se lit plus : mieux vaut regrouper
MAX_PER_OWNER = 12
#: Statuts où le bilan de clôture s'écrit : terminé, ou arrêté (rien ou partie livrée)
CLOSED = {ProjectStatus.done, ProjectStatus.stopped}

DELIVERY_LABEL = {Delivery.yes: "oui", Delivery.partial: "en partie", Delivery.no: "non"}
ADOPTION_LABEL = {
    Adoption.yes: "oui",
    Adoption.partial: "en partie",
    Adoption.no: "non",
    Adoption.too_early: "trop tôt pour le dire",
}

_MONEY = re.compile(r"€|\beuros?\b|\beur\b|k€|m€", re.IGNORECASE)


# --- Règles (pures) ---


def monetary(unit: str | None) -> bool:
    """Un bénéfice exprimé en euros est un montant : il suit les règles de masquage."""
    return bool(unit and _MONEY.search(unit))


def financial(b: Benefit) -> bool:
    """Bénéfice financier (lot RB) : choisi comme tel, ou exprimé en euros. Ses valeurs et ses
    gains sont des montants : ils suivent le masquage."""
    return (
        nature_of(b.nature, b.unit) == "financial"
        or monetary(b.unit)
        or b.annual_value is not None
        or b.annual_value_actual is not None
    )


def reached(baseline: float | None, target: float | None, actual: float | None) -> bool | None:
    """La cible est-elle atteinte ? Sans cible ou sans mesure : on ne sait pas (None).

    Le sens se lit de la valeur de départ : une cible plus basse que le départ est une baisse
    à obtenir (appels à l'accueil, coût d'une liaison) ; sinon une hausse."""
    if target is None or actual is None:
        return None
    if baseline is not None and target < baseline:
        return actual <= target
    return actual >= target


def summarize(rows: list[tuple[uuid.UUID, str, list[Benefit]]]) -> dict:
    """Résumé du portefeuille sur les projets clos lisibles : (identifiant, nom, bénéfices)."""
    with_benefits = [(pid, name, bs) for pid, name, bs in rows if bs]
    measured = [x for x in with_benefits if any(b.actual is not None for b in x[2])]
    all_benefits = [b for _, _, bs in with_benefits for b in bs]
    done = [b for b in all_benefits if b.actual is not None]
    return {
        "closed": len(rows),
        "with_benefits": len(with_benefits),
        "measured_projects": len(measured),
        "benefits": len(all_benefits),
        "benefits_measured": len(done),
        "benefits_reached": sum(1 for b in done if reached(b.baseline, b.target, b.actual) is True),
        "to_measure": [
            {"id": pid, "name": name}
            for pid, name, bs in with_benefits
            if any(b.actual is None for b in bs)
        ][:5],
    }


# --- Schémas ---


def _text(value: str | None) -> str | None:
    return (value or "").strip() or None


class BenefitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=2, max_length=200)
    indicator: str | None = Field(default=None, max_length=200)
    unit: str | None = Field(default=None, max_length=40)
    baseline: float | None = None
    target: float | None = None
    target_date: date | None = None
    #: Retour sur investissement (lot RB)
    nature: Nature | None = None
    annual_value: float | None = Field(default=None, ge=0, le=1e12)
    value_years: int | None = Field(default=None, ge=1, le=30)

    @field_validator("baseline", "target", "annual_value")
    @classmethod
    def finite(cls, v):
        if v is not None and not math.isfinite(v):
            raise ValueError("Valeur non numérique")
        return v


class BenefitPatch(BaseModel):
    """Attendu (libellé, indicateur, cible…) et résultat (valeur obtenue, mesure, commentaire)."""

    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, min_length=2, max_length=200)
    indicator: str | None = Field(default=None, max_length=200)
    unit: str | None = Field(default=None, max_length=40)
    baseline: float | None = None
    target: float | None = None
    target_date: date | None = None
    actual: float | None = None
    measured_on: date | None = None
    comment: str | None = Field(default=None, max_length=2000)
    sort_order: int | None = Field(default=None, ge=0, le=100)
    nature: Nature | None = None
    annual_value: float | None = Field(default=None, ge=0, le=1e12)
    annual_value_actual: float | None = Field(default=None, ge=0, le=1e12)
    value_years: int | None = Field(default=None, ge=1, le=30)

    @field_validator("baseline", "target", "actual", "annual_value", "annual_value_actual")
    @classmethod
    def finite(cls, v):
        if v is not None and not math.isfinite(v):
            raise ValueError("Valeur non numérique")
        return v


class BenefitOut(BaseModel):
    id: uuid.UUID
    code: str | None = None
    label: str
    indicator: str | None
    unit: str | None
    baseline: float | None
    target: float | None
    target_date: date | None
    actual: float | None = None
    measured_on: date | None = None
    comment: str | None = None
    #: Atteint (vrai), non atteint (faux), pas encore mesuré ou sans cible (vide)
    reached: bool | None = None
    #: Bénéfice en euros, valeurs retirées : la personne ne voit pas les montants
    amounts_hidden: bool = False
    #: Nature (lot RB) : choisie, ou déduite de l'unité (financier) ; vide : non précisée
    nature: Annotated[str, one_of(*NATURES)] | None = None
    #: Gain financier par an, prévu et mesuré, et sa durée en années (5 à défaut)
    annual_value: float | None = None
    annual_value_actual: float | None = None
    value_years: int | None = None
    #: Demande d'origine et projet qui le suit
    request_id: uuid.UUID | None
    project_id: uuid.UUID | None


class OutcomeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delivered: Delivery | None = None
    adopted: Adoption | None = None
    note: str | None = Field(default=None, max_length=4000)
    on: date | None = None


class OutcomeOut(BaseModel):
    delivered: Delivery | None
    adopted: Adoption | None
    note: str | None
    on: date | None


class ProjectBenefits(BaseModel):
    benefits: list[BenefitOut]
    outcome: OutcomeOut
    #: Le projet est terminé ou arrêté : le bilan de clôture s'écrit
    closed: bool
    can_edit: bool


class RequestBenefits(BaseModel):
    benefits: list[BenefitOut]
    can_edit: bool
    #: Projet créé depuis la demande : les bénéfices s'y suivent
    project_id: uuid.UUID | None


class BenefitsSummary(BaseModel):
    closed: int
    with_benefits: int
    measured_projects: int
    benefits: int
    benefits_measured: int
    benefits_reached: int
    to_measure: Annotated[list[dict], shaped(list[CodedRef])]


# --- Restitution ---


def benefit_out(b: Benefit, a: Access | None = None, results: bool = True) -> BenefitOut:
    """`a` : droits sur le projet (masquage des montants) ; `results` : valeur obtenue,
    mesure et commentaire (le projet seulement ; la demande ne montre que l'attendu)."""
    hide = financial(b) and a is not None and not a.can_see_amounts
    out = BenefitOut(
        id=b.id,
        code=b.code,
        label=b.label,
        indicator=b.indicator,
        unit=b.unit,
        baseline=None if hide else b.baseline,
        target=None if hide else b.target,
        target_date=b.target_date,
        amounts_hidden=hide,
        nature=nature_of(b.nature, b.unit),
        annual_value=None if hide else b.annual_value,
        value_years=b.value_years,
        request_id=b.request_id,
        project_id=b.project_id,
    )
    if results:
        out.annual_value_actual = None if hide else b.annual_value_actual
        out.actual = None if hide else b.actual
        out.measured_on = b.measured_on
        out.comment = b.comment
        out.reached = reached(b.baseline, b.target, b.actual)
    return out


def outcome_out(p: Project) -> OutcomeOut:
    return OutcomeOut(
        delivered=p.outcome_delivered,
        adopted=p.outcome_adopted,
        note=p.outcome_note,
        on=p.outcome_on,
    )


def _of_project(ctx: Context, project_id: uuid.UUID) -> list[Benefit]:
    return list(
        ctx.session.scalars(
            select(Benefit)
            .where(Benefit.tenant_id == ctx.tenant.id, Benefit.project_id == project_id)
            .order_by(Benefit.sort_order, Benefit.created_at)
        )
    )


def _of_request(ctx: Context, request_id: uuid.UUID) -> list[Benefit]:
    return list(
        ctx.session.scalars(
            select(Benefit)
            .where(Benefit.tenant_id == ctx.tenant.id, Benefit.request_id == request_id)
            .order_by(Benefit.sort_order, Benefit.created_at)
        )
    )


def _readable_project(ctx: Context, project_id: uuid.UUID, need: str = "read", options=()):
    """Projet lisible, hors prestataire (qui n'a que les tâches confiées à son entreprise)."""
    project, a = project_for(ctx, project_id, need, options)
    if a.vendor_view:
        raise forbidden("Les bénéfices du projet ne sont pas ouverts aux prestataires")
    return project, a


def _request(ctx: Context, request_id: uuid.UUID) -> Request:
    from app.requests.lineup import _get

    return _get(ctx, request_id)


def _request_editable(ctx: Context, r: Request) -> bool:
    from app.requests.lineup import can_edit_request

    return r.project_id is None and can_edit_request(ctx, r)


def _next_order(rows: list[Benefit]) -> int:
    return max((b.sort_order for b in rows), default=-1) + 1


def _new(ctx: Context, body: BenefitIn, **owner) -> Benefit:
    return Benefit(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        label=body.label.strip(),
        indicator=_text(body.indicator),
        unit=_text(body.unit),
        baseline=body.baseline,
        target=body.target,
        target_date=body.target_date,
        nature=body.nature,
        annual_value=body.annual_value,
        value_years=body.value_years,
        **owner,
    )


def _owner(ctx: Context, b: Benefit, write: bool):
    """Le projet (et ses droits) ou la demande qui porte le bénéfice ; introuvable sinon."""
    if b.project_id is not None:
        project, a = _readable_project(ctx, b.project_id, "closeout" if write else "read")
        return project, a, None
    if b.request_id is not None:
        r = _request(ctx, b.request_id)
        if write and not _request_editable(ctx, r):
            raise forbidden("La demande est en instruction : seul l'instructeur peut la modifier")
        return None, None, r
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Bénéfice introuvable")


def _benefit(ctx: Context, benefit_id: uuid.UUID) -> Benefit:
    b = ctx.session.get(Benefit, benefit_id)
    if b is None or b.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bénéfice introuvable")
    return b


# --- Routes : projet ---


@router.get("/projects/{project_id}/benefits", response_model=ProjectBenefits)
def project_benefits(project_id: uuid.UUID, ctx: Ctx) -> ProjectBenefits:
    # La fiche seule : ni les tâches ni les liens d'un gros planning (0.2.2)
    project, a = _readable_project(ctx, project_id, options=LIGHT)
    return ProjectBenefits(
        benefits=[benefit_out(b, a) for b in _of_project(ctx, project.id)],
        outcome=outcome_out(project),
        closed=project.status in CLOSED,
        can_edit=a.can_close_out and not a.vendor_view,
    )


@router.post(
    "/projects/{project_id}/benefits",
    response_model=BenefitOut,
    status_code=status.HTTP_201_CREATED,
)
def add_project_benefit(project_id: uuid.UUID, body: BenefitIn, ctx: Ctx) -> BenefitOut:
    project, a = _readable_project(ctx, project_id, "closeout")
    rows = _of_project(ctx, project.id)
    if len(rows) >= MAX_PER_OWNER:
        raise Refusal(422, "benefit.too_many", "{n} bénéfices au plus", {"n": MAX_PER_OWNER})
    if not a.can_see_amounts and (
        body.nature == "financial" or monetary(body.unit) or body.annual_value is not None
    ):
        raise forbidden("Montants réservés aux responsables, aux pilotes et à la direction")
    b = _new(ctx, body, project_id=project.id, sort_order=_next_order(rows))
    ctx.session.add(b)
    log(ctx, project, "benefit", f"Bénéfice attendu ajouté : {b.label}")
    ctx.session.flush()
    return benefit_out(b, a)


@router.put("/projects/{project_id}/outcome", response_model=OutcomeOut)
def set_outcome(project_id: uuid.UUID, body: OutcomeIn, ctx: Ctx) -> OutcomeOut:
    """Bilan de clôture : livré, adopté, commentaire. Le projet doit être terminé ou arrêté."""
    project, _ = _readable_project(ctx, project_id, "closeout")
    if project.status not in CLOSED:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Le bilan s'écrit à la clôture : passez d'abord le projet à « Terminé » ou « Arrêté »",
        )
    project.outcome_delivered = body.delivered
    project.outcome_adopted = body.adopted
    project.outcome_note = _text(body.note)
    project.outcome_on = body.on or ctx.today
    parts = []
    if body.delivered:
        parts.append(f"livré : {DELIVERY_LABEL[body.delivered]}")
    if body.adopted:
        parts.append(f"adopté : {ADOPTION_LABEL[body.adopted]}")
    log(ctx, project, "outcome", "Bilan de clôture" + (f" ({', '.join(parts)})" if parts else ""))
    ctx.session.flush()
    return outcome_out(project)


# --- Routes : demande ---


@router.get("/requests/{request_id}/benefits", response_model=RequestBenefits)
def request_benefits(request_id: uuid.UUID, ctx: Ctx) -> RequestBenefits:
    """L'attendu seulement : le résultat se suit sur le projet, avec ses droits."""
    r = _request(ctx, request_id)
    return RequestBenefits(
        benefits=[benefit_out(b, results=False) for b in _of_request(ctx, r.id)],
        can_edit=_request_editable(ctx, r),
        project_id=r.project_id,
    )


@router.post(
    "/requests/{request_id}/benefits",
    response_model=BenefitOut,
    status_code=status.HTTP_201_CREATED,
)
def add_request_benefit(request_id: uuid.UUID, body: BenefitIn, ctx: Ctx) -> BenefitOut:
    r = _request(ctx, request_id)
    if not _request_editable(ctx, r):
        raise forbidden("La demande est en instruction : seul l'instructeur peut la modifier")
    rows = _of_request(ctx, r.id)
    if len(rows) >= MAX_PER_OWNER:
        raise Refusal(422, "benefit.too_many", "{n} bénéfices au plus", {"n": MAX_PER_OWNER})
    b = _new(ctx, body, request_id=r.id, sort_order=_next_order(rows))
    ctx.session.add(b)
    ctx.session.flush()
    return benefit_out(b, results=False)


# --- Routes : un bénéfice ---

#: Le résultat ne se saisit que sur le projet
RESULTS = {"actual", "measured_on", "comment", "annual_value_actual"}
#: Montants d'un bénéfice financier : réservés à qui voit les montants
AMOUNTS = {"baseline", "target", "actual", "annual_value", "annual_value_actual"}


@router.patch("/benefits/{benefit_id}", response_model=BenefitOut)
def update_benefit(benefit_id: uuid.UUID, body: BenefitPatch, ctx: Ctx) -> BenefitOut:
    b = _benefit(ctx, benefit_id)
    project, a, r = _owner(ctx, b, write=True)
    changes = body.model_dump(exclude_unset=True)
    if r is not None and RESULTS & changes.keys():
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "La valeur obtenue se mesure sur le projet, une fois la demande lancée",
        )
    if (
        a is not None
        and not a.can_see_amounts
        and (financial(b) or changes.get("nature") == "financial")
        and AMOUNTS & changes.keys()
    ):
        raise forbidden("Montants réservés aux responsables, aux pilotes et à la direction")
    if "label" in changes and not (changes["label"] or "").strip():
        changes.pop("label")
    for key, value in changes.items():
        if key in ("label", "indicator", "unit", "comment"):
            value = _text(value)
        setattr(b, key, value)
    if "actual" in changes and b.actual is not None and b.measured_on is None:
        b.measured_on = ctx.today
    if project is not None and changes:
        what = "Résultat mesuré" if RESULTS & changes.keys() else "Bénéfice attendu modifié"
        log(ctx, project, "benefit", f"{what} : {b.label}")
    ctx.session.flush()
    return benefit_out(b, a, results=r is None)


@router.delete("/benefits/{benefit_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_benefit(benefit_id: uuid.UUID, ctx: Ctx) -> Response:
    b = _benefit(ctx, benefit_id)
    project, _, _ = _owner(ctx, b, write=True)
    if project is not None:
        log(ctx, project, "benefit", f"Bénéfice attendu retiré : {b.label}")
    ctx.session.delete(b)
    ctx.session.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Take-off ---


def follow_request(ctx: Context, r: Request, project: Project) -> int:
    """Take-off : les bénéfices attendus de la demande suivent le projet créé (même ligne, la
    demande d'origine gardée). Renvoie leur nombre."""
    rows = [b for b in _of_request(ctx, r.id) if b.project_id is None]
    for b in rows:
        b.project_id = project.id
    if rows:
        ctx.session.flush()
        log(
            ctx,
            project,
            "benefit",
            f"{len(rows)} bénéfice{plural(len(rows))} attendu{plural(len(rows))} repris "
            f"de la demande {r.code}",
        )
    return len(rows)


# --- Portefeuille ---


@router.get("/benefits/summary", response_model=BenefitsSummary)
def benefits_summary(ctx: Ctx) -> BenefitsSummary:
    """Projets clos (terminés) que la personne lit : bénéfices mesurés, puis atteints. Aucune
    valeur n'en sort, seulement des nombres et des noms de projets lisibles."""
    ctx.require_member()
    closed = [
        p
        for p in ctx.session.scalars(
            select(Project)
            .where(Project.tenant_id == ctx.tenant.id, Project.status == ProjectStatus.done)
            .order_by(Project.end_date.desc(), Project.name)
        )
        if ctx.access(p.id).can_read
    ]
    by_project: dict[uuid.UUID, list[Benefit]] = {p.id: [] for p in closed}
    if closed:
        for b in ctx.session.scalars(
            select(Benefit).where(
                Benefit.tenant_id == ctx.tenant.id, Benefit.project_id.in_(list(by_project))
            )
        ):
            by_project[b.project_id].append(b)
    out = summarize([(p.id, p.name, by_project[p.id]) for p in closed])
    codes = {p.id: p.code for p in closed}
    for row in out["to_measure"]:
        row["code"] = codes.get(row["id"])
    return BenefitsSummary(**out)


# --- Retour sur investissement (lot RB, rc.21) ---


class RoiOut(BaseModel):
    project_id: uuid.UUID
    #: Coût, gains et retour retirés : la personne ne voit pas les montants
    amounts_hidden: bool = False
    financial_benefits: int = 0
    cost_planned: float | None = None
    #: Budget réalisé (factures) + temps passés valorisés
    cost_actual: float | None = None
    time_cost: float | None = None
    #: Jours passés sans taux journalier : le coût réalisé les ignore
    unrated_days: float | None = None
    annual_gain: float | None = None
    gain_over_period: float | None = None
    roi_planned: float | None = None
    payback_years_planned: float | None = None
    annual_gain_actual: float | None = None
    roi_actual: float | None = None
    payback_years_actual: float | None = None
    #: rc.21.1 (SH) : coût de fonctionnement par an après le projet, déduit du gain
    running_maintenance: float | None = None
    running_licences: float | None = None
    running_cost: float | None = None
    net_annual_gain: float | None = None
    #: VAN et TRI, seulement si l'organisation les a activés
    npv_enabled: bool = False
    discount_rate: float | None = None
    cash_flows: list[float] | None = None
    npv: float | None = None
    irr: float | None = None
    #: Bénéfices non financiers, en face du coût, avec leur atteinte
    non_financial: list[BenefitOut] = []


class RoiRow(BaseModel):
    id: uuid.UUID
    code: str | None = None
    name: str
    cost_planned: float
    annual_gain: float
    roi_planned: float | None
    payback_years_planned: float | None
    roi_actual: float | None = None


class RoiSummary(BaseModel):
    #: Projets lisibles dont un bénéfice financier a un gain annuel, classés par délai de retour
    projects: list[RoiRow]
    #: Projets lisibles aux seuls bénéfices non financiers
    non_financial_only: int
    #: Projets à bénéfice financier dont la personne ne voit pas les montants
    amounts_hidden: int


def _time_costs(ctx: Context, project_ids: list[uuid.UUID]) -> dict:
    """Coût des temps saisis par projet : semaines validées seules sur un projet à validation."""
    from app.resources.validated import time_costs

    return time_costs(ctx.session, ctx.tenant.id, project_ids)


def roi_of(
    ctx: Context, project: Project, a: Access, benefits: list, times: dict | None = None
) -> RoiOut:
    fin = [b for b in benefits if financial(b)]
    out = RoiOut(
        project_id=project.id,
        financial_benefits=len(fin),
        non_financial=[benefit_out(b, a) for b in benefits if not financial(b)],
    )
    if not a.can_see_amounts:
        out.amounts_hidden = True
        return out
    time, unrated = (times or _time_costs(ctx, [project.id])).get(project.id, (0.0, 0.0))
    spent = float(project.budget_spent or 0)
    gains = [
        Gain(b.annual_value, b.annual_value_actual, b.value_years)
        for b in fin
        if b.annual_value is not None or b.annual_value_actual is not None
    ]
    maintenance = float(project.running_maintenance or 0)
    licences = float(project.running_licences or 0)
    enabled = bool(ctx.tenant.roi_npv)
    figures = compute(
        float(project.budget_planned or 0),
        spent + time if (spent or time) else None,
        gains,
        running=maintenance + licences,
        rate=discount_rate(ctx.tenant) if enabled else None,
    )
    figures["financial_benefits"] = len(fin)
    return out.model_copy(
        update={
            **figures,
            "time_cost": time,
            "unrated_days": unrated,
            "running_maintenance": None if project.running_maintenance is None else maintenance,
            "running_licences": None if project.running_licences is None else licences,
            "npv_enabled": enabled,
            "discount_rate": discount_rate(ctx.tenant) if enabled else None,
        }
    )


#: Taux d'actualisation quand l'organisation n'en a pas choisi
DEFAULT_RATE = 0.04


def discount_rate(tenant) -> float:
    return tenant.roi_discount_rate if tenant.roi_discount_rate is not None else DEFAULT_RATE


class RunningIn(BaseModel):
    maintenance: float | None = Field(default=None, ge=0, le=1e12, allow_inf_nan=False)
    licences: float | None = Field(default=None, ge=0, le=1e12, allow_inf_nan=False)


@router.put("/projects/{project_id}/roi/running", response_model=RoiOut)
def set_running_cost(project_id: uuid.UUID, body: RunningIn, ctx: Ctx) -> RoiOut:
    """Coût de fonctionnement après le projet (rc.21.1, SH) : qui modifie le projet et en voit
    les montants, comme le budget."""
    project, a = _readable_project(ctx, project_id)
    if not a.can_edit:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Lecture seule sur ce projet")
    if not a.can_see_amounts:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Vous ne voyez pas les montants de ce projet"
        )
    before = {"maintenance": project.running_maintenance, "licences": project.running_licences}
    project.running_maintenance, project.running_licences = body.maintenance, body.licences
    ctx.log(
        "project",
        "Coût de fonctionnement modifié",
        before={k: None if v is None else float(v) for k, v in before.items()},
        project=project,
        after=body.model_dump(),
    )
    ctx.session.flush()
    return roi_of(ctx, project, a, _of_project(ctx, project.id))


class RoiSettings(BaseModel):
    npv_enabled: bool
    discount_rate: float
    #: Public : l'option est « non recommandée », avec son explication à côté
    sector: str
    recommended: bool


class RoiSettingsIn(BaseModel):
    npv_enabled: bool
    #: 0 à 20 % ; vide : 4 %
    discount_rate: float | None = Field(default=None, ge=0, le=0.2, allow_inf_nan=False)


def _settings_out(tenant) -> RoiSettings:
    return RoiSettings(
        npv_enabled=bool(tenant.roi_npv),
        discount_rate=discount_rate(tenant),
        sector=tenant.sector,
        recommended=tenant.sector == "private",
    )


@router.get("/admin/roi-settings", response_model=RoiSettings)
def read_roi_settings(ctx: Ctx) -> RoiSettings:
    ctx.require_admin()
    return _settings_out(ctx.tenant)


@router.put("/admin/roi-settings", response_model=RoiSettings)
def write_roi_settings(body: RoiSettingsIn, ctx: Ctx) -> RoiSettings:
    """VAN et TRI : activables par toute organisation, désactivés par défaut (décision D3)."""
    ctx.require_admin()
    before = {"roi_npv": bool(ctx.tenant.roi_npv), "rate": ctx.tenant.roi_discount_rate}
    ctx.tenant.roi_npv = body.npv_enabled
    ctx.tenant.roi_discount_rate = body.discount_rate
    ctx.log(
        "settings",
        "VAN et TRI " + ("activés" if body.npv_enabled else "désactivés"),
        before=before,
        after={"roi_npv": body.npv_enabled, "rate": body.discount_rate},
    )
    ctx.session.flush()
    return _settings_out(ctx.tenant)


@router.get("/projects/{project_id}/roi", response_model=RoiOut)
def project_roi(project_id: uuid.UUID, ctx: Ctx) -> RoiOut:
    project, a = _readable_project(ctx, project_id)
    return roi_of(ctx, project, a, _of_project(ctx, project.id))


@router.get("/roi/summary", response_model=RoiSummary)
def roi_summary(ctx: Ctx) -> RoiSummary:
    """Portefeuille : seuls les projets lisibles, et leurs montants seulement pour qui les voit."""
    ctx.require_member()
    projects = {
        p.id: p
        for p in ctx.session.scalars(select(Project).where(Project.tenant_id == ctx.tenant.id))
        if ctx.access(p.id).can_read
        and not ctx.access(p.id).vendor_view
        # Un projet en préparation n'entre dans aucun total du portefeuille (0.2.1, C1)
        and p.status != ProjectStatus.draft
    }
    by_project: dict[uuid.UUID, list[Benefit]] = {}
    if projects:
        for b in ctx.session.scalars(
            select(Benefit).where(
                Benefit.tenant_id == ctx.tenant.id, Benefit.project_id.in_(list(projects))
            )
        ):
            by_project.setdefault(b.project_id, []).append(b)
    rows, non_financial_only, hidden = [], 0, 0
    times = _time_costs(ctx, list(by_project))
    for pid, benefits in by_project.items():
        p, a = projects[pid], ctx.access(pid)
        if not any(financial(b) for b in benefits):
            non_financial_only += 1
            continue
        if not a.can_see_amounts:
            hidden += 1
            continue
        r = roi_of(ctx, p, a, benefits, times)
        if r.annual_gain:
            rows.append(
                RoiRow(
                    id=p.id,
                    code=p.code,
                    name=p.name,
                    cost_planned=r.cost_planned or 0,
                    annual_gain=r.annual_gain,
                    roi_planned=r.roi_planned,
                    payback_years_planned=r.payback_years_planned,
                    roi_actual=r.roi_actual,
                )
            )
    rows.sort(key=lambda r: (r.payback_years_planned is None, r.payback_years_planned or 0, r.name))
    return RoiSummary(projects=rows, non_financial_only=non_financial_only, amounts_hidden=hidden)
