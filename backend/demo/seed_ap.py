"""AP de programme, reports de CP et enveloppe pluriannuelle (0.5.1) dans la démonstration.

- **Commune** : « Vidéoprotection, phase 2 », programme de deux opérations, reçoit son AP, votée
  en février, échelonnée sur trois exercices, avec un report motivé de l'exercice en cours au
  suivant. Ses deux opérations reçoivent une ligne d'investissement, une commande et une facture
  payée aux montants qu'elles affichaient déjà : prévu, engagé et facturé ne changent pas.
- **Orvane** (français et anglais) : le programme « Autonomie numérique » reçoit son enveloppe
  CAPEX, une tranche par exercice de ses lignes d'investissement.

Rien n'est refait si l'AP existe déjà : une démonstration en place la reçoit une fois.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.budget.budget import recompute
from app.budget.models import (
    BudgetLine,
    BudgetSection,
    CreditCarryover,
    Invoice,
    PaymentCredit,
    ProgramAuthorisation,
    PurchaseOrder,
)
from app.identity.models import Company
from app.models import Tenant
from app.projects.models import Project

COMMUNE_PROGRAMME = "Vidéoprotection, phase 2"
#: Opération, libellé de sa ligne d'investissement
COMMUNE_OPERATIONS = (
    ("Caméras du centre-ville", "Caméras et mâts"),
    ("Centre de supervision", "Murs d'images et postes d'opérateurs"),
)
COMMUNE_SUPPLIER = "Vigie Sécurité"
CARRY_REASON = "Retard de livraison des mâts, marché prolongé"
COMMUNE_AP_KEEPER = "Sophie Garnier"
ORVANE_PROGRAMMES = ("Autonomie numérique", "Digital autonomy")


def _named(session: Session, tenant: Tenant, name: str) -> Project | None:
    return session.scalar(
        select(Project).where(Project.tenant_id == tenant.id, Project.name == name)
    )


def _has_ap(session: Session, project: Project) -> bool:
    return (
        session.scalar(
            select(ProgramAuthorisation.id).where(ProgramAuthorisation.project_id == project.id)
        )
        is not None
    )


def _operation_figures(session: Session, project: Project, label: str, today: date, n: int):
    """Une ligne, une commande et une facture payée aux montants affichés par l'opération."""
    if session.scalar(select(BudgetLine.id).where(BudgetLine.project_id == project.id).limit(1)):
        return
    planned = float(project.budget_planned or 0)
    committed = float(project.budget_committed or 0)
    spent = float(project.budget_spent or 0)
    if not planned:
        return
    year = today.year
    line = BudgetLine(
        tenant_id=project.tenant_id,
        project_id=project.id,
        section=BudgetSection.investment,
        fiscal_year=year,
        label=label,
        amount=planned,
        created_by=project.manager or "Démonstration",
    )
    session.add(line)
    session.flush()
    if committed:
        supplier = session.scalar(
            select(Company).where(
                Company.tenant_id == project.tenant_id, Company.name == COMMUNE_SUPPLIER
            )
        )
        ordered = max(date(year, 1, 5), today - timedelta(days=120))
        order = PurchaseOrder(
            tenant_id=project.tenant_id,
            project_id=project.id,
            budget_line_id=line.id,
            company_id=supplier.id if supplier else None,
            number=f"BC-{year}-VP{n}",
            label=label,
            amount=committed,
            ordered_on=ordered,
            fiscal_year=year,
            created_by=project.manager or "Démonstration",
        )
        session.add(order)
        session.flush()
        if spent:
            billed = max(ordered, today - timedelta(days=60))
            session.add(
                Invoice(
                    tenant_id=project.tenant_id,
                    order_id=order.id,
                    number=f"F-{year}-VP{n}",
                    amount=spent,
                    invoice_date=billed,
                    paid_on=min(today, billed + timedelta(days=20)),
                    created_by=project.manager or "Démonstration",
                )
            )
            session.flush()
    recompute(session, project)


def _authorise(
    session, programme, reference, amount, voted_on, credits, by
) -> ProgramAuthorisation:
    ap = ProgramAuthorisation(
        tenant_id=programme.tenant_id,
        project_id=programme.id,
        reference=reference,
        amount=amount,
        voted_on=voted_on,
        updated_by=by,
    )
    ap.credits = [
        PaymentCredit(tenant_id=programme.tenant_id, fiscal_year=y, amount=a) for y, a in credits
    ]
    session.add(ap)
    session.flush()
    return ap


def seed_commune_ap(session: Session, tenant: Tenant | None, today: date) -> bool:
    if tenant is None:
        return False
    programme = _named(session, tenant, COMMUNE_PROGRAMME)
    if programme is None or _has_ap(session, programme):
        return False
    for n, (name, label) in enumerate(COMMUNE_OPERATIONS, start=1):
        op = _named(session, tenant, name)
        if op is not None and op.parent_id == programme.id:
            _operation_figures(session, op, label, today, n)
    total = round(sum(float(c.budget_planned or 0) for c in programme.children), -3) or 420_000.0
    year = today.year
    # Échelonnement : 45 % l'exercice en cours, 35 % le suivant, le reste le troisième
    first, second = round(total * 0.45, -3), round(total * 0.35, -3)
    # La DSI, administratrice, tient l'AP : le report porte le nom d'une personne qui le peut
    by = COMMUNE_AP_KEEPER
    ap = _authorise(
        session,
        programme,
        f"AP-{year}-07",
        total,
        min(today, date(year, 2, 12)),
        [(year, first), (year + 1, second), (year + 2, total - first - second)],
        by,
    )
    session.add(
        CreditCarryover(
            tenant_id=tenant.id,
            authorisation_id=ap.id,
            from_year=year,
            to_year=year + 1,
            amount=round(total * 0.05, -3),
            reason=CARRY_REASON,
            created_by=by,
        )
    )
    session.flush()
    return True


def seed_orvane_envelope(session: Session, tenant: Tenant | None, today: date) -> bool:
    if tenant is None:
        return False
    programme = next(
        (p for name in ORVANE_PROGRAMMES if (p := _named(session, tenant, name)) is not None), None
    )
    if programme is None or _has_ap(session, programme) or not programme.children:
        return False
    by_year: dict[int, float] = defaultdict(float)
    for line in session.scalars(
        select(BudgetLine).where(
            BudgetLine.project_id.in_([c.id for c in programme.children]),
            BudgetLine.section == BudgetSection.investment,
        )
    ):
        by_year[line.fiscal_year] += float(line.amount)
    if not by_year:
        return False
    credits = sorted((y, round(a, 2)) for y, a in by_year.items())
    total = round(sum(a for _, a in credits), 2)
    _authorise(
        session,
        programme,
        f"ENV-AUTO-{today.year}",
        total,
        min(today, date(today.year, 1, 20)),
        credits,
        programme.manager or "Démonstration",
    )
    return True


def seed_ap(session: Session, today: date) -> bool:
    """Les organisations de la démonstration qui existent ; vrai si quelque chose a été ajouté."""
    from demo import seed, seed_company, seed_company_en

    done = False
    for name, fn in (
        (seed.DEMO_NAME, seed_commune_ap),
        (seed_company.NAME, seed_orvane_envelope),
        (seed_company_en.NAME, seed_orvane_envelope),
    ):
        tenant = session.scalar(select(Tenant).where(Tenant.name == name, Tenant.is_demo))
        done = fn(session, tenant, today) or done
    return done
