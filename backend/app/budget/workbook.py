"""Budget en Excel (0.5.0, lot 4) : d'un projet, ou de tout le portefeuille lisible.

Un classeur : une feuille « Synthèse » par exercice et section (investissement / fonctionnement,
CAPEX / OPEX), puis une feuille par projet (lignes avec leur disponible, commandes, factures avec
leur date de paiement). Il part de la même vue que l'onglet Budget (`budget_out`), selon les
droits du moment : un projet dont la personne ne voit pas les montants n'y est pas, ni nommé ni
compté. Aucun contact de fournisseur, aucun nom de personne ; l'export est inscrit au journal.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date

from fastapi import APIRouter, HTTPException, Response, status
from openpyxl import Workbook
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy import or_, select

from app.arbitrage.workbooks import (
    _LANG,
    DATE,
    HEADER_ROW,
    OVER,
    XLSX,
    _filter,
    _formats,
    _table,
    _title,
    slug,
    to_bytes,
    w,
)
from app.budget.budget import BudgetOut, budget_out, budget_project
from app.budget.models import BudgetLine, PurchaseOrder
from app.core.auth import Context, Ctx
from app.core.exports import trace
from app.core.i18n import lang_of
from app.projects.models import Project

router = APIRouter(prefix="/api", tags=["budget"])

AMOUNT = '#,##0.00 "€"'
STATUS = {"ordered": "en cours", "closed": "soldée", "cancelled": "annulée"}


def summary_rows(budgets: list[BudgetOut]) -> list[dict]:
    """Synthèse consolidée par exercice et section (pur) : la somme des synthèses des projets."""
    keys = ("planned", "committed", "spent", "paid", "available")
    total: dict[tuple[int, str], dict] = defaultdict(lambda: dict.fromkeys(keys, 0.0))
    for b in budgets:
        for r in b.rows:
            for k in keys:
                total[(r["fiscal_year"], r["section"])][k] += r.get(k, 0.0)
    return [
        {"fiscal_year": y, "section": s, **{k: round(v, 2) for k, v in values.items()}}
        for (y, s), values in sorted(total.items())
    ]


def _summary(sheet: Worksheet, budgets: list[BudgetOut], labels: dict, stamp: str) -> None:
    _title(sheet, w("Budget : synthèse par exercice et section"), stamp)
    unit = w(budgets[0].unit if budgets else "TTC")
    heads = [w("Exercice"), w("Section"), w("Prévu (€ {unit})", unit=unit), w("Engagé")]
    heads += [w("Réalisé (facturé)"), w("Mandaté (payé)"), w("Reste à engager")]
    _table(sheet, heads, [10, 18, 16, 16, 18, 16, 16], freeze_cols=2)
    row = HEADER_ROW
    for r in summary_rows(budgets):
        row += 1
        values = [r["fiscal_year"], w(labels.get(r["section"], r["section"])), r["planned"]]
        values += [r["committed"], r["spent"], r["paid"], r["available"]]
        for col, v in enumerate(values, start=1):
            sheet.cell(row, col, v)
        _formats(sheet, row, {c: AMOUNT for c in range(3, 8)})
        if r["available"] < 0:
            sheet.cell(row, 7).font = OVER
    _filter(sheet, len(heads))


def _project(sheet: Worksheet, name: str, b: BudgetOut, stamp: str) -> None:
    _title(sheet, name, stamp)
    heads = [w(x) for x in ("Élément", "Exercice", "Section", "Libellé ou objet", "Fournisseur")]
    heads += [w("Statut"), w("Montant (€ {unit})", unit=w(b.unit)), w("Engagé"), w("Disponible")]
    heads += [w("Facture"), w("Date de facture"), w("Payée le")]
    _table(sheet, heads, [12, 10, 16, 36, 24, 12, 16, 16, 16, 14, 14, 14], freeze_cols=1)
    row = HEADER_ROW
    lines = {x.id: x for x in b.lines}
    for x in b.lines:
        row += 1
        values = [w("Ligne"), x.fiscal_year, w(b.labels[x.section.value]), x.label, None, None]
        values += [x.amount, x.committed, x.available]
        for col, v in enumerate(values, start=1):
            sheet.cell(row, col, v)
        _formats(sheet, row, {7: AMOUNT, 8: AMOUNT, 9: AMOUNT})
        if x.available < 0:
            sheet.cell(row, 9).font = OVER
    for o in b.orders:
        line = lines.get(o.budget_line_id) if o.budget_line_id else None
        section = w(b.labels[line.section.value] if line else b.labels["unassigned"])
        supplier = o.company["name"] if o.company else None
        # Le montant de la commande une seule fois, sur sa ligne ; ses factures en dessous
        row += 1
        order = w("Commande {number}", number=o.number)
        values = [order, o.fiscal_year, section, o.label, supplier]
        values += [w(STATUS.get(o.status.value, o.status.value)), o.amount, o.committed]
        for col, v in enumerate(values, start=1):
            sheet.cell(row, col, v)
        _formats(sheet, row, {7: AMOUNT, 8: AMOUNT})
        for i in o.invoices:
            row += 1
            sheet.cell(row, 1, w("Facture"))
            sheet.cell(row, 2, i.invoice_date.year)
            sheet.cell(row, 3, section)
            sheet.cell(row, 4, o.label)
            sheet.cell(row, 7, i.amount)
            sheet.cell(row, 10, i.number)
            sheet.cell(row, 11, i.invoice_date)
            sheet.cell(row, 12, i.paid_on)
            _formats(sheet, row, {7: AMOUNT, 11: DATE, 12: DATE})
    _filter(sheet, len(heads))


def budget_workbook(named: list[tuple[str, BudgetOut]], today: date, lang: str = "fr") -> Workbook:
    """Le classeur dans la langue de la personne, comme le planning (1.0.3)."""
    token = _LANG.set(lang)
    try:
        book = Workbook()
        day = today.strftime("%d/%m/%Y")
        stamp = w("Exporté le {day}, selon les droits de la personne", day=day)
        budgets = [b for _, b in named]
        labels = budgets[0].labels if budgets else {}
        _summary(book.active, budgets, labels, stamp)
        book.active.title = w("Synthèse")
        used = {book.active.title}
        for name, b in named:
            title = _sheet_title(name, used)
            _project(book.create_sheet(title), name, b, stamp)
        return book
    finally:
        _LANG.reset(token)


def _sheet_title(name: str, used: set[str]) -> str:
    """Titre de feuille : 31 caractères au plus, sans []:*?/\\, unique dans le classeur."""
    base = "".join(" " if c in "[]:*?/\\" else c for c in name)[:28].strip() or "Projet"
    title, n = base, 1
    while title in used:
        n += 1
        title = f"{base[:25]} ({n})"
    used.add(title)
    return title


def _file(content: bytes, name: str) -> Response:
    disposition = f'attachment; filename="{name}.xlsx"'
    return Response(content, media_type=XLSX, headers={"Content-Disposition": disposition})


@router.get("/projects/{project_id}/budget.xlsx")
def project_budget_xlsx(project_id: uuid.UUID, ctx: Ctx) -> Response:
    """Le budget d'un projet tel que la personne le lit dans l'onglet Budget."""
    ctx.require_member()
    project, access = budget_project(ctx, project_id)
    content = to_bytes(
        budget_workbook(
            [(project.name, budget_out(ctx, project, access))], ctx.today, lang_of(ctx.user)
        )
    )
    trace(ctx, "budget-xlsx", project)
    return _file(content, f"budget-{slug(project.name) or 'projet'}-{ctx.today.isoformat()}")


def readable_budgets(ctx: Context) -> list[tuple[str, BudgetOut]]:
    """Projets dont la personne voit les montants et qui ont des lignes ou des commandes ;
    les programmes sont comptés par leurs sous-projets."""
    has_budget = or_(
        Project.id.in_(select(BudgetLine.project_id)),
        Project.id.in_(select(PurchaseOrder.project_id)),
    )
    projects = ctx.session.scalars(
        select(Project).where(Project.tenant_id == ctx.tenant.id, has_budget).order_by(Project.name)
    )
    out = []
    for p in projects:
        a = ctx.access(p.id)
        if not a.can_read or a.vendor_view or not a.can_see_amounts or not p.is_leaf:
            continue
        out.append((p.name, budget_out(ctx, p, a)))
    return out


@router.get("/portfolio/budget.xlsx")
def portfolio_budget_xlsx(ctx: Ctx) -> Response:
    """Le budget de tout le portefeuille lisible : synthèse puis une feuille par projet."""
    ctx.require_member()
    named = readable_budgets(ctx)
    if not named:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aucun budget détaillé à exporter")
    content = to_bytes(budget_workbook(named, ctx.today, lang_of(ctx.user)))
    trace(ctx, "portfolio-budget-xlsx")
    name = "budget-portfolio" if lang_of(ctx.user) == "en" else "budget-portefeuille"
    return _file(content, f"{name}-{ctx.today.isoformat()}")
