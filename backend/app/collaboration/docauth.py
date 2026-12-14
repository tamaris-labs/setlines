"""Connexion de chaque personne au stockage de l'entreprise (1.0.2) : délégation OAuth 2, ou,
pour un serveur WebDAV sans OAuth (1.0.7), identifiant et mot de passe d'application.

Setlines n'a aucun compte qui voit tout : chacun relie son propre compte (Nextcloud, ownCloud,
serveur WebDAV au socle), et Setlines n'agit chez la source qu'avec ce jeton ou ce mot de passe,
pour cette personne seule.

- Même protocole que la connexion unique (code d'autorisation, PKCE S256, état à usage unique),
  mais son propre état et sa propre adresse de retour. L'état porte l'organisation, la personne
  et la source ; le retour exige la session de cette même personne : sinon un tiers ferait relier
  son compte à celui d'une victime.
- Jetons et mots de passe chiffrés (`…_enc`), jamais renvoyés par l'API, jamais journalisés, ni
  eux ni le corps d'une réponse refusée. Le mot de passe est vérifié chez la source avant d'être
  gardé ; refusé plus tard par elle (401), il est effacé comme un jeton retiré.
- Déconnexion par la personne à tout moment ; à son départ, `core.doc_accounts.disconnect_all`.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import secrets
import uuid
from datetime import timedelta
from typing import Annotated
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import object_session

from app.collaboration import nextcloud
from app.collaboration.sources import (
    KIND_VALUES,
    SourceClient,
    SourceError,
    client_for,
    uses_password,
)
from app.core.auth import Context, Ctx, SettingsDep, aware, digest, now
from app.core.config import Settings
from app.core.crypto import decrypt, encrypt
from app.core.described import one_of
from app.core.outbound import Forbidden, post
from app.core.refusals import Refusal, conflict
from app.models import DocumentAccount, DocumentSource, DocumentState, Tenant

logger = logging.getLogger("setline.stockage")

router = APIRouter(prefix="/api", tags=["stockage"])

STATE_MINUTES = 10
#: Un jeton qui expire dans moins d'une minute est renouvelé avant l'appel
MARGIN_S = 60
KINDS = {
    "nextcloud": "Nextcloud",
    "owncloud": "ownCloud",
    "webdav": "WebDAV",
    "graph": "Microsoft 365",
    "google": "Google Drive",
}


class NotConnected(Exception):
    """La personne n'a pas (ou plus) de compte relié à la source."""


def source_of(ctx: Context) -> DocumentSource | None:
    """La source active de l'organisation ; aucune : les fichiers vivent dans Setlines. Une
    source dont le client manque (Microsoft 365 sans la version Pro ou sans sa licence) est
    ignorée : rien n'est effacé chez elle, et tout revient si la licence revient."""
    source = ctx.session.scalar(
        select(DocumentSource).where(DocumentSource.tenant_id == ctx.tenant.id)
    )
    if source is None or not source.enabled or client_for(source.kind, ctx.tenant) is None:
        return None
    return source


def client_of(source: DocumentSource) -> SourceClient:
    """Le client d'une source rendue par `source_of`, donc disponible."""
    session = object_session(source)
    tenant = session.get(Tenant, source.tenant_id) if session is not None else None
    client = client_for(source.kind, tenant)
    if client is None:
        raise SourceError(502, "Stockage de l'entreprise indisponible")
    return client


def account_of(ctx: Context, source: DocumentSource) -> DocumentAccount | None:
    """Le compte de la personne qui fait la requête, jamais celui d'une autre."""
    return ctx.session.scalar(
        select(DocumentAccount).where(
            DocumentAccount.tenant_id == ctx.tenant.id,
            DocumentAccount.source_id == source.id,
            DocumentAccount.user_id == ctx.user.id,
        )
    )


def callback_url(settings: Settings) -> str:
    return settings.public_url.rstrip("/") + "/api/documents/callback"


def _endpoints(source: DocumentSource) -> tuple[str, str]:
    client = client_of(source)
    return client.authorize_url(source), client.token_url(source)


def _token_request(settings: Settings, source: DocumentSource, form: dict[str, str]) -> dict:
    """Appel au point d'émission des jetons ; rien du corps n'est journalisé ni renvoyé.
    NotConnected : refus de la source (jeton retiré, client changé). SourceError 502 : panne
    passagère (réseau, 5xx), qui ne délie pas la personne."""
    client = client_of(source)
    url = client.token_url(source)
    form = {
        **form,
        "client_id": source.client_id,
        "client_secret": decrypt(settings, source.client_secret_enc) or "",
    }
    scope = client.oauth_scope(source)
    if scope:
        form["scope"] = scope
    try:
        fetched = post(
            settings,
            url,
            urlencode(form).encode(),
            headers={"content-type": "application/x-www-form-urlencoded"},
            allow_private=True,
            timeout=client.TIMEOUT,
            transport=client.TRANSPORT,
        )
    except (Forbidden, httpx.HTTPError) as error:
        logger.warning("Stockage : point d'émission injoignable (%s)", error.__class__.__name__)
        raise SourceError(502, "Stockage de l'entreprise injoignable") from error
    if fetched.status >= 500 or fetched.status == 429:
        logger.warning("Stockage : point d'émission en panne (%s)", fetched.status)
        raise SourceError(502, "Stockage de l'entreprise injoignable")
    if fetched.status != 200:
        logger.warning("Stockage : jeton refusé par la source (%s)", fetched.status)
        raise NotConnected()
    try:
        tokens = json.loads(fetched.body)
    except ValueError as error:
        raise NotConnected() from error
    if not isinstance(tokens, dict) or not tokens.get("access_token"):
        raise NotConnected()
    return tokens


def _keep(settings: Settings, account: DocumentAccount, tokens: dict) -> None:
    account.access_token_enc = encrypt(settings, str(tokens["access_token"]))
    if tokens.get("refresh_token"):
        # Nextcloud renouvelle le jeton de rafraîchissement à chaque usage
        account.refresh_token_enc = encrypt(settings, str(tokens["refresh_token"]))
    seconds = str(tokens.get("expires_in") or "")
    account.expires_at = now() + timedelta(seconds=int(seconds) if seconds.isdigit() else 3600)


def token_for(ctx: Context, settings: Settings, source: DocumentSource) -> tuple[str, str]:
    """Nom du compte et jeton d'accès de la personne, renouvelé s'il expire. Lève NotConnected :
    pas de compte, ou rafraîchissement refusé (le compte est alors supprimé). Lève SourceError
    502 si la source est en panne : le compte est gardé."""
    account = account_of(ctx, source)
    if account is None:
        raise NotConnected()
    if uses_password(client_of(source)):
        # Identifiant et mot de passe d'application : rien à renouveler
        secret = decrypt(settings, account.access_token_enc)
        if not secret:
            raise NotConnected()
        return account.account_name, secret
    if account.expires_at and aware(account.expires_at) > now() + timedelta(seconds=MARGIN_S):
        token = decrypt(settings, account.access_token_enc)
        if token:
            return account.account_name, token
    refresh = decrypt(settings, account.refresh_token_enc)
    try:
        if not refresh:
            raise NotConnected()
        tokens = _token_request(
            settings, source, {"grant_type": "refresh_token", "refresh_token": refresh}
        )
    except NotConnected:
        ctx.session.delete(account)
        ctx.session.flush()
        raise
    _keep(settings, account, tokens)
    ctx.session.flush()
    return account.account_name, str(tokens["access_token"])


def forget(ctx: Context, source: DocumentSource) -> None:
    """La source a refusé le jeton (retiré chez elle) : le compte est à relier."""
    account = account_of(ctx, source)
    if account is not None:
        ctx.session.delete(account)
        ctx.session.flush()


def _pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    return verifier, challenge.decode()


def _back(settings: Settings, project_id: uuid.UUID | None, outcome: str) -> RedirectResponse:
    base = settings.public_url.rstrip("/")
    where = f"/projets/{project_id}?onglet=echanges&" if project_id else "/mes-sessions?"
    return RedirectResponse(f"{base}/#{where}stockage={outcome}", status_code=303)


@router.get("/documents/connect")
def connect(ctx: Ctx, settings: SettingsDep, project: uuid.UUID | None = None):
    """Démarre la connexion de la personne à la source (depuis « Mon compte » ou un projet)."""
    source = source_of(ctx)
    if source is None:
        return _back(settings, project, "indisponible")
    if uses_password(client_of(source)):
        # Pas d'OAuth : la personne saisit son identifiant dans Mes sessions
        return _back(settings, None, "motdepasse")
    authorize, _ = _endpoints(source)
    state = secrets.token_urlsafe(32)
    verifier, challenge = _pkce()
    # Les connexions jamais menées à terme ne s'accumulent pas
    ctx.session.execute(
        delete(DocumentState).where(
            DocumentState.tenant_id == ctx.tenant.id, DocumentState.expires_at < now()
        )
    )
    ctx.session.add(
        DocumentState(
            tenant_id=ctx.tenant.id,
            state_hash=digest(state),
            source_id=source.id,
            user_id=ctx.user.id,
            code_verifier=verifier,
            project_id=project,
            expires_at=now() + timedelta(minutes=STATE_MINUTES),
        )
    )
    query = {
        "response_type": "code",
        "client_id": source.client_id,
        "redirect_uri": callback_url(settings),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    client = client_of(source)
    scope = client.oauth_scope(source)
    if scope:
        query["scope"] = scope
    # Paramètres propres à une source (Google : jeton de rafraîchissement, domaine proposé)
    extra = getattr(client, "authorize_extra", None)
    if extra is not None:
        query.update(extra(source))
    return RedirectResponse(f"{authorize}?{urlencode(query)}", status_code=303)


@router.get("/documents/callback")
def callback(
    ctx: Ctx,
    settings: SettingsDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    """Retour de la source. Accepté seulement dans la session de la personne qui a démarré la
    connexion, une seule fois, dans les dix minutes."""
    if not state:
        return _back(settings, None, "erreur")
    row = ctx.session.scalar(
        select(DocumentState).where(
            DocumentState.tenant_id == ctx.tenant.id,
            DocumentState.state_hash == digest(state),
        )
    )
    if row is None:
        return _back(settings, None, "erreur")
    project_id = row.project_id
    ctx.session.delete(row)  # usage unique, qu'il réussisse ou non
    if row.user_id != ctx.user.id:
        logger.warning("Stockage : retour de connexion dans la session d'une autre personne")
        ctx.log("documents", "Connexion au stockage refusée : démarrée par une autre personne")
        return _back(settings, None, "erreur")
    if aware(row.expires_at) < now() or error or not code:
        return _back(settings, project_id, "annule" if error else "erreur")
    source = source_of(ctx)
    if source is None or source.id != row.source_id:
        return _back(settings, project_id, "indisponible")
    try:
        tokens = _token_request(
            settings,
            source,
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": callback_url(settings),
                "code_verifier": row.code_verifier,
            },
        )
    except NotConnected:
        return _back(settings, project_id, "erreur")
    except SourceError:
        return _back(settings, project_id, "indisponible")
    try:
        name = client_of(source).account_name(settings, source, tokens)
    except SourceError:
        return _back(settings, project_id, "indisponible")
    if not name:
        return _back(settings, project_id, "erreur")
    account = account_of(ctx, source)
    if account is None:
        account = DocumentAccount(
            tenant_id=ctx.tenant.id, source_id=source.id, user_id=ctx.user.id, account_name=name
        )
        ctx.session.add(account)
    account.account_name = name[:200]
    _keep(settings, account, tokens)
    ctx.log("documents", f"Compte {KINDS.get(source.kind, source.kind)} relié")
    return _back(settings, project_id, "relie")


class MyStorageOut(BaseModel):
    #: Aucune source : les fichiers vivent dans Setlines
    kind: Annotated[str, one_of(*KIND_VALUES)] | None = None
    label: str | None = None
    connected: bool = False
    account_name: str | None = None
    #: La source se relie par identifiant et mot de passe d'application (serveur WebDAV)
    password: bool = False


class PasswordIn(BaseModel):
    account_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=500)


@router.get("/me/documents", response_model=MyStorageOut)
def my_storage(ctx: Ctx) -> MyStorageOut:
    source = source_of(ctx)
    if source is None:
        return MyStorageOut(kind=None)
    account = account_of(ctx, source)
    return MyStorageOut(
        kind=source.kind,
        label=KINDS.get(source.kind),
        connected=account is not None,
        account_name=account.account_name if account else None,
        password=uses_password(client_of(source)),
    )


@router.put("/me/documents", response_model=MyStorageOut)
def connect_with_password(body: PasswordIn, ctx: Ctx, settings: SettingsDep) -> MyStorageOut:
    """La personne relie son compte d'un serveur WebDAV : son identifiant et un mot de passe
    d'application, vérifiés chez la source, puis chiffrés ; jamais renvoyés ni journalisés.
    Cinq essais par quart d'heure et par personne, cinquante par organisation : Setlines ne sert
    pas à deviner un mot de passe."""
    from app.identity.security import limiter

    source = source_of(ctx)
    client = client_of(source) if source is not None else None
    if source is None or client is None or not uses_password(client):
        raise conflict("Ce stockage se relie par sa propre page de connexion")
    name = body.account_name.strip()
    if ":" in name or any(ord(c) < 32 for c in name + body.password):
        raise conflict("Identifiant ou mot de passe refusé")
    if not (
        limiter.allow(f"webdav-login:{ctx.user.id}", 5, 900)
        and limiter.allow(f"webdav-login:{ctx.tenant.id}", 50, 900)
    ):
        raise Refusal(
            429, "storage.too_many_attempts", "Trop d'essais : réessayez dans un quart d'heure"
        )
    secret = base64.b64encode(f"{name}:{body.password}".encode()).decode()
    flavour = nextcloud.CLIENTS[source.kind].flavour
    try:
        nextcloud.check_login(settings, source.base_url or "", secret, flavour)
    except SourceError as error:
        if error.status in (401, 403):
            raise conflict("Identifiant ou mot de passe refusé par le serveur WebDAV") from None
        raise Refusal(502, "storage.unavailable", str(error)) from None
    account = account_of(ctx, source)
    if account is None:
        account = DocumentAccount(
            tenant_id=ctx.tenant.id, source_id=source.id, user_id=ctx.user.id, account_name=name
        )
        ctx.session.add(account)
    account.account_name = name[:200]
    account.access_token_enc = encrypt(settings, secret)
    account.refresh_token_enc, account.expires_at = None, None
    ctx.log("documents", f"Compte {KINDS.get(source.kind, source.kind)} relié")
    ctx.session.flush()
    return my_storage(ctx)


@router.delete("/me/documents", response_model=MyStorageOut)
def disconnect(ctx: Ctx) -> MyStorageOut:
    """La personne retire son compte : Setlines ne peut plus rien faire en son nom."""
    source = source_of(ctx)
    if source is not None and account_of(ctx, source) is not None:
        forget(ctx, source)
        ctx.log("documents", f"Compte {KINDS.get(source.kind, source.kind)} délié")
    return my_storage(ctx)
