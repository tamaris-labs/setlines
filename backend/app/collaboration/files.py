"""Fichiers du projet (lot CL) : dossiers, versions, aperçu, recherche, partage aux extérieurs.

- Un fichier de projet est une pièce jointe du projet (`Attachment`, cible « project ») rangée
  dans un dossier ; une nouvelle version remplace la précédente dans la liste, l'historique
  reste consultable et l'on peut revenir à une version.
- Un dossier se partage avec une personne nommée : lien à durée limitée, révocable, ouvert par
  un code envoyé à son adresse (comme la connexion), droits « lecture » ou « lecture et dépôt »,
  journal de chaque accès. La personne ne voit que ce dossier et ses sous-dossiers.
- Droits : lire suit le projet (prestataire exclu) ; ranger, créer des dossiers et déposer :
  contribution ; partager, révoquer, supprimer un dossier : responsable.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated

from fastapi import (
    APIRouter,
    Cookie,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.collaboration.discussion import INLINE, TYPES, safe_name
from app.collaboration.share_limits import check_code_request, check_verify
from app.collaboration.uploads import store
from app.collaboration.vendor_folders import check_vendor_folder, reachable
from app.core.auth import Context, Ctx, SettingsDep, SystemSession, aware, digest, now, send_mail
from app.core.config import get_settings
from app.core.db import scope
from app.core.i18n import lang_of, t
from app.core.richtext import plain
from app.identity.security import client_of
from app.models import Attachment, Comment, Folder, Project, ShareAccess, ShareLink
from app.projects.projects import forbidden, log, project_for

router = APIRouter(prefix="/api", tags=["fichiers"])
public = APIRouter(prefix="/api/public/share", tags=["partage"])

CODE_MINUTES = 15
#: Essais d'un même code avant qu'il soit retiré (B-08, rc.25)
CODE_ATTEMPTS = 5
SESSION_HOURS = 8


class FolderOut(BaseModel):
    id: uuid.UUID
    parent_id: uuid.UUID | None
    name: str
    shares: int
    #: Partagé avec les prestataires du projet, lui ou un dossier parent (1.0.4)
    vendors: bool = False


class FileOut(BaseModel):
    id: uuid.UUID
    folder_id: uuid.UUID | None
    filename: str
    size: int
    version: int
    author: str
    created_at: datetime
    url: str
    preview: bool
    #: Analysé par l'antivirus à son dépôt (lot RE)
    scanned: bool = False


class FilesOut(BaseModel):
    folders: list[FolderOut]
    files: list[FileOut]
    can_write: bool
    can_share: bool
    #: Prestataire (1.0.4) : il ne voit et ne dépose que dans les dossiers partagés avec lui
    vendor: bool = False


def _file(a: Attachment, base: str = "/api/attachments") -> FileOut:
    return FileOut(
        id=a.id,
        folder_id=a.folder_id,
        filename=a.filename,
        size=a.size,
        version=a.version or 1,
        author=a.author,
        created_at=a.created_at,
        url=f"{base}/{a.id}",
        preview=Path(a.filename).suffix.lower() in INLINE,
        scanned=a.scanned_at is not None,
    )


def _project(ctx: Context, project_id: uuid.UUID, need: str = "read", vendor: bool = False):
    """`vendor` : la route sert aussi un prestataire, limité aux dossiers partagés (1.0.4)."""
    project, access = project_for(ctx, project_id, need)
    if access.vendor_view and not vendor:
        raise forbidden()
    return project, access


def files_out(ctx: Context, project: Project, access) -> FilesOut:
    folders = ctx.session.scalars(
        select(Folder).where(Folder.project_id == project.id).order_by(Folder.name)
    ).all()
    open_to = reachable(ctx, project.id)
    if access.vendor_view:  # rien d'autre que les dossiers partagés avec lui (1.0.4)
        folders = [f for f in folders if f.id in open_to]
    shares: dict = {}
    for s in ctx.session.scalars(
        select(ShareLink).where(ShareLink.project_id == project.id, ShareLink.revoked_at.is_(None))
    ):
        if aware(s.expires_at) > now():
            shares[s.folder_id] = shares.get(s.folder_id, 0) + 1
    files = ctx.session.scalars(
        select(Attachment)
        .where(
            Attachment.target_type == "project",
            Attachment.target_id == project.id,
            Attachment.deleted_at.is_(None),
            Attachment.superseded_at.is_(None),
        )
        .order_by(Attachment.filename)
    ).all()
    return FilesOut(
        folders=[
            FolderOut(
                id=f.id,
                parent_id=f.parent_id if not access.vendor_view or f.parent_id in open_to else None,
                name=f.name,
                shares=0 if access.vendor_view else shares.get(f.id, 0),
                vendors=f.id in open_to,
            )
            for f in folders
        ],
        files=[_file(a) for a in files if not access.vendor_view or a.folder_id in open_to],
        can_write=access.can_update_progress,
        can_share=access.can_edit,
        vendor=access.vendor_view,
    )


@router.get("/projects/{project_id}/files", response_model=FilesOut)
def list_files(project_id: uuid.UUID, ctx: Ctx) -> FilesOut:
    project, access = _project(ctx, project_id, vendor=True)
    return files_out(ctx, project, access)


class FolderIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    parent_id: uuid.UUID | None = None


def _folder(ctx: Context, folder_id: uuid.UUID | None, project: Project) -> Folder | None:
    if folder_id is None:
        return None
    f = ctx.session.get(Folder, folder_id)
    if f is None or f.project_id != project.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dossier introuvable")
    return f


@router.post("/projects/{project_id}/folders", response_model=FilesOut, status_code=201)
def create_folder(project_id: uuid.UUID, body: FolderIn, ctx: Ctx) -> FilesOut:
    project, access = _project(ctx, project_id, "progress")
    _folder(ctx, body.parent_id, project)
    ctx.session.add(
        Folder(
            tenant_id=ctx.tenant.id,
            project_id=project.id,
            parent_id=body.parent_id,
            name=body.name.strip(),
        )
    )
    ctx.session.flush()
    return files_out(ctx, project, access)


class FolderPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    parent_id: uuid.UUID | None = None
    to_root: bool = False


def _folder_of(ctx: Context, folder_id: uuid.UUID, need: str):
    f = ctx.session.get(Folder, folder_id)
    if f is None or f.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dossier introuvable")
    project, access = _project(ctx, f.project_id, need)
    return f, project, access


@router.patch("/folders/{folder_id}", response_model=FilesOut)
def patch_folder(folder_id: uuid.UUID, body: FolderPatch, ctx: Ctx) -> FilesOut:
    f, project, access = _folder_of(ctx, folder_id, "progress")
    if body.name:
        f.name = body.name.strip()
    if body.to_root:
        f.parent_id = None
    elif body.parent_id is not None:
        target = _folder(ctx, body.parent_id, project)
        walk = target
        while walk is not None:  # pas de dossier dans lui-même ou dans un de ses descendants
            if walk.id == f.id:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, "Un dossier ne se range pas en lui-même"
                )
            walk = ctx.session.get(Folder, walk.parent_id) if walk.parent_id else None
        f.parent_id = target.id
    ctx.session.flush()
    return files_out(ctx, project, access)


@router.delete("/folders/{folder_id}", response_model=FilesOut)
def delete_folder(folder_id: uuid.UUID, ctx: Ctx) -> FilesOut:
    """Supprime le dossier ; ses fichiers et sous-dossiers remontent d'un niveau (rien ne se
    perd). Ses partages sont révoqués."""
    f, project, access = _folder_of(ctx, folder_id, "edit")
    for a in ctx.session.scalars(select(Attachment).where(Attachment.folder_id == f.id)):
        a.folder_id = f.parent_id
    for child in ctx.session.scalars(select(Folder).where(Folder.parent_id == f.id)):
        child.parent_id = f.parent_id
    ctx.session.flush()
    log(ctx, project, "update", f"Dossier supprimé : {f.name}")
    ctx.session.delete(f)
    ctx.session.flush()
    return files_out(ctx, project, access)


def _new(ctx, project, name, data, key, folder_id, author, user_id) -> Attachment:
    ext = Path(name).suffix.lower()
    a = Attachment(
        tenant_id=ctx.tenant.id,
        project_id=project.id,
        target_type="project",
        target_id=project.id,
        filename=name,
        content_type=TYPES.get(ext, "application/octet-stream"),
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        storage_key=key,
        user_id=user_id,
        author=author,
        folder_id=folder_id,
        version=1,
    )
    ctx.session.add(a)
    return a


@router.post("/projects/{project_id}/files", response_model=FilesOut, status_code=201)
def upload_file(
    project_id: uuid.UUID,
    ctx: Ctx,
    settings: SettingsDep,
    file: Annotated[UploadFile, File()],
    folder_id: Annotated[uuid.UUID | None, Form()] = None,
) -> FilesOut:
    """Dépôt dans un dossier ; un fichier de même nom au même endroit devient sa version
    suivante plutôt qu'un doublon."""
    project, access = _project(ctx, project_id, "progress", vendor=True)
    _folder(ctx, folder_id, project)
    if access.vendor_view:
        check_vendor_folder(ctx, project.id, folder_id)
    name, data, key, scanned = store(ctx, settings, file, project, ctx.user.name, ctx.user.id)

    def current(filename: str) -> Attachment | None:
        return ctx.session.scalar(
            select(Attachment).where(
                Attachment.target_type == "project",
                Attachment.target_id == project.id,
                Attachment.folder_id.is_(None)
                if folder_id is None
                else Attachment.folder_id == folder_id,
                Attachment.filename == filename,
                Attachment.deleted_at.is_(None),
                Attachment.superseded_at.is_(None),
            )
        )

    same = current(name)
    if access.vendor_view and same is not None and same.user_id != ctx.user.id:
        # Un prestataire ne remplace jamais le fichier d'un autre : le sien prend « nom (2) »
        # (relecture sécurité 1.0.4)
        stem, dot, ext = name.rpartition(".")
        if not stem:
            stem, dot, ext = name, "", ""
        n = 2
        while current(f"{stem} ({n}){dot}{ext}") is not None:
            n += 1
        name, same = f"{stem} ({n}){dot}{ext}", None
    a = _new(ctx, project, name, data, key, folder_id, ctx.user.name, ctx.user.id)
    a.scanned_at = now() if scanned else None
    if same is not None:
        same.superseded_at = now()
        a.previous_id, a.version = same.id, (same.version or 1) + 1
    log(ctx, project, "update", f"Fichier déposé : {name}" + (f" (v{a.version})" if same else ""))
    ctx.session.flush()
    return files_out(ctx, project, access)


def _attachment(ctx: Context, attachment_id: uuid.UUID, need: str):
    a = ctx.session.get(Attachment, attachment_id)
    if (
        a is None
        or a.tenant_id != ctx.tenant.id
        or a.target_type != "project"
        or a.deleted_at
        or a.purged_at
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fichier introuvable")
    project, access = _project(ctx, a.target_id, need)
    return a, project, access


@router.post("/attachments/{attachment_id}/version", response_model=FilesOut, status_code=201)
def new_version(
    attachment_id: uuid.UUID,
    ctx: Ctx,
    settings: SettingsDep,
    file: Annotated[UploadFile, File()],
) -> FilesOut:
    """Nouvelle version d'un fichier (le nom peut changer) ; la précédente reste consultable."""
    current, project, access = _attachment(ctx, attachment_id, "progress")
    if current.superseded_at:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce n'est plus la dernière version")
    name, data, key, scanned = store(ctx, settings, file, project, ctx.user.name, ctx.user.id)
    a = _new(ctx, project, name, data, key, current.folder_id, ctx.user.name, ctx.user.id)
    a.scanned_at = now() if scanned else None
    current.superseded_at = now()
    a.previous_id, a.version = current.id, (current.version or 1) + 1
    log(ctx, project, "update", f"Nouvelle version : {name} (v{a.version})")
    ctx.session.flush()
    return files_out(ctx, project, access)


@router.get("/attachments/{attachment_id}/versions", response_model=list[FileOut])
def versions(attachment_id: uuid.UUID, ctx: Ctx) -> list[FileOut]:
    a, _, _ = _attachment(ctx, attachment_id, "read")
    out = []
    while a is not None:
        out.append(_file(a))
        a = ctx.session.get(Attachment, a.previous_id) if a.previous_id else None
    return out


@router.post("/attachments/{attachment_id}/restore-version", response_model=FilesOut)
def restore_version(attachment_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> FilesOut:
    """Revenir à une version : elle redevient la dernière, en copie (l'historique ne se perd
    pas)."""
    old, project, access = _attachment(ctx, attachment_id, "progress")
    latest = old
    while True:
        nxt = ctx.session.scalar(select(Attachment).where(Attachment.previous_id == latest.id))
        if nxt is None:
            break
        latest = nxt
    if latest.id == old.id:
        return files_out(ctx, project, access)
    # Copie physique : purger l'ancienne version ne doit pas emporter la nouvelle
    source = Path(settings.storage_dir) / old.storage_key
    if not source.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fichier absent du stockage")
    data = source.read_bytes()
    key = f"attachments/{ctx.tenant.id}/{uuid.uuid4()}{Path(old.filename).suffix.lower()}"
    target = Path(settings.storage_dir) / key
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    copy = _new(ctx, project, old.filename, data, key, latest.folder_id, ctx.user.name, ctx.user.id)
    copy.scanned_at = old.scanned_at  # même contenu : l'analyse d'origine vaut
    latest.superseded_at = now()
    copy.previous_id, copy.version = latest.id, (latest.version or 1) + 1
    log(ctx, project, "update", f"Version {old.version} rétablie : {old.filename}")
    ctx.session.flush()
    return files_out(ctx, project, access)


class FileMove(BaseModel):
    folder_id: uuid.UUID | None = None


@router.patch("/attachments/{attachment_id}/folder", response_model=FilesOut)
def move_file(attachment_id: uuid.UUID, body: FileMove, ctx: Ctx) -> FilesOut:
    a, project, access = _attachment(ctx, attachment_id, "progress")
    _folder(ctx, body.folder_id, project)
    a.folder_id = body.folder_id
    ctx.session.flush()
    return files_out(ctx, project, access)


# --- Partage avec des externes ---


class ShareIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    name: str = Field(min_length=2, max_length=120)
    days: int = Field(default=14, ge=1, le=90)
    can_upload: bool = False


class AccessOut(BaseModel):
    at: datetime
    action: str
    filename: str | None


class ShareOut(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    can_upload: bool
    expires_at: datetime
    revoked: bool
    created_by: str
    accesses: list[AccessOut]
    #: Lien à transmettre, donné une seule fois (à la création)
    link: str | None = None


def _shares(ctx: Context, folder: Folder) -> list[ShareOut]:
    rows = ctx.session.scalars(
        select(ShareLink)
        .where(ShareLink.folder_id == folder.id)
        .order_by(ShareLink.created_at.desc())
    )
    out = []
    for s in rows:
        acc = ctx.session.scalars(
            select(ShareAccess).where(ShareAccess.share_id == s.id).order_by(ShareAccess.at.desc())
        ).all()
        out.append(
            ShareOut(
                id=s.id,
                email=s.email,
                name=s.name,
                can_upload=s.can_upload,
                expires_at=s.expires_at,
                revoked=s.revoked_at is not None or aware(s.expires_at) < now(),
                created_by=s.created_by,
                accesses=[
                    AccessOut(at=x.at, action=x.action, filename=x.filename) for x in acc[:50]
                ],
            )
        )
    return out


@router.get("/folders/{folder_id}/shares", response_model=list[ShareOut])
def list_shares(folder_id: uuid.UUID, ctx: Ctx) -> list[ShareOut]:
    f, _, _ = _folder_of(ctx, folder_id, "edit")
    return _shares(ctx, f)


@router.post("/folders/{folder_id}/shares", response_model=ShareOut, status_code=201)
def share_folder(folder_id: uuid.UUID, body: ShareIn, ctx: Ctx, settings: SettingsDep) -> ShareOut:
    f, project, _ = _folder_of(ctx, folder_id, "edit")
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Adresse électronique invalide")
    token = secrets.token_urlsafe(32)
    s = ShareLink(
        tenant_id=ctx.tenant.id,
        project_id=project.id,
        folder_id=f.id,
        email=email,
        name=body.name.strip(),
        token_hash=digest(token),
        can_upload=body.can_upload,
        expires_at=now() + timedelta(days=body.days),
        created_by=ctx.user.name,
    )
    ctx.session.add(s)
    log(ctx, project, "update", f"Dossier « {f.name} » partagé avec {email} ({body.days} j)")
    ctx.session.commit()  # commit volontaire : durable avant le courriel de partage
    link = f"{settings.public_url.rstrip('/')}/#/partage/{token}"
    lang = lang_of()  # destinataire sans compte : la langue de l'écran qui partage (lot LB)
    send_mail(
        settings,
        email,
        t(lang, "{person} partage des documents avec vous", person=ctx.user.name),
        t(
            lang,
            "Bonjour {name},\n\n{person} vous donne accès au dossier « {folder} » du projet "
            "« {project} » jusqu'au {day}.\n\n{link}\n\nUn code vous sera envoyé à cette "
            "adresse pour l'ouvrir.",
            name=s.name,
            person=ctx.user.name,
            folder=f.name,
            project=project.name,
            day=f"{s.expires_at:%d/%m/%Y}",
            link=link,
        ),
    )
    out = _shares(ctx, f)[0]
    out.link = link
    return out


@router.delete("/shares/{share_id}", response_model=list[ShareOut])
def revoke_share(share_id: uuid.UUID, ctx: Ctx) -> list[ShareOut]:
    s = ctx.session.get(ShareLink, share_id)
    if s is None or s.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Partage introuvable")
    f, project, _ = _folder_of(ctx, s.folder_id, "edit")
    s.revoked_at = now()
    s.session_hash = None
    log(ctx, project, "update", f"Partage révoqué : {s.email}")
    ctx.session.flush()
    return _shares(ctx, f)


# --- Accès extérieur (sans compte) ---


def _share(session, token: str, lock: bool = False) -> ShareLink:
    """Partage désigné par son jeton. `lock` : verrou de la ligne jusqu'à la fin de la requête,
    pour que des demandes simultanées ne dépassent pas les limites d'essais (relecture 1.0.8)."""
    q = select(ShareLink).where(ShareLink.token_hash == digest(token))
    s = session.scalar(q.with_for_update() if lock else q)
    if s is None or s.revoked_at is not None or aware(s.expires_at) < now():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ce partage n'existe pas ou a expiré")
    # Le jeton désigne une organisation : la suite ne voit plus qu'elle (RLS)
    scope(session, s.tenant_id)
    return s


def _record(session, s: ShareLink, action: str, request: Request, filename: str | None = None):
    session.add(
        ShareAccess(
            tenant_id=s.tenant_id,
            share_id=s.id,
            action=action,
            filename=filename,
            ip=client_of(request)[0],
        )
    )


def _opened(session, token: str, cookie: str | None) -> ShareLink:
    s = _share(session, token)
    if (
        not cookie
        or s.session_hash != digest(cookie)
        or s.session_expires_at is None
        or aware(s.session_expires_at) < now()
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Code de confirmation requis")
    return s


def _subtree(session, folder_id: uuid.UUID) -> list[Folder]:
    out, todo = [], [folder_id]
    while todo:
        fid = todo.pop()
        f = session.get(Folder, fid)
        if f:
            out.append(f)
            todo.extend(session.scalars(select(Folder.id).where(Folder.parent_id == fid)))
    return out


@public.get("/{token}")
def share_info(token: str, session: SystemSession) -> dict:
    s = _share(session, token)
    f = session.get(Folder, s.folder_id)
    p = session.get(Project, s.project_id)
    masked = s.email[0] + "•••@" + s.email.split("@")[1]
    return {
        "folder": f.name if f else "",
        "project": p.name if p else "",
        "email": masked,
        "expires_at": s.expires_at.isoformat(),
        "can_upload": s.can_upload,
    }


@public.post("/{token}/code")
def send_code(token: str, request: Request, session: SystemSession, settings: SettingsDep) -> dict:
    """Envoie un code à six chiffres à l'adresse du partage (jamais à une autre)."""
    s = _share(session, token, lock=True)
    check_code_request(session, s, client_of(request)[0])  # limites d'essais (S6)
    code = f"{secrets.randbelow(1_000_000):06d}"
    s.code_hash, s.code_expires_at = digest(code), now() + timedelta(minutes=CODE_MINUTES)
    _record(session, s, "code", request)
    session.commit()  # commit volontaire : durable avant le courriel du code
    lang = lang_of()  # la page du partage, dans la langue de qui l'ouvre (lot LB)
    send_mail(
        settings,
        s.email,
        t(lang, "Votre code d'accès aux documents partagés"),
        t(
            lang,
            "Votre code : {code}\n\nValable {minutes} minutes.",
            code=code,
            minutes=CODE_MINUTES,
        ),
    )
    return {"sent": True, "code": code if settings.links_in_log else None}


class CodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=6)


@public.post("/{token}/verify")
def verify_code(
    token: str, body: CodeIn, request: Request, response: Response, session: SystemSession
) -> dict:
    s = _share(session, token, lock=True)
    check_verify(session, s, client_of(request)[0])  # limites d'essais (S6)
    if (
        not s.code_hash
        or s.code_expires_at is None
        or aware(s.code_expires_at) < now()
        or not secrets.compare_digest(s.code_hash, digest(body.code))
    ):
        # Cinq essais par code au plus, refus comptés au journal du partage (B-08, rc.25, S-17)
        if s.code_hash and s.code_expires_at is not None:
            _record(session, s, "refused", request)
            session.flush()
            issued = aware(s.code_expires_at) - timedelta(minutes=CODE_MINUTES)
            refused = sum(
                aware(at) >= issued
                for at in session.scalars(
                    select(ShareAccess.at).where(
                        ShareAccess.share_id == s.id, ShareAccess.action == "refused"
                    )
                )
            )
            if refused >= CODE_ATTEMPTS:
                s.code_hash = None
            session.commit()  # commit volontaire : tentative comptée malgré le refus
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Code incorrect ou expiré")
    cookie = secrets.token_urlsafe(32)
    s.code_hash = None
    s.session_hash, s.session_expires_at = digest(cookie), now() + timedelta(hours=SESSION_HOURS)
    _record(session, s, "open", request)
    session.commit()
    response.set_cookie(
        "setline_share",
        cookie,
        max_age=SESSION_HOURS * 3600,
        httponly=True,
        secure=get_settings().cookie_secure,  # derrière le frontal, le schéma vu est « http »
        samesite="strict",
        path="/api/public/share",
    )
    return {"ok": True}


@public.get("/{token}/files")
def share_files(
    token: str,
    session: SystemSession,
    setline_share: Annotated[str | None, Cookie()] = None,
) -> dict:
    s = _opened(session, token, setline_share)
    folders = _subtree(session, s.folder_id)
    ids = [f.id for f in folders]
    files = session.scalars(
        select(Attachment).where(
            Attachment.folder_id.in_(ids),
            Attachment.deleted_at.is_(None),
            Attachment.superseded_at.is_(None),
        )
    ).all()
    base = f"/api/public/share/{token}/files"
    return {
        "folders": [
            {
                "id": str(f.id),
                "parent_id": str(f.parent_id) if f.parent_id and f.id != s.folder_id else None,
                "name": f.name,
            }
            for f in folders
        ],
        "root": str(s.folder_id),
        "files": [_file(a, base).model_dump(mode="json") for a in files],
        "can_upload": s.can_upload,
    }


@public.get("/{token}/files/{attachment_id}")
def share_download(
    token: str,
    attachment_id: uuid.UUID,
    request: Request,
    session: SystemSession,
    settings: SettingsDep,
    setline_share: Annotated[str | None, Cookie()] = None,
):
    s = _opened(session, token, setline_share)
    a = session.get(Attachment, attachment_id)
    ids = {f.id for f in _subtree(session, s.folder_id)}
    if a is None or a.folder_id not in ids or a.deleted_at or a.purged_at:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fichier introuvable")
    _record(session, s, "download", request, a.filename)
    session.commit()
    path = Path(settings.storage_dir) / a.storage_key
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fichier absent du stockage")
    return FileResponse(
        path,
        media_type=a.content_type,
        filename=a.filename,
        content_disposition_type="inline"
        if Path(a.filename).suffix.lower() in INLINE
        else "attachment",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self'",
            "Cache-Control": "private, no-store",
        },
    )


@public.post("/{token}/files", status_code=201)
def share_upload(
    token: str,
    request: Request,
    session: SystemSession,
    settings: SettingsDep,
    file: Annotated[UploadFile, File()],
    folder_id: Annotated[uuid.UUID | None, Form()] = None,
    setline_share: Annotated[str | None, Cookie()] = None,
) -> dict:
    s = _opened(session, token, setline_share)
    if not s.can_upload:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Ce partage est en lecture seule")
    target = folder_id or s.folder_id
    if target not in {f.id for f in _subtree(session, s.folder_id)}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dossier introuvable")
    from app.models import Tenant

    class _Ctx:  # le contrôle de quota et l'écriture n'ont besoin que de l'organisation
        pass

    ctx = _Ctx()
    ctx.session = session
    ctx.tenant = session.get(Tenant, s.tenant_id)
    project = session.get(Project, s.project_id)
    author = f"{s.name} (externe)"
    try:
        name, data, key, scanned = store(ctx, settings, file, project, author, None)
    except HTTPException as refused:
        if refused.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT and "antivirus" in str(
            refused.detail
        ):
            _record(session, s, "refused", request, safe_name(file.filename or ""))
            session.commit()  # commit volontaire : trace gardée malgré l'erreur
        raise
    a = _new(ctx, project, name, data, key, target, author, None)
    a.scanned_at = now() if scanned else None
    _record(session, s, "upload", request, name)
    session.flush()
    return {"id": str(a.id), "filename": name}


# --- Recherche dans les échanges et documents ---


@router.get("/search")
def search(q: str, ctx: Ctx) -> dict:
    """Messages, documents, tâches et stories des projets que la personne peut lire
    (prestataire : rien). Tâches et stories : recette des méthodes du 31 octobre (« retrouver »)."""
    text = q.strip()
    empty = {"messages": [], "files": [], "tasks": []}
    if len(text) < 2:
        return empty
    like = f"%{text.lower()}%"
    readable = {}
    for p in ctx.session.scalars(select(Project).where(Project.tenant_id == ctx.tenant.id)):
        a = ctx.access(p.id)
        if a.can_read and not a.vendor_view:
            readable[p.id] = p.name
    if not readable:
        return empty
    from sqlalchemy import func

    from app.models import Story, Task, TaskKind

    msgs = ctx.session.scalars(
        select(Comment)
        .where(
            Comment.tenant_id == ctx.tenant.id,
            Comment.project_id.in_(readable),
            func.lower(Comment.body).like(like),
        )
        .order_by(Comment.created_at.desc())
        .limit(30)
    ).all()
    files = ctx.session.scalars(
        select(Attachment)
        .where(
            Attachment.tenant_id == ctx.tenant.id,
            Attachment.project_id.in_(readable),
            func.lower(Attachment.filename).like(like),
            Attachment.deleted_at.is_(None),
            Attachment.superseded_at.is_(None),
        )
        .order_by(Attachment.created_at.desc())
        .limit(30)
    ).all()
    tasks = ctx.session.scalars(
        select(Task)
        .where(
            Task.tenant_id == ctx.tenant.id,
            Task.project_id.in_(readable),
            Task.kind != TaskKind.phase,
            func.lower(Task.name).like(like),
        )
        .order_by(Task.name)
        .limit(20)
    ).all()
    stories = ctx.session.scalars(
        select(Story)
        .where(
            Story.tenant_id == ctx.tenant.id,
            Story.project_id.in_(readable),
            func.lower(Story.title).like(like),
        )
        .order_by(Story.title)
        .limit(20)
    ).all()
    return {
        "tasks": [
            {
                "id": str(t.id),
                "code": t.code,
                "project_id": str(t.project_id),
                "project": readable[t.project_id],
                "name": t.name,
                "kind": t.kind.value,
            }
            for t in tasks
        ]
        + [
            {
                "id": str(st.id),
                "code": st.code,
                "project_id": str(st.project_id),
                "project": readable[st.project_id],
                "name": st.title,
                "kind": "story",
            }
            for st in stories
        ],
        "messages": [
            {
                "id": str(c.id),
                "project_id": str(c.project_id),
                "project": readable[c.project_id],
                "author": c.author,
                "excerpt": plain(c.body)[:200],
                "created_at": c.created_at.isoformat(),
                "target_type": c.target_type,
                "target_id": str(c.target_id),
            }
            for c in msgs
        ],
        "files": [
            {
                "id": str(a.id),
                "project_id": str(a.project_id),
                "project": readable[a.project_id],
                "filename": a.filename,
                "url": f"/api/attachments/{a.id}",
                "created_at": a.created_at.isoformat(),
            }
            for a in files
        ],
    }
