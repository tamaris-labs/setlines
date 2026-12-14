"""Canaux Teams et Slack (lot L11) : des nouvelles des projets là où les équipes se parlent.

Un canal reçoit ce que tous ses membres peuvent lire, pas davantage. D'où ces règles :
- un canal de projet est posé par le responsable du projet, qui en assume la diffusion ;
  jamais sur un projet confidentiel ;
- un canal d'organisation (administration) ne parle que des projets ouverts ;
- aucun montant, aucun risque, aucun commentaire de météo : un fait, un titre, un lien ;
- l'adresse du webhook vaut droit d'écrire dans le canal : elle est chiffrée et jamais réaffichée.

Les envois se font après l'enregistrement ; un échec n'empêche jamais l'action et reste visible
dans les réglages du canal.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any, Literal
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core import outbound
from app.core.auth import Context, Ctx, Directory, SettingsDep
from app.core.config import Settings
from app.core.crypto import SecretMissing, decrypt, encrypt
from app.core.produit import PRODUIT
from app.core.refusals import Refusal
from app.models import ChannelHook, Project, Visibility
from app.projects.projects import project_for

logger = logging.getLogger("setline.channels")
router = APIRouter(prefix="/api")

EVENTS = {
    "weather": "Changement de météo",
    "decision": "Décision enregistrée",
    "report": "Compte rendu validé",
    "milestone": "Date protégée menacée",
    "project": "Nouveau projet",
}
#: Hôtes acceptés : on n'envoie rien ailleurs (pas de requête vers le réseau interne)
HOSTS = {
    "slack": ("hooks.slack.com",),
    "teams": (".webhook.office.com", ".logic.azure.com", ".api.powerplatform.com"),
}
TIMEOUT = 5.0
#: Transport des appels ; remplacé par des réponses enregistrées dans les tests
TRANSPORT: httpx.BaseTransport | None = None


def valid_url(kind: str, url: str) -> bool:
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    return any(host == h or (h.startswith(".") and host.endswith(h)) for h in HOSTS[kind])


def payload(kind: str, title: str, text: str, link: str) -> dict:
    if kind == "slack":
        return {
            "text": f"{title}\n{text}",
            "blocks": [
                {"type": "section", "text": {"type": "mrkdwn", "text": f"*{title}*\n{text}"}},
                {
                    "type": "actions",
                    "elements": [
                        {
                            "type": "button",
                            "text": {"type": "plain_text", "text": f"Ouvrir dans {PRODUIT}"},
                            "url": link,
                        }
                    ],
                },
            ],
        }
    return {
        "type": "message",
        "attachments": [
            {
                "contentType": "application/vnd.microsoft.card.adaptive",
                "content": {
                    "type": "AdaptiveCard",
                    "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "version": "1.4",
                    "body": [
                        {"type": "TextBlock", "text": title, "weight": "Bolder", "wrap": True},
                        {"type": "TextBlock", "text": text, "wrap": True},
                    ],
                    "actions": [
                        {"type": "Action.OpenUrl", "title": f"Ouvrir dans {PRODUIT}", "url": link}
                    ],
                },
            }
        ],
    }


def post(settings: Settings, hook: ChannelHook, title: str, text: str, link: str) -> bool:
    url = decrypt(settings, hook.url_enc)
    if not url or not valid_url(hook.kind, url):
        hook.last_error = "Adresse illisible : enregistrez-la à nouveau"
        return False
    try:
        # Client sortant commun (1.0.4) : une résolution, pas de redirection, délai total,
        # coupe-circuit ; la liste des hôtes reste le premier garde
        response = outbound.post(
            settings,
            url,
            json.dumps(payload(hook.kind, title, text, link)).encode(),
            headers={"content-type": "application/json"},
            timeout=TIMEOUT,
            transport=TRANSPORT,
            scope=str(hook.tenant_id),
        )
    except outbound.Forbidden as error:
        hook.last_error = f"Adresse refusée ({error})"
        return False
    except httpx.HTTPError as error:
        hook.last_error = f"Canal injoignable ({error.__class__.__name__})"
        return False
    if response.status >= 300:
        hook.last_error = f"Refusé par {hook.kind.title()} ({response.status})"
        return False
    hook.last_error = None
    hook.last_sent_at = datetime.now(UTC)
    return True


def visibility_of(session: Session, project: Project) -> Visibility:
    """Visibilité effective : la plus stricte du projet et de ses parents."""
    return Directory(session, project.tenant_id).place(project.id).visibility


def dispatch(
    session: Session,
    settings: Settings,
    project: Project,
    event: str,
    title: str,
    text: str,
    *,
    detail_for_project_channel: str | None = None,
) -> int:
    """Envoie un événement aux canaux concernés ; renvoie le nombre d'envois réussis."""
    vis = visibility_of(session, project)
    if vis == Visibility.confidential:
        return 0
    hooks = session.scalars(
        select(ChannelHook).where(
            ChannelHook.tenant_id == project.tenant_id,
            ChannelHook.active,
            or_(ChannelHook.project_id == project.id, ChannelHook.project_id.is_(None)),
        )
    ).all()
    link = f"{settings.public_url.rstrip('/')}/#/projets/{project.id}"
    sent = 0
    for hook in hooks:
        if event not in (hook.events or []):
            continue
        if hook.project_id is None and vis != Visibility.open:
            continue  # canal d'organisation : projets ouverts seulement
        body = (
            detail_for_project_channel if hook.project_id and detail_for_project_channel else text
        )
        sent += post(settings, hook, title, body, link)
    session.flush()
    return sent


def safely(
    fn, session: Session, settings: Settings, project: Project, *args: Any, **kwargs: Any
) -> None:
    """Un canal en panne n'empêche jamais l'action de la personne, ni ne la ralentit : l'envoi
    part en arrière-plan une fois l'écriture validée (1.0.4, `core/background`), dans sa propre
    session ; `fn` reçoit (session, settings, projet, …), comme `dispatch`."""
    from app.core import background
    from app.core.auth import HELD_SENDS

    held = HELD_SENDS.get()
    if held is not None:  # écriture de l'assistant : envoi après validation effective
        held.append(lambda: safely(fn, session, settings, project, *args, **kwargs))
        return
    project_id = project.id

    def job(own: Session) -> None:
        found = own.get(Project, project_id)
        if found is None:
            return
        try:
            fn(own, settings, found, *args, **kwargs)
        except Exception:  # noqa: BLE001
            logger.exception("Envoi vers un canal impossible")

    background.later_db(session, project.tenant_id, job)


# --- Routes ---


class HookOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID | None
    kind: str
    name: str
    host: str
    events: list[str]
    active: bool
    created_by: str
    last_sent_at: datetime | None
    last_error: str | None


class HookIn(BaseModel):
    kind: Literal["teams", "slack"]
    name: str = Field(min_length=2, max_length=120)
    url: str = Field(min_length=12, max_length=1000)
    events: list[Literal["weather", "decision", "report", "milestone", "project"]] = Field(
        min_length=1
    )


class HookPatch(BaseModel):
    active: bool | None = None
    events: list[Literal["weather", "decision", "report", "milestone", "project"]] | None = None


def hook_out(settings: Settings, h: ChannelHook) -> HookOut:
    url = decrypt(settings, h.url_enc) or ""
    return HookOut(
        id=h.id,
        project_id=h.project_id,
        kind=h.kind,
        name=h.name,
        host=urlparse(url).hostname or "adresse illisible",
        events=list(h.events or []),
        active=h.active,
        created_by=h.created_by,
        last_sent_at=h.last_sent_at,
        last_error=h.last_error,
    )


def _create(ctx: Context, settings: Settings, project: Project | None, body: HookIn) -> ChannelHook:
    if not valid_url(body.kind, body.url):
        hosts = ", ".join(h.lstrip(".") for h in HOSTS[body.kind])
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "channel.webhook_address",
            "Adresse de webhook {kind} attendue (https, {hosts})",
            {"kind": body.kind.title(), "hosts": hosts},
        )
    try:
        url_enc = encrypt(settings, body.url.strip())
    except SecretMissing as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    hook = ChannelHook(
        tenant_id=ctx.tenant.id,
        project_id=project.id if project else None,
        kind=body.kind,
        name=body.name.strip(),
        url_enc=url_enc,
        events=sorted(set(body.events)),
        created_by=ctx.user.name,
    )
    ctx.session.add(hook)
    where = f"projet {project.name}" if project else "organisation"
    ctx.log(
        "channel", f"Canal {body.kind.title()} « {hook.name} » ajouté ({where})", project=project
    )
    return hook


def _project_editable(ctx: Context, project_id: uuid.UUID) -> Project:
    project, _ = project_for(ctx, project_id, "edit")
    if visibility_of(ctx.session, project) == Visibility.confidential:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Projet confidentiel : aucune nouvelle n'en sort vers un canal",
        )
    return project


def _hook(ctx: Context, hook_id: uuid.UUID) -> ChannelHook:
    h = ctx.session.get(ChannelHook, hook_id)
    if h is None or h.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Canal introuvable")
    if h.project_id is None:
        ctx.require_admin()
    else:
        project_for(ctx, h.project_id, "edit")
    return h


def _list(ctx: Context, settings: Settings, project_id: uuid.UUID | None) -> list[HookOut]:
    cond = ChannelHook.project_id == project_id if project_id else ChannelHook.project_id.is_(None)
    rows = ctx.session.scalars(
        select(ChannelHook)
        .where(ChannelHook.tenant_id == ctx.tenant.id, cond)
        .order_by(ChannelHook.created_at)
    )
    return [hook_out(settings, h) for h in rows]


@router.get("/projects/{project_id}/channels", response_model=list[HookOut])
def project_channels(project_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> list[HookOut]:
    project_for(ctx, project_id, "edit")
    return _list(ctx, settings, project_id)


@router.post("/projects/{project_id}/channels", response_model=list[HookOut], status_code=201)
def add_project_channel(
    project_id: uuid.UUID, body: HookIn, ctx: Ctx, settings: SettingsDep
) -> list[HookOut]:
    project = _project_editable(ctx, project_id)
    if "project" in body.events:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "« Nouveau projet » concerne le canal d'organisation",
        )
    _create(ctx, settings, project, body)
    ctx.session.flush()
    return _list(ctx, settings, project_id)


@router.get("/admin/channels", response_model=list[HookOut])
def org_channels(ctx: Ctx, settings: SettingsDep) -> list[HookOut]:
    ctx.require_admin()
    return _list(ctx, settings, None)


@router.post("/admin/channels", response_model=list[HookOut], status_code=201)
def add_org_channel(body: HookIn, ctx: Ctx, settings: SettingsDep) -> list[HookOut]:
    ctx.require_admin()
    _create(ctx, settings, None, body)
    ctx.session.flush()
    return _list(ctx, settings, None)


@router.patch("/channels/{hook_id}", response_model=HookOut)
def update_channel(hook_id: uuid.UUID, body: HookPatch, ctx: Ctx, settings: SettingsDep) -> HookOut:
    h = _hook(ctx, hook_id)
    if body.active is not None:
        h.active = body.active
    if body.events is not None:
        if h.project_id and "project" in body.events:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "« Nouveau projet » concerne le canal d'organisation",
            )
        h.events = sorted(set(body.events))
    ctx.session.flush()
    return hook_out(settings, h)


@router.delete("/channels/{hook_id}", status_code=204)
def delete_channel(hook_id: uuid.UUID, ctx: Ctx) -> None:
    h = _hook(ctx, hook_id)
    project = ctx.session.get(Project, h.project_id) if h.project_id else None
    ctx.log("channel", f"Canal {h.kind.title()} « {h.name} » retiré", project=project)
    ctx.session.delete(h)
    ctx.session.commit()


@router.post("/channels/{hook_id}/test", response_model=HookOut)
def test_channel(hook_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> HookOut:
    h = _hook(ctx, hook_id)
    project = ctx.session.get(Project, h.project_id) if h.project_id else None
    where = f"le projet {project.name}" if project else "l'organisation"
    post(
        settings,
        h,
        f"{PRODUIT} · test du canal",
        f"Ce canal recevra les nouvelles de {where}. Message envoyé par {ctx.user.name}.",
        settings.public_url.rstrip("/") + (f"/#/projets/{project.id}" if project else "/#/"),
    )
    ctx.session.flush()
    return hook_out(settings, h)
