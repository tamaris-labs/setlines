"""Gains financiers des jeux d'essai (0.5.0, lot 7) : la Métropole et le Service numérique
n'en avaient aucun, et leur retour sur investissement restait vide.

Deux gains par organisation, sur ses deux projets lancés au plus gros budget (le choix suit le
jeu, sans dépendre des noms) : un gain prévu, l'autre déjà mesuré, pour que la vue du retour sur
investissement montre les deux.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Benefit, Project, ProjectStatus, Tenant

#: (libellé, gain prévu par an, gain mesuré par an ou rien)
GAINS = (
    ("Licences et maintenance évitées", 42_000, 38_500),
    ("Heures de saisie économisées, valorisées", 26_000, None),
)


def add_gains(session: Session, tenant: Tenant, today: date) -> int:
    """Ajoute les gains si l'organisation n'en a aucun ; renvoie le nombre ajouté."""
    known = session.scalar(
        select(Benefit.id).where(Benefit.tenant_id == tenant.id, Benefit.annual_value.is_not(None))
    )
    if known is not None:
        return 0
    projects = [
        p
        for p in session.scalars(
            select(Project).where(
                Project.tenant_id == tenant.id, Project.status == ProjectStatus.active
            )
        )
        if not p.children
    ]
    projects.sort(key=lambda p: (-float(p.budget_planned or 0), p.name))
    for (label, annual, measured), project in zip(GAINS, projects[:2], strict=False):
        session.add(
            Benefit(
                tenant_id=tenant.id,
                project_id=project.id,
                label=label,
                indicator=label,
                unit="€",
                nature="financial",
                annual_value=annual,
                annual_value_actual=measured,
                measured_on=today - timedelta(days=30) if measured else None,
                value_years=5,
                target_date=today + timedelta(days=365),
                sort_order=90,
            )
        )
    session.flush()
    return min(len(GAINS), len(projects))
