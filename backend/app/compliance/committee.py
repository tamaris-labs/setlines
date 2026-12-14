"""Conformité au dossier de comité et sur la diapositive d'ouverture (0.5.3, L12, vue 8).

Une ligne par point obligatoire manquant d'un projet lisible (« AIPD : analyse d'impact… ») et
le compte des projets en manque. Un projet confidentiel est compté sans nom ni point ; un projet
que la personne ne lit pas n'est ni nommé ni compté (plan § 6). Un dossier figé (comité clos) ne
reçoit pas l'état du jour, qui ne serait pas celui de la séance.
"""

from __future__ import annotations

import uuid

from pydantic import BaseModel
from sqlalchemy import select

from app.compliance.gate import CLOSED_STATES
from app.compliance.service import enabled
from app.core.auth import Context
from app.models import Project


class CompliancePointLine(BaseModel):
    template: str
    label: str
    #: Le manque bloque la prochaine porte du projet (check-list en mode bloquer)
    blocking: bool
    gate: str | None = None


class CommitteeCompliance(BaseModel):
    #: Projets du dossier en manque, confidentiels compris (sans nom)
    missing: int
    blocked: int


def annotate(ctx: Context, row, lines: list) -> CommitteeCompliance | None:
    """Remplit `line.compliance` des lignes lisibles et rend le compte du dossier."""
    from app.compliance.routes import NEXT_GATE, project_state

    if row.frozen or not enabled(ctx):
        return None
    ids = [uuid.UUID(str(i)) for i in row.project_ids or []]
    found = {
        p.id: p
        for p in ctx.session.scalars(
            select(Project).where(Project.tenant_id == ctx.tenant.id, Project.id.in_(ids))
        )
    }
    missing = blocked = 0
    any_list = False
    for real, line in zip(ids, lines, strict=False):
        project, a = found.get(real), ctx.access(real)
        if line.hidden or project is None or not (a.can_read or a.masked) or a.vendor_view:
            continue
        state = project_state(ctx, project, with_people=False)
        any_list = any_list or bool(state.checklists)
        if state.health == "ok":
            continue
        missing += 1
        blocked += state.health == "blocked"
        if line.masked:
            continue
        gate = NEXT_GATE.get(project.status)
        line.compliance = [
            CompliancePointLine(
                template=c.name,
                label=p.label,
                blocking=c.mode == "block" and c.gate == gate,
                gate=c.gate,
            )
            for c in state.checklists
            for p in c.points
            if p.required and p.state not in CLOSED_STATES
        ]
    return CommitteeCompliance(missing=missing, blocked=blocked) if any_list else None
