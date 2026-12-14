"""Étiquettes de l'organisation (lot CH) : posées sur les tâches, cartes et stories.

Une liste par organisation. Tout membre la lit (pour afficher et filtrer) ; la créer, la
renommer, la supprimer est réservé aux responsables (responsable de projet, pilote,
administrateur). Supprimer une étiquette la retire des tâches et stories qui la portaient.

Une personne extérieure (invité, prestataire) ne lit que les étiquettes posées sur ce qu'elle
voit (1.0.4, vérification des profils 0.9.3) : un prestataire, celles des tâches confiées à son
entreprise ; jamais le catalogue de l'organisation.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.auth import Context, Ctx
from app.core.refusals import Refusal
from app.models import Label, Role, Story, Task

router = APIRouter(prefix="/api/labels", tags=["étiquettes"])

TONES = ("neutral", "accent", "calm", "swell", "rough")
MAX = 60


class LabelOut(BaseModel):
    id: uuid.UUID
    name: str
    tone: str


class LabelsOut(BaseModel):
    labels: list[LabelOut]
    can_manage: bool


class LabelIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    tone: str = Field(default="neutral", pattern="^(neutral|accent|calm|swell|rough)$")


class LabelPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    tone: str | None = Field(default=None, pattern="^(neutral|accent|calm|swell|rough)$")


def can_manage(ctx: Context) -> bool:
    return ctx.actor.is_member and any(
        g.role in (Role.manager, Role.pilot, Role.admin) for g in ctx.actor.grants
    )


def _seen(ctx: Context) -> set[str]:
    """Étiquettes posées sur les tâches et stories qu'une personne extérieure voit."""
    seen: set[str] = set()
    for pid in ctx.directory.projects:
        access = ctx.access(pid)
        if not access.can_read or access.masked:
            continue
        tasks = select(Task.labels).where(Task.tenant_id == ctx.tenant.id, Task.project_id == pid)
        if access.vendor_view:
            # Même filtre que le planning (`shared_with`) : les tâches de son entreprise
            company = ctx.actor.company_id
            if company is None:
                continue
            tasks = tasks.where(Task.company_id == company)
        else:
            stories = select(Story.labels).where(
                Story.tenant_id == ctx.tenant.id, Story.project_id == pid
            )
            for labels in ctx.session.scalars(stories):
                seen.update(labels or [])
        for labels in ctx.session.scalars(tasks):
            seen.update(labels or [])
    return seen


def _out(ctx: Context) -> LabelsOut:
    rows = list(
        ctx.session.scalars(
            select(Label).where(Label.tenant_id == ctx.tenant.id).order_by(func.lower(Label.name))
        )
    )
    if not ctx.actor.is_member:
        seen = _seen(ctx)
        rows = [r for r in rows if str(r.id) in seen]
    return LabelsOut(
        labels=[LabelOut(id=r.id, name=r.name, tone=r.tone) for r in rows],
        can_manage=can_manage(ctx),
    )


def _manager(ctx: Context) -> None:
    if not can_manage(ctx):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Les étiquettes sont gérées par les responsables"
        )


def _same_name(ctx: Context, name: str, other: uuid.UUID | None = None) -> None:
    q = select(Label).where(
        Label.tenant_id == ctx.tenant.id, func.lower(Label.name) == name.lower()
    )
    found = ctx.session.scalar(q)
    if found is not None and found.id != other:
        raise Refusal(
            status.HTTP_409_CONFLICT,
            "label.exists",
            "L'étiquette « {name} » existe déjà",
            {"name": name},
        )


def valid_ids(ctx: Context, ids: list[uuid.UUID]) -> list[str]:
    """Identifiants d'étiquettes de l'organisation, dédoublonnés ; refuse les inconnus."""
    wanted = list(dict.fromkeys(ids))
    if not wanted:
        return []
    known = set(
        ctx.session.scalars(
            select(Label.id).where(Label.tenant_id == ctx.tenant.id, Label.id.in_(wanted))
        )
    )
    if len(known) != len(wanted):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Étiquette inconnue")
    return [str(i) for i in wanted]


@router.get("", response_model=LabelsOut)
def list_labels(ctx: Ctx) -> LabelsOut:
    return _out(ctx)


@router.post("", response_model=LabelsOut, status_code=201)
def create_label(body: LabelIn, ctx: Ctx) -> LabelsOut:
    _manager(ctx)
    name = body.name.strip()
    _same_name(ctx, name)
    count = ctx.session.scalar(
        select(func.count()).select_from(Label).where(Label.tenant_id == ctx.tenant.id)
    )
    if count >= MAX:
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "label.too_many",
            "{max} étiquettes au plus",
            {"max": MAX},
        )
    ctx.session.add(Label(tenant_id=ctx.tenant.id, name=name, tone=body.tone))
    ctx.log("setup", f"Étiquette « {name} » créée")
    ctx.session.flush()
    return _out(ctx)


def _label(ctx: Context, label_id: uuid.UUID) -> Label:
    row = ctx.session.get(Label, label_id)
    if row is None or row.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Étiquette introuvable")
    return row


@router.patch("/{label_id}", response_model=LabelsOut)
def update_label(label_id: uuid.UUID, body: LabelPatch, ctx: Ctx) -> LabelsOut:
    _manager(ctx)
    row = _label(ctx, label_id)
    if body.name:
        _same_name(ctx, body.name.strip(), row.id)
        row.name = body.name.strip()
    if body.tone:
        row.tone = body.tone
    ctx.session.flush()
    return _out(ctx)


@router.delete("/{label_id}", response_model=LabelsOut)
def delete_label(label_id: uuid.UUID, ctx: Ctx) -> LabelsOut:
    _manager(ctx)
    row = _label(ctx, label_id)
    key = str(row.id)
    for model in (Task, Story):
        for item in ctx.session.scalars(select(model).where(model.tenant_id == ctx.tenant.id)):
            if item.labels and key in item.labels:
                item.labels = [x for x in item.labels if x != key]
    ctx.log("setup", f"Étiquette « {row.name} » supprimée")
    ctx.session.delete(row)
    ctx.session.flush()
    return _out(ctx)
