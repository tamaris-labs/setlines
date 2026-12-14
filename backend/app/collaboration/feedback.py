"""Retours utilisateurs : recueil dans l'application, puis traitement par export ou par GitHub.

Deux voies de traitement :
- export Markdown (un retour ou tous les retours ouverts), à coller dans un outil de suivi ;
- création d'une issue GitHub, traitée ensuite dans le dépôt.
"""

import json
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import Context, Ctx
from app.core.config import Settings, get_settings
from app.core.refusals import Refusal
from app.core.version import VERSION
from app.identity.demo_access import PREFIX
from app.identity.invitations import InviteCookie, tester
from app.models import Feedback, FeedbackKind, FeedbackStatus

router = APIRouter(prefix="/api/feedback", tags=["retours"])

KIND_LABEL = {
    FeedbackKind.bug: "Anomalie",
    FeedbackKind.idea: "Idée",
    FeedbackKind.question: "Question",
}
GITHUB_LABELS = {
    FeedbackKind.bug: "bug",
    FeedbackKind.idea: "enhancement",
    FeedbackKind.question: "question",
}
CONTEXT_KEYS = ("style", "theme", "density", "viewport", "user_agent", "app_version")


class FeedbackIn(BaseModel):
    kind: FeedbackKind
    title: str = Field(min_length=3, max_length=140)
    message: str = Field(min_length=3, max_length=5000)
    author: str | None = Field(default=None, max_length=120)
    page: str | None = Field(default=None, max_length=300)
    context: dict[str, str] = Field(default_factory=dict)


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: FeedbackKind
    status: FeedbackStatus
    title: str
    message: str
    author: str | None
    page: str | None
    context: dict
    github_issue_url: str | None
    created_at: datetime


class FeedbackPatch(BaseModel):
    status: FeedbackStatus


class FeedbackConfig(BaseModel):
    github_enabled: bool
    github_repo: str | None
    admin_required: bool
    editor_email: str | None = None
    version: str = ""


SettingsDep = Annotated[Settings, Depends(get_settings)]


def require_admin(ctx: Ctx) -> Context:
    """Le traitement des retours est réservé à l'administrateur de l'organisation."""
    ctx.require_admin()
    return ctx


Admin = Annotated[Context, Depends(require_admin)]


def to_markdown(item: Feedback) -> str:
    """Rendu Markdown d'un retour : sert pour l'export comme pour le corps de l'issue GitHub."""
    ctx = item.context or {}
    lines = [
        f"## {KIND_LABEL[item.kind]} : {item.title}",
        "",
        item.message.strip(),
        "",
        "### Contexte",
        "",
        f"- Reçu le : {item.created_at:%Y-%m-%d %H:%M} (UTC)",
        f"- Page : {item.page or 'non précisée'}",
    ]
    if item.author:
        lines.append(f"- Auteur : {item.author}")
    lines += [f"- {key} : {ctx[key]}" for key in CONTEXT_KEYS if ctx.get(key)]
    lines += ["", f"_Retour Setlines `{item.id}`_"]
    return "\n".join(lines)


def _get(session: Session, tenant_id: uuid.UUID, feedback_id: uuid.UUID) -> Feedback:
    item = session.get(Feedback, feedback_id)
    if item is None or item.tenant_id != tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Retour introuvable")
    return item


@router.get("/config", response_model=FeedbackConfig)
def feedback_config(ctx: Ctx, settings: SettingsDep) -> FeedbackConfig:
    return FeedbackConfig(
        github_enabled=bool(settings.github_token and settings.github_repo),
        github_repo=settings.github_repo,
        # Vrai quand la personne connectée ne peut pas traiter les retours
        admin_required=not ctx.actor.is_admin,
        editor_email=settings.editor_email or None,
        version=VERSION,
    )


@router.post("", response_model=FeedbackOut, status_code=status.HTTP_201_CREATED)
def create_feedback(
    body: FeedbackIn, ctx: Ctx, settings: SettingsDep, invite: InviteCookie = None
) -> Feedback:
    session, tenant = ctx.session, ctx.tenant
    # Démonstration ouverte par un lien personnel (#196) : son identifiant suit le retour
    tester_name = tester(settings, invite) if tenant.is_demo else None
    link_id = (
        tester_name.removeprefix(PREFIX) if tester_name and tester_name.startswith(PREFIX) else None
    )
    context = {k: str(v)[:300] for k, v in body.context.items() if k in CONTEXT_KEYS}
    item = Feedback(
        tenant_id=tenant.id,
        kind=body.kind,
        title=body.title.strip(),
        message=body.message.strip(),
        author=ctx.user.name,
        page=body.page,
        context=context,
        link_id=link_id,
    )
    session.add(item)
    session.flush()
    session.refresh(item)
    return item


@router.get("", response_model=list[FeedbackOut])
def list_feedback(ctx: Admin) -> list[Feedback]:
    session, tenant = ctx.session, ctx.tenant
    return list(
        session.scalars(
            select(Feedback)
            .where(Feedback.tenant_id == tenant.id)
            .order_by(Feedback.created_at.desc())
        )
    )


@router.get("/export.md", response_class=PlainTextResponse)
def export_open(ctx: Admin) -> str:
    """Tous les retours non clos, prêts à être traités en une fois."""
    session, tenant = ctx.session, ctx.tenant
    items = session.scalars(
        select(Feedback)
        .where(
            Feedback.tenant_id == tenant.id,
            Feedback.status.in_([FeedbackStatus.new, FeedbackStatus.triaged]),
        )
        .order_by(Feedback.created_at)
    ).all()
    head = f"# Retours Setlines à traiter ({len(items)})\n"
    return "\n\n".join([head, *(to_markdown(i) for i in items)]) + "\n"


@router.get("/{feedback_id}/markdown", response_class=PlainTextResponse)
def feedback_markdown(feedback_id: uuid.UUID, ctx: Admin) -> str:
    session, tenant = ctx.session, ctx.tenant
    return to_markdown(_get(session, tenant.id, feedback_id)) + "\n"


@router.patch("/{feedback_id}", response_model=FeedbackOut)
def update_feedback(feedback_id: uuid.UUID, body: FeedbackPatch, ctx: Admin) -> Feedback:
    session, tenant = ctx.session, ctx.tenant
    item = _get(session, tenant.id, feedback_id)
    item.status = body.status
    session.flush()
    return item


def create_github_issue(settings: Settings, item: Feedback) -> str:
    """Crée l'issue via l'API REST de GitHub et renvoie son adresse."""
    payload = {
        "title": f"[Retour] {item.title}",
        "body": to_markdown(item),
        "labels": ["retour-utilisateur", GITHUB_LABELS[item.kind]],
    }
    request = urllib.request.Request(
        f"https://api.github.com/repos/{settings.github_repo}/issues",
        data=json.dumps(payload).encode(),
        method="POST",
        headers={
            "Authorization": f"Bearer {settings.github_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "setline",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.load(response)["html_url"]
    except urllib.error.HTTPError as error:
        raise Refusal(
            status.HTTP_502_BAD_GATEWAY,
            "feedback.github_refused",
            "GitHub a refusé la création de l'issue ({code})",
            {"code": error.code},
        ) from error
    except urllib.error.URLError as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "GitHub injoignable") from error


@router.post("/{feedback_id}/github", response_model=FeedbackOut)
def send_to_github(feedback_id: uuid.UUID, ctx: Admin, settings: SettingsDep) -> Feedback:
    session, tenant = ctx.session, ctx.tenant
    if not (settings.github_token and settings.github_repo):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "GitHub n'est pas configuré : renseignez SETLINE_GITHUB_TOKEN et SETLINE_GITHUB_REPO",
        )
    item = _get(session, tenant.id, feedback_id)
    if item.github_issue_url:
        return item
    item.github_issue_url = create_github_issue(settings, item)
    item.status = FeedbackStatus.sent
    session.flush()
    return item
