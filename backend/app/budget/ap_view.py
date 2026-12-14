"""Lecture d'une AP ou d'une enveloppe pluriannuelle (0.5.1) : ce que montrent l'onglet Budget,
l'assistant et l'export, selon les droits du moment.

Opération : ses commandes d'investissement. Programme : celles des sous-projets que son AP
couvre (`ap.coverage`) ; un sous-projet confidentiel est compté sans être nommé, un sous-projet
que la personne ne lit pas n'est pas compté et l'écran dit que la lecture est partielle (règle
de la 0.5.0) ; une opération qui a son AP propre est citée si la personne la lit.
"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select

from app.budget import ap as calc
from app.budget.credits import order_committed
from app.budget.models import (
    BudgetLine,
    OrderStatus,
    ProgramAuthorisation,
    PurchaseOrder,
)
from app.core.auth import Context
from app.projects.models import Project, ProjectStatus


def year_facts(orders: list[PurchaseOrder], sections: dict) -> dict[int, dict[str, float]]:
    """Engagé (exercice de la commande), réalisé (date de facture) et mandaté (date de paiement)
    d'investissement, par exercice."""
    out: dict[int, dict[str, float]] = defaultdict(lambda: dict.fromkeys(calc.KEYS, 0.0))
    for o in orders:
        if sections.get(o.budget_line_id) != "investment" or o.status == OrderStatus.cancelled:
            continue
        out[o.fiscal_year or o.ordered_on.year]["committed"] += order_committed(o)
        for i in o.invoices:
            out[i.invoice_date.year]["spent"] += float(i.amount)
            if i.paid_on:
                out[i.paid_on.year]["paid"] += float(i.amount)
    return out


def ap_of(session, project_id) -> ProgramAuthorisation | None:
    return session.scalar(
        select(ProgramAuthorisation).where(ProgramAuthorisation.project_id == project_id)
    )


def _tree(project: Project, owned: set) -> calc.Node:
    return calc.Node(
        id=project.id,
        has_ap=project.id in owned,
        draft=project.status == ProjectStatus.draft,
        children=[_tree(c, owned) for c in project.children],
    )


def covered_orders(
    ctx: Context, programme: Project, everything: bool = False
) -> tuple[list, dict, dict]:
    """Commandes des sous-projets couverts que la personne compte, leurs sections, et ce que
    l'écran dit de la couverture. `everything` : tous les sous-projets couverts, sans égard aux
    droits de lecture, pour contrôler un report ou une révision (rien n'en est montré)."""
    session = ctx.session
    owned = set(
        session.scalars(
            select(ProgramAuthorisation.project_id).where(
                ProgramAuthorisation.tenant_id == ctx.tenant.id
            )
        )
    )
    owned.discard(programme.id)
    root = _tree(programme, owned)
    covered, own = calc.coverage(root, launched=programme.status != ProjectStatus.draft)
    counted, confidential, unread = [], 0, 0
    for n in covered:
        a = ctx.access(n.id)
        if everything:
            counted.append(n.id)
        elif a.masked:
            confidential += 1
            counted.append(n.id)
        elif not a.can_read or a.vendor_view or not a.can_see_amounts:
            unread += 1
        else:
            counted.append(n.id)
    named_own, hidden_own = [], 0
    for n in own:
        a = ctx.access(n.id)
        p = session.get_one(Project, n.id)
        ap = ap_of(session, n.id)
        if ap and a.can_read and not a.masked and not a.vendor_view and a.can_see_amounts:
            named_own.append({"id": str(n.id), "name": p.name, "reference": ap.reference})
        else:
            hidden_own += 1
    orders = (
        list(session.scalars(select(PurchaseOrder).where(PurchaseOrder.project_id.in_(counted))))
        if counted
        else []
    )
    sections = {
        x.id: x.section.value
        for x in session.scalars(select(BudgetLine).where(BudgetLine.project_id.in_(counted)))
    }
    info = {
        "covered": len(covered) - unread,
        "confidential": confidential,
        "unread": unread,
        "own": named_own,
        "own_hidden": hidden_own,
    }
    return orders, sections, info


def paid_by_year(ctx: Context, project: Project) -> dict[int, float]:
    """Mandaté d'investissement par exercice, sur tout ce que l'AP couvre (contrôles)."""
    if project.children:
        orders, sections, _ = covered_orders(ctx, project, everything=True)
    else:
        orders = list(
            ctx.session.scalars(select(PurchaseOrder).where(PurchaseOrder.project_id == project.id))
        )
        sections = {
            x.id: x.section.value
            for x in ctx.session.scalars(
                select(BudgetLine).where(BudgetLine.project_id == project.id)
            )
        }
    return {y: v["paid"] for y, v in year_facts(orders, sections).items()}


def authorisation_out(ctx: Context, project: Project, orders, sections) -> dict | None:
    ap = ap_of(ctx.session, project.id)
    if ap is None:
        return None
    coverage = None
    if project.children:
        orders, sections, coverage = covered_orders(ctx, project)
    carries = [calc.Carry(c.from_year, c.to_year, float(c.amount)) for c in ap.carryovers]
    voted = {c.fiscal_year: float(c.amount) for c in ap.credits}
    out = calc.schedule(float(ap.amount), voted, carries, year_facts(orders, sections))
    return {
        "id": str(ap.id),
        "reference": ap.reference,
        "amount": float(ap.amount),
        "voted_on": ap.voted_on,
        "updated_by": ap.updated_by,
        #: Programme : sous-projets couverts, confidentiels, non lus, AP propres
        "coverage": coverage,
        "carryovers": [
            {
                "id": str(c.id),
                "from_year": c.from_year,
                "to_year": c.to_year,
                "amount": float(c.amount),
                "reason": c.reason,
                "created_by": c.created_by,
                "created_at": c.created_at,
            }
            for c in ap.carryovers
        ],
        **out,
    }
