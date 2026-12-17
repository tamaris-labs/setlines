"""Décisions d'un comité (0.5.2, P26 ; règle unique en 0.5.3) : une décision saisie, en
séance comme dans le bloc « Décisions prises », entre aussitôt au registre du projet, datée du
jour de la saisie ; « Marquer comme tenu » ne fait que clore le comité. Le registre ne s'efface
pas : une décision se corrige en la remplaçant."""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import select

from app.core.auth import Context, Ctx
from app.governance.committee import (
    CommitteeOut,
    Taken,
    TakenIn,
    _get,
    _require_change,
    _require_prepare,
    committee_out,
    router,
)
from app.models import Committee, Project


def taken(ctx: Context, row: Committee) -> list[Taken]:
    """Décisions du comité inscrites aux registres des projets que la personne lit."""
    from app.models import Decision

    out = []
    for d in ctx.session.scalars(
        select(Decision)
        .where(Decision.tenant_id == ctx.tenant.id, Decision.committee_id == row.id)
        .order_by(Decision.created_at)
    ):
        access = ctx.access(d.project_id)
        if d.replaced or not access.can_read or access.vendor_view:  # remplacée : la nouvelle
            continue
        project = ctx.session.get_one(Project, d.project_id)
        out.append(
            Taken(
                id=d.id,
                code=d.code,
                project_id=d.project_id,
                project=project.name,
                project_code=project.code,
                text=d.text,
                author=d.author,
                decided_on=d.decided_on,
            )
        )
    return out


def record_decisions(
    ctx: Context,
    row: Committee,
    decisions: list[TakenIn],
    decided_on: date | None = None,
    open_only: bool = False,
) -> None:
    """Inscrit chaque décision au registre de son projet : un projet du comité, que la personne
    fait avancer (N5). Le registre ne se modifie pas ensuite : une décision se remplace."""
    from app.models import Decision

    if open_only and row.closed_at is not None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, CLOSED)
    listed = {str(i) for i in row.project_ids or []}
    for d in decisions:
        if str(d.project_id) not in listed or not ctx.access(d.project_id).can_edit:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Une décision s'inscrit au registre d'un projet du comité que vous faites avancer",
            )
    for d in decisions:
        replaced = _replaced(ctx, row, d) if d.replaces_id else None
        ctx.session.add(
            Decision(
                tenant_id=ctx.tenant.id,
                project_id=d.project_id,
                committee_id=row.id,
                text=d.text.strip(),
                decided_on=decided_on or row.held_on,
                replaces_id=replaced.id if replaced else None,
                author=ctx.user.name,
            )
        )
        if replaced:
            replaced.replaced = True


CLOSED = "Ce comité est tenu : une décision s'inscrit désormais au registre du projet"


def _replaced(ctx: Context, row: Committee, d: TakenIn):
    """La décision du comité que celle-ci remplace : du même comité et du même projet."""
    from app.models import Decision

    old = ctx.session.get(Decision, d.replaces_id)
    if old is None or old.committee_id != row.id or old.project_id != d.project_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Décision à remplacer introuvable")
    if old.replaced:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette décision est déjà remplacée")
    return old


@router.post("/{committee_id}/decisions", response_model=CommitteeOut)
def decide_in_session(committee_id: uuid.UUID, body: TakenIn, ctx: Ctx) -> CommitteeOut:
    """Décision notée en séance (0.5.2, P26) : elle entre aussitôt au registre du projet, datée du
    jour de la saisie ; qui tient le comité (`can_change`, donc pilote) et fait avancer le projet.
    Un comité tenu ne la prend plus. `replaces_id` corrige une décision du comité."""
    _require_prepare(ctx)
    if not body.text.strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "La décision est vide")
    row = _get(ctx, committee_id)
    _require_change(ctx, row)
    access = ctx.access(body.project_id)
    if not access.can_read or access.vendor_view:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Projet introuvable")
    if row.closed_at is not None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, CLOSED)
    # Le jour de la saisie, la date réelle (décision du propriétaire du 28/11, question 2)
    record_decisions(ctx, row, [body], decided_on=ctx.today)
    # Le journal garde le geste, jamais le texte de la décision
    ctx.log(
        "committee",
        f"Décision inscrite en séance : {row.title}",
        project=ctx.session.get(Project, body.project_id),
    )
    ctx.session.flush()
    out = committee_out(ctx, row)
    ctx.session.flush()
    return out
