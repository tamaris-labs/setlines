"""API publique et assistants extérieurs : jetons personnels et triple activation (0.3.2, PR 1).

Trois clés, toutes nécessaires (étude experts-et-interface § 3) :
1. **l'organisation** active l'API (Réglages, administration ; jamais en démonstration) ;
2. **l'administrateur** autorise chaque personne jusqu'à une date (un an au plus), jamais un
   invité ni un prestataire ;
3. **la personne** accepte la charte, puis crée ses jetons : portée lecture, ou lecture et
   écriture (version Pro), expiration de 90 jours au plus, montrés une seule fois.

Un jeton agit au nom de la personne, avec ses droits et rien de plus (`core/auth.token_context`).
L'administration voit tous les jetons, ce qu'ils ont fait (journal d'usage), et les révoque ;
retirer l'autorisation d'une personne révoque ses jetons. Jetons et journal entrent dans l'export
et l'effacement des données d'une personne (`core/privacy.py`, empreinte exclue).
"""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from app.core.api_policy import (
    INTERNAL_TOKEN_DAYS,
    POLICIES,
    closed_refusal,
    networks_of,
    personal_tokens_refusal,
    token_refusal,
)
from app.core.auth import (
    TOKEN_PREFIX,
    Context,
    Ctx,
    SettingsDep,
    aware,
    digest,
    now,
)
from app.core.config import Settings
from app.core.refusals import Refusal, forbidden
from app.models import (
    AccountType,
    ApiToken,
    ApiUsage,
    Membership,
    OAuthApproval,
    OAuthBlock,
    OAuthClient,
    OAuthGrant,
    User,
)

router = APIRouter(prefix="/api", tags=["api"])

MAX_DAYS = 90
MAX_ALLOWED_DAYS = 366
MAX_TOKENS = 10
MAX_APPS = 20
USAGE_SHOWN = 100

CHARTER_VERSION = "2026-11-25"
#: Texte de la charte (à faire relire par un DPO tant qu'aucune collectivité n'est à l'essai)
CHARTER = (
    "1. Un jeton agit en mon nom : ce qu'il lit ou écrit, je pourrais le lire ou l'écrire "
    "moi-même dans Setlines, et chaque usage est inscrit à mon nom.\n"
    "2. Je le garde secret comme un mot de passe et je le révoque dès qu'il ne sert plus, ou au "
    "moindre doute.\n"
    "3. Je ne le confie qu'à une application ou à un assistant que mon organisation autorise. "
    "Ce qu'un assistant extérieur lit quitte Setlines et suit les conditions de son fournisseur. "
    "Setlines ne peut pas vérifier quel assistant emploie le jeton : c'est mon engagement.\n"
    "4. Je ne lui fais pas lire ce que je n'aurais pas le droit de transmettre à ce fournisseur "
    "(données personnelles, informations confidentielles).\n"
    "5. L'administration voit mes jetons et leur journal, et peut les révoquer à tout moment."
)

Scope = Literal["read", "write"]
SCOPE_LABEL = {"read": "lecture", "write": "lecture et écriture"}


class ApiTokenOut(BaseModel):
    id: uuid.UUID
    name: str
    prefix: str
    scope: Scope
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    last_used_at: datetime | None
    #: Nom de la personne (vue de l'administration)
    user: str | None = None
    active: bool


Policy = Literal["off", "internal", "external"]


class OAuthAppOut(BaseModel):
    """Application branchée par OAuth, vue de l'administration (0.3.3)."""

    id: uuid.UUID
    client_id: str
    #: Nom déclaré ; non vérifié pour une application enregistrée seule
    name: str
    #: declared : déclarée par l'organisation ; dynamic : enregistrée seule
    kind: Literal["declared", "dynamic"]
    redirect_uris: list[str]
    confidential: bool
    blocked: bool
    #: Application enregistrée seule (1.0.4) : « pending » demandée par une personne, en attente
    #: de l'administration ; « approved » approuvée ; vide pour une application déclarée
    approval: Literal["pending", "approved"] | None = None
    #: Personnes de l'organisation qui l'ont autorisée (accès en cours)
    users: int
    created_at: datetime


class OAuthGrantOut(BaseModel):
    """Accès donné par une personne à une application (0.3.3)."""

    id: uuid.UUID
    app: str
    app_id: uuid.UUID
    user: str | None = None
    scope: Scope
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None
    active: bool


class ApiUsageOut(BaseModel):
    at: datetime
    user: str | None = None
    token: str
    channel: Literal["api", "mcp"]
    method: str
    path: str
    tool: str | None
    refused: str | None


class ApiMemberOut(BaseModel):
    user_id: uuid.UUID
    name: str
    allowed_until: date | None
    charter_at: datetime | None
    tokens: int


class ApiAdminOut(BaseModel):
    enabled: bool
    #: Faux en démonstration, ou quand le serveur coupe l'API : elle n'y ouvre jamais
    available: bool
    #: Politique de l'organisation (0.3.3) et réglages communs
    policy: Policy
    read_only: bool
    exclude_confidential: bool
    max_days: int
    networks: str
    internal_tokens: bool
    members: list[ApiMemberOut]
    tokens: list[ApiTokenOut]
    usage: list[ApiUsageOut]
    apps: list[OAuthAppOut]
    grants: list[OAuthGrantOut]


class MyApiOut(BaseModel):
    enabled: bool
    allowed_until: date | None
    charter_at: datetime | None
    charter: str
    charter_version: str
    #: Vide : la personne peut créer un jeton ; sinon ce qui manque
    blocked: str | None
    tokens: list[ApiTokenOut]
    usage: list[ApiUsageOut]
    max_days: int
    #: Jetons personnels permis par la politique (vide : oui ; sinon pourquoi non)
    personal_blocked: str | None = None
    #: Écriture permise (lecture seule imposée, ou outil interne sans OAuth : non)
    write_allowed: bool = True
    #: Applications que la personne a autorisées (0.3.3)
    grants: list[OAuthGrantOut] = []


class ApiEnabledIn(BaseModel):
    """Politique et réglages communs ; `enabled` seul (0.3.2) : vrai → outils externes permis,
    faux → interdit."""

    enabled: bool | None = None
    policy: Policy | None = None
    read_only: bool | None = None
    exclude_confidential: bool | None = None
    max_days: int | None = Field(default=None, ge=1, le=MAX_DAYS)
    networks: str | None = Field(default=None, max_length=500)
    internal_tokens: bool | None = None


class OAuthAppIn(BaseModel):
    """Application déclarée par l'administration (Copilot de l'entreprise, assistant interne)."""

    name: str = Field(min_length=2, max_length=80)
    redirect_uris: list[str] = Field(min_length=1, max_length=5)
    #: Avec un secret (application serveur : Copilot, LibreChat) ; sinon PKCE seul
    confidential: bool = True


class OAuthAppCreated(BaseModel):
    client_id: str
    #: Montré cette fois seulement (application confidentielle)
    client_secret: str | None
    admin: ApiAdminOut


class OAuthBlockIn(BaseModel):
    blocked: bool


class OAuthApprovalIn(BaseModel):
    approved: bool


class ApiMemberIn(BaseModel):
    #: Vide : autorisation retirée (ses jetons sont révoqués)
    until: date | None = None


class ApiTokenIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    scope: Scope = "read"
    days: int = Field(default=30, ge=1, le=MAX_DAYS)


class ApiTokenCreated(BaseModel):
    #: Le jeton en clair, montré cette fois seulement
    token: str
    item: ApiTokenOut


def _active(t: ApiToken) -> bool:
    return t.revoked_at is None and aware(t.expires_at) > now()


def _token_out(t: ApiToken, names: dict | None = None) -> ApiTokenOut:
    return ApiTokenOut(
        id=t.id,
        name=t.name,
        prefix=t.prefix,
        scope=t.scope,  # type: ignore[arg-type]
        created_at=t.created_at,
        expires_at=t.expires_at,
        revoked_at=t.revoked_at,
        last_used_at=t.last_used_at,
        user=names.get(t.user_id) if names is not None else None,
        active=_active(t),
    )


def _usage_out(ctx: Context, user_id: uuid.UUID | None, names: dict | None) -> list[ApiUsageOut]:
    query = select(ApiUsage, ApiToken.name).join(ApiToken, ApiToken.id == ApiUsage.token_id)
    query = query.where(ApiUsage.tenant_id == ctx.tenant.id)
    if user_id is not None:
        query = query.where(ApiUsage.user_id == user_id)
    rows = ctx.session.execute(query.order_by(ApiUsage.at.desc()).limit(USAGE_SHOWN)).all()
    return [
        ApiUsageOut(
            at=u.at,
            user=names.get(u.user_id) if names is not None else None,
            token=token_name,
            channel=u.channel,  # type: ignore[arg-type]
            method=u.method,
            path=u.path,
            tool=u.tool,
            refused=u.refused,
        )
        for u, token_name in rows
    ]


def _members(ctx: Context) -> list[Membership]:
    return list(
        ctx.session.scalars(
            select(Membership)
            .join(User, User.id == Membership.user_id)
            .where(
                Membership.tenant_id == ctx.tenant.id,
                Membership.account_type == AccountType.member,
                Membership.active.is_(True),
            )
            .order_by(User.name)
        )
    )


def _grant_active(g: OAuthGrant) -> bool:
    return g.revoked_at is None and aware(g.expires_at) > now()


def _grants(ctx: Context, user_id: uuid.UUID | None) -> list[tuple[OAuthGrant, OAuthClient]]:
    query = (
        select(OAuthGrant, OAuthClient)
        .join(OAuthClient, OAuthClient.id == OAuthGrant.client_id)
        .where(OAuthGrant.tenant_id == ctx.tenant.id)
    )
    if user_id is not None:
        query = query.where(OAuthGrant.user_id == user_id)
    return [
        (g, c)
        for g, c in ctx.session.execute(
            query.order_by(OAuthGrant.created_at.desc()).limit(USAGE_SHOWN)
        ).all()
    ]


def _grant_out(g: OAuthGrant, c: OAuthClient, names: dict | None) -> OAuthGrantOut:
    return OAuthGrantOut(
        id=g.id,
        app=c.name,
        app_id=c.id,
        user=names.get(g.user_id) if names is not None else None,
        scope=g.scope,  # type: ignore[arg-type]
        created_at=g.created_at,
        expires_at=g.expires_at,
        last_used_at=g.last_used_at,
        active=_grant_active(g),
    )


def _apps(ctx: Context, grants: list[tuple[OAuthGrant, OAuthClient]]) -> list[OAuthAppOut]:
    """Applications de l'organisation : déclarées par elle, autorisées par une de ses personnes,
    ou bloquées par elle."""
    blocked = set(
        ctx.session.scalars(
            select(OAuthBlock.client_id).where(OAuthBlock.tenant_id == ctx.tenant.id)
        )
    )
    approvals = dict(
        ctx.session.execute(
            select(OAuthApproval.client_id, OAuthApproval.approved_at).where(
                OAuthApproval.tenant_id == ctx.tenant.id
            )
        ).all()
    )
    clients = {c.id: c for _, c in grants}
    known = blocked | set(approvals)
    for c in ctx.session.scalars(
        select(OAuthClient).where(
            (OAuthClient.owner_tenant_id == ctx.tenant.id)
            | OAuthClient.id.in_(known or {uuid.uuid4()})
        )
    ):
        clients[c.id] = c
    users: dict[uuid.UUID, set] = {}
    for g, c in grants:
        if _grant_active(g):
            users.setdefault(c.id, set()).add(g.user_id)
    return [
        OAuthAppOut(
            id=c.id,
            client_id=c.client_id,
            name=c.name,
            kind="declared" if c.owner_tenant_id else "dynamic",
            redirect_uris=list(c.redirect_uris or []),
            confidential=bool(c.secret_hash),
            blocked=c.id in blocked,
            approval=None
            if c.owner_tenant_id or c.id not in approvals
            else ("approved" if approvals[c.id] else "pending"),
            users=len(users.get(c.id, ())),
            created_at=c.created_at,
        )
        for c in sorted(clients.values(), key=lambda c: c.name.lower())
    ]


def _admin_out(ctx: Context, settings: Settings | None = None) -> ApiAdminOut:
    from app.core.config import get_settings

    settings = settings or get_settings()
    members = _members(ctx)
    tokens = list(
        ctx.session.scalars(
            select(ApiToken)
            .where(ApiToken.tenant_id == ctx.tenant.id, ApiToken.kind == "personal")
            .order_by(ApiToken.created_at.desc())
        )
    )
    grants = _grants(ctx, None)
    people = {t.user_id for t in tokens} | {g.user_id for g, _ in grants}
    names = {
        u.id: u.name
        for u in ctx.session.scalars(select(User).where(User.id.in_(people or {uuid.uuid4()})))
    }
    names.update({m.user_id: m.user.name for m in members})
    counts: dict[uuid.UUID, int] = {}
    for t in tokens:
        if _active(t):
            counts[t.user_id] = counts.get(t.user_id, 0) + 1
    tenant = ctx.tenant
    return ApiAdminOut(
        enabled=tenant.api_policy != "off" and not tenant.is_demo,
        available=not tenant.is_demo and settings.api_enabled,
        policy=tenant.api_policy if tenant.api_policy in POLICIES else "off",  # type: ignore[arg-type]
        read_only=bool(tenant.api_read_only),
        exclude_confidential=bool(tenant.api_exclude_confidential),
        max_days=tenant.api_max_days or MAX_DAYS,
        networks=tenant.api_networks or "",
        internal_tokens=bool(tenant.api_internal_tokens),
        apps=_apps(ctx, grants),
        grants=[_grant_out(g, c, names) for g, c in grants],
        members=[
            ApiMemberOut(
                user_id=m.user_id,
                name=m.user.name,
                allowed_until=m.api_allowed_until,
                charter_at=m.api_charter_at,
                tokens=counts.get(m.user_id, 0),
            )
            for m in members
        ],
        tokens=[_token_out(t, names) for t in tokens],
        usage=_usage_out(ctx, None, names),
    )


def _revoke_all(ctx: Context, user_id: uuid.UUID) -> int:
    result = ctx.session.execute(
        update(ApiToken)
        .where(
            ApiToken.tenant_id == ctx.tenant.id,
            ApiToken.user_id == user_id,
            ApiToken.revoked_at.is_(None),
        )
        .values(revoked_at=now())
    )
    ctx.session.execute(
        update(OAuthGrant)
        .where(
            OAuthGrant.tenant_id == ctx.tenant.id,
            OAuthGrant.user_id == user_id,
            OAuthGrant.revoked_at.is_(None),
        )
        .values(revoked_at=now())
    )
    return result.rowcount or 0  # type: ignore[attr-defined]


POLICY_LABEL = {
    "off": "interdit",
    "internal": "outils de l'entreprise seulement",
    "external": "outils externes permis",
}


def _check_networks(value: str) -> str:
    """Réseaux saisis (« 10.0.0.0/8, 192.168.1.0/24 ») : tous lisibles, sinon 422."""
    import ipaddress

    parts = [p.strip() for p in value.replace(";", ",").split(",") if p.strip()]
    for part in parts:
        try:
            ipaddress.ip_network(part, strict=False)
        except ValueError as exc:
            raise Refusal(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "api_token.network_unreadable",
                "Réseau illisible : « {part} » (exemple : 10.0.0.0/8)",
                {"part": part[:40]},
            ) from exc
    return ", ".join(parts)


# --- Administration ---


@router.get("/admin/api-access", response_model=ApiAdminOut)
def read_api_admin(ctx: Ctx, settings: SettingsDep) -> ApiAdminOut:
    ctx.require_admin()
    return _admin_out(ctx, settings)


@router.put("/admin/api-access", response_model=ApiAdminOut)
def write_api_enabled(body: ApiEnabledIn, ctx: Ctx, settings: SettingsDep) -> ApiAdminOut:
    """Politique de l'organisation (0.3.3) et réglages communs, chacun facultatif."""
    ctx.require_admin()
    if ctx.tenant.is_demo:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Démonstration : l'API et les assistants extérieurs y sont fermés",
        )
    t = ctx.tenant
    policy = body.policy
    if policy is None and body.enabled is not None:
        policy = "external" if body.enabled else "off"
    changes = []
    if policy is not None and policy != t.api_policy:
        t.api_policy = policy
        changes.append(f"politique « {POLICY_LABEL[policy]} »")
    for field, label in (
        ("read_only", "lecture seule imposée"),
        ("exclude_confidential", "projets confidentiels exclus"),
        ("internal_tokens", "outil interne sans OAuth"),
    ):
        value = getattr(body, field)
        if value is not None and value != getattr(t, f"api_{field}"):
            setattr(t, f"api_{field}", value)
            changes.append(f"{label} : {'oui' if value else 'non'}")
    if body.max_days is not None and body.max_days != t.api_max_days:
        t.api_max_days = body.max_days
        changes.append(f"durée maximale : {body.max_days} jours")
    if body.networks is not None:
        networks = _check_networks(body.networks) or None
        if networks != t.api_networks:
            t.api_networks = networks
            changes.append(f"réseaux : {networks or 'partout'}")
    # api_enabled (0.3.2) reste le reflet de la politique, une version
    t.api_enabled = t.api_policy != "off"
    if changes:
        ctx.log("api", "API et assistants : " + ", ".join(changes))
        ctx.session.flush()
    return _admin_out(ctx, settings)


@router.put("/admin/api-access/members/{user_id}", response_model=ApiAdminOut)
def write_api_member(user_id: uuid.UUID, body: ApiMemberIn, ctx: Ctx) -> ApiAdminOut:
    ctx.require_admin()
    member = ctx.session.scalar(
        select(Membership).where(
            Membership.tenant_id == ctx.tenant.id, Membership.user_id == user_id
        )
    )
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Personne introuvable")
    if body.until is not None:
        if member.account_type != AccountType.member:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Jamais pour un invité ni un prestataire : réservé aux membres de l'organisation",
            )
        if body.until < ctx.today or body.until > ctx.today + timedelta(days=MAX_ALLOWED_DAYS):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Choisissez une date entre aujourd'hui et un an",
            )
    member.api_allowed_until = body.until
    if body.until is None:
        revoked = _revoke_all(ctx, user_id)
        extra = f", {revoked} jeton(s) révoqué(s)" if revoked else ""
        ctx.log("api", f"API : autorisation retirée à {member.user.name}{extra}")
    else:
        ctx.log("api", f"API : {member.user.name} autorisé(e) jusqu'au {body.until:%d/%m/%Y}")
    ctx.session.flush()
    return _admin_out(ctx)


@router.delete("/admin/api-tokens/{token_id}", response_model=ApiAdminOut)
def revoke_any_token(token_id: uuid.UUID, ctx: Ctx) -> ApiAdminOut:
    ctx.require_admin()
    token = ctx.session.get(ApiToken, token_id)
    if token is None or token.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Jeton introuvable")
    if token.revoked_at is None:
        token.revoked_at = now()
        ctx.log("api", f"API : jeton « {token.name} » révoqué par l'administration")
        ctx.session.flush()
    return _admin_out(ctx)


# --- La personne ---


def _personal_days(tenant) -> int:
    """Durée maximale d'un jeton personnel : politique de l'organisation, et 30 jours pour un
    outil interne sans OAuth."""
    days = min(tenant.api_max_days or MAX_DAYS, MAX_DAYS)
    if tenant.api_policy == "internal":
        days = min(days, INTERNAL_TOKEN_DAYS)
    return max(1, days)


def _my_out(ctx: Context) -> MyApiOut:
    m = ctx.membership
    t = ctx.tenant
    tokens = list(
        ctx.session.scalars(
            select(ApiToken)
            .where(
                ApiToken.tenant_id == t.id,
                ApiToken.user_id == ctx.user.id,
                ApiToken.kind == "personal",
            )
            .order_by(ApiToken.created_at.desc())
        )
    )
    blocked = token_refusal(t, m, ctx.today)
    return MyApiOut(
        enabled=t.api_policy != "off" and not t.is_demo,
        allowed_until=m.api_allowed_until if m.account_type == AccountType.member else None,
        charter_at=m.api_charter_at,
        charter=CHARTER,
        charter_version=CHARTER_VERSION,
        blocked=blocked,
        tokens=[_token_out(x) for x in tokens],
        usage=_usage_out(ctx, ctx.user.id, None),
        max_days=_personal_days(t),
        personal_blocked=personal_tokens_refusal(t),
        write_allowed=not t.api_read_only and t.api_policy != "internal",
        grants=[_grant_out(g, c, None) for g, c in _grants(ctx, ctx.user.id)],
    )


@router.get("/me/api-access", response_model=MyApiOut)
def read_my_api(ctx: Ctx) -> MyApiOut:
    return _my_out(ctx)


#: Codes des trois fermetures de l'API (charte refusée, 1.0.8)
CLOSED_CODES = {
    "API fermée dans la démonstration": "api.closed_demo",
    "API fermée sur ce serveur": "core.api_closed_server",
    "API non activée par l'organisation": "api.not_enabled",
}


@router.post("/me/api-charter", response_model=MyApiOut)
def accept_charter(ctx: Ctx) -> MyApiOut:
    m = ctx.membership
    if m.account_type != AccountType.member:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Réservé aux membres de l'organisation")
    # Une charte ne s'accepte que pour une API ouverte (relecture 1.0.7) : sinon, rien n'est
    # inscrit, ni au compte ni au journal
    closed = closed_refusal(ctx.tenant)
    if closed:
        raise forbidden(closed, CLOSED_CODES.get(closed))
    if m.api_charter_at is None:
        m.api_charter_at = now()
        ctx.log("api", f"API : charte acceptée par {ctx.user.name} (version {CHARTER_VERSION})")
        ctx.session.flush()
    return _my_out(ctx)


@router.post("/me/api-tokens", response_model=ApiTokenCreated, status_code=201)
def create_token(body: ApiTokenIn, ctx: Ctx) -> ApiTokenCreated:
    reason = token_refusal(ctx.tenant, ctx.membership, ctx.today) or personal_tokens_refusal(
        ctx.tenant
    )
    if reason:
        raise HTTPException(status.HTTP_403_FORBIDDEN, reason)
    if body.scope == "write" and (ctx.tenant.api_read_only or ctx.tenant.api_policy == "internal"):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Votre organisation n'autorise que la lecture pour ces jetons",
        )
    if ctx.tenant.api_policy == "internal" and not networks_of(ctx.tenant):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Outil interne sans OAuth : l'administration doit d'abord déclarer les réseaux",
        )
    if body.days > _personal_days(ctx.tenant):
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "api_token.too_many_days",
            "{personal_days} jours au plus dans votre organisation",
            {"personal_days": _personal_days(ctx.tenant)},
        )
    active = [
        t
        for t in ctx.session.scalars(
            select(ApiToken).where(
                ApiToken.tenant_id == ctx.tenant.id,
                ApiToken.user_id == ctx.user.id,
                ApiToken.revoked_at.is_(None),
            )
        )
        if _active(t)
    ]
    if len(active) >= MAX_TOKENS:
        raise Refusal(
            status.HTTP_409_CONFLICT,
            "api_token.too_many",
            "{max_tokens} jetons actifs au plus : révoquez-en un d'abord",
            {"max_tokens": MAX_TOKENS},
        )
    allowed = ctx.membership.api_allowed_until
    assert allowed is not None  # vérifié par token_refusal
    # Le jeton ne survit pas à l'autorisation : il expire au plus tard avec elle
    end = min(now() + timedelta(days=body.days), datetime.combine(allowed, time.max, UTC))
    raw = TOKEN_PREFIX + secrets.token_urlsafe(32)
    token = ApiToken(
        tenant_id=ctx.tenant.id,
        user_id=ctx.user.id,
        name=body.name.strip(),
        token_hash=digest(raw),
        prefix=raw[: len(TOKEN_PREFIX) + 6],
        scope=body.scope,
        expires_at=end,
    )
    ctx.session.add(token)
    ctx.log(
        "api",
        f"API : jeton « {token.name} » créé par {ctx.user.name} ({SCOPE_LABEL[body.scope]}, "
        f"jusqu'au {end:%d/%m/%Y})",
    )
    ctx.session.flush()
    return ApiTokenCreated(token=raw, item=_token_out(token))


@router.delete("/me/api-tokens/{token_id}", response_model=MyApiOut)
def revoke_my_token(token_id: uuid.UUID, ctx: Ctx) -> MyApiOut:
    token = ctx.session.get(ApiToken, token_id)
    if (
        token is None
        or token.tenant_id != ctx.tenant.id
        or token.user_id != ctx.user.id
        or token.kind != "personal"
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Jeton introuvable")
    if token.revoked_at is None:
        token.revoked_at = now()
        ctx.log("api", f"API : jeton « {token.name} » révoqué par {ctx.user.name}")
        ctx.session.flush()
    return _my_out(ctx)
