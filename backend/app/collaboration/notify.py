"""Notifications (lot L8, cahier des charges 8 ter).

Par défaut, une notification attend le résumé quotidien ; seules les alertes urgentes (invitation,
action en retard, date protégée menacée) partent aussitôt par courriel. Chacun règle ce qu'il
reçoit (résumé, alertes) sur son adhésion à l'organisation.

Une notification ne dit rien que son destinataire ne pourrait lire : elle n'est créée que si la
personne a accès au projet concerné (mêmes droits que l'API, cahier des charges 8 quater).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Body, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core import background
from app.core.access import Access, access
from app.core.auth import Context, Ctx, SettingsDep, load_actor, load_actors, send_mail
from app.core.codes import format_code
from app.core.config import Settings
from app.core.i18n import lang_of, t, translate
from app.core.richtext import plain
from app.models import Membership, Notification, User

router = APIRouter(prefix="/api/notifications", tags=["notifications"])

#: Fils d'échanges où l'on répond depuis « À traiter » (ceux de `discussion.target_of`)
THREAD_KINDS = ("project", "task", "meeting", "request", "story")


def access_of(ctx: Context, user_id: uuid.UUID, project_id: uuid.UUID) -> Access | None:
    """Droits d'une autre personne sur un projet (pour décider si on peut la notifier)."""
    membership = ctx.session.scalar(
        select(Membership).where(
            Membership.tenant_id == ctx.tenant.id,
            Membership.user_id == user_id,
            Membership.active.is_(True),
        )
    )
    if membership is None or project_id not in ctx.directory.projects:
        return None
    actor = load_actor(ctx.session, membership)
    return access(actor, ctx.directory.place(project_id), ctx.today)


def can_receive(ctx: Context, user_id: uuid.UUID, project_id: uuid.UUID) -> bool:
    """Peut recevoir une demande : lit le projet et n'est pas prestataire."""
    a = access_of(ctx, user_id, project_id)
    return a is not None and a.can_read and not a.vendor_view


def can_arbitrate(ctx: Context, user_id: uuid.UUID, project_id: uuid.UUID) -> bool:
    """Peut recevoir un arbitrage : le reçoit et lit les arbitrages du projet. L'invité client ne
    les lit pas (décision Q3 du 17/11) : il n'est plus proposé, plutôt que de recevoir une demande
    qu'il ne retrouve pas (vérification de la 1.0.8, 1.2.0)."""
    a = access_of(ctx, user_id, project_id)
    return can_receive(ctx, user_id, project_id) and a is not None and a.can_see_risks


def accesses_of(ctx: Context, user_ids, project_id: uuid.UUID) -> dict[uuid.UUID, Access | None]:
    """`access_of` pour plusieurs personnes, leurs droits lus en une fois (1.1.1, profilage :
    le planning relisait ceux de chaque collègue, trois requêtes par personne). Lus à chaque
    appel, jamais gardés d'une requête à l'autre."""
    actors = load_actors(ctx.session, ctx.tenant.id, user_ids)
    if project_id not in ctx.directory.projects:
        return dict.fromkeys(actors)
    place = ctx.directory.place(project_id)
    return {u: access(a, place, ctx.today) if a else None for u, a in actors.items()}


def notify(
    session,
    settings: Settings,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    key: str,
    kind: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    urgent: bool = False,
    reply_to: str | None = None,
    project_id: uuid.UUID | None = None,
    thread: tuple[str, uuid.UUID] | None = None,
    subject_ref: str | None = None,
    code: str | None = None,
) -> Notification | None:
    """Crée la notification (une seule fois par clé) ; envoie tout de suite si urgente et voulue.

    `project_id` range la notification sous son projet ; `thread` (type, id : project, task,
    meeting, request) désigne le fil d'échanges où l'on peut répondre depuis « À traiter ». Ce
    ne sont que des références : nom du projet et droit de répondre se relisent à chaque lecture.
    `code` (1.2.0) : code court de l'objet concerné, mis devant le titre dans l'objet du courriel
    (« [Setlines] [T-45] … ») ; le titre de la notification, traduit par gabarit, n'en a pas.
    """
    # Texte enrichi (0.1.14) : la mise en page ne passe pas dans la notification ni le courriel
    title = plain(title)
    body = plain(body) if body else body
    exists = session.scalar(
        select(Notification).where(Notification.user_id == user_id, Notification.key == key)
    )
    if exists is not None:
        return None
    n = Notification(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        user_id=user_id,
        key=key[:200],
        kind=kind,
        title=title[:300],
        body=body,
        link=link,
        urgent=urgent,
        project_id=project_id,
        thread_type=thread[0] if thread else None,
        thread_id=thread[1] if thread else None,
    )
    session.add(n)
    if urgent:
        membership = session.scalar(
            select(Membership).where(
                Membership.tenant_id == tenant_id, Membership.user_id == user_id
            )
        )
        user = session.get(User, user_id)
        if membership is not None and membership.notify_urgent and user is not None:
            # Langue du destinataire (lot LB) : celle de son compte, jamais celle de l'écran de
            # la personne qui déclenche la notification
            lang = lang_of(user, fallback_to_request=False)
            url = f"{settings.public_url.rstrip('/')}/{link}" if link else settings.public_url
            text = f"{translate(body or title, lang)}\n\n{url}"
            if reply_to:
                text += "\n\n" + t(lang, "Répondez à ce courriel : votre réponse s'ajoute au fil.")
            shown = translate(title, lang)
            if code:
                shown = f"[{code}] {shown}"
            subject = t(lang, "[Setlines] {title}", title=shown) + (
                f" {subject_ref}" if subject_ref else ""
            )
            # En arrière-plan, après validation (1.0.4) : l'action qui notifie n'attend pas le
            # serveur de courriel, et rien ne part pour une écriture annulée
            to = user.email
            background.mail(
                session, lambda: send_mail(settings, to, subject, text, reply_to=reply_to)
            )
            n.emailed_at = datetime.now(UTC)
    return n


def digest_body(items: list[Notification], settings: Settings, lang: str = "fr") -> str:
    base = settings.public_url.rstrip("/")
    lines = [t(lang, "Voici ce qui s'est passé dans Setlines depuis votre dernier résumé :"), ""]
    for n in items:
        lines.append(f"• {translate(n.title, lang)}")
        if n.body:
            lines.append(f"  {translate(n.body, lang)}")
        if n.link:
            lines.append(f"  {base}/{n.link}")
    lines += ["", t(lang, "Réglez ce que vous recevez depuis le centre de notifications.")]
    return "\n".join(lines)


def send_digests(session, settings: Settings) -> int:
    """Un courriel par personne avec ses notifications non lues et pas encore envoyées.
    Renvoie le nombre de courriels."""
    sent = 0
    pending = session.scalars(
        select(Notification)
        .where(Notification.read_at.is_(None), Notification.emailed_at.is_(None))
        .order_by(Notification.user_id, Notification.created_at)
    ).all()
    by_user: dict = {}
    for n in pending:
        by_user.setdefault((n.tenant_id, n.user_id), []).append(n)
    now = datetime.now(UTC)
    for (tenant_id, user_id), items in by_user.items():
        membership = session.scalar(
            select(Membership).where(
                Membership.tenant_id == tenant_id, Membership.user_id == user_id
            )
        )
        user = session.get(User, user_id)
        if membership is None or user is None or not membership.notify_digest:
            continue
        lang = lang_of(user, fallback_to_request=False)
        plural = "s" if len(items) > 1 else ""
        send_mail(
            settings,
            user.email,
            t(lang, f"[Setlines] Votre résumé : {{count}} nouveauté{plural}", count=len(items)),
            digest_body(items, settings, lang),
        )
        for n in items:
            n.emailed_at = now
        sent += 1
    return sent


# --- Centre de notifications ---


class NotificationOut(BaseModel):
    id: uuid.UUID
    kind: str
    title: str
    body: str | None
    link: str | None
    urgent: bool
    created_at: datetime
    read: bool
    #: Projet concerné, seulement si la personne peut le lire maintenant (sinon « Général »)
    project_id: uuid.UUID | None = None
    project_name: str | None = None
    #: Son code (P-12), aux mêmes conditions (1.2.1)
    project_code: str | None = None
    #: Fil d'échanges où répondre, seulement si la personne peut y écrire maintenant
    thread_type: str | None = None
    thread_id: uuid.UUID | None = None
    can_reply: bool = False


class NotificationsOut(BaseModel):
    items: list[NotificationOut]
    unread: int
    notify_digest: bool
    notify_urgent: bool
    #: Rappel du lundi des feuilles de temps (0.4.3)
    notify_timesheet: bool = True


class ReplyIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class PrefsIn(BaseModel):
    notify_digest: bool | None = None
    notify_urgent: bool | None = None
    notify_timesheet: bool | None = None


def _mine(ctx: Context):
    return select(Notification).where(
        Notification.user_id == ctx.user.id, Notification.tenant_id == ctx.tenant.id
    )


def _project_of(ctx: Context, n: Notification, names: dict) -> tuple[uuid.UUID | None, tuple]:
    """Le projet de la notification, relu avec les droits du moment : un projet devenu
    invisible, ou confidentiel vu d'en haut (ligne masquée), n'est ni nommé ni désigné."""
    a = ctx.access(n.project_id) if n.project_id is not None and n.project_id in names else None
    if a is None or not a.can_read or a.masked:
        return None, (None, None)
    name, number = names[n.project_id]
    return n.project_id, (name, format_code("project", number))


def _names(ctx: Context, rows) -> dict:
    """Noms des projets cités, lus d'une requête (0.1.15, etudes/performances.md) : relire chaque
    projet entier chargeait aussi ses sous-projets, tâches et risques, à chaque ouverture."""
    from app.models import Project

    ids = {n.project_id for n in rows if n.project_id}
    if not ids:
        return {}
    query = select(Project.id, Project.name, Project.number).where(
        Project.id.in_(ids), Project.tenant_id == ctx.tenant.id
    )
    return {pid: (name, number) for pid, name, number in ctx.session.execute(query).all()}


def _writable(ctx: Context, n: Notification):
    """Le fil où répondre, s'il existe et si la personne peut y écrire maintenant (mêmes
    règles que les échanges : `discussion.target_of`) ; sinon None."""
    if n.thread_type not in THREAD_KINDS or n.thread_id is None:
        return None
    from app.collaboration.discussion import target_of

    try:
        t = target_of(ctx, n.thread_type, n.thread_id)
    except HTTPException:
        return None
    return t if t.can_write else None


def center(ctx: Context) -> NotificationsOut:
    rows = ctx.session.scalars(_mine(ctx).order_by(Notification.created_at.desc()).limit(50)).all()
    # Gardées en français, elles se lisent dans la langue de la personne (lot LB)
    lang = lang_of(ctx.user)
    items = []
    names = _names(ctx, rows)
    for n in rows:
        project_id, (project_name, project_code) = _project_of(ctx, n, names)
        thread = _writable(ctx, n)
        items.append(
            NotificationOut(
                id=n.id,
                kind=n.kind,
                title=translate(n.title, lang),
                body=translate(n.body, lang),
                link=n.link,
                urgent=n.urgent,
                created_at=n.created_at,
                read=n.read_at is not None,
                project_id=project_id,
                project_name=project_name,
                project_code=project_code,
                thread_type=thread.kind if thread else None,
                thread_id=thread.id if thread else None,
                can_reply=thread is not None,
            )
        )
    unread = ctx.session.scalar(
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.user_id == ctx.user.id,
            Notification.tenant_id == ctx.tenant.id,
            Notification.read_at.is_(None),
        )
    )
    return NotificationsOut(
        items=items,
        unread=unread or 0,
        notify_digest=ctx.membership.notify_digest,
        notify_urgent=ctx.membership.notify_urgent,
        notify_timesheet=ctx.membership.notify_timesheet,
    )


@router.get("", response_model=NotificationsOut)
def list_notifications(ctx: Ctx) -> NotificationsOut:
    return center(ctx)


@router.post("/read", response_model=NotificationsOut)
def mark_read(ctx: Ctx, ids: Annotated[list[uuid.UUID] | None, Body()] = None) -> NotificationsOut:
    """Marque comme lues les notifications données, ou toutes."""
    now = datetime.now(UTC)
    for n in ctx.session.scalars(_mine(ctx).where(Notification.read_at.is_(None))):
        if ids is None or n.id in ids:
            n.read_at = now
    ctx.session.commit()
    return center(ctx)


@router.post("/{notification_id}/reply", response_model=NotificationsOut, status_code=201)
def reply(
    notification_id: uuid.UUID, body: ReplyIn, ctx: Ctx, settings: SettingsDep
) -> NotificationsOut:
    """Répondre depuis « À traiter » (lot DI) : le message s'écrit dans le fil de la
    notification par la fonction même des échanges, avec ses droits ; puis la notification est
    marquée lue. Une notification d'autrui, ou d'une autre organisation, est introuvable ; un
    fil devenu invisible est introuvable ; un fil où l'on ne peut plus écrire est refusé."""
    n = ctx.session.scalar(_mine(ctx).where(Notification.id == notification_id))
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification introuvable")
    if n.thread_type not in THREAD_KINDS or n.thread_id is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Cette notification n'a pas de fil où répondre"
        )
    if not body.body.strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Message vide")
    if n.thread_type == "request":
        # Le fil d'une demande (0.5.3) : même route que la fiche, qui écrit un message du fil
        from app.collaboration.discussion import target_of
        from app.requests.lineup import comment
        from app.schemas import RequestCommentIn

        t = target_of(ctx, "request", n.thread_id)
        if not t.can_write:
            from app.projects.projects import forbidden

            raise forbidden("Vos droits permettent de lire ce fil, pas d'y écrire")
        comment(n.thread_id, RequestCommentIn(comment=body.body), ctx, settings)
    else:
        from app.collaboration.discussion import CommentIn, add_comment

        add_comment(n.thread_type, n.thread_id, CommentIn(body=body.body), ctx, settings)
    n = ctx.session.get(Notification, notification_id)
    if n.read_at is None:
        n.read_at = datetime.now(UTC)
    ctx.session.commit()
    return center(ctx)


@router.put("/preferences", response_model=NotificationsOut)
def set_preferences(body: PrefsIn, ctx: Ctx) -> NotificationsOut:
    if body.notify_digest is not None:
        ctx.membership.notify_digest = body.notify_digest
    if body.notify_urgent is not None:
        ctx.membership.notify_urgent = body.notify_urgent
    if body.notify_timesheet is not None:
        ctx.membership.notify_timesheet = body.notify_timesheet
    ctx.session.commit()
    return center(ctx)


@router.post("/digest")
def run_digest(ctx: Ctx, settings: SettingsDep) -> dict:
    """Lance la veille et le résumé tout de suite (administration ; d'ordinaire, chaque matin)."""
    ctx.require_admin()
    from app.collaboration.watch import daily

    result = daily(ctx.session, settings, today=ctx.today)
    ctx.session.commit()
    return result
