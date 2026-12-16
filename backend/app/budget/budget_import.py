"""Import Excel du budget (0.5.1, lot 1) : lignes, commandes et factures, sans ressaisie.

Décisions du propriétaire (28/11) : un fichier peut viser plusieurs projets (colonne « Projet »
facultative, vide = le projet d'où l'on importe), chaque ligne contrôlée selon les droits ; un
fournisseur ou un marché inconnu fait refuser la commande (l'import n'en crée pas) ; les lignes
valides sont importées, les refusées listées.

- **À blanc puis confirmé** : la même lecture, écrite dans un point de sauvegarde (`SAVEPOINT`)
  que l'essai annule ; chaque ligne a le sien, si bien qu'un refus n'emporte qu'elle. Les
  contrôles sont ceux de l'écran : facture au-delà du reste de la commande, commande au-delà du
  maximum du marché, crédits (`warn` : importée et signalée ; `block` : refusée).
- **Référence externe** : même référence, l'élément est mis à jour ; un élément sans référence
  (saisi à la main) n'est jamais touché ; rien n'est supprimé par un réimport.
- **Droits** : chaque projet visé passe par `budget_project(…, "edit")` ; un projet invisible est
  « introuvable », sans dire s'il existe. Ni l'assistant ni l'API publique n'importent.
- **Journal** : une ligne par projet touché, « Import du budget : 12 lignes, 30 commandes,
  41 factures ». Le fichier n'est pas gardé.
"""

from __future__ import annotations

import re
import uuid
from collections import defaultdict
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select

from app.arbitrage.workbooks import to_bytes
from app.budget import credits
from app.budget import import_read as rd
from app.budget.budget import (
    _check_contract,
    _euros,
    _sector,
    budget_project,
    invoiced,
    recompute,
)
from app.budget.models import (
    BudgetLine,
    BudgetSection,
    Contract,
    Invoice,
    OrderStatus,
    PurchaseOrder,
)
from app.budget.rules import order_year
from app.core.auth import Context, Ctx
from app.core.described import one_of
from app.identity.models import Company
from app.organisation.modules import hidden_of
from app.projects.lifecycle import settle, watch
from app.projects.models import Project
from app.projects.projects import forbidden, log, project_for

router = APIRouter(prefix="/api", tags=["budget"])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CODE = re.compile(r"^[0-9A-Za-z.\-]*$")
REASON = "Import du budget"
#: Imputation comptable : champ, colonne du fichier, longueur
CODES = (("chapter", "chapter", 10), ("nature", "nature", 20), ("function_code", "function", 10))


class Refused(Exception):
    """Ligne refusée : le message est montré tel quel."""


class RowOut(BaseModel):
    sheet: Annotated[str, one_of("lines", "orders", "invoices")]
    row: int
    reference: str | None = None
    status: Annotated[str, one_of("created", "updated", "same", "refused")]
    #: Refus, champs mis à jour ou exercice d'une commande
    detail: str | None = None
    #: Dépassement signalé (contrôle des crédits « avertir »)
    warning: str | None = None


class SheetCount(BaseModel):
    created: int = 0
    updated: int = 0
    same: int = 0
    refused: int = 0


class ImportOut(BaseModel):
    applied: bool
    #: Éléments créés, mis à jour ou inchangés
    ready: int
    refused: int
    warned: int
    sheets: dict[str, SheetCount]
    rows: list[RowOut]


# --- Contexte de l'import ---


class Run:
    """Ce que l'import connaît : projets, références de l'organisation, éléments du fichier."""

    def __init__(self, ctx: Context, entry: Project):
        self.ctx, self.session, self.entry = ctx, ctx.session, entry
        tid = ctx.tenant.id
        self.projects: dict[str, list[Project]] = defaultdict(list)
        for p in self.session.scalars(select(Project).where(Project.tenant_id == tid)):
            self.projects[rd.normalize(p.name)].append(p)
        kinds: tuple[tuple[str, Any], ...] = (
            ("lines", BudgetLine),
            ("orders", PurchaseOrder),
            ("invoices", Invoice),
        )
        self.refs: dict[str, dict[str, Any]] = {
            kind: {
                x.external_ref: x
                for x in self.session.scalars(
                    select(model).where(model.tenant_id == tid, model.external_ref.is_not(None))
                )
            }
            for kind, model in kinds
        }
        self.companies = list(self.session.scalars(select(Company).where(Company.tenant_id == tid)))
        self.contracts = list(
            self.session.scalars(select(Contract).where(Contract.tenant_id == tid))
        )
        self.editable: dict[uuid.UUID, Project | str] = {}
        self.before: dict[uuid.UUID, dict | None] = {}
        self.counts: dict[uuid.UUID, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self.seen: dict[str, dict[str, int]] = {k: {} for k in rd.KINDS}
        self.refused: dict[str, set[str]] = {k: set() for k in rd.KINDS}

    def project(self, name: str, existing_id=None) -> Project:
        """Le projet visé par une ligne, que la personne peut modifier."""
        if name:
            found = [
                p
                for p in self.projects.get(rd.normalize(name), [])
                if self.ctx.access(p.id).can_read
            ]
            if not found:
                raise Refused(f"Projet « {name} » introuvable")
            if len(found) > 1:
                raise Refused(f"Plusieurs projets s'appellent « {name} » : renommez-en un")
            target = found[0]
            if existing_id and existing_id != target.id:
                raise Refused("Cette référence est déjà sur un autre projet")
        elif existing_id:
            target = self.session.get_one(Project, existing_id)
        else:
            target = self.entry
        return self.check(target)

    def check(self, target: Project) -> Project:
        if target.id not in self.editable:
            try:
                project, _ = budget_project(self.ctx, target.id, "edit")
                self.editable[target.id] = project
                self.before[target.id] = watch(project)
            except HTTPException as error:
                self.editable[target.id] = str(error.detail)
        got = self.editable[target.id]
        if isinstance(got, str):
            raise Refused(got)
        return got

    def known(self, kind: str, ref: str):
        """L'élément de l'organisation qui porte cette référence ; refusé si son projet n'est
        pas modifiable par la personne (sans dire lequel)."""
        x = self.refs[kind].get(ref)
        if x is None:
            return None
        project_id = self.parent_of(x).project_id if isinstance(x, Invoice) else x.project_id
        access = self.ctx.access(project_id)
        if not access.can_read or access.masked:
            raise Refused("Référence déjà employée ailleurs dans l'organisation")
        return x

    def parent_of(self, invoice: Invoice) -> PurchaseOrder:
        return self.session.get_one(PurchaseOrder, invoice.order_id)

    def company(self, name: str) -> Company | None:
        if not name:
            return None
        digits = re.sub(r"\s", "", name)
        key = rd.normalize(name)
        for c in self.companies:
            if (c.siret and c.siret == digits) or rd.normalize(c.name) == key:
                return c
        raise Refused(f"Fournisseur « {name} » inconnu : créez-le dans Achats, puis réimportez")

    def contract(self, reference: str) -> Contract | None:
        if not reference:
            return None
        key = rd.normalize(reference)
        for c in self.contracts:
            if rd.normalize(c.reference) == key:
                return c
        raise Refused(f"Marché « {reference} » inconnu : créez-le dans Achats, puis réimportez")


# --- Une ligne de chaque feuille ---


#: Longueur de la colonne `external_ref` : une référence plus longue est refusée, jamais tronquée
#: (deux références distinctes se confondaient, revue externe B du 15/12)
REF_MAX = 80


def _ref(run: Run, row: rd.Row) -> str:
    ref = rd.text(row.values.get("ref"))
    if len(ref) > REF_MAX:
        raise Refused(
            f"Référence trop longue ({len(ref)} caractères) : {REF_MAX} caractères au plus"
        )
    if not ref:
        raise Refused("Référence manquante : chaque élément du fichier en porte une")
    if ref in run.seen[row.kind]:
        raise Refused(f"Référence déjà vue ligne {run.seen[row.kind][ref]}")
    run.seen[row.kind][ref] = row.number
    return ref


def _vat(row: rd.Row, default: float) -> float:
    """Taux de TVA de la ligne ; cellule vide : `default` (20 % pour une commande, le taux de sa
    commande pour une facture) ; illisible : la ligne est refusée (1.1.6, revue externe B)."""
    try:
        vat = rd.vat_rate(row.values.get("vat"), percent="vat" in row.percent)
    except ValueError as error:
        raise Refused(str(error)) from error
    return default if vat is None else vat


def _need(value, message: str):
    """La valeur, ou le refus `message` (« Date manquante ou illisible ») : le message entier,
    accordé, pour qu'il se traduise tel quel (1.1.7)."""
    if value is None or value == "":
        raise Refused(message)
    return value


def _same(current, wanted) -> bool:
    if isinstance(current, Decimal | float) and isinstance(wanted, int | float):
        return round(float(current), 2) == round(float(wanted), 2)
    return current == wanted


def _changes(x, wanted: dict) -> list[str]:
    changed = [k for k, v in wanted.items() if not _same(getattr(x, k), v)]
    for k in changed:
        setattr(x, k, wanted[k])
    return changed


FIELDS = {
    "section": "section",
    "fiscal_year": "exercice",
    "label": "libellé",
    "amount": "montant",
    "chapter": "chapitre",
    "nature": "nature",
    "function_code": "fonction",
    "number": "numéro",
    "vat_rate": "TVA",
    "ordered_on": "date",
    "budget_line_id": "ligne",
    "company_id": "fournisseur",
    "contract_id": "marché",
    "invoice_date": "date",
    "paid_on": "paiement",
}


def _said(changed: list[str]) -> str:
    return "Mis à jour : " + ", ".join(dict.fromkeys(FIELDS.get(k, k) for k in changed))


def do_line(run: Run, row: rd.Row) -> tuple[str, str | None, str | None]:
    ref = _ref(run, row)
    v = row.values
    existing = run.known("lines", ref)
    project = run.project(rd.text(v.get("project")), existing.project_id if existing else None)
    label = rd.text(v.get("label"))
    if not 2 <= len(label) <= 200:
        raise Refused("Libellé manquant (2 à 200 caractères)")
    amount = _need(rd.amount(v.get("amount")), "Montant manquant ou illisible")
    if amount < 0 or amount > 1e12:
        raise Refused("Montant hors limites")
    wanted = {
        "section": BudgetSection(
            _need(rd.section(v.get("section")), "Section manquante ou illisible")
        ),
        "fiscal_year": _need(rd.year(v.get("year")), "Exercice manquant ou illisible"),
        "label": label,
        "amount": round(amount, 2),
    }
    for key, col, size in CODES:
        code = rd.text(v.get(col))
        if len(code) > size or not CODE.match(code):
            raise Refused(f"Imputation illisible : « {code} »")
        wanted[key] = code or None
    if existing is None:
        x = BudgetLine(
            tenant_id=run.ctx.tenant.id,
            project_id=project.id,
            external_ref=ref,
            created_by=run.ctx.user.name,
            **wanted,
        )
        run.session.add(x)
        run.session.flush()
        run.refs["lines"][ref] = x
        return "created", None, None
    before = float(existing.amount)
    changed = _changes(existing, wanted)
    if not changed:
        return "same", None, None
    run.session.flush()
    warning = credits.check_line(run.session, run.ctx.tenant, existing, before)
    return "updated", _said(changed), warning


def do_order(run: Run, row: rd.Row) -> tuple[str, str | None, str | None]:
    ref = _ref(run, row)
    v = row.values
    existing = run.known("orders", ref)
    line = None
    line_ref = rd.text(v.get("line"))
    if line_ref:
        if line_ref in run.refused["lines"]:
            raise Refused(f"Sa ligne {line_ref} est refusée")
        line = run.known("lines", line_ref)
        if line is None:
            raise Refused(f"Ligne {line_ref} inconnue")
    name = rd.text(v.get("project"))
    if line is not None:
        project = run.project(name, line.project_id)
        if existing is not None and existing.project_id != line.project_id:
            raise Refused("Cette référence est déjà sur un autre projet")
    else:
        project = run.project(name, existing.project_id if existing else None)
    number = rd.text(v.get("number"))[:60]
    label = rd.text(v.get("label"))
    if not number:
        raise Refused("N° de commande manquant")
    if not 2 <= len(label) <= 200:
        raise Refused("Libellé manquant (2 à 200 caractères)")
    amount = _need(rd.amount(v.get("amount")), "Montant manquant ou illisible")
    if not 0 < amount <= 1e12:
        raise Refused("Le montant d'une commande est positif")
    vat = _vat(row, 20.0)
    ordered_on = _need(rd.day(v.get("date")), "Date manquante ou illisible")
    contract = run.contract(rd.text(v.get("contract")))
    company = run.company(rd.text(v.get("supplier")))
    if contract and not company:
        company = run.session.get(Company, contract.company_id)
    year_cell = v.get("year")
    fiscal = rd.year(year_cell) if not rd.blank(year_cell) else None
    if not rd.blank(year_cell) and fiscal is None:
        raise Refused("Exercice illisible")
    fiscal = fiscal or order_year(line.fiscal_year if line else None, ordered_on)
    wanted = {
        "number": number,
        "label": label,
        "amount": round(amount, 2),
        "vat_rate": vat,
        "ordered_on": ordered_on,
        "fiscal_year": fiscal,
        "budget_line_id": line.id if line else None,
        "company_id": company.id if company else None,
        "contract_id": contract.id if contract else None,
    }
    line_before = credits.committed_on(run.session, wanted["budget_line_id"])
    year_said = f"Exercice {fiscal}"
    if existing is None:
        _check_contract(run.ctx, wanted["contract_id"], wanted["company_id"], amount)
        o = PurchaseOrder(
            tenant_id=run.ctx.tenant.id,
            project_id=project.id,
            external_ref=ref,
            created_by=run.ctx.user.name,
            **wanted,
        )
        run.session.add(o)
        run.session.flush()
        run.refs["orders"][ref] = o
        warning = credits.check_order(run.session, run.ctx.tenant, o.budget_line_id, line_before)
        return "created", year_said, warning
    done = invoiced(existing)
    if amount + 0.005 < done:
        raise Refused(f"Déjà facturé {_euros(done)} : la commande ne peut pas descendre en dessous")
    skip = float(existing.amount) if existing.contract_id == wanted["contract_id"] else 0
    _check_contract(run.ctx, wanted["contract_id"], wanted["company_id"], amount, skip=skip)
    changed = _changes(existing, wanted)
    if not changed:
        return "same", year_said, None
    run.session.flush()
    warning = credits.check_order(run.session, run.ctx.tenant, existing.budget_line_id, line_before)
    return "updated", f"{_said(changed)} ; {year_said.lower()}", warning


def do_invoice(run: Run, row: rd.Row) -> tuple[str, str | None, str | None]:
    ref = _ref(run, row)
    v = row.values
    existing = run.known("invoices", ref)
    order_ref = rd.text(v.get("order"))
    if not order_ref:
        raise Refused("Commande manquante (sa référence)")
    if order_ref in run.refused["orders"]:
        raise Refused(f"Sa commande {order_ref} est refusée")
    order = run.known("orders", order_ref)
    if order is None:
        raise Refused(f"Commande {order_ref} inconnue")
    if existing is not None and existing.order_id != order.id:
        raise Refused("Cette référence est déjà sur une autre commande")
    run.check(run.session.get_one(Project, order.project_id))
    number = rd.text(v.get("number"))[:60]
    if not number:
        raise Refused("N° de facture manquant")
    amount = _need(rd.amount(v.get("amount")), "Montant manquant ou illisible")
    if not 0 < amount <= 1e12:
        raise Refused("Le montant d'une facture est positif")
    # Cellule vide : une facture déjà importée garde son taux, une nouvelle prend celui de sa
    # commande (une cellule vide ne change rien, même sur une commande soldée)
    vat = _vat(row, float((existing or order).vat_rate))
    paid_cell = v.get("paid")
    paid_on = rd.day(paid_cell) if not rd.blank(paid_cell) else None
    if not rd.blank(paid_cell) and paid_on is None:
        raise Refused("Date de paiement illisible")
    wanted = {
        "number": number,
        "amount": round(amount, 2),
        "invoice_date": _need(rd.day(v.get("date")), "Date manquante ou illisible"),
        "paid_on": paid_on,
        "vat_rate": vat,
    }
    mine = float(existing.amount) if existing is not None else 0.0
    left = float(order.amount) - (invoiced(order) - mine)
    if amount > left + 0.005:
        raise Refused(f"Dépasse le reste de la commande ({_euros(max(left, 0))})")
    if existing is None:
        if order.status != OrderStatus.ordered:
            raise Refused("Commande soldée ou annulée : rouvrez-la d'abord")
        i = Invoice(
            tenant_id=run.ctx.tenant.id,
            order_id=order.id,
            external_ref=ref,
            created_by=run.ctx.user.name,
            **wanted,
        )
        order.invoices.append(i)
        run.session.flush()
        run.refs["invoices"][ref] = i
        return "created", None, None
    if order.status != OrderStatus.ordered:
        # Commande soldée ou annulée : comme à l'écran, seule la date de paiement change ; un
        # montant changé ferait bouger l'engagé sans contrôle des crédits (revue externe B)
        moved = [
            k for k, x in wanted.items() if k != "paid_on" and not _same(getattr(existing, k), x)
        ]
        if moved:
            raise Refused(
                "Commande soldée ou annulée : seule la date de paiement de ses factures peut "
                f"changer ({_said(moved).removeprefix('Mis à jour : ')}) ; rouvrez-la d'abord"
            )
    changed = _changes(existing, wanted)
    if not changed:
        return "same", None, None
    run.session.flush()
    return "updated", _said(changed), None


HANDLERS = {"lines": do_line, "orders": do_order, "invoices": do_invoice}
NOUNS = {"lines": ("ligne", "lignes"), "orders": ("commande", "commandes"),
         "invoices": ("facture", "factures")}  # fmt: skip


def _project_of(run: Run, kind: str, ref: str | None) -> uuid.UUID | None:
    x = run.refs[kind].get(ref) if ref else None
    if isinstance(x, Invoice):
        return run.parent_of(x).project_id
    return getattr(x, "project_id", None)


def run_import(ctx: Context, entry: Project, rows: list[rd.Row], apply: bool) -> ImportOut:
    run = Run(ctx, entry)
    session = ctx.session
    out: list[RowOut] = []
    sheets = {k: SheetCount() for k in rd.KINDS}
    outer = session.begin_nested()
    for row in rows:
        ref = rd.text(row.values.get("ref")) or None
        result = RowOut(sheet=row.kind, row=row.number, reference=ref, status="refused")
        try:
            if row.error:
                raise Refused(row.error)
            with session.begin_nested():
                result.status, result.detail, result.warning = HANDLERS[row.kind](run, row)
        except Refused as error:
            result.detail = str(error)
        except HTTPException as error:  # contrôles de l'écran : marché, crédits « bloquer »
            result.detail = str(error.detail)
        if result.status == "refused":
            if ref:
                run.refused[row.kind].add(ref)
        else:
            project_id = _project_of(run, row.kind, ref)
            if project_id and result.status != "same":
                run.counts[project_id][row.kind] += 1
        setattr(sheets[row.kind], result.status, getattr(sheets[row.kind], result.status) + 1)
        out.append(result)
    if apply:
        for project_id, counts in run.counts.items():
            project = run.editable[project_id]
            assert isinstance(project, Project)  # compté seulement si modifiable
            recompute(session, project)
            settle(ctx, project, run.before.get(project_id), REASON)
            said = ", ".join(
                f"{counts[k]} {NOUNS[k][counts[k] > 1]}" for k in rd.KINDS if counts.get(k)
            )
            log(ctx, project, "budget", f"Import du budget : {said}")
        session.flush()
        outer.commit()  # commit volontaire : libère le point de sauvegarde, la requête valide
    else:
        outer.rollback()
    return ImportOut(
        applied=apply,
        ready=sum(r.status != "refused" for r in out),
        refused=sum(r.status == "refused" for r in out),
        warned=sum(bool(r.warning) and r.status != "refused" for r in out),
        sheets=sheets,
        rows=out,
    )


# --- Routes ---


def entry_project(ctx: Context, project_id: uuid.UUID) -> Project:
    """Le projet d'où l'on importe : modifiable, montants visibles, budget détaillé actif. Un
    programme est admis : chaque ligne vise alors un de ses sous-projets. Un projet que la
    personne ne lit pas est « introuvable » avant tout autre refus."""
    project, access = project_for(ctx, project_id, "edit")
    ctx.require_member()
    if "budget_detail" in hidden_of(ctx.tenant):
        raise forbidden("Le budget détaillé n'est pas activé pour votre organisation")
    if access.vendor_view or not access.can_see_amounts:
        raise forbidden("Les montants de ce projet ne sont pas visibles pour votre rôle")
    return project


@router.get("/projects/{project_id}/budget/import-template.xlsx")
def import_template(project_id: uuid.UUID, ctx: Ctx) -> Response:
    """Le modèle d'import : mode d'emploi, lignes, commandes, factures, une ligne d'exemple."""
    entry_project(ctx, project_id)
    content = to_bytes(rd.template(_sector(ctx), ctx.today.year))
    disposition = 'attachment; filename="modele-import-budget.xlsx"'
    return Response(content, media_type=XLSX, headers={"Content-Disposition": disposition})


@router.post("/projects/{project_id}/budget/import", response_model=ImportOut)
def import_budget(
    project_id: uuid.UUID,
    ctx: Ctx,
    file: UploadFile = File(...),  # noqa: B008
    apply: bool = Form(False),  # noqa: B008
) -> ImportOut:
    """Essai à blanc (`apply` faux : rien n'est écrit) ou import confirmé du fichier."""
    entry = entry_project(ctx, project_id)
    if not (file.filename or "").lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Déposez un fichier Excel (.xlsx)"
        )
    content = file.file.read(rd.MAX_BYTES + 1)
    try:
        rows = rd.read_book(content)
    except rd.ReadError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    if not rows:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Le fichier ne contient aucune ligne"
        )
    return run_import(ctx, entry, rows, apply)
