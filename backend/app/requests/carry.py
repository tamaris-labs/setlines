"""Ce que le projet né d'une demande en reprend (0.1.12, N42 ; sorti de `lineup.py` en 1.0.2) :
pièces jointes et décision. Quand l'organisation a choisi son stockage (1.0.2), le dossier du
projet est créé chez la source et les pièces y sont copiées, sous « Demande »."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select

from app.collaboration.storage import REQUEST, prepare, to_source
from app.core.auth import Context
from app.models import Attachment, Comment, Request


def carry_over(ctx: Context, settings, r: Request, project) -> None:
    """Le projet créé reprend ce que la demande portait : ses pièces jointes, copiées dans le
    projet (la purge de l'une n'emporte pas l'autre), et la décision, posée dans ses échanges.
    Le projet n'est pas « vide » pour qui l'a demandé."""
    # Dossier du projet chez la source, avant d'y copier les pièces (1.0.2)
    prepare(ctx, settings, project)
    root = Path(settings.storage_dir)
    sources = ctx.session.scalars(
        select(Attachment).where(
            Attachment.tenant_id == ctx.tenant.id,
            Attachment.target_type == "request",
            Attachment.target_id == r.id,
            Attachment.deleted_at.is_(None),
            Attachment.purged_at.is_(None),
        )
    )
    for old in sources:
        source = root / old.storage_key
        if not old.storage_key or not source.is_file():
            continue
        data = source.read_bytes()
        # Copiée dans « Demande » du dossier du projet, au nom de qui crée le projet ; sans
        # dossier, ou si la source refuse, elle reste dans Setlines
        try:
            if to_source(ctx, settings, project, REQUEST, old.filename, data) is not None:
                continue
        except HTTPException:
            pass
        ext = Path(old.filename).suffix.lower()
        key = f"attachments/{ctx.tenant.id}/{uuid.uuid4()}{ext}"
        target = root / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        ctx.session.add(
            Attachment(
                tenant_id=ctx.tenant.id,
                project_id=project.id,
                target_type="project",
                target_id=project.id,
                filename=old.filename,
                content_type=old.content_type,
                size=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
                storage_key=key,
                user_id=old.user_id,
                author=old.author,
                scanned_at=old.scanned_at,
                version=1,
            )
        )
    if r.decision_note:
        ctx.session.add(
            Comment(
                tenant_id=ctx.tenant.id,
                project_id=project.id,
                target_type="project",
                target_id=project.id,
                user_id=ctx.user.id,
                author=ctx.user.name,
                body=f"Décision sur la demande {r.code} : {r.decision_note}",
            )
        )
