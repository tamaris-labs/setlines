"""Échanges et documents (V1) : commentaires et pièces jointes (projet, tâche, demande).

Droits (les mêmes que pour l'objet commenté) :
- lire : qui peut lire l'objet ; un prestataire ne voit que les fils des tâches confiées à son
  entreprise, jamais celui du projet ;
- écrire et déposer : contributeur et au-dessus (un lecteur lit) ; pour une demande, le demandeur
  et ceux qui l'instruisent ;
- retirer : l'auteur, ou le responsable du projet (l'instructeur pour une demande).

Une mention (@personne) ne notifie que quelqu'un qui peut lire l'objet. Les fichiers sont rangés
hors base ; leur type est déduit de l'extension, jamais de ce que dit le navigateur, et ils sont
servis en téléchargement, sans exécution possible dans la page.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.collaboration.notify import notify
from app.collaboration.request_thread import (
    ThreadEventOut,
    moved_ids,
    request_events,
    tell_other_side,
)
from app.collaboration.vendor_folders import vendor_may_open
from app.core import links
from app.core.auth import Context, Ctx, SettingsDep, aware, load_actor
from app.core.refusals import Refusal, too_large
from app.core.richtext import plain
from app.models import (
    AccountType,
    Attachment,
    Comment,
    Committee,
    Epic,
    Membership,
    Method,
    Project,
    ProjectStatus,
    Request,
    Risk,
    Role,
    RoleAssignment,
    Scope,
    Story,
    Task,
)
from app.planning.plan import shared_with
from app.projects.projects import forbidden, log, project_for

router = APIRouter(prefix="/api")

Kind = Literal["project", "task", "request", "meeting", "story"]
# Images dans le texte (0.1.14) : les fils, plus les objets sans fil d'échanges. Une image se
# range en pièce jointe de l'objet, et se lit avec les droits de l'objet.
ImageKind = Literal["project", "task", "request", "meeting", "story", "epic", "risk", "committee"]
IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
EXTENSIONS = {
    ".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".md", ".csv",
    ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp",
    ".png", ".jpg", ".jpeg", ".gif", ".webp",
    ".zip", ".7z", ".eml", ".msg", ".dwg", ".dxf", ".mpp", ".xml",
}  # fmt: skip
INLINE = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp"}
#: Types connus, indépendants de la machine (le module mimetypes dépend du système)
TYPES = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".ppt": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".odt": "application/vnd.oasis.opendocument.text",
    ".ods": "application/vnd.oasis.opendocument.spreadsheet",
    ".odp": "application/vnd.oasis.opendocument.presentation",
    ".rtf": "application/rtf",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".zip": "application/zip",
    ".7z": "application/x-7z-compressed",
    ".eml": "message/rfc822",
    ".msg": "application/vnd.ms-outlook",
    ".xml": "application/xml",
}
MAX_BODY = 20_000


@dataclass
class Target:
    kind: str
    id: uuid.UUID
    label: str
    project: Project | None
    can_write: bool
    can_moderate: bool
    link: str
    #: Code court de l'objet (1.2.0 ; séance et comité, 1.2.1) : courriels « [T-45] … »
    code: str | None = None


def target_of(ctx: Context, kind: str, target_id: uuid.UUID) -> Target:
    """L'objet commenté et les droits de la personne ; invisible = introuvable."""
    if kind == "project":
        project, access = project_for(ctx, target_id, "read")
        if access.vendor_view:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Fil introuvable")
        return Target(
            kind, project.id, project.name, project, access.can_comment, access.can_edit,
            f"#/projets/{project.id}", project.code,
        )  # fmt: skip
    if kind == "task":
        task = ctx.session.get(Task, target_id)
        if task is None or task.tenant_id != ctx.tenant.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Tâche introuvable")
        project, access = project_for(ctx, task.project_id, "read")
        shared = shared_with(ctx, project, access)
        if shared is not None and task.id not in shared:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Tâche introuvable")
        own = access.vendor_view and task.company_id == ctx.actor.company_id
        write = access.can_update_progress and (not access.vendor_view or own)
        return Target(
            kind, task.id, f"{task.name} ({project.name})", project, write, access.can_edit,
            links.task(project.id, task.id, kanban=project.method == Method.kanban), task.code,
        )  # fmt: skip
    if kind == "story":
        # Fil d'une story Scrum (lot SL, rc.19) : mêmes droits que son projet ; jamais pour un
        # prestataire, qui ne voit que ses tâches
        story = ctx.session.get(Story, target_id)
        if story is None or story.tenant_id != ctx.tenant.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Story introuvable")
        project, access = project_for(ctx, story.project_id, "read")
        if access.vendor_view:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Story introuvable")
        return Target(
            kind, story.id, f"{story.title} ({project.name})", project,
            access.can_update_progress, access.can_edit, links.story(project.id, story.id),
            story.code,
        )  # fmt: skip
    if kind == "meeting":
        # Fil d'une séance (lot CL) : lisible par qui voit la séance, écrit par qui y contribue
        from app.governance.instances import meeting_for

        meeting, project, access = meeting_for(ctx, target_id)
        if access.vendor_view:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Séance introuvable")
        return Target(
            kind, meeting.id, f"{meeting.title} ({project.name})", project,
            access.can_update_progress, access.can_edit, f"#/seances/{meeting.id}", meeting.code,
        )  # fmt: skip
    if kind == "epic":
        # Images de l'objectif d'un épic (0.1.14) : lu comme son projet, écrit par qui le modifie
        epic = ctx.session.get(Epic, target_id)
        if epic is None or epic.tenant_id != ctx.tenant.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Épic introuvable")
        project, access = project_for(ctx, epic.project_id, "read")
        if access.vendor_view:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Épic introuvable")
        return Target(
            kind, epic.id, f"{epic.name} ({project.name})", project, access.can_edit,
            access.can_edit, f"#/projets/{project.id}", epic.code,
        )  # fmt: skip
    if kind == "risk":
        # Images du plan d'action d'un risque (0.1.14) : invisibles de qui ne voit pas les risques
        risk = ctx.session.get(Risk, target_id)
        if risk is None or risk.tenant_id != ctx.tenant.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Risque introuvable")
        project, access = project_for(ctx, risk.project_id, "read")
        if not access.can_see_risks or access.vendor_view:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Risque introuvable")
        return Target(
            kind, risk.id, f"{risk.label} ({project.name})", project, access.can_edit,
            access.can_edit, f"#/projets/{project.id}", risk.code,
        )  # fmt: skip
    if kind == "committee":
        # Images du compte rendu d'un comité (0.1.14) : mêmes droits que le comité
        from app.governance.committee import can_change
        from app.governance.committee import can_read as can_read_committee

        row = ctx.session.get(Committee, target_id)
        if row is None or row.tenant_id != ctx.tenant.id or not can_read_committee(ctx):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Comité introuvable")
        change = can_change(ctx, row)
        return Target(
            kind, row.id, row.title, None, change, change, "#/comites", row.code,
        )  # fmt: skip
    from app.requests.lineup import can_instruct, can_see

    r = ctx.session.get(Request, target_id)
    if r is None or r.tenant_id != ctx.tenant.id or not can_see(ctx, r):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Demande introuvable")
    instructs = can_instruct(ctx, r)
    return Target(
        kind, r.id, r.title, None, instructs or r.requester_id == ctx.user.id, instructs,
        f"#/demandes/{r.id}", r.code,
    )  # fmt: skip


def user_can_read(ctx: Context, target: Target, user_id: uuid.UUID) -> bool:
    """Une autre personne peut-elle lire cet objet ? (pour les mentions)"""
    if target.project is None:
        return False
    membership = ctx.session.scalar(
        select(Membership).where(
            Membership.tenant_id == ctx.tenant.id,
            Membership.user_id == user_id,
            Membership.active.is_(True),
        )
    )
    if membership is None:
        return False
    from app.core.access import access as compute

    actor = load_actor(ctx.session, membership)
    a = compute(actor, ctx.directory.place(target.project.id), ctx.today)
    if not a.can_read:
        return False
    if membership.account_type == AccountType.vendor:
        if target.kind != "task":
            return False
        task = ctx.session.get(Task, target.id)
        return bool(task and task.company_id and task.company_id == membership.company_id)
    return True


def _known_to_outsider(ctx: Context, target: Target) -> set[uuid.UUID]:
    """Un prestataire ou un invité ne parcourt pas l'annuaire par les mentions (audit 0.1.9) :
    il peut citer le responsable du projet, la personne de la tâche, ceux qui ont déjà écrit
    dans ce fil et les gens de son entreprise."""
    project = target.project
    known = set(
        ctx.session.scalars(
            select(RoleAssignment.user_id).where(
                RoleAssignment.tenant_id == ctx.tenant.id,
                RoleAssignment.scope == Scope.project,
                RoleAssignment.scope_id == project.id,
                RoleAssignment.role == Role.manager,
                RoleAssignment.user_id.is_not(None),
            )
        )
    )
    if target.kind == "task":
        task = ctx.session.get(Task, target.id)
        if task is not None and task.assignee_id:
            known.add(task.assignee_id)
    known |= set(
        ctx.session.scalars(
            select(Comment.user_id).where(
                Comment.tenant_id == ctx.tenant.id,
                Comment.target_type == target.kind,
                Comment.target_id == target.id,
                Comment.user_id.is_not(None),
            )
        )
    )
    if ctx.actor.company_id:
        known |= set(
            ctx.session.scalars(
                select(Membership.user_id).where(
                    Membership.tenant_id == ctx.tenant.id,
                    Membership.company_id == ctx.actor.company_id,
                )
            )
        )
    return known


def mentionable(ctx: Context, target: Target) -> list[dict]:
    if target.project is None:
        return []
    known = None if ctx.actor.is_member else _known_to_outsider(ctx, target)
    rows = ctx.session.scalars(
        select(Membership).where(Membership.tenant_id == ctx.tenant.id, Membership.active)
    ).all()
    out = []
    for m in rows:
        if known is not None and m.user_id not in known:
            continue
        if m.user_id != ctx.user.id and user_can_read(ctx, target, m.user_id):
            out.append({"id": str(m.user_id), "name": m.user.name})
    return sorted(out, key=lambda x: x["name"])


# --- Schémas ---


class CommentOut(BaseModel):
    id: uuid.UUID
    author: str
    user_id: uuid.UUID | None
    body: str | None
    mentions: list[dict]
    created_at: datetime
    edited_at: datetime | None
    deleted: bool
    mine: bool
    can_delete: bool


class AttachmentOut(BaseModel):
    id: uuid.UUID
    filename: str
    content_type: str
    size: int
    author: str
    created_at: datetime
    can_delete: bool
    url: str


class RemovedOut(BaseModel):
    """Document retiré, encore restaurable (corbeille)."""

    id: uuid.UUID
    filename: str
    size: int
    author: str
    removed_by: str | None
    removed_at: datetime
    #: Date de la purge automatique
    restorable_until: datetime
    can_purge: bool


class ThreadOut(BaseModel):
    kind: str
    target_id: uuid.UUID
    label: str
    can_write: bool
    max_mb: int
    extensions: list[str]
    comments: list[CommentOut]
    attachments: list[AttachmentOut]
    #: Documents retirés que la personne peut restaurer (les siens, ou tous pour le responsable)
    removed: list[RemovedOut] = []
    retention_days: int = 30
    mentionable: list[dict]
    #: Fil d'une demande (0.5.3) : ses événements (dépôt, statuts, décisions), lus avec ses messages
    events: list[ThreadEventOut] = []
    moved: list[uuid.UUID] = []


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=MAX_BODY)
    mentions: list[uuid.UUID] = Field(default_factory=list, max_length=20)


class CommentPatch(BaseModel):
    body: str = Field(min_length=1, max_length=MAX_BODY)


def _comments(ctx: Context, t: Target) -> list[CommentOut]:
    rows = ctx.session.scalars(
        select(Comment)
        .where(Comment.target_type == t.kind, Comment.target_id == t.id)
        .order_by(Comment.created_at, Comment.id)
    )
    out = []
    for c in rows:
        mine = c.user_id == ctx.user.id
        out.append(
            CommentOut(
                id=c.id,
                author=c.author,
                user_id=c.user_id,
                body=None if c.deleted_at else c.body,
                mentions=[] if c.deleted_at else list(c.mentions or []),
                created_at=c.created_at,
                edited_at=c.edited_at,
                deleted=c.deleted_at is not None,
                mine=mine,
                can_delete=not c.deleted_at and (mine or t.can_moderate),
            )
        )
    return out


def _attachments(ctx: Context, t: Target) -> list[AttachmentOut]:
    rows = ctx.session.scalars(
        select(Attachment)
        .where(
            Attachment.target_type == t.kind,
            Attachment.target_id == t.id,
            Attachment.deleted_at.is_(None),
            Attachment.superseded_at.is_(None),
        )
        .order_by(Attachment.created_at.desc())
    )
    return [
        AttachmentOut(
            id=a.id,
            filename=a.filename,
            content_type=a.content_type,
            size=a.size,
            author=a.author,
            created_at=a.created_at,
            can_delete=a.user_id == ctx.user.id or t.can_moderate,
            url=f"/api/attachments/{a.id}",
        )
        for a in rows
    ]


def _removed(ctx: Context, settings, t: Target) -> list[RemovedOut]:
    rows = ctx.session.scalars(
        select(Attachment)
        .where(
            Attachment.target_type == t.kind,
            Attachment.target_id == t.id,
            Attachment.deleted_at.is_not(None),
            Attachment.purged_at.is_(None),
        )
        .order_by(Attachment.deleted_at.desc())
    )
    keep = timedelta(days=settings.attachment_retention_days)
    return [
        RemovedOut(
            id=a.id,
            filename=a.filename,
            size=a.size,
            author=a.author,
            removed_by=a.deleted_by,
            removed_at=a.deleted_at,
            restorable_until=aware(a.deleted_at) + keep,
            can_purge=a.user_id == ctx.user.id or t.can_moderate,
        )
        for a in rows
        if a.user_id == ctx.user.id or t.can_moderate
    ]


def journal(ctx: Context, t: Target, action: str, summary: str) -> None:
    """Même trace pour un projet, une tâche ou une demande : objet, auteur, date, contexte."""
    if t.project:
        where = f" (tâche « {t.label.split(' (')[0]} »)" if t.kind == "task" else ""
        log(ctx, t.project, action, f"{summary}{where}")
    else:
        what = "comité" if t.kind == "committee" else "demande"
        ctx.log(action, f"{summary} ({what} « {t.label} »)")


def thread_out(ctx: Context, settings, t: Target) -> ThreadOut:
    return ThreadOut(
        kind=t.kind,
        target_id=t.id,
        label=t.label,
        can_write=t.can_write,
        max_mb=settings.attachment_max_mb,
        extensions=sorted(EXTENSIONS),
        comments=_comments(ctx, t),
        attachments=_attachments(ctx, t),
        removed=_removed(ctx, settings, t),
        retention_days=settings.attachment_retention_days,
        mentionable=mentionable(ctx, t) if t.can_write else [],
        events=request_events(ctx, t.id) if t.kind == "request" else [],
        moved=moved_ids(ctx, t.id) if t.kind == "request" else [],
    )


# --- Routes : fil d'un objet ---


@router.get("/threads/{kind}/{target_id}", response_model=ThreadOut)
def read_thread(kind: Kind, target_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> ThreadOut:
    return thread_out(ctx, settings, target_of(ctx, kind, target_id))


def need_write(t: Target) -> None:
    if not t.can_write:
        # Projet terminé ou arrêté : le dire, plutôt qu'un refus de droits (vérification des
        # profils de la 0.8.0, 1.0.0) ; vaut pour l'administration comme pour tous
        ended = (ProjectStatus.done, ProjectStatus.stopped)
        if t.project is not None and t.project.status in ended:
            raise Refusal(
                status.HTTP_409_CONFLICT,
                "thread.project_closed",
                "Projet terminé ou arrêté : ses échanges se lisent, ils ne s'écrivent plus",
            )
        raise forbidden("Vos droits permettent de lire ce fil, pas d'y écrire")


@router.post("/threads/{kind}/{target_id}/comments", response_model=ThreadOut, status_code=201)
def add_comment(
    kind: Kind,
    target_id: uuid.UUID,
    body: CommentIn,
    ctx: Ctx,
    settings: SettingsDep,
) -> ThreadOut:
    t = target_of(ctx, kind, target_id)
    need_write(t)
    text = body.body.strip()
    if not text:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Message vide")
    # Mentions : seulement des personnes qui peuvent lire l'objet
    people = {}
    for uid in dict.fromkeys(body.mentions):
        if uid != ctx.user.id and user_can_read(ctx, t, uid):
            m = ctx.session.scalar(select(Membership).where(Membership.user_id == uid))
            people[uid] = m.user.name
    c = Comment(
        tenant_id=ctx.tenant.id,
        project_id=t.project.id if t.project else None,
        target_type=t.kind,
        target_id=t.id,
        user_id=ctx.user.id,
        author=ctx.user.name,
        body=text,
        mentions=[{"id": str(k), "name": v} for k, v in people.items()],
    )
    ctx.session.add(c)
    ctx.session.flush()
    from app.collaboration.mailbox import reply_for

    for uid in people:
        hint = reply_for(ctx.session, settings, ctx.tenant.id, t.kind, t.id, uid)
        reply = hint.reply_to
        notify(
            ctx.session,
            settings,
            ctx.tenant.id,
            uid,
            key=f"mention:{c.id}:{uid}",
            kind="mention",
            title=f"{ctx.user.name} vous mentionne",
            body=f"{t.label} : {plain(text)[:160]}",  # texte riche : sans balises (audit 0.1.18)
            link=links.message(t.kind, t.link, c.id),
            project_id=t.project.id if t.project else None,
            thread=(t.kind, t.id),
            # Avec une adresse de réponse, la mention part tout de suite : on y répond par courriel
            urgent=reply is not None,
            reply_to=reply,
            subject_ref=hint.subject_ref,
            code=t.code,
        )
    if t.kind == "request":
        tell_other_side(ctx, settings, t, c, set(people))
    if t.kind in ("task", "story"):
        _tell_owner(ctx, settings, t, c, set(people))
    ctx.session.flush()
    return thread_out(ctx, settings, t)


def _owners(ctx: Context, t: Target) -> set[uuid.UUID]:
    """Qui répond d'une tâche ou d'une story : son responsable ; s'il écrit lui-même, ou s'il n'y
    en a pas, les responsables du projet (D6)."""
    if t.kind == "task":
        owner = ctx.session.get(Task, t.id).assignee_id
    else:
        owner = ctx.session.get(Story, t.id).owner_id
    if owner is not None and owner != ctx.user.id:
        return {owner}
    return set(
        ctx.session.scalars(
            select(RoleAssignment.user_id).where(
                RoleAssignment.tenant_id == ctx.tenant.id,
                RoleAssignment.scope == Scope.project,
                RoleAssignment.scope_id == t.project.id,
                RoleAssignment.role == Role.manager,
                RoleAssignment.user_id.is_not(None),
            )
        )
    )


def _tell_owner(ctx: Context, settings, t: Target, c: Comment, done: set) -> None:
    """Un message sur une tâche prévient son responsable sans qu'on ait à le mentionner (D6)."""
    for uid in _owners(ctx, t) - done - {ctx.user.id}:
        if not user_can_read(ctx, t, uid):
            continue
        notify(
            ctx.session,
            settings,
            ctx.tenant.id,
            uid,
            key=f"task-message:{c.id}:{uid}",
            kind="message",
            title=f"{ctx.user.name} écrit sur {t.label}",
            body=plain(c.body)[:160],
            link=links.message(t.kind, t.link, c.id),
            project_id=t.project.id,
            thread=(t.kind, t.id),
            code=t.code,
        )


def _comment(ctx: Context, comment_id: uuid.UUID) -> tuple[Comment, Target]:
    c = ctx.session.get(Comment, comment_id)
    if c is None or c.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Message introuvable")
    return c, target_of(ctx, c.target_type, c.target_id)


@router.patch("/comments/{comment_id}", response_model=ThreadOut)
def edit_comment(
    comment_id: uuid.UUID, body: CommentPatch, ctx: Ctx, settings: SettingsDep
) -> ThreadOut:
    c, t = _comment(ctx, comment_id)
    if c.user_id != ctx.user.id or c.deleted_at:
        raise forbidden("Seul l'auteur modifie son message")
    c.body = body.body.strip()
    c.edited_at = datetime.now(UTC)
    ctx.session.flush()
    return thread_out(ctx, settings, t)


@router.delete("/comments/{comment_id}", response_model=ThreadOut)
def delete_comment(comment_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> ThreadOut:
    c, t = _comment(ctx, comment_id)
    if c.user_id != ctx.user.id and not t.can_moderate:
        raise forbidden("L'auteur ou le responsable du projet retire un message")
    # Le contenu est effacé (rien d'inutile n'est gardé) ; le fait est tracé dans tous les cas
    if c.user_id == ctx.user.id:
        journal(ctx, t, "comment", "Message retiré par son auteur")
    else:
        journal(ctx, t, "comment", f"Message de {c.author} retiré (modération)")
    c.deleted_at = datetime.now(UTC)
    c.body = ""
    ctx.session.flush()
    return thread_out(ctx, settings, t)


# --- Pièces jointes ---


def safe_name(filename: str) -> str:
    name = Path(filename or "fichier").name
    name = re.sub(r"[\x00-\x1f/\\:*?\"<>|]+", "_", name).strip(" .") or "fichier"
    return name[:200]


@router.post("/threads/{kind}/{target_id}/attachments", response_model=ThreadOut, status_code=201)
def upload(
    kind: Kind,
    target_id: uuid.UUID,
    ctx: Ctx,
    settings: SettingsDep,
    file: Annotated[UploadFile, File()],
) -> ThreadOut:
    t = target_of(ctx, kind, target_id)
    need_write(t)
    _store(ctx, settings, t, file)
    return thread_out(ctx, settings, t)


class ImageOut(BaseModel):
    id: uuid.UUID
    filename: str


#: Signatures des formats d'image acceptés dans le texte
MAGIC = (bytes.fromhex("89504e470d0a1a0a"), bytes.fromhex("ffd8ff"), b"GIF87a", b"GIF89a")


@router.post("/images/{kind}/{target_id}", response_model=ImageOut, status_code=201)
def upload_image(
    kind: ImageKind,
    target_id: uuid.UUID,
    ctx: Ctx,
    settings: SettingsDep,
    file: Annotated[UploadFile, File()],
) -> ImageOut:
    """Image collée ou glissée dans un texte (0.1.14) : rangée en pièce jointe de l'objet, avec
    ses droits ; le texte la désigne par `![nom](piece:<id>)`."""
    t = target_of(ctx, kind, target_id)
    need_write(t)
    a = _store(ctx, settings, t, file, images=True)
    return ImageOut(id=a.id, filename=a.filename)


def _store(ctx: Context, settings, t: Target, file: UploadFile, images: bool = False) -> Attachment:
    name = safe_name(file.filename or "")
    ext = Path(name).suffix.lower()
    if images and ext not in IMAGES:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Seules les images PNG, JPEG, GIF ou WebP s'insèrent dans le texte",
        )
    if ext not in EXTENSIONS:
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "discussion.file_type_refused",
            "Type de fichier non accepté ({ext}) : documents, tableurs, présentations, images, "
            "archives",
            {"ext": ext or "sans extension"},
        )
    limit = settings.attachment_max_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise too_large(settings.attachment_max_mb)
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Fichier vide")
    webp = data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if images and not (data.startswith(MAGIC) or webp):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ce fichier n'est pas une image")
    from app.platform.quotas import check_storage

    check_storage(ctx, len(data))
    from app.organisation.macros import guard as refuse_macros

    refuse_macros(ctx.session, ctx.tenant, data, name, ctx.user.name, ctx.user.id)
    from app.organisation.antivirus import guard

    scanned = guard(
        ctx.session,
        ctx.tenant,
        settings,
        data,
        name,
        ctx.user.name,
        ctx.user.id,
        t.project.id if t.project else None,
    )
    entry = None
    if not images and t.kind == "task" and t.project is not None:
        # Stockage de l'entreprise (1.0.2) : rangée dans « Tâches » du dossier du projet
        from app.collaboration.storage import TASKS, to_source

        entry = to_source(ctx, settings, t.project, TASKS, name, data)
    key = "" if entry else f"attachments/{ctx.tenant.id}/{uuid.uuid4()}{ext}"
    if key:
        path = Path(settings.storage_dir) / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    a = Attachment(
        tenant_id=ctx.tenant.id,
        project_id=t.project.id if t.project else None,
        target_type=t.kind,
        target_id=t.id,
        filename=name,
        content_type=TYPES.get(ext, "application/octet-stream"),
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        storage_key=key,
        user_id=ctx.user.id,
        author=ctx.user.name,
        scanned_at=datetime.now(UTC) if scanned else None,
        source_ref=entry.ref if entry else None,
        source_url=entry.url if entry else None,
    )
    ctx.session.add(a)
    added = "Image ajoutée" if images else "Document ajouté"
    journal(ctx, t, "attachment", f"{added} : {name}")
    ctx.session.flush()
    return a


def _attachment(
    ctx: Context, attachment_id: uuid.UUID, removed: bool = False
) -> tuple[Attachment, Target]:
    """Un document en place (ou, avec `removed`, un document retiré encore restaurable)."""
    a = ctx.session.get(Attachment, attachment_id)
    if a is None or a.tenant_id != ctx.tenant.id or a.purged_at or bool(a.deleted_at) != removed:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document introuvable")
    t = target_of(ctx, a.target_type, a.target_id)
    # La corbeille d'un fil n'est visible que de l'auteur du document et du responsable
    if removed and a.user_id != ctx.user.id and not t.can_moderate:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document introuvable")
    return a, t


@router.get("/attachments/{attachment_id}")
def download(attachment_id: uuid.UUID, ctx: Ctx, settings: SettingsDep):
    a = ctx.session.get(Attachment, attachment_id)
    if a is None or a.tenant_id != ctx.tenant.id or a.deleted_at:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document introuvable")
    if not (a.target_type == "project" and vendor_may_open(ctx, a)):
        target_of(ctx, a.target_type, a.target_id)
    if a.source_ref:
        # Chez la source (1.0.2) : on y ouvre le fichier, qui redemande l'identité au besoin
        return RedirectResponse(a.source_url or "/", status_code=303)
    path = Path(settings.storage_dir) / a.storage_key
    if not a.storage_key or not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fichier absent du stockage")
    inline = Path(a.filename).suffix.lower() in INLINE
    return FileResponse(
        path,
        media_type=a.content_type,
        filename=a.filename,
        content_disposition_type="inline" if inline else "attachment",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self'",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/attachments/{attachment_id}", response_model=ThreadOut)
def remove(attachment_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> ThreadOut:
    """Retirer : le document quitte le fil mais reste restaurable (corbeille), fichier compris."""
    a, t = _attachment(ctx, attachment_id)
    if a.user_id != ctx.user.id and not t.can_moderate:
        raise forbidden("L'auteur ou le responsable retire un document")
    a.deleted_at = datetime.now(UTC)
    a.deleted_by = ctx.user.name
    days = settings.attachment_retention_days
    journal(ctx, t, "attachment", f"Document retiré : {a.filename} (restaurable {days} jours)")
    ctx.session.flush()
    return thread_out(ctx, settings, t)


@router.post("/attachments/{attachment_id}/restore", response_model=ThreadOut)
def restore(attachment_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> ThreadOut:
    a, t = _attachment(ctx, attachment_id, removed=True)
    if not a.source_ref and not (Path(settings.storage_dir) / a.storage_key).exists():
        raise HTTPException(status.HTTP_409_CONFLICT, "Le fichier n'est plus au stockage")
    a.deleted_at, a.deleted_by = None, None
    journal(ctx, t, "attachment", f"Document restauré : {a.filename}")
    ctx.session.flush()
    return thread_out(ctx, settings, t)


@router.post("/attachments/{attachment_id}/purge", response_model=ThreadOut)
def purge(attachment_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> ThreadOut:
    """Supprimer définitivement un document déjà retiré : le fichier est effacé du stockage."""
    a, t = _attachment(ctx, attachment_id, removed=True)
    if a.storage_key:  # chez la source (1.0.2), sa corbeille fait foi
        (Path(settings.storage_dir) / a.storage_key).unlink(missing_ok=True)
    a.purged_at = datetime.now(UTC)
    journal(ctx, t, "attachment", f"Document supprimé définitivement : {a.filename}")
    ctx.session.flush()
    return thread_out(ctx, settings, t)


# --- Compteurs d'un projet (pastilles du planning et de la fiche) ---


@router.get("/projects/{project_id}/threads")
def project_counts(project_id: uuid.UUID, ctx: Ctx) -> dict:
    """Nombre de messages et de documents par objet du projet, selon ce que la personne voit."""
    project, access = project_for(ctx, project_id, "read")
    shared = shared_with(ctx, project, access)
    visible_tasks = {t.id for t in project.tasks if shared is None or t.id in shared}
    ids = set(visible_tasks) | ({project.id} if not access.vendor_view else set())
    out: dict[str, dict] = {}
    for model, key, extra in (
        (Comment, "comments", Comment.deleted_at.is_(None)),
        (Attachment, "attachments", Attachment.deleted_at.is_(None)),
    ):
        rows = ctx.session.execute(
            select(model.target_id, func.count())
            .where(model.project_id == project.id, extra)
            .group_by(model.target_id)
        ).all()
        for tid, n in rows:
            if tid in ids:
                out.setdefault(str(tid), {"comments": 0, "attachments": 0})[key] = n
    return out


# --- Recherche dans les échanges (rc.14) : écran et outil de l'assistant ---

SEARCH_SCAN = 400  # messages examinés au plus, des plus récents aux plus anciens
SEARCH_LIMIT = 20


class FoundMessage(BaseModel):
    thread: str  # « Messagerie et agendas », « Pilote (Messagerie et agendas) »
    kind: str
    link: str
    author: str
    created_at: datetime
    excerpt: str


def _words(q: str) -> list[str]:
    return [w for w in re.findall(r"\w+", q.lower()) if len(w) >= 3][:6]


def search_messages(
    ctx: Context,
    q: str | None = None,
    person: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    project_id: uuid.UUID | None = None,
    limit: int = SEARCH_LIMIT,
) -> list[FoundMessage]:
    """Messages des fils lisibles par la personne : par mot, auteur et période.

    Les droits sont ceux de l'écran, recalculés fil par fil (`target_of`) : un fil illisible ne
    sort jamais, un projet invisible reste introuvable. Messages supprimés exclus.
    """
    stmt = select(Comment).where(Comment.tenant_id == ctx.tenant.id, Comment.deleted_at.is_(None))
    words = _words(q or "")
    if words:
        from sqlalchemy import or_

        stmt = stmt.where(or_(*(func.lower(Comment.body).contains(w) for w in words)))
    if person and person.strip():
        stmt = stmt.where(func.lower(Comment.author).contains(person.strip().lower()))
    if since:
        stmt = stmt.where(Comment.created_at >= since)
    if until:
        stmt = stmt.where(Comment.created_at <= until)
    if project_id:
        stmt = stmt.where(Comment.project_id == project_id)
    rows = ctx.session.scalars(stmt.order_by(Comment.created_at.desc()).limit(SEARCH_SCAN))
    readable: dict[tuple[str, uuid.UUID], Target | None] = {}
    out: list[FoundMessage] = []
    for c in rows:
        key = (c.target_type, c.target_id)
        if key not in readable:
            try:
                readable[key] = target_of(ctx, c.target_type, c.target_id)
            except HTTPException:
                readable[key] = None
        t = readable[key]
        if t is None:
            continue
        out.append(
            FoundMessage(
                thread=t.label,
                kind=t.kind,
                link=links.message(t.kind, t.link, c.id),
                author=c.author,
                created_at=c.created_at,
                excerpt=plain(c.body)[:600],
            )
        )
        if len(out) >= limit:
            break
    return out


@router.get("/threads/search", response_model=list[FoundMessage])
def search_threads(
    ctx: Ctx,
    q: str | None = None,
    person: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> list[FoundMessage]:
    if not (q or person or since or until):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Précisez un mot, une personne ou une période"
        )
    return search_messages(ctx, q, person, since, until)


# --- Lecture d'un document joint par l'assistant (rc.14) ---


def read_attachment_text(ctx: Context, settings, attachment_id: uuid.UUID) -> tuple[str, str]:
    """Texte d'un document en place, avec les droits de la personne (comme le téléchargement)."""
    from app.ai.documents import extract_text

    a, _ = _attachment(ctx, attachment_id)
    path = Path(settings.storage_dir) / a.storage_key
    # Rangé chez la source (1.0.2) : l'assistant ne lit pas le contenu d'un fichier de la source
    if not a.storage_key or not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fichier absent du stockage")
    return a.filename, extract_text(a.filename, path.read_bytes())
