"""Formation (0.3.1, E39) : plusieurs comptes de stagiaires par profil, pour une session.

L'administration crée en lot les comptes d'une session (lecteurs, contributeurs, responsables),
reçoit un lien de connexion par stagiaire (valable la durée de la session, jamais renvoyé ensuite),
réinitialise un compte (sessions fermées, prise en main rejouée, nouveau lien) et, la session
terminée, efface les comptes : les données personnelles sont effacées comme pour toute personne
(`core/privacy.erase`), sans envoyer de courriel. Les adresses sont fictives
(`…@formation.invalid`) : rien ne part vers une boîte réelle.

Le profil s'applique sur toute l'organisation, ou sur un seul projet (recommandé : un projet
d'entraînement) si l'administration en désigne un.
"""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.core.auth import Context, Ctx, SettingsDep, digest, now
from app.core.refusals import Refusal
from app.models import (
    AccountType,
    LoginToken,
    Membership,
    Project,
    Role,
    RoleAssignment,
    Scope,
    TrainingAccount,
    User,
    UserSession,
)

router = APIRouter(prefix="/api", tags=["formation"])

DOMAIN = "formation.invalid"
#: Validité du lien de connexion d'un stagiaire : la durée d'une session, avec de la marge
LINK_HOURS = 36
MAX_BATCH = 60
PROFILES = {"reader": "Lecteur", "contributor": "Contributeur", "manager": "Responsable"}
Profile = Literal["reader", "contributor", "manager"]


class Group(BaseModel):
    role: Profile
    count: int = Field(ge=1, le=MAX_BATCH)


class TrainingIn(BaseModel):
    session_name: str = Field(min_length=2, max_length=60)
    groups: list[Group] = Field(min_length=1, max_length=3)
    #: Projet d'entraînement : le profil ne vaut que sur lui. Exigé dès qu'un stagiaire écrit
    #: (contributeur, responsable) : sans lui, seuls des lecteurs de toute l'organisation
    project_id: uuid.UUID | None = None


class CloseIn(BaseModel):
    session_name: str = Field(min_length=2, max_length=60)


class AccountOut(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    role: Profile
    created_at: datetime


class SessionOut(BaseModel):
    name: str
    accounts: list[AccountOut]


class LinkOut(BaseModel):
    account_id: uuid.UUID
    name: str
    #: Lien de connexion à remettre au stagiaire : montré une seule fois
    link: str


class TrainingOut(BaseModel):
    sessions: list[SessionOut]
    #: Liens des comptes créés ou réinitialisés par cet appel (vide pour une simple lecture)
    links: list[LinkOut] = []


def _link(session, settings, user: User) -> str:
    token = secrets.token_urlsafe(32)
    session.add(
        LoginToken(
            user_id=user.id,
            token_hash=digest(token),
            expires_at=now() + timedelta(hours=LINK_HOURS),
        )
    )
    return f"{settings.public_url.rstrip('/')}/api/auth/verify?token={token}"


def _out(ctx: Context, links: list[LinkOut] | None = None) -> TrainingOut:
    rows = ctx.session.execute(
        select(TrainingAccount, User)
        .join(User, User.id == TrainingAccount.user_id)
        .where(TrainingAccount.tenant_id == ctx.tenant.id)
        .order_by(TrainingAccount.session_name, TrainingAccount.created_at, User.name)
    ).all()
    sessions: dict[str, list[AccountOut]] = {}
    for account, user in rows:
        sessions.setdefault(account.session_name, []).append(
            AccountOut(
                id=account.id,
                name=user.name,
                email=user.email,
                role=account.role,  # type: ignore[arg-type]
                created_at=account.created_at,
            )
        )
    return TrainingOut(
        sessions=[SessionOut(name=n, accounts=a) for n, a in sessions.items()],
        links=links or [],
    )


def _account(ctx: Context, account_id: uuid.UUID) -> tuple[TrainingAccount, User]:
    account = ctx.session.get(TrainingAccount, account_id)
    if account is None or account.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Compte de formation introuvable")
    user = ctx.session.get(User, account.user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Compte de formation introuvable")
    return account, user


def _guard(ctx: Context) -> None:
    ctx.require_admin()
    if ctx.tenant.is_demo:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Démonstration : les comptes de formation se créent dans une organisation réelle",
        )


@router.get("/admin/training", response_model=TrainingOut)
def read_training(ctx: Ctx) -> TrainingOut:
    ctx.require_admin()
    return _out(ctx)


@router.post("/admin/training", response_model=TrainingOut, status_code=201)
def create_training(body: TrainingIn, ctx: Ctx, settings: SettingsDep) -> TrainingOut:
    """Crée d'un coup les comptes d'une session, un lien de connexion par stagiaire."""
    _guard(ctx)
    session = ctx.session
    total = sum(g.count for g in body.groups)
    if total > MAX_BATCH:
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "training.too_many_accounts",
            "{max_batch} comptes au plus par session",
            {"max_batch": MAX_BATCH},
        )
    if body.project_id is None and any(g.role != "reader" for g in body.groups):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Choisissez un projet d'entraînement : un stagiaire contributeur ou responsable "
            "n'écrit que dans ce projet",
        )
    label = body.session_name.strip()
    project = None
    if body.project_id is not None:
        project = session.get(Project, body.project_id)
        if project is None or project.tenant_id != ctx.tenant.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Projet introuvable")
    from app.platform.quotas import check_members

    check_members(ctx, total)
    links: list[LinkOut] = []
    for group in body.groups:
        for number in range(1, group.count + 1):
            name = f"Stagiaire {PROFILES[group.role].lower()} {number} ({label})"[:120]
            user = User(
                email=f"stagiaire-{secrets.token_hex(4)}@{DOMAIN}", name=name, title="Formation"
            )
            session.add(user)
            session.flush()
            session.add(
                Membership(
                    tenant_id=ctx.tenant.id, user_id=user.id, account_type=AccountType.member
                )
            )
            session.add(
                RoleAssignment(
                    tenant_id=ctx.tenant.id,
                    user_id=user.id,
                    scope=Scope.project if project else Scope.tenant,
                    scope_id=project.id if project else None,
                    role=Role(group.role),
                )
            )
            account = TrainingAccount(
                id=uuid.uuid4(),
                tenant_id=ctx.tenant.id,
                session_name=label,
                role=group.role,
                user_id=user.id,
            )
            session.add(account)
            session.flush()
            links.append(
                LinkOut(account_id=account.id, name=user.name, link=_link(session, settings, user))
            )
    ctx.log("training", f"Session de formation « {label} » : {total} comptes de stagiaires créés")
    session.flush()
    return _out(ctx, links)


@router.post("/admin/training/accounts/{account_id}/reset", response_model=TrainingOut)
def reset_account(account_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> TrainingOut:
    """Repart de zéro pour ce stagiaire : sessions fermées, prise en main rejouée, nouveau lien."""
    _guard(ctx)
    account, user = _account(ctx, account_id)
    session = ctx.session
    session.execute(
        delete(UserSession).where(
            UserSession.user_id == user.id, UserSession.tenant_id == ctx.tenant.id
        )
    )
    session.execute(delete(LoginToken).where(LoginToken.user_id == user.id))
    membership = session.scalar(
        select(Membership).where(
            Membership.tenant_id == ctx.tenant.id, Membership.user_id == user.id
        )
    )
    if membership is not None:
        membership.onboarding = None
        membership.dashboard = None
        membership.active = True
    user.totp_secret_enc = None
    user.totp_enabled_at = None
    user.totp_recovery_hash = None
    link = _link(session, settings, user)
    ctx.log("training", f"Compte de formation réinitialisé : {user.name}")
    session.flush()
    return _out(ctx, [LinkOut(account_id=account.id, name=user.name, link=link)])


def _erase(ctx: Context, account: TrainingAccount, user: User) -> None:
    from app.core.privacy import erase

    erase(ctx.session, ctx.tenant.id, user)


@router.delete("/admin/training/accounts/{account_id}", response_model=TrainingOut)
def delete_account(account_id: uuid.UUID, ctx: Ctx) -> TrainingOut:
    """Efface un compte de stagiaire avec ses données personnelles."""
    _guard(ctx)
    account, user = _account(ctx, account_id)
    name = user.name
    _erase(ctx, account, user)
    ctx.log("training", f"Compte de formation effacé : {name}")
    ctx.session.flush()
    return _out(ctx)


@router.post("/admin/training/close", response_model=TrainingOut)
def close_session(body: CloseIn, ctx: Ctx) -> TrainingOut:
    """Fin de session : tous ses comptes sont effacés avec leurs données personnelles."""
    _guard(ctx)
    label = body.session_name.strip()
    accounts = ctx.session.scalars(
        select(TrainingAccount).where(
            TrainingAccount.tenant_id == ctx.tenant.id, TrainingAccount.session_name == label
        )
    ).all()
    if not accounts:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session de formation introuvable")
    for account in accounts:
        user = ctx.session.get(User, account.user_id)
        if user is not None:
            _erase(ctx, account, user)
    ctx.log(
        "training", f"Session de formation « {label} » terminée : {len(accounts)} comptes effacés"
    )
    ctx.session.flush()
    return _out(ctx)
