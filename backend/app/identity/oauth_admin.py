"""Applications des assistants et accès donnés par OAuth (0.3.3, etudes/oauth-assistants.md § 4) :
l'administration déclare, bloque ou retire une application et retire un accès ; la personne
retire l'accès qu'elle a donné. Politique et jetons personnels : `identity/api_access.py`.
"""

from __future__ import annotations

import secrets
import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select, update

from app.core.auth import Context, Ctx, SettingsDep, digest, now
from app.core.refusals import Refusal, conflict
from app.identity.api_access import (
    MAX_APPS,
    ApiAdminOut,
    MyApiOut,
    OAuthAppCreated,
    OAuthAppIn,
    OAuthApprovalIn,
    OAuthBlockIn,
    _admin_out,
    _my_out,
)
from app.models import ApiToken, OAuthApproval, OAuthBlock, OAuthClient, OAuthGrant

router = APIRouter(prefix="/api", tags=["api"])


@router.post("/admin/oauth-apps", response_model=OAuthAppCreated, status_code=201)
def declare_app(body: OAuthAppIn, ctx: Ctx, settings: SettingsDep) -> OAuthAppCreated:
    """Application déclarée par l'administration : la seule voie en « outils de l'entreprise
    seulement » (Copilot de l'entreprise, assistant hébergé en interne). Réservée à cette
    organisation ; secret montré une fois."""
    from app.identity.oauth import CLIENT_PREFIX, redirect_problem

    ctx.require_admin()
    if ctx.tenant.is_demo:
        raise HTTPException(status.HTTP_409_CONFLICT, "Démonstration : fermé")
    uris = [u.strip() for u in body.redirect_uris]
    for uri in uris:
        problem = redirect_problem(uri)
        if problem:
            raise Refusal(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "oauth_app.redirect_invalid",
                "{problem} : {uri}",
                {"problem": problem, "uri": uri[:80]},
            )
    declared = ctx.session.scalar(
        select(func.count())
        .select_from(OAuthClient)
        .where(OAuthClient.owner_tenant_id == ctx.tenant.id)
    )
    if (declared or 0) >= MAX_APPS:
        raise Refusal(
            status.HTTP_409_CONFLICT,
            "oauth_app.too_many",
            "{max_apps} applications déclarées au plus",
            {"max_apps": MAX_APPS},
        )
    secret = "sls_" + secrets.token_urlsafe(32) if body.confidential else None
    client = OAuthClient(
        client_id=CLIENT_PREFIX + secrets.token_urlsafe(24),
        name=body.name.strip(),
        redirect_uris=uris,
        kind="declared",
        secret_hash=digest(secret) if secret else None,
        owner_tenant_id=ctx.tenant.id,
    )
    ctx.session.add(client)
    ctx.log("api", f"Assistants : application « {client.name} » déclarée")
    ctx.session.flush()
    return OAuthAppCreated(
        client_id=client.client_id, client_secret=secret, admin=_admin_out(ctx, settings)
    )


def _app_of(ctx: Context, app_id: uuid.UUID) -> OAuthClient:
    """Application que l'organisation connaît (déclarée par elle, ou autorisée, bloquée,
    demandée ou approuvée chez elle) ; sinon introuvable."""
    client = ctx.session.get(OAuthClient, app_id)
    known = client is not None and (
        client.owner_tenant_id == ctx.tenant.id
        or ctx.session.scalar(
            select(OAuthGrant.id).where(
                OAuthGrant.tenant_id == ctx.tenant.id, OAuthGrant.client_id == client.id
            )
        )
        or ctx.session.scalar(
            select(OAuthBlock.id).where(
                OAuthBlock.tenant_id == ctx.tenant.id, OAuthBlock.client_id == client.id
            )
        )
        or ctx.session.scalar(
            select(OAuthApproval.id).where(
                OAuthApproval.tenant_id == ctx.tenant.id, OAuthApproval.client_id == client.id
            )
        )
    )
    if not known:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Application introuvable")
    assert client is not None
    return client


@router.delete("/admin/oauth-apps/{app_id}", response_model=ApiAdminOut)
def remove_app(app_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> ApiAdminOut:
    """Retire une application déclarée : ses accès tombent avec elle."""
    ctx.require_admin()
    client = _app_of(ctx, app_id)
    if client.owner_tenant_id != ctx.tenant.id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Application enregistrée seule : bloquez-la plutôt",
        )
    ctx.log("api", f"Assistants : application « {client.name} » retirée")
    ctx.session.delete(client)
    ctx.session.flush()
    return _admin_out(ctx, settings)


@router.put("/admin/oauth-apps/{app_id}/block", response_model=ApiAdminOut)
def block_app(
    app_id: uuid.UUID, body: OAuthBlockIn, ctx: Ctx, settings: SettingsDep
) -> ApiAdminOut:
    """Bloque (ou débloque) une application enregistrée seule ; bloquer retire ses accès dans
    l'organisation."""
    ctx.require_admin()
    client = _app_of(ctx, app_id)
    if client.owner_tenant_id is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Application déclarée par l'organisation : retirez-la"
        )
    row = ctx.session.scalar(
        select(OAuthBlock).where(
            OAuthBlock.tenant_id == ctx.tenant.id, OAuthBlock.client_id == client.id
        )
    )
    if body.blocked and row is None:
        ctx.session.add(OAuthBlock(tenant_id=ctx.tenant.id, client_id=client.id))
        for grant in ctx.session.scalars(
            select(OAuthGrant).where(
                OAuthGrant.tenant_id == ctx.tenant.id,
                OAuthGrant.client_id == client.id,
                OAuthGrant.revoked_at.is_(None),
            )
        ):
            _revoke_grant(ctx, grant)
        ctx.log("api", f"Assistants : application « {client.name} » bloquée")
    elif not body.blocked and row is not None:
        ctx.session.delete(row)
        ctx.log("api", f"Assistants : application « {client.name} » débloquée")
    ctx.session.flush()
    return _admin_out(ctx, settings)


@router.put("/admin/oauth-apps/{app_id}/approval", response_model=ApiAdminOut)
def approve_app(
    app_id: uuid.UUID, body: OAuthApprovalIn, ctx: Ctx, settings: SettingsDep
) -> ApiAdminOut:
    """Approuve (ou retire l'approbation d') une application enregistrée seule (1.0.4, M4) :
    sans approbation, personne de l'organisation ne peut l'autoriser ; la retirer coupe ses
    accès en cours."""
    ctx.require_admin()
    client = _app_of(ctx, app_id)
    if client.owner_tenant_id is not None:
        raise conflict("Application déclarée par l'organisation : déjà permise")
    row = ctx.session.scalar(
        select(OAuthApproval).where(
            OAuthApproval.tenant_id == ctx.tenant.id, OAuthApproval.client_id == client.id
        )
    )
    if body.approved:
        if row is None:
            row = OAuthApproval(tenant_id=ctx.tenant.id, client_id=client.id)
            ctx.session.add(row)
        if row.approved_at is None:
            row.approved_at = now()
            ctx.log("api", f"Assistants : application « {client.name} » approuvée")
    elif row is not None:
        for grant in ctx.session.scalars(
            select(OAuthGrant).where(
                OAuthGrant.tenant_id == ctx.tenant.id,
                OAuthGrant.client_id == client.id,
                OAuthGrant.revoked_at.is_(None),
            )
        ):
            _revoke_grant(ctx, grant)
        ctx.session.delete(row)
        ctx.log("api", f"Assistants : approbation de « {client.name} » retirée")
    ctx.session.flush()
    return _admin_out(ctx, settings)


def _revoke_grant(ctx: Context, grant: OAuthGrant) -> None:
    grant.revoked_at = grant.revoked_at or now()
    ctx.session.execute(
        update(ApiToken)
        .where(
            ApiToken.tenant_id == ctx.tenant.id,
            ApiToken.grant_id == grant.id,
            ApiToken.revoked_at.is_(None),
        )
        .values(revoked_at=now())
    )


@router.delete("/admin/oauth-grants/{grant_id}", response_model=ApiAdminOut)
def revoke_any_grant(grant_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> ApiAdminOut:
    ctx.require_admin()
    grant = ctx.session.get(OAuthGrant, grant_id)
    if grant is None or grant.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Accès introuvable")
    if grant.revoked_at is None:
        _revoke_grant(ctx, grant)
        ctx.log("api", "Assistants : accès d'une application retiré par l'administration")
        ctx.session.flush()
    return _admin_out(ctx, settings)


@router.delete("/me/oauth-grants/{grant_id}", response_model=MyApiOut)
def revoke_my_grant(grant_id: uuid.UUID, ctx: Ctx) -> MyApiOut:
    """La personne retire l'accès qu'elle avait donné à une application."""
    grant = ctx.session.get(OAuthGrant, grant_id)
    if grant is None or grant.tenant_id != ctx.tenant.id or grant.user_id != ctx.user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Accès introuvable")
    if grant.revoked_at is None:
        _revoke_grant(ctx, grant)
        ctx.log("api", f"Assistants : accès d'une application retiré par {ctx.user.name}")
        ctx.session.flush()
    return _my_out(ctx)
