"""Modèles de planning de l'organisation (0.3.1, A3) : enregistrer un projet comme modèle.

Qui peut modifier le planning d'un projet l'enregistre comme modèle ; tous les membres de
l'organisation le retrouvent à la création d'un projet et dans l'onglet Planning, à côté des
modèles standard (identifiant « org: » suivi de celui du modèle). Le modèle ne garde que les
noms, les types, les durées en jours ouvrés, les jalons et les liens : ni personne, ni montant,
ni avancement. Il se supprime par son auteur ou par l'administration.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.auth import Context, Ctx
from app.core.holidays import WorkCalendar, work_calendar
from app.models import Project, TaskKind, Visibility
from app.planning.models import PlanTemplate
from app.projects.projects import log, project_for

router = APIRouter(tags=["planning"])

MAX_TEMPLATES = 100
MAX_ITEMS = 2000


class PlanTemplateIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=300)


class PlanTemplateOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    method: str
    #: Durée du projet d'origine, en semaines
    weeks: int
    tasks: int
    milestones: int
    author: str | None
    created_at: datetime
    #: La personne peut le supprimer (son auteur, ou l'administration)
    can_delete: bool


def _out(ctx: Context, row: PlanTemplate) -> PlanTemplateOut:
    items = row.items or []
    mine = row.user_id is not None and row.user_id == ctx.user.id
    return PlanTemplateOut(
        id=row.id,
        name=row.name,
        description=row.description,
        method=row.method,
        weeks=max(1, -(-int(row.span_days or 1) // 7)),
        tasks=sum(1 for i in items if i.get("kind") == "task"),
        milestones=sum(1 for i in items if i.get("kind") == "milestone"),
        author=row.author,
        created_at=row.created_at,
        can_delete=mine or ctx.actor.is_admin,
    )


def saved_templates(ctx: Context) -> list[PlanTemplate]:
    """Les modèles de l'organisation, pour les membres seulement."""
    if not ctx.actor.is_member:
        return []
    return list(
        ctx.session.scalars(
            select(PlanTemplate)
            .where(PlanTemplate.tenant_id == ctx.tenant.id)
            .order_by(PlanTemplate.name)
        )
    )


def saved_template(ctx: Context, template_id: str) -> PlanTemplate | None:
    """Le modèle d'identifiant « org:… » de l'organisation, ou rien (inconnu, autre organisation,
    ou personne sans compte membre)."""
    try:
        key = uuid.UUID(template_id.removeprefix("org:"))
    except ValueError:
        return None
    row = ctx.session.get(PlanTemplate, key)
    if row is None or row.tenant_id != ctx.tenant.id or not ctx.actor.is_member:
        return None
    return row


def capture(project: Project, calendar: WorkCalendar) -> tuple[list[dict], int]:
    """Le planning du projet en éléments relatifs à son début, en jours ouvrés.

    Retourne les éléments et la durée du projet en jours calendaires. Les clés sont des rangs
    (« e0 », « e1 »…) : aucun identifiant du projet d'origine ne survit dans le modèle."""
    tasks = sorted(project.tasks, key=lambda t: (t.sort_order, t.start_date))
    if not tasks:
        return [], 1
    origin = min(t.start_date for t in tasks)
    last = max(t.end_date for t in tasks)
    key_of = {t.id: f"e{i}" for i, t in enumerate(tasks)}
    deps: dict[uuid.UUID, list[list]] = {}
    for dep in project.dependencies:
        if dep.predecessor_id in key_of and dep.successor_id in key_of:
            # Type du lien (0.4.0) en troisième : un modèle plus ancien n'en a pas (fin-début)
            link = [key_of[dep.predecessor_id], dep.lag_days]
            if (dep.link_type or "FS") != "FS":
                link.append(dep.link_type)
            deps.setdefault(dep.successor_id, []).append(link)
    items = []
    for task in tasks:
        before = calendar.count(origin, task.start_date) - (
            1 if calendar.is_working(task.start_date) else 0
        )
        item = {
            "key": key_of[task.id],
            "kind": task.kind.value,
            "name": task.name,
            "parent": key_of.get(task.parent_id) if task.parent_id else None,
            "start": max(0, before),
            "length": 0
            if task.kind == TaskKind.milestone
            else calendar.working_length(task.start_date, task.end_date),
            "vendor": bool(task.vendor),
            "milestone_kind": task.milestone_kind.value if task.milestone_kind else None,
            "deps": deps.get(task.id, []),
        }
        items.append(item)
    return items, (last - origin).days + 1


@router.get("/plan-templates", response_model=list[PlanTemplateOut])
def list_plan_templates(ctx: Ctx) -> list[PlanTemplateOut]:
    return [_out(ctx, row) for row in saved_templates(ctx)]


@router.post(
    "/projects/{project_id}/plan-template",
    response_model=PlanTemplateOut,
    status_code=status.HTTP_201_CREATED,
)
def save_plan_template(project_id: uuid.UUID, body: PlanTemplateIn, ctx: Ctx) -> PlanTemplateOut:
    """Enregistre le planning du projet comme modèle de l'organisation."""
    project, _ = project_for(ctx, project_id, "edit")
    if not ctx.actor.is_member:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Réservé aux membres de l'organisation")
    # Un modèle se lit par tous les membres : publier celui d'un projet restreint est un choix que
    # l'écran annonce ; un projet confidentiel, que les pilotes eux-mêmes ne voient pas, n'en
    # devient jamais un (vérification 0.3.1)
    if ctx.directory.place(project.id).visibility == Visibility.confidential:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Un projet confidentiel ne devient pas un modèle",
        )
    if not any(t.kind == TaskKind.task for t in project.tasks):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Ce projet n'a pas encore de planning détaillé"
        )
    if len(project.tasks) > MAX_ITEMS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Planning trop gros pour devenir un modèle"
        )
    name = body.name.strip()
    count = ctx.session.scalar(
        select(func.count(PlanTemplate.id)).where(PlanTemplate.tenant_id == ctx.tenant.id)
    )
    if (count or 0) >= MAX_TEMPLATES:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Trop de modèles : supprimez-en d'abord"
        )
    taken = ctx.session.scalar(
        select(PlanTemplate.id).where(
            PlanTemplate.tenant_id == ctx.tenant.id, func.lower(PlanTemplate.name) == name.lower()
        )
    )
    if taken:
        raise HTTPException(status.HTTP_409_CONFLICT, "Un modèle porte déjà ce nom")
    items, span = capture(project, work_calendar(ctx.tenant))
    row = PlanTemplate(
        tenant_id=ctx.tenant.id,
        name=name,
        description=(body.description or "").strip() or None,
        method=getattr(project.method, "value", project.method) or "waterfall",
        span_days=span,
        items=items,
        author=ctx.user.name,
        user_id=ctx.user.id,
    )
    ctx.session.add(row)
    ctx.session.flush()
    log(ctx, project, "plan", f"Planning enregistré comme modèle « {name} »")
    return _out(ctx, row)


@router.delete("/plan-templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_plan_template(template_id: uuid.UUID, ctx: Ctx) -> None:
    """Supprime un modèle de l'organisation : son auteur ou l'administration. Les projets déjà
    créés avec lui ne changent pas."""
    row = ctx.session.get(PlanTemplate, template_id)
    if row is None or row.tenant_id != ctx.tenant.id or not ctx.actor.is_member:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Modèle introuvable")
    if not (ctx.actor.is_admin or (row.user_id is not None and row.user_id == ctx.user.id)):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Seul son auteur ou l'administration supprime ce modèle"
        )
    name = row.name
    ctx.session.delete(row)
    ctx.log("settings", f"Modèle de planning supprimé : « {name} »")
    ctx.session.flush()
