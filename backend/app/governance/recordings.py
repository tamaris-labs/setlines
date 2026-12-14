"""Enregistrement des séances (lot L8 ; transcription et synthèse en L10, cahier des charges 8 ter).

- On enregistre depuis l'application (ordinateur, téléphone) ou on dépose un fichier audio.
- Pas d'enregistrement sans l'accord, tracé, de chaque participant non marqué absent.
- L'audio est écouté par le responsable du projet et les participants de la séance, personne
  d'autre ; il est supprimé selon la durée de conservation de la séance (par défaut, à la
  validation du compte rendu).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from app.collaboration.watch import delete_audio
from app.core.auth import Ctx, SettingsDep
from app.core.refusals import too_large
from app.governance.instances import meeting_for, meeting_out
from app.models import MeetingStatus, Recording
from app.projects.projects import log

router = APIRouter(prefix="/api", tags=["enregistrements"])

EXTENSIONS = {
    "audio/webm": "webm",
    "video/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mpeg": "mp3",
    "audio/mp4": "m4a",
    "audio/x-m4a": "m4a",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
}


@router.post("/meetings/{meeting_id}/recordings", status_code=201)
def upload(
    meeting_id: uuid.UUID, ctx: Ctx, settings: SettingsDep, file: Annotated[UploadFile, File()]
):
    meeting, project, access = meeting_for(ctx, meeting_id, "edit")
    if meeting.status == MeetingStatus.closed:
        raise HTTPException(status.HTTP_409_CONFLICT, "Le compte rendu est validé")
    missing = [p.name for p in meeting.participants if p.present is not False and not p.consent_at]
    if missing:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Accord manquant pour l'enregistrement : " + ", ".join(missing),
        )
    mime = (file.content_type or "").split(";")[0].strip().lower()
    if mime not in EXTENSIONS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Format audio non reconnu (webm, ogg, mp3, m4a, wav)",
        )
    data = file.file.read(settings.recording_max_mb * 1024 * 1024 + 1)
    if len(data) > settings.recording_max_mb * 1024 * 1024:
        raise too_large(settings.recording_max_mb)
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Fichier vide")
    rid = uuid.uuid4()
    key = f"{ctx.tenant.id}/{meeting.id}/{rid}.{EXTENSIONS[mime]}"
    path = Path(settings.storage_dir) / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    consents = [p.name for p in meeting.participants if p.consent_at]
    ctx.session.add(
        Recording(
            id=rid,
            tenant_id=ctx.tenant.id,
            meeting_id=meeting.id,
            storage_key=key,
            filename=(file.filename or f"seance.{EXTENSIONS[mime]}")[:200],
            mime=mime,
            size=len(data),
            consents=consents,
            created_by=ctx.user.name,
        )
    )
    log(
        ctx,
        project,
        "recording",
        f"Enregistrement de « {meeting.title} » ({len(data) // 1024} ko), accord de : "
        + ", ".join(consents or ["—"]),
    )
    ctx.session.flush()
    return meeting_out(ctx, meeting, project, access)


def _recording(ctx, recording_id: uuid.UUID, need: str):
    r = ctx.session.get(Recording, recording_id)
    if r is None or r.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Enregistrement introuvable")
    meeting, project, access = meeting_for(ctx, r.meeting_id)
    participant = any(p.user_id == ctx.user.id for p in meeting.participants)
    if not (access.can_edit or (need == "listen" and participant)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Enregistrement introuvable")
    return r, meeting, project, access


@router.get("/recordings/{recording_id}/audio")
def listen(recording_id: uuid.UUID, ctx: Ctx, settings: SettingsDep):
    r, *_ = _recording(ctx, recording_id, "listen")
    path = Path(settings.storage_dir) / r.storage_key
    if r.deleted_at or not path.exists():
        raise HTTPException(status.HTTP_410_GONE, "L'audio a été supprimé")
    return FileResponse(path, media_type=r.mime, filename=r.filename)


@router.delete("/recordings/{recording_id}")
def remove(recording_id: uuid.UUID, ctx: Ctx, settings: SettingsDep):
    r, meeting, project, access = _recording(ctx, recording_id, "delete")
    if r.deleted_at is None:
        delete_audio(settings, r)
        r.deleted_at = datetime.now(UTC)
        log(ctx, project, "recording", f"Audio de « {meeting.title} » supprimé")
        ctx.session.flush()
    return meeting_out(ctx, meeting, project, access)
