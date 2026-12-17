"""Rattacher un projet existant à un programme (0.6.9, decoupage-0.6.md § 12.44), ou à un
projet qui devient alors programme (0.8.2) ; transformer un projet en programme (0.8.2).

Droits des deux côtés : modifier le projet rattaché, lire le programme d'arrivée. Le projet prend
le portefeuille du programme (ses sous-projets aussi) et quitte le classement s'il était de
premier niveau. Un programme qui perd son dernier enfant reste un programme (0.8.2 : un programme
se crée vide). Un projet qui a déjà son propre travail (planning, budget, avancement) ne devient
pas programme : ses sous-projets seuls feraient sa synthèse. Pas de sous-programme sous un
programme à l'Agile à l'échelle : un seul niveau d'équipes (§ 12.34).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app.core.auth import Context, Ctx
from app.core.concurrency import lock_ranking
from app.core.refusals import Refusal
from app.models import Feature, Project, ProjectKind, Story
from app.portfolio.link_loops import would_loop
from app.projects.create import own_work
from app.projects.projects import detail, log, project_for
from app.schemas import ProjectDetail

router = APIRouter(prefix="/api", tags=["projects"])


class AttachIn(BaseModel):
    program_id: uuid.UUID


class AttachOption(BaseModel):
    """Un programme d'arrivée possible, ou un projet qui le deviendra (`becomes_programme`)."""

    id: uuid.UUID
    name: str
    becomes_programme: bool = False


def _descendants(project: Project) -> list[Project]:
    out, todo = [], list(project.children)
    while todo:
        child = todo.pop()
        out.append(child)
        todo.extend(child.children)
    return out


def programme_refusal(ctx: Context, project: Project) -> Refusal | None:
    """Pourquoi `project` ne devient pas un programme ; None s'il le peut."""
    if project.kind == ProjectKind.program:
        return Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "programme.already",
            "« {name} » est déjà un programme",
            {"name": project.name},
        )
    if project.archived_at is not None or ctx.access(project.id).closed:
        return Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "programme.project_closed",
            "« {name} » est terminé, arrêté ou archivé : il ne devient pas un programme",
            {"name": project.name},
        )
    parent = ctx.session.get(Project, project.parent_id) if project.parent_id else None
    if parent is not None and parent.agile_scale:
        return Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "programme.scaled_team",
            "« {name} » est une équipe d'un programme Agile à l'échelle : il ne devient pas "
            "un programme",
            {"name": project.name},
        )
    if own_work(project):
        return Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "programme.project_has_work",
            "« {name} » a déjà son planning, son budget ou son avancement : un programme ne "
            "fait sa synthèse que de ses sous-projets. Rattachez-le plutôt à un programme.",
            {"name": project.name},
        )
    return None


def refusal(ctx: Context, project: Project, programme: Project) -> str | None:
    """Pourquoi `project` ne se rattache pas à `programme` ; None s'il le peut. `programme` peut
    être un projet : il deviendra programme, s'il le peut."""
    if programme.id == project.id or programme in _descendants(project):
        return f"« {project.name} » ne se rattache ni à lui-même ni à l'un de ses sous-projets"
    if programme.id == project.parent_id:
        return f"« {project.name} » est déjà rattaché à « {programme.name} »"
    if programme.kind != ProjectKind.program:
        becomes = programme_refusal(ctx, programme)
        if becomes is not None:
            return str(becomes.detail)
    if programme.archived_at is not None:
        return f"« {programme.name} » est archivé : on n'y rattache plus de projet"
    if ctx.access(programme.id).closed:
        return f"« {programme.name} » est terminé ou arrêté : on n'y rattache plus de projet"
    grand = ctx.session.get(Project, programme.parent_id) if programme.parent_id else None
    if grand is not None and grand.agile_scale:
        return (
            f"« {programme.name} » est une équipe d'un programme Agile à l'échelle : on ne "
            "rattache rien dessous"
        )
    if programme.agile_scale and project.children:
        return (
            f"« {programme.name} » est à l'Agile à l'échelle, avec un seul niveau d'équipes : "
            f"« {project.name} », qui a ses sous-projets, n'y devient pas un sous-programme"
        )
    return None


@router.get("/projects/{project_id}/attach/options", response_model=list[AttachOption])
def attach_options(project_id: uuid.UUID, ctx: Ctx) -> list[AttachOption]:
    """Les programmes que la personne lit et auxquels ce projet peut se rattacher, puis les
    projets qu'elle modifie et qui peuvent devenir son programme (0.8.2)."""
    project, _ = project_for(ctx, project_id, "edit")
    # Tâches préchargées : `own_work` les lit pour chaque projet candidat (pas de N+1)
    candidates = ctx.session.scalars(
        select(Project)
        .where(Project.tenant_id == ctx.tenant.id, Project.archived_at.is_(None))
        .options(selectinload(Project.tasks))
        .order_by(Project.name)
    )
    out: list[AttachOption] = []
    for p in candidates:
        becomes = p.kind != ProjectKind.program
        access = ctx.access(p.id)
        if not (access.can_edit if becomes else access.can_read):
            continue
        if refusal(ctx, project, p) is None:
            out.append(AttachOption(id=p.id, name=p.name, becomes_programme=becomes))
    # Les programmes d'abord, puis les projets qui le deviendraient
    return sorted(out, key=lambda o: o.becomes_programme)


@router.get("/projects/{project_id}/attachable", response_model=list[AttachOption])
def attachable(project_id: uuid.UUID, ctx: Ctx) -> list[AttachOption]:
    """« + » d'un programme (0.8.2) : les projets que la personne modifie et qui peuvent s'y
    rattacher. Le programme se lit ; s'il est encore un projet, il se modifie."""
    programme, access = project_for(ctx, project_id, "read")
    if programme.kind != ProjectKind.program and not access.can_edit:
        project_for(ctx, project_id, "edit")
    projects = ctx.session.scalars(
        select(Project)
        .where(Project.tenant_id == ctx.tenant.id, Project.archived_at.is_(None))
        .options(selectinload(Project.children))
        .order_by(Project.name)
    )
    return [
        AttachOption(id=p.id, name=p.name, becomes_programme=False)
        for p in projects
        if ctx.access(p.id).can_edit and refusal(ctx, p, programme) is None
    ]


@router.post("/projects/{project_id}/programme", response_model=ProjectDetail)
def make_programme(project_id: uuid.UUID, ctx: Ctx) -> ProjectDetail:
    """Transformer un projet en programme (0.8.2) : il garde son nom, ses dates, son équipe et
    son portefeuille, et accueille ensuite ses sous-projets. Refusé s'il a son propre travail."""
    project, _ = project_for(ctx, project_id, "edit")
    reason = programme_refusal(ctx, project)
    if reason is not None:
        raise reason
    _become_programme(ctx, project)
    ctx.session.flush()
    ctx.reset()
    return detail(ctx, project)


def _become_programme(ctx: Context, project: Project) -> None:
    project.kind = ProjectKind.program
    log(ctx, project, "programme", "Transformé en programme")


@router.post("/projects/{project_id}/attach", response_model=ProjectDetail)
def attach(project_id: uuid.UUID, body: AttachIn, ctx: Ctx) -> ProjectDetail:
    session = ctx.session
    project, _ = project_for(ctx, project_id, "edit")
    programme, _ = project_for(ctx, body.program_id, "read")
    becomes = programme.kind != ProjectKind.program
    if becomes:  # un projet qui deviendra programme se modifie : droit vérifié avant les motifs
        project_for(ctx, programme.id, "edit")
    reason = refusal(ctx, project, programme)
    if reason:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, reason)
    if would_loop(session, ctx.tenant.id, attach=(project.id, programme.id)):
        # 1.2.0, option C : les dépendances du programme feraient attendre au projet sa propre fin
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "project_attach.loop",
            "Rattaché à « {name} », ce projet attendrait sa propre fin par les dépendances "
            "entre projets : ce serait une boucle",
            {"name": programme.name},
        )
    if becomes:
        # Rattaché à un projet : celui-ci devient programme (avertissement à l'écran avant)
        _become_programme(ctx, programme)

    before = session.get(Project, project.parent_id) if project.parent_id else None
    if before is None:
        # Sort du classement des projets de premier niveau ; les autres se renumérotent
        lock_ranking(session, ctx.tenant.id)
        ranked = session.scalars(
            select(Project)
            .where(
                Project.tenant_id == ctx.tenant.id,
                Project.parent_id.is_(None),
                Project.id != project.id,
                Project.rank.is_not(None),
            )
            .order_by(Project.rank, Project.name)
        ).all()
        for position, item in enumerate(ranked, start=1):
            item.rank = position
        project.rank = None
    else:
        before.children.remove(project)
        if before.agile_scale:
            # Une équipe quitte le programme : ses stories lâchent les features de celui-ci
            session.execute(
                update(Story)
                .where(
                    Story.project_id == project.id,
                    Story.feature_id.in_(select(Feature.id).where(Feature.project_id == before.id)),
                )
                .values(feature_id=None)
                .execution_options(synchronize_session=False)
            )
    programme.children.append(project)
    if project.kind == ProjectKind.project:
        project.kind = ProjectKind.subproject
    for item in [project, *_descendants(project)]:
        item.portfolio_id = programme.portfolio_id

    log(
        ctx,
        project,
        "attach",
        f"Rattaché au programme « {programme.name} »",
        {"parent": before.name if before else None},
        {"parent": programme.name},
    )
    log(ctx, programme, "attach", f"« {project.name} » rattaché au programme")
    if before is not None:
        # Sans enfant, il reste un programme (0.8.2) : il en accueillera d'autres
        log(ctx, before, "attach", f"« {project.name} » rattaché à « {programme.name} »")
    session.flush()
    ctx.reset()  # la situation du projet a changé : visibilité et rôles hérités du programme
    return detail(ctx, project)
