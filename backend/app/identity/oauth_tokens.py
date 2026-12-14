"""Points de jetons du serveur d'autorisation (0.3.3, `docs/etudes/oauth-assistants.md`) :
échange du code (RFC 6749, PKCE RFC 7636), renouvellement qui change à chaque usage avec
détection de rejeu, révocation (RFC 7009). Enregistrement, autorisation et consentement :
`identity/oauth.py`.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import re
import secrets
from datetime import timedelta

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select, update

from app.core.api_policy import client_refusal, token_refusal
from app.core.auth import (
    ACCESS_PREFIX,
    REFRESH_PREFIX,
    SettingsDep,
    SystemSession,
    aware,
    digest,
    now,
    org_today,
    rate_allow,
    resource_url,
)
from app.core.config import Settings
from app.identity.oauth import (
    NO_STORE,
    _client,
    _closed,
    _not_found,
    _oauth_error,
    _resource_ok,
)
from app.models import ApiToken, Membership, OAuthClient, OAuthCode, OAuthGrant, Tenant

logger = logging.getLogger("setline.oauth")

router = APIRouter(tags=["oauth"])

ACCESS_MINUTES = 30
#: Accès en écriture plus court (étude § 3)
WRITE_ACCESS_MINUTES = 15
REFRESH_DAYS = 7
#: Réessai réseau d'un renouvellement, ou deux renouvellements simultanés du même assistant :
#: servis sans révoquer (0.3.4) ; au-delà c'est un rejeu
REPLAY_GRACE = timedelta(seconds=30)
#: Jetons servis au plus dans la fenêtre de grâce pour un même renouvellement consommé
GRACE_ISSUES = 3
VERIFIER = re.compile(r"^[A-Za-z0-9._~-]{43,128}$")


def _client_auth(request: Request, form) -> tuple[str | None, str | None]:
    """Identifiant et secret : dans le formulaire, ou en Basic."""
    client_id, secret = form.get("client_id"), form.get("client_secret")
    header = request.headers.get("authorization") or ""
    if header.lower().startswith("basic "):
        try:
            decoded = base64.b64decode(header[6:].strip()).decode()
            from urllib.parse import unquote

            user, _, password = decoded.partition(":")
            client_id, secret = unquote(user), unquote(password)
        except (ValueError, UnicodeDecodeError):
            return None, None
    return (str(client_id) if client_id else None), (str(secret) if secret else None)


def _authenticated(session, client_id: str | None, secret: str | None) -> OAuthClient | None:
    client = _client(session, client_id or "")
    if client is None:
        return None
    if client.secret_hash:
        # Client confidentiel (déclaré par l'administration) : son secret est exigé
        if not secret or not hmac.compare_digest(client.secret_hash, digest(secret)):
            return None
    return client


def _pkce_ok(verifier: str, challenge: str) -> bool:
    if not VERIFIER.match(verifier or ""):
        return False
    computed = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    return hmac.compare_digest(computed.decode(), challenge)


def _revoke_grant(session, grant: OAuthGrant) -> None:
    grant.revoked_at = grant.revoked_at or now()
    session.execute(
        update(ApiToken)
        .where(ApiToken.grant_id == grant.id, ApiToken.revoked_at.is_(None))
        .values(revoked_at=now())
    )


def _still_allowed(session, settings: Settings, grant: OAuthGrant, client: OAuthClient):
    """Raison d'un refus au moment d'émettre un jeton, ou None."""
    if grant.revoked_at is not None or aware(grant.expires_at) < now():
        return "Accès retiré ou expiré"
    tenant = session.get(Tenant, grant.tenant_id)
    membership = session.scalar(
        select(Membership).where(
            Membership.tenant_id == grant.tenant_id, Membership.user_id == grant.user_id
        )
    )
    if tenant is None or tenant.suspended_at is not None:
        return "Organisation suspendue"
    return token_refusal(tenant, membership, org_today(settings), settings) or client_refusal(
        session, tenant, client
    )


def _issue(token: ApiToken, grant: OAuthGrant, settings: Settings) -> dict:
    """Nouveaux accès et renouvellement sur la ligne du jeton ; rendus en clair une fois."""
    access = ACCESS_PREFIX + secrets.token_urlsafe(32)
    refresh = REFRESH_PREFIX + secrets.token_urlsafe(32)
    minutes = WRITE_ACCESS_MINUTES if grant.scope == "write" else ACCESS_MINUTES
    token.token_hash = digest(access)
    token.prefix = access[: len(ACCESS_PREFIX) + 6]
    token.scope = grant.scope
    token.expires_at = now() + timedelta(minutes=minutes)
    token.refresh_hash = digest(refresh)
    token.refresh_expires_at = min(now() + timedelta(days=REFRESH_DAYS), aware(grant.expires_at))
    token.audience = resource_url(settings)
    return {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": minutes * 60,
        "refresh_token": refresh,
        "scope": grant.scope,
    }


@router.post("/oauth/token", include_in_schema=False)
async def token(request: Request, session: SystemSession, settings: SettingsDep):
    from app.identity.security import client_of

    if _closed(settings):
        raise _not_found()
    ip = client_of(request)[0] or "?"
    wait = rate_allow(f"oauth-token:{ip}", 120, 60.0)
    if wait:
        return JSONResponse(
            {"error": "slow_down", "error_description": "Trop de demandes"},
            status_code=429,
            headers={"Retry-After": str(wait), **NO_STORE},
        )
    form = await request.form()
    client = _authenticated(session, *_client_auth(request, form))
    if client is None:
        return _oauth_error(401, "invalid_client", "Application inconnue ou secret invalide")
    kind = form.get("grant_type")
    if kind == "authorization_code":
        return _from_code(session, settings, client, form)
    if kind == "refresh_token":
        return _from_refresh(session, settings, client, form)
    return _oauth_error(400, "unsupported_grant_type", "authorization_code ou refresh_token")


def _from_code(session, settings: Settings, client: OAuthClient, form) -> JSONResponse:
    raw = str(form.get("code") or "")
    code = session.scalar(select(OAuthCode).where(OAuthCode.code_hash == digest(raw)))
    if code is None:
        return _oauth_error(400, "invalid_grant", "Code inconnu")
    grant = session.get(OAuthGrant, code.grant_id)
    # Usage unique, marqué avant toute autre vérification : un second essai est un rejeu
    taken = session.execute(
        update(OAuthCode)
        .where(OAuthCode.id == code.id, OAuthCode.used_at.is_(None))
        .values(used_at=now())
    ).rowcount
    if not taken:
        if grant is not None:
            _revoke_grant(session, grant)
            logger.warning("oauth code rejoué : accès %s révoqué", grant.id)
        session.commit()  # commit volontaire : la révocation survit à l'erreur
        return _oauth_error(400, "invalid_grant", "Code déjà utilisé : accès révoqué")
    session.commit()  # commit volontaire : code consommé même si la suite échoue
    if aware(code.expires_at) < now() or grant is None or grant.client_id != client.id:
        return _oauth_error(400, "invalid_grant", "Code expiré ou émis pour une autre application")
    if str(form.get("redirect_uri") or "") != code.redirect_uri:
        return _oauth_error(400, "invalid_grant", "Adresse de retour différente")
    if not _pkce_ok(str(form.get("code_verifier") or ""), code.challenge):
        return _oauth_error(400, "invalid_grant", "Vérification PKCE échouée")
    if not _resource_ok(settings, form.get("resource")):
        return _oauth_error(400, "invalid_target", "Ressource inconnue")
    reason = _still_allowed(session, settings, grant, client)
    if reason:
        return _oauth_error(400, "invalid_grant", reason)
    row = ApiToken(
        tenant_id=grant.tenant_id,
        user_id=grant.user_id,
        name=client.name[:80],
        kind="oauth",
        grant_id=grant.id,
        token_hash="",
        prefix="",
        scope=grant.scope,
        expires_at=now(),
    )
    answer = _issue(row, grant, settings)
    session.add(row)
    session.flush()
    return JSONResponse(answer, headers=NO_STORE)


def _from_refresh(session, settings: Settings, client: OAuthClient, form) -> JSONResponse:
    raw = str(form.get("refresh_token") or "")
    if not raw.startswith(REFRESH_PREFIX):
        return _oauth_error(400, "invalid_grant", "Renouvellement inconnu")
    hashed = digest(raw)
    # Ligne verrouillée : deux renouvellements simultanés passent l'un après l'autre, le second
    # trouve le renouvellement déjà consommé et suit la règle de la fenêtre de grâce (0.3.4)
    row = session.scalar(select(ApiToken).where(ApiToken.refresh_hash == hashed).with_for_update())
    if row is None:
        old = session.scalar(
            select(ApiToken).where(ApiToken.previous_refresh_hash == hashed).with_for_update()
        )
        if old is not None and old.grant_id is not None:
            rotated = old.rotated_at and aware(old.rotated_at) > now() - REPLAY_GRACE
            if rotated:
                # Réponse perdue ou appels simultanés : l'assistant reçoit ses propres jetons, sur
                # une ligne sœur de la même autorisation, au lieu d'être déconnecté
                served = _grace_issue(session, settings, old, client)
                if served is not None:
                    return served
            else:
                # Un renouvellement déjà consommé revient : vol probable, tout est coupé
                grant = session.get(OAuthGrant, old.grant_id)
                if grant is not None:
                    _revoke_grant(session, grant)
                    logger.warning("oauth renouvellement rejoué : accès %s révoqué", grant.id)
                session.commit()  # commit volontaire : la révocation survit à l'erreur
        return _oauth_error(400, "invalid_grant", "Renouvellement inconnu ou déjà utilisé")
    grant = session.get(OAuthGrant, row.grant_id) if row.grant_id else None
    if (
        row.kind != "oauth"
        or grant is None
        or grant.client_id != client.id
        or row.revoked_at is not None
        or row.refresh_expires_at is None
        or aware(row.refresh_expires_at) < now()
    ):
        return _oauth_error(400, "invalid_grant", "Renouvellement expiré ou révoqué")
    reason = _still_allowed(session, settings, grant, client)
    if reason:
        return _oauth_error(400, "invalid_grant", reason)
    row.previous_refresh_hash = row.refresh_hash
    row.rotated_at = now()
    answer = _issue(row, grant, settings)
    session.flush()
    return JSONResponse(answer, headers=NO_STORE)


def _grace_issue(session, settings: Settings, old: ApiToken, client: OAuthClient):
    """Jetons d'une ligne sœur pour un renouvellement consommé il y a moins de REPLAY_GRACE ;
    None (refus ordinaire) si l'autorisation ne vaut plus ou si la fenêtre a déjà trop servi."""
    grant = session.get(OAuthGrant, old.grant_id)
    if grant is None or grant.client_id != client.id or old.revoked_at is not None:
        return None
    if _still_allowed(session, settings, grant, client):
        return None
    since = aware(old.rotated_at or now()) - timedelta(seconds=1)
    recent = session.scalars(
        select(ApiToken.created_at).where(ApiToken.grant_id == grant.id, ApiToken.id != old.id)
    ).all()
    if sum(1 for at in recent if aware(at) >= since) >= GRACE_ISSUES:
        return None
    sibling = ApiToken(
        tenant_id=grant.tenant_id,
        user_id=grant.user_id,
        name=old.name,
        kind="oauth",
        grant_id=grant.id,
        token_hash="",
        prefix="",
        scope=grant.scope,
        expires_at=now(),
    )
    answer = _issue(sibling, grant, settings)
    session.add(sibling)
    session.flush()
    logger.info("oauth renouvellement servi dans la fenêtre de grâce : accès %s", grant.id)
    return JSONResponse(answer, headers=NO_STORE)


@router.post("/oauth/revoke", include_in_schema=False)
async def revoke(request: Request, session: SystemSession, settings: SettingsDep):
    """Révocation par l'application (RFC 7009) : toujours 200, sans dire si le jeton existait."""
    if _closed(settings):
        raise _not_found()
    form = await request.form()
    client = _authenticated(session, *_client_auth(request, form))
    if client is None:
        return _oauth_error(401, "invalid_client", "Application inconnue ou secret invalide")
    raw = str(form.get("token") or "")
    hashed = digest(raw)
    row = session.scalar(
        select(ApiToken).where(
            (ApiToken.token_hash == hashed) | (ApiToken.refresh_hash == hashed),
            ApiToken.kind == "oauth",
        )
    )
    if row is not None and row.grant_id is not None:
        grant = session.get(OAuthGrant, row.grant_id)
        if grant is not None and grant.client_id == client.id and row.revoked_at is None:
            row.revoked_at = now()
            session.flush()
    return JSONResponse({}, headers=NO_STORE)
