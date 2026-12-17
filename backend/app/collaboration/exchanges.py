"""Échanges : « Mes échanges » et discussions déléguées (lot DK, rc.10 ; issue #117, décision du
31 octobre).

Pas de chat interne : il doublerait les fils d'échanges (projet, tâche, séance, demande) et
sortirait du cadre de droits. L'organisation règle son module de discussion :

- **interne** (par défaut) : les fils d'échanges existants, rassemblés pour chacun dans
  « Mes échanges » (fils où la personne a écrit, a été mentionnée, ou qu'elle suit : un fil
  qu'une de ses notifications désigne, une demande qu'elle a déposée) ;
- **délégué** : en plus des fils, un bouton « Discuter » sur une tâche, un projet ou une personne
  ouvre l'outil de l'organisation (Teams par lien de conversation, sans application enregistrée ;
  Slack, Mattermost ou autre par un modèle de lien https).

Droits, recalculés à chaque lecture :
- un fil devenu illisible disparaît de « Mes échanges » (mêmes règles que `discussion.target_of`) ;
- seuls sortent vers l'outil le titre de l'élément et son lien Setlines : jamais de contenu, de
  montant ni de risque ;
- les personnes jointes sont celles qui peuvent lire l'élément ; un projet invisible (dont un
  projet confidentiel vu d'en haut) est introuvable ; un prestataire ne discute que de ses tâches ;
  discuter avec une personne nommée est réservé aux membres (comme l'annuaire).
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Literal
from urllib.parse import quote, urlparse

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import String, cast, select

from app.collaboration.discussion import Target, target_of, user_can_read
from app.core import links
from app.core.auth import Context, Ctx, SettingsDep, aware
from app.core.batch import MAX_BATCH, BatchOut, run_batch
from app.core.refusals import Refusal
from app.core.richtext import plain
from app.models import (
    AccountType,
    Comment,
    Membership,
    Notification,
    Request,
    RoleAssignment,
    Scope,
    Task,
    TeamMember,
    User,
)

router = APIRouter(prefix="/api", tags=["échanges"])

Mode = Literal["internal", "delegated"]
Tool = Literal["teams", "slack", "mattermost", "other"]
TOOL_LABEL = {
    "teams": "Teams",
    "slack": "Slack",
    "mattermost": "Mattermost",
    "other": "Autre outil",
}
TEAMS = "https://teams.microsoft.com/l/chat/0/0"
MAX_PEOPLE = 30
THREADS = ("project", "task", "meeting", "request", "story")


# --- Réglage de l'organisation ---


class DiscussionsOut(BaseModel):
    mode: Mode
    tool: Tool | None
    template: str | None
    tools: dict[str, str] = TOOL_LABEL


class DiscussionsIn(BaseModel):
    mode: Mode
    tool: Tool | None = None
    template: str | None = Field(default=None, max_length=500)


def check_template(template: str) -> str:
    """Un modèle de lien sûr : https, une adresse de serveur fixe, aucune variable inconnue."""
    t = template.strip()
    bad = HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "Modèle de lien : une adresse https://, avec au plus les variables "
        "{emails}, {topic}, {url}",
    )
    if not t.lower().startswith("https://") or "javascript:" in t.lower():
        raise bad
    if any(ord(c) < 33 or c in "<>\"'\\`" for c in t):
        raise bad
    unknown = re.sub(r"\{(emails|topic|url)\}", "", t)
    if "{" in unknown or "}" in unknown:
        raise bad
    host = urlparse(t).netloc
    if not host or "{" in host or "@" in host:
        raise bad
    return t


def settings_out(ctx: Context) -> DiscussionsOut:
    t = ctx.tenant
    delegated = t.discussion_mode == "delegated"
    return DiscussionsOut(
        mode="delegated" if delegated else "internal",
        tool=t.discussion_tool if delegated else None,
        template=t.discussion_template,
    )


@router.get("/admin/discussions", response_model=DiscussionsOut)
def read_discussions(ctx: Ctx) -> DiscussionsOut:
    ctx.require_admin()
    return settings_out(ctx)


@router.put("/admin/discussions", response_model=DiscussionsOut)
def write_discussions(body: DiscussionsIn, ctx: Ctx) -> DiscussionsOut:
    ctx.require_admin()
    if ctx.tenant.is_demo:
        # La démonstration est partagée : ce réglage changerait l'écran de tous les visiteurs
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Démonstration partagée : le réglage des discussions n'y change pas",
        )
    tenant = ctx.tenant
    if body.mode == "internal":
        tenant.discussion_mode, tenant.discussion_tool = "internal", None
        # Le modèle saisi est gardé : repasser en délégué le retrouve
        if body.template:
            tenant.discussion_template = check_template(body.template)
        ctx.log("discussions", "Discussions : fils d'échanges internes")
    else:
        if body.tool is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choisissez l'outil")
        template = check_template(body.template) if body.template else None
        if body.tool != "teams" and not template:
            raise Refusal(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "exchange.link_template_required",
                "{tool_label} : indiquez le modèle de lien",
                {"tool_label": TOOL_LABEL[body.tool]},
            )
        tenant.discussion_mode, tenant.discussion_tool = "delegated", body.tool
        if template:
            tenant.discussion_template = template
        ctx.log("discussions", f"Discussions déléguées à {TOOL_LABEL[body.tool]}")
    ctx.session.flush()
    return settings_out(ctx)


# --- Liens « Discuter » ---


def build_link(tool: str, template: str | None, emails: list[str], topic: str, url: str) -> str:
    """Le lien vers l'outil : seuls les adresses, le titre et le lien Setlines y figurent,
    chacun encodé (aucune valeur ne peut changer de partie d'adresse)."""
    if tool == "teams":
        parts = [f"users={quote(','.join(emails), safe='@,')}"]
        if topic:
            parts.append(f"topicName={quote(topic, safe='')}")
        if url:
            parts.append(f"message={quote(url, safe='')}")
        return f"{TEAMS}?{'&'.join(parts)}"
    if not template:
        raise HTTPException(status.HTTP_409_CONFLICT, "Le modèle de lien n'est pas réglé")
    link = check_template(template)
    values = {
        "{emails}": quote(",".join(emails), safe="@,"),
        "{topic}": quote(topic, safe=""),
        "{url}": quote(url, safe=""),
    }
    return re.sub(r"\{(emails|topic|url)\}", lambda m: values[m.group(0)], link)


class DiscussOut(BaseModel):
    tool: Tool
    tool_label: str
    #: Vide quand personne d'autre ne peut être joint
    url: str | None
    #: Personnes jointes (noms), pour l'infobulle du bouton
    people: list[str]


def _delegated(ctx: Context) -> tuple[str, str | None]:
    t = ctx.tenant
    if t.discussion_mode != "delegated" or not t.discussion_tool:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Discussions internes : aucun outil n'est délégué"
        )
    return t.discussion_tool, t.discussion_template


def _active(ctx: Context, user_ids) -> dict[uuid.UUID, User]:
    """Les personnes actives de l'organisation, hors soi-même."""
    ids = {u for u in user_ids if u and u != ctx.user.id}
    if not ids:
        return {}
    rows = ctx.session.scalars(
        select(Membership).where(
            Membership.tenant_id == ctx.tenant.id,
            Membership.user_id.in_(ids),
            Membership.active.is_(True),
        )
    ).all()
    return {m.user_id: m.user for m in rows}


def _readers(ctx: Context, target: Target, user_ids) -> list[User]:
    """Parmi ces personnes, celles qui peuvent lire l'élément (règle des mentions)."""
    people = _active(ctx, user_ids)
    kept = [u for uid, u in people.items() if user_can_read(ctx, target, uid)]
    return sorted(kept, key=lambda u: u.name)[:MAX_PEOPLE]


def _project_people(ctx: Context, project_id: uuid.UUID) -> set[uuid.UUID]:
    """Équipage déclaré du projet : personnes nommées et membres des équipes nommées."""
    rows = ctx.session.scalars(
        select(RoleAssignment).where(
            RoleAssignment.tenant_id == ctx.tenant.id,
            RoleAssignment.scope == Scope.project,
            RoleAssignment.scope_id == project_id,
        )
    ).all()
    ids = {r.user_id for r in rows if r.user_id}
    teams = {r.team_id for r in rows if r.team_id}
    if teams:
        ids |= set(
            ctx.session.scalars(select(TeamMember.user_id).where(TeamMember.team_id.in_(teams)))
        )
    return ids


def _origin(settings) -> str:
    return settings.public_url.rstrip("/")


@router.get("/discuss/{kind}/{target_id}", response_model=DiscussOut)
def discuss(
    kind: Literal["task", "project", "person"],
    target_id: uuid.UUID,
    ctx: Ctx,
    settings: SettingsDep,
) -> DiscussOut:
    tool, template = _delegated(ctx)
    if kind == "person":
        # Comme l'annuaire : réservé aux membres de l'organisation
        ctx.require_member()
        people = list(_active(ctx, [target_id]).values())
        if not people:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Personne introuvable")
        topic, url = "", ""
    else:
        target = target_of(ctx, kind, target_id)
        if kind == "task":
            task = ctx.session.get(Task, target.id)
            vendor = ctx.actor.account_type == AccountType.vendor
            if vendor and task.company_id != ctx.actor.company_id:
                # Un prestataire ne discute que des tâches confiées à son entreprise
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Tâche introuvable")
            people = _readers(ctx, target, [task.assignee_id])
            topic = task.name
        else:
            people = _readers(ctx, target, _project_people(ctx, target.id))
            topic = target.project.name
        url = f"{_origin(settings)}/{target.link}"
    emails = [u.email for u in people]
    return DiscussOut(
        tool=tool,
        tool_label=TOOL_LABEL[tool],
        url=build_link(tool, template, emails, topic, url) if emails else None,
        people=[u.name for u in people],
    )


# --- Mes échanges ---


class ExchangeOut(BaseModel):
    kind: str
    target_id: uuid.UUID
    title: str
    #: Code de l'élément (T-45, S-3, D-12…) et de son projet, aux mêmes conditions (1.2.1)
    code: str | None = None
    #: Projet de l'élément, nommé seulement s'il est lisible
    project_id: uuid.UUID | None
    project_name: str | None
    project_code: str | None = None
    link: str
    last_at: datetime | None
    last_author: str | None
    excerpt: str | None
    messages: int
    #: Notifications non lues qui désignent ce fil (marquées lues à l'ouverture)
    unread_ids: list[uuid.UUID]
    why: list[Literal["wrote", "mentioned", "followed"]]
    can_write: bool


def _candidates(ctx: Context) -> dict[tuple[str, uuid.UUID], set[str]]:
    me, tenant = ctx.user.id, ctx.tenant.id
    found: dict[tuple[str, uuid.UUID], set[str]] = {}

    def add(kind, tid, why):
        if kind in THREADS and tid is not None:
            found.setdefault((kind, tid), set()).add(why)

    for kind, tid in ctx.session.execute(
        select(Comment.target_type, Comment.target_id)
        .where(Comment.tenant_id == tenant, Comment.user_id == me)
        .distinct()
    ):
        add(kind, tid, "wrote")
    for kind, tid, mentions in ctx.session.execute(
        select(Comment.target_type, Comment.target_id, Comment.mentions).where(
            Comment.tenant_id == tenant,
            Comment.deleted_at.is_(None),
            cast(Comment.mentions, String).contains(str(me)),
        )
    ):
        if any(m.get("id") == str(me) for m in mentions or []):
            add(kind, tid, "mentioned")
    for kind, tid in ctx.session.execute(
        select(Notification.thread_type, Notification.thread_id)
        .where(
            Notification.tenant_id == tenant,
            Notification.user_id == me,
            Notification.thread_id.is_not(None),
        )
        .distinct()
    ):
        add(kind, tid, "followed")
    if ctx.actor.is_member:
        for rid in ctx.session.scalars(
            select(Request.id).where(Request.tenant_id == tenant, Request.requester_id == me)
        ):
            add("request", rid, "followed")
    return found


def _last(ctx: Context, t: Target) -> tuple[int, datetime | None, str | None, str | None]:
    """Nombre de messages, puis date, auteur et extrait du dernier."""
    rows = ctx.session.scalars(
        select(Comment)
        .where(
            Comment.target_type == t.kind,
            Comment.target_id == t.id,
            Comment.deleted_at.is_(None),
        )
        .order_by(Comment.created_at)
    ).all()
    if not rows:
        return 0, None, None, None
    last = rows[-1]
    return len(rows), last.created_at, last.author, plain(last.body)


def _title(t: Target) -> str:
    suffix = f" ({t.project.name})" if t.project else ""
    return t.label[: -len(suffix)] if suffix and t.label.endswith(suffix) else t.label


@router.get("/exchanges", response_model=list[ExchangeOut])
def my_exchanges(ctx: Ctx) -> list[ExchangeOut]:
    """Mes échanges, recalculés à chaque lecture avec les droits du moment : un fil devenu
    illisible disparaît, sans que son titre ni son projet soient révélés."""
    unread: dict[tuple[str, uuid.UUID], list[uuid.UUID]] = {}
    for nid, kind, tid in ctx.session.execute(
        select(Notification.id, Notification.thread_type, Notification.thread_id).where(
            Notification.tenant_id == ctx.tenant.id,
            Notification.user_id == ctx.user.id,
            Notification.thread_id.is_not(None),
            Notification.read_at.is_(None),
        )
    ):
        unread.setdefault((kind, tid), []).append(nid)
    out: list[ExchangeOut] = []
    for (kind, tid), why in _candidates(ctx).items():
        try:
            t = target_of(ctx, kind, tid)
        except HTTPException:
            continue
        count, last_at, author, body = _last(ctx, t)
        if not count and "followed" not in why:
            continue
        project = t.project if t.project and ctx.access(t.project.id).can_read else None
        excerpt = " ".join(body.split())[:160] if body else None
        out.append(
            ExchangeOut(
                kind=kind,
                target_id=t.id,
                title=_title(t),
                code=t.code,
                project_id=project.id if project else None,
                project_name=project.name if project else None,
                project_code=project.code if project else None,
                link=links.thread(kind, t.link),
                last_at=last_at,
                last_author=author,
                excerpt=excerpt,
                messages=count,
                unread_ids=unread.get((kind, tid), []),
                why=sorted(why, key=["wrote", "mentioned", "followed"].index),
                can_write=t.can_write,
            )
        )
    floor = aware(datetime.min)
    out.sort(key=lambda e: aware(e.last_at) if e.last_at else floor, reverse=True)
    return out[:60]


# --- Demander un point (E15, 0.3.0) ---


class PointIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


@router.post("/projects/{project_id}/point", status_code=201)
def ask_for_point(project_id: uuid.UUID, body: PointIn, ctx: Ctx, settings: SettingsDep) -> dict:
    """Un décideur qui lit le projet sans le modifier (élu, DGS ; commanditaire, dirigeant)
    demande un point : son message entre au fil du projet et ses responsables sont prévenus
    aussitôt. Mêmes droits qu'écrire dans les échanges du projet (`Access.can_comment`)."""
    _point_rate(ctx)
    return {"told": _ask_point(project_id, body, ctx, settings)}


#: Points demandés par personne et par heure, un lot comptant pour un (panel « après » de la
#: 0.8.0, sécurité ; 1.0.0) : de quoi travailler, pas de quoi submerger des responsables
POINT_RATE = (30, 3600.0)


def _point_rate(ctx: Context) -> None:
    from app.identity.security import limiter

    if not limiter.allow(f"point:{ctx.user.id}", *POINT_RATE):
        raise Refusal(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "point.too_many",
            "Trop de points demandés en une heure : réessayez plus tard",
        )


def _ask_point(
    project_id: uuid.UUID,
    body: PointIn,
    ctx: Context,
    settings,
    emailed: set[uuid.UUID] | None = None,
    fresh: set[uuid.UUID] | None = None,
) -> int:
    """Le point demandé sur un projet ; le nombre de personnes prévenues. `emailed` (lot de
    projets, 0.8.0) : une personne déjà prévenue par courriel dans le lot ne l'est plus que dans
    l'application, pour qu'un lot de 200 projets n'envoie pas 200 courriels au même responsable ;
    `fresh` reçoit les personnes prévenues par courriel sur ce projet."""
    from app.collaboration.discussion import CommentIn, add_comment, journal
    from app.collaboration.notify import notify
    from app.models import Role

    add_comment("project", project_id, CommentIn(body=body.body), ctx, settings)
    t = target_of(ctx, "project", project_id)
    c = ctx.session.scalars(
        select(Comment)
        .where(Comment.target_id == t.id, Comment.user_id == ctx.user.id)
        .order_by(Comment.created_at.desc())
        .limit(1)
    ).one()
    journal(ctx, t, "point", f"Point demandé par {ctx.user.name}")
    managers: set[uuid.UUID] = {
        uid
        for uid in ctx.session.scalars(
            select(RoleAssignment.user_id).where(
                RoleAssignment.tenant_id == ctx.tenant.id,
                RoleAssignment.scope == Scope.project,
                RoleAssignment.scope_id == t.id,
                RoleAssignment.role == Role.manager,
                RoleAssignment.user_id.is_not(None),
            )
        )
        if uid is not None
    }
    told = 0
    for uid in managers - {ctx.user.id}:
        if not user_can_read(ctx, t, uid):
            continue
        urgent = emailed is None or uid not in emailed
        sent = (
            notify(
                ctx.session,
                settings,
                ctx.tenant.id,
                uid,
                key=f"point:{c.id}:{uid}",
                kind="message",
                title=f"{ctx.user.name} demande un point sur {t.label}",
                body=plain(body.body)[:160],
                link=links.message(t.kind, t.link, c.id),
                urgent=urgent,
                project_id=t.id,
                thread=(t.kind, t.id),
                code=t.code,
            )
            is not None
        )
        told += sent
        # Seul un courriel réellement parti compte (relecture de la 0.8.0)
        if sent and urgent and fresh is not None:
            fresh.add(uid)
    return told


class ProjectBatchIn(BaseModel):
    """Action groupée sur des projets (0.8.0) : demander un point à leurs responsables."""

    ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_BATCH)
    action: Literal["point"]
    body: str = Field(min_length=1, max_length=2000)


class ProjectBatchOut(BatchOut):
    #: Personnes prévenues, tous projets confondus
    told: int = 0


@router.post("/projects/batch", response_model=ProjectBatchOut)
def projects_batch(body: ProjectBatchIn, ctx: Ctx, settings: SettingsDep) -> ProjectBatchOut:
    """Demander un point sur plusieurs projets à la fois : chaque projet passe par
    `ask_for_point`, avec ses droits (écrire dans les échanges du projet)."""
    _point_rate(ctx)
    told = 0
    emailed: set[uuid.UUID] = set()

    def one(project_id: uuid.UUID) -> None:
        nonlocal told
        # Les courriels d'un projet refusé ne partent pas : ses destinataires ne comptent
        # comme prévenus qu'une fois le projet fait
        fresh: set[uuid.UUID] = set()
        told += _ask_point(project_id, PointIn(body=body.body), ctx, settings, emailed, fresh)
        emailed.update(fresh)

    out = run_batch(ctx, body.ids, one)
    return ProjectBatchOut(**out.model_dump(), told=told)
