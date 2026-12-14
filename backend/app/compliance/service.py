"""Conformité des projets (0.5.3, L12) : points applicables, état d'un projet, portes.

Une seule fonction pour chaque porte (`launch_gate`, `closeout_gate`), appelée par la route, par
l'assistant (qui emprunte les routes), par l'arbitrage validé et par l'import en masse : même
contrôle partout. Module coupé (`compliance`) : aucune porte ne joue, rien n'est rendu.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from fastapi import HTTPException, status
from sqlalchemy import select

from app.compliance.gate import GatePoint, GateResult, check
from app.compliance.models import ComplianceItem, ComplianceTemplate, ProjectCompliance
from app.core.auth import Context
from app.core.switches import module_off
from app.models import Project, ProjectStatus, ProjectType

GATE_LABEL = {"launch": "lancement", "closeout": "clôture"}


def enabled(ctx: Context) -> bool:
    return not module_off(ctx.tenant, "compliance")


def digital_types(ctx: Context) -> set[uuid.UUID]:
    return set(
        ctx.session.scalars(
            select(ProjectType.id).where(
                ProjectType.tenant_id == ctx.tenant.id, ProjectType.digital.is_(True)
            )
        )
    )


def active_templates(ctx: Context, gate: str | None = None) -> list[ComplianceTemplate]:
    query = select(ComplianceTemplate).where(
        ComplianceTemplate.tenant_id == ctx.tenant.id, ComplianceTemplate.active.is_(True)
    )
    if gate:
        query = query.where(ComplianceTemplate.gate == gate)
    return list(
        ctx.session.scalars(query.order_by(ComplianceTemplate.position, ComplianceTemplate.name))
    )


def applies(template: ComplianceTemplate, project: Project, digital: set[uuid.UUID]) -> bool:
    """Portée d'une check-list : tous les projets, les types « numérique », ou les types choisis
    (0.9.0). Un projet sans type n'entre que dans les check-lists de tous les projets."""
    if template.scope == "all":
        return True
    if project.type_id is None:
        return False
    if template.scope == "types":
        return project.type_id in template.type_ids
    return project.type_id in digital


def rows_of(ctx: Context, project_ids: Iterable[uuid.UUID]) -> dict[tuple, ProjectCompliance]:
    ids = list(project_ids)
    if not ids:
        return {}
    rows = ctx.session.scalars(
        select(ProjectCompliance).where(
            ProjectCompliance.tenant_id == ctx.tenant.id, ProjectCompliance.project_id.in_(ids)
        )
    )
    return {(r.project_id, r.item_id): r for r in rows}


def points(
    ctx: Context, projects: list[Project], gate: str | None = None, templates=None, digital=None
) -> list[GatePoint]:
    """Points des check-lists actives qui s'appliquent à ces projets, avec leur état."""
    templates = active_templates(ctx, gate) if templates is None else templates
    digital = digital_types(ctx) if digital is None else digital
    rows = rows_of(ctx, [p.id for p in projects])
    out = []
    for project in projects:
        for t in templates:
            if gate and t.gate != gate or not applies(t, project, digital):
                continue
            for item in t.items:
                row = rows.get((project.id, item.id))
                out.append(
                    GatePoint(
                        project.id, project.name, t.name, item.label, item.required,
                        row.state if row else "todo", t.mode,
                    )
                )  # fmt: skip
    return out


def gate_for(ctx: Context, projects: list[Project], gate: str) -> GateResult:
    if not enabled(ctx) or not projects:
        return GateResult()
    return check(points(ctx, projects, gate), len(projects))


def _refuse(result: GateResult, gate: str) -> None:
    lines = result.lines(blocking_only=True)
    what = "Lancement" if gate == "launch" else "Clôture"
    point = "ce point n'est" if len(lines) == 1 else "ces points ne sont"
    raise HTTPException(
        status.HTTP_409_CONFLICT,
        f"{what} impossible tant que {point} pas traités (conformité) : " + " ; ".join(lines),
    )


def launch_gate(ctx: Context, project: Project) -> GateResult:
    """Porte de lancement : le projet et ses sous-projets en préparation, lancés ensemble. Refus
    (409, la liste dite) en mode bloquer ; en mode avertir, les manques sont rendus."""
    targets = [p for p in [project, *project.children] if p.status == ProjectStatus.draft]
    result = gate_for(ctx, targets, "launch")
    if result.blocked:
        _refuse(result, "launch")
    return result


def creation_gate(ctx: Context, project: Project) -> list[GatePoint]:
    """Création directe d'un projet lancé : même porte que le lancement, aucun point coché."""
    result = gate_for(ctx, [project], "launch")
    if result.blocked:
        _refuse(result, "launch")
    return result.missing


def closeout_gate(ctx: Context, project: Project) -> GateResult:
    """Porte de clôture : le passage à « terminé » (fiche, assistant, import en masse)."""
    result = gate_for(ctx, [project], "closeout")
    if result.blocked:
        _refuse(result, "closeout")
    return result


def warned(missing: list[GatePoint]) -> str:
    """Ce que le journal garde d'un geste fait malgré des manques (mode avertir)."""
    n = len(missing)
    if not n:
        return ""
    s = "s" if n > 1 else ""
    return f" avec {n} point{s} de conformité manquant{s}"


def item_of(ctx: Context, item_id: uuid.UUID) -> ComplianceItem:
    item = ctx.session.get(ComplianceItem, item_id)
    if item is None or item.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Point de conformité introuvable")
    template = ctx.session.get(ComplianceTemplate, item.template_id)
    if template is None or template.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Point de conformité introuvable")
    return item


def import_refusal(ctx: Context, name: str, target: ProjectStatus | None) -> str | None:
    """Import en masse (0.5.3) : un projet importé déjà lancé passe la porte de lancement, un
    projet importé terminé aussi celle de clôture. Il n'a encore aucun point coché : seules les
    check-lists de tous les projets jouent (un projet importé n'a pas de type)."""
    if target in (None, ProjectStatus.draft, ProjectStatus.stopped) or not enabled(ctx):
        return None
    draft = Project(id=uuid.uuid4(), name=name, type_id=None)
    gates = ["launch", "closeout"] if target == ProjectStatus.done else ["launch"]
    for gate in gates:
        result = check(points(ctx, [draft], gate))
        if result.blocked:
            what = "lancement" if gate == "launch" else "clôture"
            return f"Conformité : {what} bloqué ({' ; '.join(result.lines(blocking_only=True))})"
    return None
