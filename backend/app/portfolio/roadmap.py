"""Plan pluriannuel : plan de mandat (public) ou plan stratégique (privé).

Les projets se rangent en deux étages : les projets phares, visibles des habitants ou des
clients, et les projets internes ou structurants qui les rendent possibles. Les préprojets
(demandes Lineup encore ouvertes) s'y ajoutent d'après leur date souhaitée et leur durée
estimée. Le budget se lit par exercice, comme il se saisit.

La précision baisse avec l'éloignement : l'écran élargit son échelle (trimestres, puis semestres,
puis années) et chaque ligne porte un niveau de confiance calculé, sans saisie :
- committed (libellé « Acté », pour ne pas le confondre avec l'engagé financier) : planning
  détaillé et projet dans la dernière baseline validée ;
- planned (planifié) : dates posées, sans plan détaillé validé ;
- envisaged (envisagé) : préprojet, ou projet sans dates.

Droits : la vue est réservée aux membres de l'organisation. Elle se construit avec les mêmes
fonctions que le portefeuille (projets invisibles absents, ligne confidentielle masquée,
montants retirés selon le rôle) et que Lineup (seules les demandes visibles).
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select

from app.core.auth import Context, Ctx
from app.core.described import one_of
from app.models import Baseline, BudgetLine, Project, Request, RequestStatus, Tenant, Urgency
from app.portfolio.api import list_projects
from app.requests.lineup import list_requests
from app.schemas import NamedRef, ProjectOut

router = APIRouter(prefix="/api", tags=["plan"])

OPEN_REQUESTS = {
    RequestStatus.submitted,
    RequestStatus.review,
    RequestStatus.arbitration,
    RequestStatus.on_hold,
}
Confidence = Literal["committed", "planned", "envisaged"]


# --- Schémas ---


class TermMilestone(BaseModel):
    """Jalon du mandat ou du plan (lot CN) : élection, mi-mandat, vote du budget…"""

    date: date
    label: str = Field(min_length=2, max_length=80)
    #: Calculé (mi-mandat) plutôt que saisi
    computed: bool = False


class PlanIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    start: date | None = None
    end: date | None = None
    #: Jalons saisis ; absent : inchangés
    milestones: list[TermMilestone] | None = Field(default=None, max_length=20)

    @model_validator(mode="after")
    def _period(self):
        if (self.start is None) != (self.end is None):
            raise ValueError("Donnez le début et la fin du plan, ou aucun des deux")
        if self.start and self.end:
            if self.end <= self.start:
                raise ValueError("La fin du plan doit suivre son début")
            if self.end.year - self.start.year > 10:
                raise ValueError("Un plan couvre au plus dix ans")
        return self


class Then(BaseModel):
    """Le projet à la date de comparaison (bilan, lot CN) ; montants retirés selon le rôle."""

    weather: str
    progress: int
    start_date: date | None
    end_date: date | None
    budget_planned: float | None


class RowDetail(BaseModel):
    confidence: Confidence
    #: Budget prévu par exercice ; vide si la personne ne voit pas les montants
    budget_by_year: dict[int, float] | None
    #: À la date de comparaison ; vide si le projet n'existait pas encore ou sans comparaison
    then: Then | None = None


class Preproject(BaseModel):
    id: uuid.UUID
    number: int
    title: str
    theme: NamedRef | None
    portfolio: NamedRef | None
    status: RequestStatus
    urgency: Urgency
    start: date | None
    months: int | None
    estimate_budget: float | None
    score: int | None


class PlanSettings(BaseModel):
    name: str
    start: date
    end: date
    #: Vrai tant que l'administrateur n'a rien réglé : nom et période par défaut du secteur
    default: bool
    sector: Annotated[str, one_of("public", "private")]
    #: Jalons du mandat sur la frise, mi-mandat compris (calculé)
    milestones: list[TermMilestone] = []


class Confidential(BaseModel):
    """Projets confidentiels vus d'au-dessus : un total, jamais une ligne (cahier, 8 bis)."""

    count: int
    #: Budget prévu par exercice, cumulé ; vide si aucun montant n'est saisi par exercice
    budget_by_year: dict[int, float]
    #: Enveloppe cumulée (budget prévu), pour la couverture de la ventilation
    budget_planned: float = 0


class PlanOut(BaseModel):
    plan: PlanSettings
    today: date
    projects: list[ProjectOut]
    details: dict[uuid.UUID, RowDetail]
    preprojects: list[Preproject]
    #: Projets confidentiels non lisibles : comptés dans le total du plan seulement
    confidential: Confidential | None = None
    can_configure: bool
    #: Date de comparaison (bilan) et dates disponibles pour comparer
    compare_at: date | None = None
    compare_dates: list[date] = []


# --- Calculs ---


def default_plan(tenant: Tenant, today: date) -> tuple[str, date, date]:
    """Public : un mandat de six ans ; privé : un plan stratégique de quatre ans."""
    years = 5 if tenant.sector != "private" else 3
    start, end = date(today.year, 1, 1), date(today.year + years, 12, 31)
    label = "Plan de mandat" if tenant.sector != "private" else "Plan stratégique"
    return f"{label} {start.year}-{end.year}", start, end


def term_milestones(tenant: Tenant, start: date, end: date) -> list[TermMilestone]:
    """Jalons saisis, plus le mi-mandat (ou mi-parcours) calculé s'il n'est pas déjà saisi."""
    saved = []
    for m in tenant.plan_milestones or []:
        try:
            saved.append(TermMilestone(date=date.fromisoformat(m["date"]), label=m["label"]))
        except (KeyError, TypeError, ValueError):
            continue
    middle = start + (end - start) / 2
    label = "Mi-mandat" if tenant.sector != "private" else "Mi-parcours"
    if not any(abs((m.date - middle).days) < 45 for m in saved):
        saved.append(TermMilestone(date=middle, label=label, computed=True))
    return sorted(saved, key=lambda m: m.date)


def plan_settings(tenant: Tenant, today: date) -> PlanSettings:
    name, start, end = default_plan(tenant, today)
    custom = tenant.plan_start is not None and tenant.plan_end is not None
    start, end = (tenant.plan_start, tenant.plan_end) if custom else (start, end)
    return PlanSettings(
        name=tenant.plan_name or name,
        start=start,
        end=end,
        default=not custom and not tenant.plan_name,
        sector=tenant.sector,
        milestones=term_milestones(tenant, start, end),
    )


def confidence_of(project: Project, baselined: set[str]) -> Confidence:
    if project.start_date is None or project.end_date is None:
        return "envisaged"
    if project.has_plan and str(project.id) in baselined:
        return "committed"
    return "planned"


def _walk(rows: list[ProjectOut]):
    for row in rows:
        yield row
        yield from _walk(row.children)


def split_masked(rows: list[ProjectOut]) -> tuple[list[ProjectOut], list[ProjectOut]]:
    """Retire les lignes masquées de l'arbre ; leurs sous-projets lisibles remontent d'un niveau."""
    kept: list[ProjectOut] = []
    masked: list[ProjectOut] = []
    for row in rows:
        children, hidden = split_masked(row.children)
        masked += hidden
        if row.masked:
            masked.append(row)
            kept += children
        else:
            kept.append(row.model_copy(update={"children": children}))
    return kept, masked


def yearly_budgets(ctx: Context, ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[int, float]]:
    budgets: dict[uuid.UUID, dict[int, float]] = {}
    if not ids:
        return budgets
    for project_id, year, amount in ctx.session.execute(
        select(BudgetLine.project_id, BudgetLine.fiscal_year, func.sum(BudgetLine.amount))
        .where(BudgetLine.tenant_id == ctx.tenant.id, BudgetLine.project_id.in_(ids))
        .group_by(BudgetLine.project_id, BudgetLine.fiscal_year)
    ):
        budgets.setdefault(project_id, {})[int(year)] = float(amount or 0)
    return budgets


def confidential_for(ctx: Context, masked: list[ProjectOut]) -> Confidential | None:
    """Projets confidentiels placés dans le plan : comptés dans le total, jamais montrés."""
    placed = [m for m in masked if (p := ctx.session.get(Project, m.id)) and p.plan_tier]
    if not placed:
        return None
    total: dict[int, float] = {}
    for by_year in yearly_budgets(ctx, [m.id for m in placed]).values():
        for year, amount in by_year.items():
            total[year] = total.get(year, 0.0) + amount
    envelope = sum(float(m.budget_planned or 0) for m in placed)
    return Confidential(count=len(placed), budget_by_year=total, budget_planned=envelope)


def details_for(ctx: Context, rows: list[ProjectOut]) -> dict[uuid.UUID, RowDetail]:
    ids = [r.id for r in _walk(rows)]
    if not ids:
        return {}
    latest = ctx.session.scalar(
        select(Baseline)
        .where(Baseline.tenant_id == ctx.tenant.id)
        .order_by(Baseline.created_at.desc())
        .limit(1)
    )
    baselined = set((latest.content or {}).get("projects", {})) if latest else set()
    budgets = yearly_budgets(ctx, ids)
    out = {}
    for row in _walk(rows):
        project = ctx.session.get(Project, row.id)
        amounts = row.budget_planned is not None
        out[row.id] = RowDetail(
            confidence=confidence_of(project, baselined),
            budget_by_year=budgets.get(row.id, {}) if amounts else None,
        )
    return out


def preprojects_for(ctx: Context) -> list[Preproject]:
    out = []
    for r in list_requests(ctx):
        if r.status not in OPEN_REQUESTS:
            continue
        detail = ctx.session.get(Request, r.id)
        out.append(
            Preproject(
                id=r.id,
                number=r.number,
                title=r.title,
                theme=r.theme,
                portfolio=r.portfolio,
                status=r.status,
                urgency=r.urgency,
                start=r.desired_date,
                months=detail.estimate_months if detail else None,
                estimate_budget=r.estimate_budget,
                score=r.score,
            )
        )
    return out


# --- Routes ---


def compare_with(ctx: Context, rows: list[ProjectOut], details, when: date) -> None:
    """Bilan (lot CN) : chaque ligne reçoit son état à la date choisie, d'après les photos
    hebdomadaires ; les montants ne sont donnés qu'à qui les voit aujourd'hui."""
    from app.portfolio.snapshots import at

    snaps = at(ctx.session, ctx.tenant.id, when)
    for row in _walk(rows):
        snap = snaps.get(row.id)
        if snap is None or row.id not in details:
            continue
        details[row.id].then = Then(
            weather=snap.weather,
            progress=snap.progress,
            start_date=snap.start_date,
            end_date=snap.end_date,
            budget_planned=float(snap.budget_planned or 0)
            if row.budget_planned is not None
            else None,
        )


@router.get("/plan", response_model=PlanOut)
def read_plan(ctx: Ctx, compare: date | None = None) -> PlanOut:
    """Le plan ; avec `compare`, chaque projet porte aussi son état à cette date (bilan)."""
    ctx.require_member()
    from app.portfolio.snapshots import dates

    rows, masked = split_masked(list_projects(ctx))
    details = details_for(ctx, rows)
    past = compare is not None and compare < ctx.today
    if past:
        compare_with(ctx, rows, details, compare)
    return PlanOut(
        plan=plan_settings(ctx.tenant, ctx.today),
        today=ctx.today,
        projects=rows,
        details=details,
        preprojects=preprojects_for(ctx),
        confidential=confidential_for(ctx, masked),
        can_configure=ctx.actor.is_admin,
        compare_at=compare if past else None,
        compare_dates=dates(ctx.session, ctx.tenant.id),
    )


@router.put("/admin/plan", response_model=PlanSettings)
def set_plan(body: PlanIn, ctx: Ctx) -> PlanSettings:
    """Nom, période et jalons du plan ; nom et période vides = plan par défaut du secteur."""
    ctx.require_admin()
    name = (body.name or "").strip() or None
    if name is not None and len(name) < 3:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Nom du plan trop court")
    sent = body.model_fields_set
    # Enregistrer les jalons seuls ne touche pas à la période ; un envoi vide la remet par défaut
    if not sent or sent & {"name", "start", "end"}:
        ctx.tenant.plan_name, ctx.tenant.plan_start = name, body.start
        ctx.tenant.plan_end = body.end
    if body.milestones is not None:
        ctx.tenant.plan_milestones = [
            {"date": m.date.isoformat(), "label": m.label.strip()}
            for m in sorted(body.milestones, key=lambda m: m.date)
            if not m.computed
        ]
    settings = plan_settings(ctx.tenant, ctx.today)
    ctx.log("setup", f"Plan pluriannuel : {settings.name} ({settings.start} → {settings.end})")
    ctx.session.flush()
    return settings
