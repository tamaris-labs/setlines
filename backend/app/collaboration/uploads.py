"""Contrôles communs d'un dépôt de fichier (lot CL ; 1.0.2) : nom réduit à un segment, type,
plafond, quota, macros, antivirus ; puis écriture au stockage de Setlines (`store`), ou contenu
rendu pour un dépôt chez le stockage de l'entreprise (`checked`)."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import UploadFile, status

from app.collaboration.discussion import EXTENSIONS, safe_name
from app.core.auth import Context
from app.core.refusals import Refusal, invalid, too_large
from app.models import Project


def store(
    ctx: Context,
    settings,
    upload: UploadFile,
    project: Project | None = None,
    author: str | None = None,
    user_id: uuid.UUID | None = None,
) -> tuple[str, bytes, str, bool]:
    """Contrôles communs d'un dépôt (type, taille, quota, antivirus si l'organisation l'a
    activé), puis écriture au stockage. Le dernier élément dit si le fichier a été analysé."""
    name, data, scanned = checked(ctx, settings, upload, project, author, user_id)
    ext = Path(name).suffix.lower()
    key = f"attachments/{ctx.tenant.id}/{uuid.uuid4()}{ext}"
    path = Path(settings.storage_dir) / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return name, data, key, scanned


def checked(
    ctx: Context,
    settings,
    upload: UploadFile,
    project: Project | None = None,
    author: str | None = None,
    user_id: uuid.UUID | None = None,
    quota: bool = True,
) -> tuple[str, bytes, bool]:
    """Contrôles d'un dépôt, sans l'écrire : nom réduit à un segment, type, taille (lue au plus
    jusqu'au plafond), quota de l'organisation (sauf dépôt chez la source, 1.0.2), macros,
    antivirus. Rend le nom, le contenu, et si le fichier a été analysé."""
    from app.organisation.antivirus import guard
    from app.platform.quotas import check_storage

    name = safe_name(upload.filename or "")
    ext = Path(name).suffix.lower()
    if ext not in EXTENSIONS:
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "file.type_not_accepted",
            "Type de fichier non accepté ({ext})",
            {"ext": ext or "sans extension"},
        )
    limit = settings.attachment_max_mb * 1024 * 1024
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise too_large(settings.attachment_max_mb)
    if not data:
        raise invalid("Fichier vide")
    if quota:
        check_storage(ctx, len(data))
    from app.organisation.macros import guard as refuse_macros

    refuse_macros(
        ctx.session,
        ctx.tenant,
        data,
        name,
        author or ctx.user.name,
        user_id,
        project.id if project else None,
    )
    scanned = guard(
        ctx.session,
        ctx.tenant,
        settings,
        data,
        name,
        author or ctx.user.name,
        user_id,
        project.id if project else None,
    )
    return name, data, scanned
