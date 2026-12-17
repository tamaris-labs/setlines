"""Budget et achats (V1) : prévu, engagé, réalisé ; fournisseurs, marchés, commandes, factures.

- Prévu : somme des lignes de budget (par exercice et par section : investissement et
  fonctionnement dans le secteur public, CAPEX et OPEX dans le privé).
- Engagé : somme des commandes ; une commande soldée ne compte plus que pour ce qui a été
  facturé (le reste est dégagé) ; une commande annulée ne compte plus.
- Réalisé : somme des factures.
- TVA (lot AC) : chaque commande et chaque facture porte son taux ; le montant saisi reste dans
  l'unité de l'organisation (TTC dans le public, HT dans le privé), l'autre s'en déduit.
- AP/CP (lot AD, secteur public) : l'autorisation de programme d'une opération et son
  échéancier de crédits de paiement, face à l'engagé et au réalisé d'investissement par exercice.
- Imputation comptable (lot AD) : chapitre, nature et fonction, facultatifs, sur chaque ligne.
- Sous-traitance déclarée (lot AE) : sous-traitants d'une commande, leur part, le paiement
  direct (attendu dans le public à partir de 600 € TTC) et la date d'acceptation.
- Avenants et reconductions (lot AC) : le maximum en vigueur d'un marché est son montant
  initial plus ses avenants, sa fin en vigueur la plus tardive des fins posées.

Tant qu'un projet n'a ni ligne ni commande, son prévu et son engagé se saisissent à la main comme
avant ; dès qu'il en a, ils sont calculés. Les montants suivent les droits : qui ne voit pas les
montants d'un projet ne voit pas son budget, et le détail d'un marché ne montre que les projets
que la personne peut lire.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.arbitrage.arbitrage import can_simulate
from app.budget import credits
from app.budget.ap_view import authorisation_out
from app.budget.rules import (
    OrderFacts,
    committed,
    consolidate,
    contract_state,
    contract_terms,
    future_invoice,
    order_year,
    paid,
    vat_exact,
    vat_split,
)
from app.core.access import LEVEL
from app.core.auth import Context, Ctx
from app.core.concurrency import Seen, expect
from app.core.refusals import Refusal, conflict
from app.models import (
    AmendmentKind,
    BudgetLine,
    BudgetSection,
    Company,
    CompanyKind,
    Contract,
    ContractAmendment,
    Invoice,
    Membership,
    OrderStatus,
    Project,
    PurchaseOrder,
    Role,
    Scope,
    Subcontract,
)
from app.organisation.modules import hidden_of
from app.projects.lifecycle import settle, watch
from app.projects.projects import forbidden, log, project_for

router = APIRouter(prefix="/api")

SECTION_LABELS = {
    "public": {"investment": "Investissement", "operating": "Fonctionnement"},
    "private": {"investment": "CAPEX", "operating": "OPEX"},
}
UNIT = {"public": "TTC", "private": "HT"}


def _num(v) -> float | None:
    return float(v) if v is not None else None


def terms_of(c: Contract) -> tuple[float | None, date | None, float]:
    return contract_terms(
        float(c.amount_max) if c.amount_max is not None else None,
        c.end_date,
        [(_num(a.amount_delta), a.end_date) for a in c.amendments],
    )


#: Seuil du paiement direct d'un sous-traitant dans les marchés publics (€ TTC)
DIRECT_PAYMENT_THRESHOLD = 600


def subcontract_out(x: Subcontract, sector: str) -> dict:
    expected = sector == "public" and float(x.amount) >= DIRECT_PAYMENT_THRESHOLD
    return {
        "id": str(x.id),
        "name": x.name,
        "siret": x.siret,
        "scope": x.scope,
        "amount": float(x.amount),
        "direct_payment": x.direct_payment,
        #: Public, 600 € TTC ou plus : le paiement direct est attendu
        "direct_payment_expected": expected,
        "accepted_on": x.accepted_on,
    }


# --- Accès aux données ---


def order_facts(session, project_id) -> tuple[list[BudgetLine], list[PurchaseOrder]]:
    lines = list(
        session.scalars(
            select(BudgetLine)
            .where(BudgetLine.project_id == project_id)
            .order_by(BudgetLine.fiscal_year, BudgetLine.section, BudgetLine.label)
        )
    )
    orders = list(
        session.scalars(
            select(PurchaseOrder)
            .where(PurchaseOrder.project_id == project_id)
            .order_by(PurchaseOrder.ordered_on.desc(), PurchaseOrder.created_at.desc())
        )
    )
    return lines, orders


def invoiced(o: PurchaseOrder) -> float:
    return sum(float(i.amount) for i in o.invoices)


def facts_of(o: PurchaseOrder, sections: dict) -> OrderFacts:
    return OrderFacts(
        amount=float(o.amount),
        status=o.status,
        invoiced=invoiced(o),
        year=o.fiscal_year or o.ordered_on.year,
        section=sections.get(o.budget_line_id),
        invoices=[(i.invoice_date.year, float(i.amount)) for i in o.invoices],
        payments=[(i.paid_on.year, float(i.amount)) for i in o.invoices if i.paid_on],
    )


def recompute(session, project: Project) -> None:
    """Prévu, engagé et réalisé du projet, à partir de ses lignes, commandes et factures."""
    lines, orders = order_facts(session, project.id)
    if lines:
        project.budget_planned = round(sum(float(x.amount) for x in lines), 2)
    if orders:
        sections = {x.id: x.section.value for x in lines}
        project.budget_committed = round(sum(committed(facts_of(o, sections)) for o in orders), 2)
    project.budget_spent = round(
        sum(invoiced(o) for o in orders if o.status != OrderStatus.cancelled), 2
    )


def consumed_on(session, contract_id) -> float:
    orders = session.scalars(
        select(PurchaseOrder).where(PurchaseOrder.contract_id == contract_id)
    ).all()
    return round(sum(committed(facts_of(o, {})) for o in orders), 2)


# --- Droits ---


def can_manage_procurement(ctx: Context) -> bool:
    """Fournisseurs et marchés : administration et pilotes."""
    return ctx.actor.is_admin or can_simulate(ctx)


def can_see_contract_amounts(ctx: Context) -> bool:
    """Montants des marchés (N11) : ceux qui gèrent les marchés, et la lecture de direction (D8,
    DGS, élus), qui voit déjà tous les budgets du périmètre. Lecture seule : rien n'est ouvert
    en écriture, et un lecteur de projet ou un prestataire ne voit pas les montants."""
    return can_manage_procurement(ctx) or (
        ctx.actor.is_member
        and any(g.role == Role.reader and g.scope != Scope.project for g in ctx.actor.grants)
    )


def whole_procurement(ctx: Context) -> bool:
    """Consommé de tout un marché, projets hors périmètre compris : l'administration et la
    lecture de toute l'organisation (DGS, D8). Un pilote, ou un élu lecteur de sa délégation, ne
    lit que la part des projets dont il voit les montants (R3, 0.2.1 ; balayage 1.0.7)."""
    return ctx.actor.is_admin or (
        ctx.actor.is_member
        and any(g.role == Role.reader and g.scope == Scope.tenant for g in ctx.actor.grants)
    )


def can_add_supplier(ctx: Context) -> bool:
    """Un responsable de projet peut ajouter un fournisseur en passant commande."""
    return ctx.actor.is_member and any(
        LEVEL[g.role] >= LEVEL[Role.manager] for g in ctx.actor.grants
    )


def can_see_supplier_contacts(ctx: Context) -> bool:
    """Coordonnées des fournisseurs (B-14, S-23) : contributeur et au-dessus, membres seulement.
    Lecteurs, invités et prestataires ne les voient pas."""
    return ctx.actor.is_member and any(
        LEVEL[g.role] >= LEVEL[Role.contributor] for g in ctx.actor.grants
    )


def budget_project(ctx: Context, project_id: uuid.UUID, need: str = "read"):
    project, access = project_for(ctx, project_id, need)
    if access.vendor_view or not access.can_see_amounts:
        raise forbidden("Les montants de ce projet ne sont pas visibles pour votre rôle")
    if need == "edit" and project.children:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Le budget d'un programme se saisit sur ses sous-projets",
        )
    return project, access


# --- Schémas ---


class LineOut(BaseModel):
    id: uuid.UUID
    version: int = 1
    section: BudgetSection
    fiscal_year: int
    label: str
    amount: float
    committed: float
    chapter: str | None = None
    nature: str | None = None
    function_code: str | None = None
    #: Disponible (0.5.0) : prévu − engagé de la ligne ; négatif, la ligne est dépassée
    available: float = 0
    #: Référence externe (import du budget, 0.5.1) ; vide : saisie à la main
    external_ref: str | None = None


class InvoiceOut(BaseModel):
    id: uuid.UUID
    code: str | None = None
    number: str
    amount: float
    vat_rate: float = 20
    #: HT, TVA, TTC
    vat: dict = {}
    invoice_date: date
    paid_on: date | None
    future: bool = False
    external_ref: str | None = None


class OrderOut(BaseModel):
    id: uuid.UUID
    code: str | None = None
    number: str
    label: str
    amount: float
    vat_rate: float = 20
    #: HT, TVA, TTC
    vat: dict = {}
    ordered_on: date
    fiscal_year: int | None = None
    status: OrderStatus
    budget_line_id: uuid.UUID | None
    company: dict | None
    contract: dict | None
    invoiced: float
    committed: float
    invoices: list[InvoiceOut]
    #: Sous-traitants déclarés
    subcontracts: list[dict] = []
    #: Référence externe (import du budget, 0.5.1) ; vide : saisie à la main
    external_ref: str | None = None


class BudgetOut(BaseModel):
    project_id: uuid.UUID
    sector: str
    labels: dict[str, str]
    unit: str
    can_edit: bool
    manual: bool  # ni ligne ni commande : prévu et engagé saisis à la main
    planned: float
    committed: float
    spent: float
    paid: float = 0
    rows: list[dict]
    #: Engagé et réalisé en HT et en TTC (commandes et factures, chacune à son taux)
    vat_totals: dict = {}
    lines: list[LineOut]
    orders: list[OrderOut]
    suppliers: list[dict]
    contracts: list[dict]
    #: AP/CP de l'opération (secteur public) ; None : aucune AP
    authorisation: dict | None = None
    can_manage_ap: bool = False
    #: Import Excel du budget (0.5.1) : qui modifie le projet, budget détaillé actif
    can_import: bool = False
    #: Contrôle des crédits de l'organisation (0.5.0) : off, warn ou block
    credit_control: str = "off"
    #: Avertissement du geste qui vient d'être fait (dépassement en mode « avertir »)
    warning: str | None = None


class LineIn(BaseModel):
    section: BudgetSection
    fiscal_year: int = Field(ge=2000, le=2100)
    label: str = Field(min_length=2, max_length=200)
    amount: float = Field(ge=0, le=1e12)
    #: Imputation comptable, facultative ; vide : non renseignée
    chapter: str | None = Field(default=None, max_length=10, pattern=r"^[0-9A-Za-z.\-]*$")
    nature: str | None = Field(default=None, max_length=20, pattern=r"^[0-9A-Za-z.\-]*$")
    function_code: str | None = Field(default=None, max_length=10, pattern=r"^[0-9A-Za-z.\-]*$")
    #: Motif d'un écart à la référence (rc.27) : exigé si le prévu d'un projet lancé change
    reason: str | None = Field(default=None, max_length=300)


class LineRemoval(BaseModel):
    """Corps facultatif de la suppression d'une ligne : le motif d'un écart à la référence."""

    reason: str | None = Field(default=None, max_length=300)


class LinePatch(BaseModel):
    section: BudgetSection | None = None
    fiscal_year: int | None = Field(default=None, ge=2000, le=2100)
    label: str | None = Field(default=None, min_length=2, max_length=200)
    amount: float | None = Field(default=None, ge=0, le=1e12)
    chapter: str | None = Field(default=None, max_length=10, pattern=r"^[0-9A-Za-z.\-]*$")
    nature: str | None = Field(default=None, max_length=20, pattern=r"^[0-9A-Za-z.\-]*$")
    function_code: str | None = Field(default=None, max_length=10, pattern=r"^[0-9A-Za-z.\-]*$")
    reason: str | None = Field(default=None, max_length=300)


IMPUTATION = ("chapter", "nature", "function_code")


class OrderIn(BaseModel):
    number: str = Field(min_length=1, max_length=60)
    label: str = Field(min_length=2, max_length=200)
    amount: float = Field(gt=0, le=1e12)
    vat_rate: float = Field(default=20, ge=0, le=100)
    ordered_on: date
    budget_line_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    contract_id: uuid.UUID | None = None
    #: Exercice de l'engagement ; vide : celui de la ligne, à défaut l'année de commande
    fiscal_year: int | None = Field(default=None, ge=2000, le=2100)


class OrderPatch(BaseModel):
    label: str | None = Field(default=None, min_length=2, max_length=200)
    amount: float | None = Field(default=None, gt=0, le=1e12)
    vat_rate: float | None = Field(default=None, ge=0, le=100)
    status: OrderStatus | None = None
    budget_line_id: uuid.UUID | None = None
    #: Changer de ligne sans dire l'exercice : la commande prend celui de la nouvelle ligne
    fiscal_year: int | None = Field(default=None, ge=2000, le=2100)


class InvoiceIn(BaseModel):
    number: str = Field(min_length=1, max_length=60)
    amount: float = Field(gt=0, le=1e12)
    #: Vide : le taux de la commande
    vat_rate: float | None = Field(default=None, ge=0, le=100)
    invoice_date: date
    paid_on: date | None = None


class InvoicePatch(BaseModel):
    paid_on: date | None = None


def _sector(ctx: Context) -> str:
    return ctx.tenant.sector if ctx.tenant.sector in SECTION_LABELS else "public"


def contract_ref(c: Contract | None) -> dict | None:
    if c is None:
        return None
    return {"id": str(c.id), "reference": c.reference, "title": c.title}


def ap_allowed(sector: str, project: Project) -> bool:
    """AP/CP : opération ou programme dans le public ; enveloppe d'un programme dans le privé."""
    return sector == "public" or bool(project.children)


def budget_out(ctx: Context, project: Project, access) -> BudgetOut:
    session = ctx.session
    lines, orders = order_facts(session, project.id)
    sections = {x.id: x.section.value for x in lines}
    facts = [facts_of(o, sections) for o in orders]
    per_line: dict = defaultdict(float)
    for o, f in zip(orders, facts, strict=True):
        if o.budget_line_id:
            per_line[o.budget_line_id] += committed(f)
    contracts = {
        c.id: c
        for c in session.scalars(select(Contract).where(Contract.tenant_id == ctx.tenant.id))
    }
    sector = _sector(ctx)
    unit = UNIT[sector]
    totals = {"committed_ht": 0.0, "committed_ttc": 0.0, "spent_ht": 0.0, "spent_ttc": 0.0}
    for o, f in zip(orders, facts, strict=True):
        ht, ttc = vat_exact(committed(f), float(o.vat_rate), unit)
        totals["committed_ht"] += ht
        totals["committed_ttc"] += ttc
        if o.status != OrderStatus.cancelled:
            for i in o.invoices:
                ht, ttc = vat_exact(float(i.amount), float(i.vat_rate), unit)
                totals["spent_ht"] += ht
                totals["spent_ttc"] += ttc
    # Titulaires possibles d'une commande : fournisseurs, puis partenaires (AMO, 0.1.3)
    suppliers = session.scalars(
        select(Company)
        .where(Company.tenant_id == ctx.tenant.id)
        .order_by(Company.kind != CompanyKind.supplier, Company.name)
    ).all()
    return BudgetOut(
        project_id=project.id,
        sector=sector,
        labels={**SECTION_LABELS[sector], "unassigned": "Non affecté"},
        unit=UNIT[sector],
        can_edit=access.can_edit and not project.children,
        manual=not lines and not orders,
        planned=float(project.budget_planned or 0),
        committed=float(project.budget_committed or 0),
        spent=float(project.budget_spent or 0),
        paid=paid(facts),
        rows=consolidate([(x.fiscal_year, x.section.value, float(x.amount)) for x in lines], facts),
        vat_totals={k: round(v, 2) for k, v in totals.items()},
        lines=[
            LineOut(
                id=x.id,
                version=x.version,
                section=x.section,
                fiscal_year=x.fiscal_year,
                label=x.label,
                amount=float(x.amount),
                committed=round(per_line[x.id], 2),
                available=round(float(x.amount) - per_line[x.id], 2),
                chapter=x.chapter,
                nature=x.nature,
                function_code=x.function_code,
                external_ref=x.external_ref,
            )
            for x in lines
        ],
        orders=[
            OrderOut(
                id=o.id,
                code=o.code,
                number=o.number,
                label=o.label,
                amount=float(o.amount),
                vat_rate=float(o.vat_rate),
                vat=vat_split(float(o.amount), float(o.vat_rate), unit),
                ordered_on=o.ordered_on,
                fiscal_year=f.year,
                status=o.status,
                budget_line_id=o.budget_line_id,
                company={"id": str(o.company.id), "name": o.company.name} if o.company else None,
                contract=contract_ref(contracts.get(o.contract_id)),
                invoiced=round(f.invoiced, 2),
                committed=round(committed(f), 2),
                subcontracts=[subcontract_out(x, sector) for x in o.subcontracts],
                external_ref=o.external_ref,
                invoices=[
                    InvoiceOut(
                        id=i.id,
                        code=i.code,
                        number=i.number,
                        amount=float(i.amount),
                        vat_rate=float(i.vat_rate),
                        vat=vat_split(float(i.amount), float(i.vat_rate), unit),
                        invoice_date=i.invoice_date,
                        future=future_invoice(i.invoice_date, ctx.today),
                        paid_on=i.paid_on,
                        external_ref=i.external_ref,
                    )
                    for i in o.invoices
                ],
            )
            for o, f in zip(orders, facts, strict=True)
        ],
        suppliers=[{"id": str(c.id), "name": c.name, "kind": c.kind.value} for c in suppliers],
        # AP d'une opération ou d'un programme (public) ; enveloppe d'un programme (privé, 0.5.1)
        authorisation=authorisation_out(ctx, project, orders, sections)
        if ap_allowed(sector, project)
        else None,
        can_manage_ap=ap_allowed(sector, project)
        and can_manage_procurement(ctx)
        and access.can_edit
        and "budget_detail" not in hidden_of(ctx.tenant),
        can_import=access.can_edit
        and ctx.actor.is_member
        and "budget_detail" not in hidden_of(ctx.tenant),
        credit_control=credits.mode_of(ctx.tenant),
        contracts=[
            {**contract_ref(c), "company_id": str(c.company_id)}
            for c in sorted(contracts.values(), key=lambda c: c.reference)
            if not terms_of(c)[1] or terms_of(c)[1] >= ctx.today
        ],
    )


def _refresh(
    ctx: Context, project: Project, access, before: dict | None = None, reason: str | None = None
) -> BudgetOut:
    """Recalcule les totaux. `before` (lignes de budget) : un projet lancé dont le prévu change
    en dit le motif (rc.27, option C) ; sinon 422 et rien n'est écrit."""
    recompute(ctx.session, project)
    settle(ctx, project, before, reason)
    ctx.session.flush()
    return budget_out(ctx, project, access)


def _euros(v: float) -> str:
    return f"{v:,.2f} €".replace(",", " ").replace(".", ",")


def _line(ctx: Context, line_id: uuid.UUID) -> tuple[BudgetLine, Project, object]:
    x = ctx.session.get(BudgetLine, line_id)
    if x is None or x.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ligne de budget introuvable")
    project, access = budget_project(ctx, x.project_id, "edit")
    return x, project, access


def _order(ctx: Context, order_id: uuid.UUID, need: str = "edit"):
    o = ctx.session.get(PurchaseOrder, order_id)
    if o is None or o.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Commande introuvable")
    project, access = budget_project(ctx, o.project_id, need)
    return o, project, access


def _check_line(ctx: Context, project: Project, line_id) -> None:
    if line_id is None:
        return
    x = ctx.session.get(BudgetLine, line_id)
    if x is None or x.project_id != project.id:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Ligne de budget d'un autre projet"
        )


def _check_contract(ctx: Context, contract_id, company_id, amount: float, skip=None) -> None:
    if contract_id is None:
        return
    c = ctx.session.get(Contract, contract_id)
    if c is None or c.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Marché inconnu")
    if company_id and c.company_id != company_id:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Ce marché est passé avec un autre fournisseur"
        )
    maximum = terms_of(c)[0]
    if maximum:
        used = consumed_on(ctx.session, c.id) - (skip or 0)
        if used + amount > maximum + 0.005:
            left = max(maximum - used, 0)
            raise Refusal(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "contract.exceeded",
                "Le marché {reference} serait dépassé : il reste {amount} à engager",
                {"reference": c.reference, "amount": _euros(left)},
            )


# --- Routes du projet ---


@router.get("/projects/{project_id}/budget", response_model=BudgetOut)
def read_budget(project_id: uuid.UUID, ctx: Ctx) -> BudgetOut:
    project, access = budget_project(ctx, project_id)
    return budget_out(ctx, project, access)


@router.post("/projects/{project_id}/budget/lines", response_model=BudgetOut, status_code=201)
def add_line(project_id: uuid.UUID, body: LineIn, ctx: Ctx) -> BudgetOut:
    project, access = budget_project(ctx, project_id, "edit")
    ref_before = watch(project)
    x = BudgetLine(
        tenant_id=ctx.tenant.id,
        project_id=project.id,
        section=body.section,
        fiscal_year=body.fiscal_year,
        label=body.label.strip(),
        amount=round(body.amount, 2),
        created_by=ctx.user.name,
        **{k: (getattr(body, k) or "").strip() or None for k in IMPUTATION},
    )
    ctx.session.add(x)
    label = SECTION_LABELS[_sector(ctx)][body.section.value]
    log(
        ctx,
        project,
        "budget",
        f"Budget {label.lower()} {body.fiscal_year} : {x.label}, {_euros(body.amount)}",
    )
    ctx.session.flush()
    return _refresh(ctx, project, access, ref_before, body.reason)


@router.patch("/budget-lines/{line_id}", response_model=BudgetOut)
def update_line(line_id: uuid.UUID, body: LinePatch, ctx: Ctx, seen: Seen = None) -> BudgetOut:
    x, project, access = _line(ctx, line_id)
    expect(ctx.session, x, seen)
    ref_before = watch(project)
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    reason = changes.pop("reason", None)
    before = float(x.amount)
    for k, v in changes.items():
        v = v.strip() if isinstance(v, str) else v
        setattr(x, k, (v or None) if k in IMPUTATION else v)
    if "amount" in changes and changes["amount"] != before:
        log(
            ctx,
            project,
            "budget",
            f"Budget « {x.label} » : {_euros(before)} → {_euros(changes['amount'])}",
        )
    ctx.session.flush()
    warning = credits.check_line(ctx.session, ctx.tenant, x, before)
    out = _refresh(ctx, project, access, ref_before, reason)
    return out.model_copy(update={"warning": warning})


@router.delete("/budget-lines/{line_id}", response_model=BudgetOut)
def delete_line(
    line_id: uuid.UUID, ctx: Ctx, seen: Seen = None, body: LineRemoval | None = None
) -> BudgetOut:
    x, project, access = _line(ctx, line_id)
    expect(ctx.session, x, seen)
    ref_before = watch(project)
    attached = ctx.session.scalar(
        select(func.count()).select_from(PurchaseOrder).where(PurchaseOrder.budget_line_id == x.id)
    )
    if attached:
        raise Refusal(
            status.HTTP_409_CONFLICT,
            "budget_line.orders_attached",
            "{attached} commande(s) imputée(s) sur cette ligne : réimputez-les d'abord",
            {"attached": attached},
        )
    log(ctx, project, "budget", f"Ligne de budget retirée : {x.label}")
    ctx.session.delete(x)
    ctx.session.flush()
    return _refresh(ctx, project, access, ref_before, body.reason if body else None)


@router.post("/projects/{project_id}/orders", response_model=BudgetOut, status_code=201)
def add_order(project_id: uuid.UUID, body: OrderIn, ctx: Ctx) -> BudgetOut:
    project, access = budget_project(ctx, project_id, "edit")
    _check_line(ctx, project, body.budget_line_id)
    line_before = credits.committed_on(ctx.session, body.budget_line_id)
    company_id = body.company_id
    if company_id:
        c = ctx.session.get(Company, company_id)
        if c is None or c.tenant_id != ctx.tenant.id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Fournisseur inconnu")
    if body.contract_id and not company_id:
        contract = ctx.session.get(Contract, body.contract_id)
        company_id = contract.company_id if contract else None
    _check_contract(ctx, body.contract_id, company_id, body.amount)
    o = PurchaseOrder(
        tenant_id=ctx.tenant.id,
        project_id=project.id,
        budget_line_id=body.budget_line_id,
        company_id=company_id,
        contract_id=body.contract_id,
        number=body.number.strip(),
        label=body.label.strip(),
        amount=round(body.amount, 2),
        vat_rate=body.vat_rate,
        ordered_on=body.ordered_on,
        fiscal_year=body.fiscal_year,
        created_by=ctx.user.name,
    )
    ctx.session.add(o)
    log(ctx, project, "order", f"Commande {o.number} : {o.label}, {_euros(body.amount)}")
    warning = credits.check_order(ctx.session, ctx.tenant, o.budget_line_id, line_before)
    ctx.session.flush()
    return _refresh(ctx, project, access).model_copy(update={"warning": warning})


@router.patch("/orders/{order_id}", response_model=BudgetOut)
def update_order(order_id: uuid.UUID, body: OrderPatch, ctx: Ctx) -> BudgetOut:
    o, project, access = _order(ctx, order_id)
    changes = body.model_dump(exclude_unset=True)
    line_before = credits.committed_on(ctx.session, changes.get("budget_line_id", o.budget_line_id))
    done = invoiced(o)
    if "budget_line_id" in changes:
        _check_line(ctx, project, changes["budget_line_id"])
        o.budget_line_id = changes["budget_line_id"]
        if changes.get("fiscal_year") is None:
            line = ctx.session.get(BudgetLine, o.budget_line_id) if o.budget_line_id else None
            o.fiscal_year = order_year(line.fiscal_year if line else None, o.ordered_on)
    if changes.get("fiscal_year") is not None and changes["fiscal_year"] != o.fiscal_year:
        log(ctx, project, "order", f"Commande {o.number} : exercice {changes['fiscal_year']}")
        o.fiscal_year = changes["fiscal_year"]
    if changes.get("label"):
        o.label = changes["label"].strip()
    if changes.get("vat_rate") is not None and float(changes["vat_rate"]) != float(o.vat_rate):
        log(ctx, project, "order", f"Commande {o.number} : TVA {changes['vat_rate']:g} %")
        o.vat_rate = changes["vat_rate"]
    if changes.get("amount") is not None:
        amount = round(changes["amount"], 2)
        if amount + 0.005 < done:
            raise Refusal(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "order.below_invoiced",
                "Déjà facturé {amount} : la commande ne peut pas descendre en dessous",
                {"amount": _euros(done)},
            )
        _check_contract(ctx, o.contract_id, o.company_id, amount, skip=float(o.amount))
        log(
            ctx,
            project,
            "order",
            f"Commande {o.number} : {_euros(float(o.amount))} → {_euros(amount)}",
        )
        o.amount = amount
    new = changes.get("status")
    if new and new != o.status:
        if new == OrderStatus.cancelled and done > 0:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Commande déjà facturée : soldez-la plutôt que l'annuler"
            )
        labels = {"ordered": "rouverte", "closed": "soldée", "cancelled": "annulée"}
        log(ctx, project, "order", f"Commande {o.number} {labels[new.value]}")
        o.status = new
    warning = credits.check_order(ctx.session, ctx.tenant, o.budget_line_id, line_before)
    ctx.session.flush()
    return _refresh(ctx, project, access).model_copy(update={"warning": warning})


@router.delete("/orders/{order_id}", response_model=BudgetOut)
def delete_order(order_id: uuid.UUID, ctx: Ctx) -> BudgetOut:
    o, project, access = _order(ctx, order_id)
    if o.invoices:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Commande facturée : elle ne se supprime pas, elle se solde"
        )
    log(ctx, project, "order", f"Commande {o.number} supprimée")
    ctx.session.delete(o)
    ctx.session.flush()
    return _refresh(ctx, project, access)


@router.post("/orders/{order_id}/invoices", response_model=BudgetOut, status_code=201)
def add_invoice(order_id: uuid.UUID, body: InvoiceIn, ctx: Ctx) -> BudgetOut:
    o, project, access = _order(ctx, order_id)
    if o.status != OrderStatus.ordered:
        raise HTTPException(status.HTTP_409_CONFLICT, "Commande soldée ou annulée : rouvrez-la")
    done = invoiced(o)
    if done + body.amount > float(o.amount) + 0.005:
        left = float(o.amount) - done
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "invoice.exceeds_order",
            "La facture dépasse le reste de la commande ({amount}) : augmentez la commande",
            {"amount": _euros(left)},
        )
    o.invoices.append(
        Invoice(
            tenant_id=ctx.tenant.id,
            order_id=o.id,
            number=body.number.strip(),
            amount=round(body.amount, 2),
            vat_rate=body.vat_rate if body.vat_rate is not None else o.vat_rate,
            invoice_date=body.invoice_date,
            paid_on=body.paid_on,
            created_by=ctx.user.name,
        )
    )
    log(
        ctx,
        project,
        "invoice",
        f"Facture {body.number} sur la commande {o.number} : {_euros(body.amount)}",
    )
    ctx.session.flush()
    return _refresh(ctx, project, access)


def _invoice(ctx: Context, invoice_id: uuid.UUID):
    i = ctx.session.get(Invoice, invoice_id)
    if i is None or i.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Facture introuvable")
    o, project, access = _order(ctx, i.order_id)
    return i, o, project, access


@router.patch("/invoices/{invoice_id}", response_model=BudgetOut)
def update_invoice(invoice_id: uuid.UUID, body: InvoicePatch, ctx: Ctx) -> BudgetOut:
    i, o, project, access = _invoice(ctx, invoice_id)
    i.paid_on = body.paid_on
    log(ctx, project, "invoice", f"Facture {i.number} {'payée' if body.paid_on else 'à payer'}")
    ctx.session.flush()
    return _refresh(ctx, project, access)


@router.delete("/invoices/{invoice_id}", response_model=BudgetOut)
def delete_invoice(invoice_id: uuid.UUID, ctx: Ctx) -> BudgetOut:
    i, o, project, access = _invoice(ctx, invoice_id)
    if o.status != OrderStatus.ordered:
        raise HTTPException(status.HTTP_409_CONFLICT, "Commande soldée : rouvrez-la d'abord")
    log(ctx, project, "invoice", f"Facture {i.number} retirée")
    o.invoices.remove(i)
    ctx.session.flush()
    return _refresh(ctx, project, access)


# --- Fournisseurs et marchés ---


class SupplierIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    siret: str | None = Field(default=None, pattern=r"^\d{14}$")
    contact_name: str | None = Field(default=None, max_length=120)
    contact_email: str | None = Field(default=None, max_length=254)
    contact_phone: str | None = Field(default=None, max_length=30)
    #: Fournisseur ou partenaire (0.1.3) ; absent : fournisseur, ou inchangé à la modification
    kind: CompanyKind | None = None


class ContractIn(BaseModel):
    company_id: uuid.UUID
    reference: str = Field(min_length=1, max_length=60)
    title: str = Field(min_length=2, max_length=200)
    start_date: date | None = None
    end_date: date | None = None
    amount_max: float | None = Field(default=None, gt=0, le=1e12)
    notes: str | None = Field(default=None, max_length=2000)


class ProcurementOut(BaseModel):
    can_manage: bool
    #: Montants des marchés visibles (gestion ou lecture de direction), sans droit d écriture
    can_see_amounts: bool = False
    can_add_supplier: bool
    sector: str
    unit: str
    suppliers: list[dict]
    #: Partenaires (0.1.3) : AMO, autres organisations, clients, entreprises des invités
    partners: list[dict] = []
    contracts: list[dict]
    #: Vrai si les coordonnées des fournisseurs sont retirées pour ce profil
    contacts_hidden: bool = False
    #: Devise d'affichage (lot PB, rc.20)
    currency: str = "EUR"


def procurement_out(ctx: Context) -> ProcurementOut:
    session = ctx.session
    manage = can_manage_procurement(ctx)
    amounts = can_see_contract_amounts(ctx)
    contacts = can_see_supplier_contacts(ctx)
    companies = session.scalars(
        select(Company).where(Company.tenant_id == ctx.tenant.id).order_by(Company.name)
    ).all()
    # Personnes rattachées à chaque entreprise (prestataires et invités)
    people = dict(
        session.execute(
            select(Membership.company_id, func.count())
            .where(Membership.tenant_id == ctx.tenant.id, Membership.company_id.is_not(None))
            .group_by(Membership.company_id)
        ).all()
    )

    def company_out(c: Company) -> dict:
        return {
            "id": str(c.id),
            "name": c.name,
            "kind": c.kind.value,
            "people": people.get(c.id, 0),
            "siret": c.siret if contacts else None,
            "contact_name": c.contact_name if contacts else None,
            "contact_email": c.contact_email if contacts else None,
            "contact_phone": c.contact_phone if contacts else None,
        }

    contracts = session.scalars(
        select(Contract).where(Contract.tenant_id == ctx.tenant.id).order_by(Contract.reference)
    ).all()
    out_contracts = []
    for c in contracts:
        orders = session.scalars(
            select(PurchaseOrder).where(PurchaseOrder.contract_id == c.id)
        ).all()
        consumed = round(sum(committed(facts_of(o, {})) for o in orders), 2)
        maximum, end, delta = terms_of(c)
        row = {
            "id": str(c.id),
            "code": c.code,
            "reference": c.reference,
            "title": c.title,
            "company": {"id": str(c.company_id), "name": c.company.name},
            "start_date": c.start_date,
            "end_date": end,  # fin en vigueur, après reconductions
            "end_initial": c.end_date,
            "state": contract_state(maximum, consumed),
            "expired": bool(end and end < ctx.today),
            "amendments": [
                {
                    "id": str(a.id),
                    "number": a.number,
                    "kind": a.kind,
                    "signed_on": a.signed_on,
                    "end_date": a.end_date,
                    "note": a.note,
                    **({"amount_delta": _num(a.amount_delta)} if amounts else {}),
                }
                for a in c.amendments
            ],
        }
        if amounts:
            # Détail par projet : seulement les projets lisibles avec leurs montants. Le reste n'est
            # agrégé que pour qui voit tout le périmètre (administration, lecture de direction) :
            # un pilote d'une direction n'y lit pas l'engagé des autres (R3, 0.2.1)
            whole = whole_procurement(ctx)
            per_project: dict = defaultdict(float)
            others = 0.0
            for o in orders:
                amount = committed(facts_of(o, {}))
                a = ctx.access(o.project_id)
                if a.can_read and a.can_see_amounts:
                    per_project[o.project_id] += amount
                else:
                    others += amount
            # Une part du marché lui échappe : le consommé n'est que celui de ses projets, et
            # l'écran le dit au lieu d'afficher « 0 € » (contre-vérification 0.2.1)
            partial = not whole and others > 0
            if not whole:
                consumed = round(sum(per_project.values()), 2)
                others = 0.0
            names = {
                p.id: {"code": p.code, "name": p.name}
                for p in session.scalars(select(Project).where(Project.id.in_(per_project)))
            }
            row |= {
                "amount_max": maximum,  # en vigueur, après avenants
                "amount_initial": float(c.amount_max) if c.amount_max else None,
                #: Variation cumulée des avenants, en % du montant initial
                "change_pct": round(100 * delta / float(c.amount_max), 1)
                if c.amount_max and delta
                else None,
                "consumed": consumed,
                "notes": c.notes,
                "projects": [
                    {"id": str(pid), **names.get(pid, {"name": "?"}), "committed": round(v, 2)}
                    for pid, v in sorted(per_project.items(), key=lambda kv: -kv[1])
                ],
                "others": round(others, 2),
                "partial": partial,
            }
        out_contracts.append(row)
    return ProcurementOut(
        can_manage=manage,
        can_see_amounts=amounts,
        can_add_supplier=manage or can_add_supplier(ctx),
        sector=_sector(ctx),
        unit=UNIT[_sector(ctx)],
        currency=ctx.tenant.currency or "EUR",
        contacts_hidden=not contacts,
        suppliers=[company_out(c) for c in companies if c.kind == CompanyKind.supplier],
        partners=[company_out(c) for c in companies if c.kind == CompanyKind.partner],
        contracts=out_contracts,
    )


@router.get("/procurement", response_model=ProcurementOut)
def read_procurement(ctx: Ctx) -> ProcurementOut:
    ctx.require_member()
    return procurement_out(ctx)


@router.post("/suppliers", response_model=ProcurementOut, status_code=201)
def add_supplier(body: SupplierIn, ctx: Ctx) -> ProcurementOut:
    ctx.require_member()
    if not (can_manage_procurement(ctx) or can_add_supplier(ctx)):
        raise forbidden("Réservé aux responsables de projet, aux pilotes et à l'administration")
    name = body.name.strip()
    exists = ctx.session.scalar(
        select(Company).where(
            Company.tenant_id == ctx.tenant.id, func.lower(Company.name) == name.lower()
        )
    )
    if exists:
        raise Refusal(
            status.HTTP_409_CONFLICT, "budget.name_exists", "« {name} » existe déjà", {"name": name}
        )
    ctx.session.add(
        Company(
            tenant_id=ctx.tenant.id,
            kind=body.kind or CompanyKind.supplier,
            name=name,
            **body.model_dump(exclude={"name", "kind"}),
        )
    )
    label = "Partenaire" if body.kind == CompanyKind.partner else "Fournisseur"
    ctx.log("supplier", f"{label} ajouté : {name}")
    ctx.session.flush()
    return procurement_out(ctx)


@router.patch("/suppliers/{company_id}", response_model=ProcurementOut)
def update_supplier(company_id: uuid.UUID, body: SupplierIn, ctx: Ctx) -> ProcurementOut:
    if not can_manage_procurement(ctx):
        raise forbidden("Réservé aux pilotes et à l'administration")
    c = ctx.session.get(Company, company_id)
    if c is None or c.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fournisseur introuvable")
    for k, v in body.model_dump(exclude={"kind"}).items():
        setattr(c, k, v.strip() if isinstance(v, str) else v)
    if body.kind:
        c.kind = body.kind
    ctx.log("supplier", f"Société modifiée : {c.name}")
    ctx.session.flush()
    return procurement_out(ctx)


@router.post("/contracts", response_model=ProcurementOut, status_code=201)
def add_contract(body: ContractIn, ctx: Ctx) -> ProcurementOut:
    if not can_manage_procurement(ctx):
        raise forbidden("Les marchés sont tenus par les pilotes et l'administration")
    c = ctx.session.get(Company, body.company_id)
    if c is None or c.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Fournisseur inconnu")
    if body.start_date and body.end_date and body.end_date < body.start_date:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "La fin précède le début")
    ctx.session.add(Contract(tenant_id=ctx.tenant.id, **body.model_dump()))
    ctx.log("contract", f"Marché {body.reference} : {body.title} ({c.name})")
    ctx.session.flush()
    return procurement_out(ctx)


@router.patch("/contracts/{contract_id}", response_model=ProcurementOut)
def update_contract(contract_id: uuid.UUID, body: ContractIn, ctx: Ctx) -> ProcurementOut:
    if not can_manage_procurement(ctx):
        raise forbidden("Les marchés sont tenus par les pilotes et l'administration")
    c = ctx.session.get(Contract, contract_id)
    if c is None or c.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Marché introuvable")
    delta = terms_of(c)[2]
    if body.amount_max is not None and consumed_on(ctx.session, c.id) > body.amount_max + delta:
        raise conflict("Le maximum ne peut pas descendre sous ce qui est déjà engagé")
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    ctx.log("contract", f"Marché {c.reference} modifié")
    ctx.session.flush()
    return procurement_out(ctx)


class SectorIn(BaseModel):
    sector: str = Field(pattern="^(public|private)$")
    #: Devise d'affichage (lot PB, rc.20) ; absente : inchangée
    currency: str | None = Field(default=None, pattern="^(EUR|USD|GBP|CHF|CAD)$")


@router.put("/admin/sector", response_model=ProcurementOut)
def set_sector(body: SectorIn, ctx: Ctx) -> ProcurementOut:
    """Secteur de l'organisation : vocabulaire budgétaire et montants TTC ou HT."""
    ctx.require_admin()
    ctx.tenant.sector = body.sector
    ctx.log(
        "setup", f"Secteur de l'organisation : {'public' if body.sector == 'public' else 'privé'}"
    )
    if body.currency and body.currency != ctx.tenant.currency:
        ctx.tenant.currency = body.currency
        ctx.log("setup", f"Devise des montants : {body.currency}")
    ctx.session.flush()
    return procurement_out(ctx)


# --- Avenants et reconductions ---


class AmendmentIn(BaseModel):
    kind: AmendmentKind
    signed_on: date
    amount_delta: float | None = Field(default=None, ge=-1e12, le=1e12)
    end_date: date | None = None
    note: str | None = Field(default=None, max_length=500)


def _contract(ctx: Context, contract_id: uuid.UUID) -> Contract:
    if not can_manage_procurement(ctx):
        raise forbidden("Les marchés sont tenus par les pilotes et l'administration")
    c = ctx.session.get(Contract, contract_id)
    if c is None or c.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Marché introuvable")
    return c


@router.post("/contracts/{contract_id}/amendments", response_model=ProcurementOut, status_code=201)
def add_amendment(contract_id: uuid.UUID, body: AmendmentIn, ctx: Ctx) -> ProcurementOut:
    """Avenant (montant ou durée) ou reconduction (nouvelle période) d'un marché."""
    c = _contract(ctx, contract_id)
    if not body.amount_delta and not body.end_date:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Un avenant change le montant maximum, la fin du marché, ou les deux",
        )
    if body.kind == AmendmentKind.renewal and not body.end_date:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Une reconduction porte une nouvelle fin"
        )
    if body.amount_delta and c.amount_max is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Ce marché n'a pas de maximum : son montant ne se modifie pas par avenant",
        )
    maximum, end, _ = terms_of(c)
    if body.end_date and end and body.end_date <= end and body.kind == AmendmentKind.renewal:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "La reconduction doit prolonger le marché au-delà de sa fin actuelle",
        )
    if body.amount_delta and maximum is not None:
        if maximum + body.amount_delta < consumed_on(ctx.session, c.id) - 0.005:
            raise conflict("Le maximum ne peut pas descendre sous ce qui est déjà engagé")
        if maximum + body.amount_delta <= 0:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Le maximum doit rester positif"
            )
    number = max((a.number for a in c.amendments), default=0) + 1
    c.amendments.append(
        ContractAmendment(
            tenant_id=ctx.tenant.id,
            contract_id=c.id,
            number=number,
            kind=body.kind,
            signed_on=body.signed_on,
            amount_delta=round(body.amount_delta, 2) if body.amount_delta else None,
            end_date=body.end_date,
            note=(body.note or "").strip() or None,
            created_by=ctx.user.name,
        )
    )
    label = "Reconduction" if body.kind == AmendmentKind.renewal else f"Avenant n° {number}"
    parts = []
    if body.amount_delta:
        parts.append(("+" if body.amount_delta > 0 else "") + _euros(body.amount_delta))
    if body.end_date:
        parts.append(f"fin au {body.end_date.strftime('%d/%m/%Y')}")
    ctx.log("contract", f"Marché {c.reference} : {label}, " + ", ".join(parts))
    ctx.session.flush()
    return procurement_out(ctx)


@router.delete("/amendments/{amendment_id}", response_model=ProcurementOut)
def delete_amendment(amendment_id: uuid.UUID, ctx: Ctx) -> ProcurementOut:
    """Retire le dernier avenant d'un marché (saisie erronée)."""
    a = ctx.session.get(ContractAmendment, amendment_id)
    if a is None or a.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Avenant introuvable")
    c = _contract(ctx, a.contract_id)
    if a.number != max(x.number for x in c.amendments):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Seul le dernier avenant se retire, pour garder la numérotation",
        )
    maximum = terms_of(c)[0]
    if maximum is not None and a.amount_delta:
        if maximum - float(a.amount_delta) < consumed_on(ctx.session, c.id) - 0.005:
            raise conflict("Sans cet avenant, le marché serait dépassé par ce qui est déjà engagé")
    c.amendments.remove(a)
    ctx.log("contract", f"Marché {c.reference} : avenant n° {a.number} retiré")
    ctx.session.flush()
    return procurement_out(ctx)


# --- Sous-traitance déclarée ---


class SubcontractIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    siret: str | None = Field(default=None, pattern=r"^\d{14}$")
    scope: str = Field(min_length=2, max_length=300)
    amount: float = Field(gt=0, le=1e12)
    direct_payment: bool | None = None  # vide : attendu dans le public dès 600 € TTC
    accepted_on: date | None = None


class SubcontractPatch(BaseModel):
    direct_payment: bool | None = None
    accepted_on: date | None = None
    amount: float | None = Field(default=None, gt=0, le=1e12)


def _sub_total(o: PurchaseOrder, skip: Subcontract | None = None) -> float:
    return sum(float(x.amount) for x in o.subcontracts if x is not skip)


@router.post("/orders/{order_id}/subcontracts", response_model=BudgetOut, status_code=201)
def add_subcontract(order_id: uuid.UUID, body: SubcontractIn, ctx: Ctx) -> BudgetOut:
    """Déclare un sous-traitant sur une commande : le responsable du projet."""
    o, project, access = _order(ctx, order_id)
    if _sub_total(o) + body.amount > float(o.amount) + 0.005:
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "subcontract.exceeds_order",
            "La sous-traitance dépasserait la commande ({amount})",
            {"amount": _euros(float(o.amount))},
        )
    sector = _sector(ctx)
    direct = body.direct_payment
    if direct is None:
        direct = sector == "public" and body.amount >= DIRECT_PAYMENT_THRESHOLD
    o.subcontracts.append(
        Subcontract(
            tenant_id=ctx.tenant.id,
            order_id=o.id,
            name=body.name.strip(),
            siret=body.siret,
            scope=body.scope.strip(),
            amount=round(body.amount, 2),
            direct_payment=direct,
            accepted_on=body.accepted_on,
            created_by=ctx.user.name,
        )
    )
    log(
        ctx,
        project,
        "order",
        f"Sous-traitance sur la commande {o.number} : {body.name.strip()}, {_euros(body.amount)}",
    )
    ctx.session.flush()
    return _refresh(ctx, project, access)


def _subcontract(ctx: Context, subcontract_id: uuid.UUID):
    x = ctx.session.get(Subcontract, subcontract_id)
    if x is None or x.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sous-traitance introuvable")
    o, project, access = _order(ctx, x.order_id)
    return x, o, project, access


@router.patch("/subcontracts/{subcontract_id}", response_model=BudgetOut)
def update_subcontract(subcontract_id: uuid.UUID, body: SubcontractPatch, ctx: Ctx) -> BudgetOut:
    x, o, project, access = _subcontract(ctx, subcontract_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("amount") is not None:
        if _sub_total(o, skip=x) + changes["amount"] > float(o.amount) + 0.005:
            raise Refusal(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "subcontract.exceeds_order",
                "La sous-traitance dépasserait la commande ({amount})",
                {"amount": _euros(float(o.amount))},
            )
        x.amount = round(changes["amount"], 2)
    if "direct_payment" in changes and changes["direct_payment"] is not None:
        x.direct_payment = changes["direct_payment"]
    if "accepted_on" in changes:
        x.accepted_on = changes["accepted_on"]
        if x.accepted_on:
            log(ctx, project, "order", f"Sous-traitant {x.name} accepté (commande {o.number})")
    ctx.session.flush()
    return _refresh(ctx, project, access)


@router.delete("/subcontracts/{subcontract_id}", response_model=BudgetOut)
def delete_subcontract(subcontract_id: uuid.UUID, ctx: Ctx) -> BudgetOut:
    x, o, project, access = _subcontract(ctx, subcontract_id)
    log(ctx, project, "order", f"Sous-traitance retirée : {x.name} (commande {o.number})")
    o.subcontracts.remove(x)
    ctx.session.flush()
    return _refresh(ctx, project, access)
