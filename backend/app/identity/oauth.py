"""Brancher un assistant par OAuth (0.3.3, `docs/etudes/oauth-assistants.md`).

Setlines est le serveur d'autorisation de son propre serveur MCP et de l'API v1 (OAuth 2.1, tel
que le demande la norme MCP) :

1. un assistant appelle `/mcp` sans jeton : le 401 désigne les métadonnées de la ressource
   (RFC 9728), qui désignent celles du serveur d'autorisation (RFC 8414) ;
2. il s'enregistre (`/oauth/register`, RFC 7591, client public) s'il n'a pas été déclaré par
   l'administration ;
3. il ouvre `/oauth/authorize` (code, PKCE S256 obligatoire, ressource RFC 8707) : la personne se
   connecte comme d'habitude, puis consent à l'écran « Autoriser une application » ;
4. le code (soixante secondes, usage unique) s'échange à `/oauth/token` contre un accès court et un
   renouvellement qui change à chaque usage ; `/oauth/revoke` (RFC 7009).

Un accès agit au nom de la personne, avec ses droits et rien de plus, dans une seule organisation
(`core/auth.token_context`). La politique de l'organisation (interdit, outils de l'entreprise
seulement, outils externes permis) et la triple activation de la 0.3.2 sont relues au
consentement, à chaque échange et à chaque appel. Jetons opaques, gardés hachés ; jamais de compte
de service. Fermé dans la démonstration et quand le serveur coupe l'API (`SETLINE_API_ENABLED`).
"""

from __future__ import annotations

import logging
import re
import secrets
import unicodedata
from datetime import UTC, datetime, time, timedelta
from typing import Annotated, Literal
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.api_policy import PENDING, POLICIES, client_refusal, token_refusal
from app.core.auth import (
    Ctx,
    SettingsDep,
    SystemSession,
    aware,
    digest,
    now,
    rate_allow,
    resource_url,
)
from app.core.config import Settings
from app.core.produit import PRODUIT
from app.models import (
    Membership,
    OAuthApproval,
    OAuthClient,
    OAuthCode,
    OAuthGrant,
    Tenant,
)

logger = logging.getLogger("setline.oauth")

router = APIRouter(tags=["oauth"])

CLIENT_PREFIX = "slc_"
CODE_MINUTES = 1
MAX_REDIRECTS = 5
#: Enregistrements par adresse et par heure, et applications enregistrées seules sur l'instance
REGISTER_RATE = (20, 3600.0)
MAX_DYNAMIC_CLIENTS = 5000
#: Demandes d'approbation en attente par organisation : au-delà, plus rien n'est ajouté à la
#: liste de l'administration ni au journal (relecture 1.0.4)
MAX_PENDING_APPROVALS = 50
#: Lettres qui imitent celles du nom de l'outil (« SetIines », cyrillique) : pliées avant la
#: comparaison du nom d'une application
LOOKALIKE = str.maketrans(
    {
        "1": "l",
        "i": "l",
        "|": "l",
        "!": "l",
        "0": "o",
        "5": "s",
        "3": "e",
        "е": "e",
        "ѕ": "s",
        "т": "t",
        "і": "l",
        "ӏ": "l",
        "о": "o",
        "ո": "n",
        "п": "n",
        "ν": "v",
    }
)


def _impersonates(name: str) -> bool:
    """Le nom se ferait-il passer pour l'outil lui-même ? Accents retirés, lettres semblables
    pliées (« Sétlines », « SetIines », cyrillique), puis tout sauf les lettres ôté."""
    plain = "".join(
        c for c in unicodedata.normalize("NFKD", name.lower()) if not unicodedata.combining(c)
    )
    letters = re.sub(r"[^a-z]", "", plain.translate(LOOKALIKE))
    # « setline » plié devient « setllne » (le i est plié en l, comme ses imitations)
    return "setllne" in letters


#: Une application enregistrée seule et jamais autorisée est oubliée au bout de sept jours
UNUSED_CLIENT_DAYS = 7
SCOPES = ("read", "write")
FORBIDDEN_SCHEMES = {"javascript", "data", "file", "vbscript", "about", "blob", "ftp"}
LOOPBACK = {"127.0.0.1", "::1", "localhost"}
CHALLENGE = re.compile(r"^[A-Za-z0-9_-]{43,128}$")
SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*$")
NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}


# --- Adresses de retour ---


def redirect_problem(uri: str) -> str | None:
    """Pourquoi une adresse de retour est refusée, ou None (étude § 6) : https, ou http vers la
    machine elle-même, ou un schéma propre à une application de bureau ; jamais de fragment, de
    nom d'utilisateur dans l'adresse, ni de schéma dangereux."""
    if not uri or len(uri) > 500 or any(c.isspace() for c in uri):
        return "Adresse de retour invalide"
    try:
        parts = urlsplit(uri)
    except ValueError:
        return "Adresse de retour invalide"
    scheme = parts.scheme.lower()
    if not SCHEME.match(scheme) or scheme in FORBIDDEN_SCHEMES:
        return "Adresse de retour invalide"
    if parts.fragment or "#" in uri or "@" in parts.netloc:
        return "Adresse de retour invalide"
    if scheme == "https":
        return None if parts.hostname else "Adresse de retour invalide"
    if scheme == "http":
        host = (parts.hostname or "").lower()
        return None if host in LOOPBACK else "http n'est permis que vers la machine elle-même"
    # Schéma propre à une application de bureau (« cursor://… ») : accepté tel qu'enregistré
    return None


def _loopback(uri: str) -> bool:
    parts = urlsplit(uri)
    return parts.scheme == "http" and (parts.hostname or "") in LOOPBACK


def redirect_matches(registered: list[str], given: str) -> bool:
    """Correspondance exacte, caractère pour caractère ; seul le port d'une adresse de la machine
    elle-même peut varier (RFC 8252, applications de bureau)."""
    if given in registered:
        return True
    if not _loopback(given):
        return False
    g = urlsplit(given)
    for uri in registered:
        if _loopback(uri):
            r = urlsplit(uri)
            same = (r.hostname, r.path, r.query) == (g.hostname, g.path, g.query)
            if same:
                return True
    return False


def with_params(uri: str, params: dict) -> str:
    query = urlencode({k: v for k, v in params.items() if v is not None})
    return f"{uri}{'&' if '?' in uri else '?'}{query}"


def base_url(settings: Settings) -> str:
    return settings.public_url.rstrip("/")


def _closed(settings: Settings, session=None) -> bool:
    """OAuth fermé sur ce serveur : API coupée (SETLINE_API_ENABLED), ou aucune organisation
    réelle (hors démonstration) qui ait ouvert l'API."""
    if not settings.api_enabled:
        return True
    if session is None:
        return False
    open_one = session.scalar(
        select(Tenant.id)
        .where(Tenant.api_policy.in_(POLICIES[1:]), Tenant.is_demo.is_(False))
        .limit(1)
    )
    return open_one is None


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Introuvable")


def _resource_ok(settings: Settings, resource: str | None) -> bool:
    if not resource:
        return True
    base = base_url(settings)
    return resource.rstrip("/") in (base, resource_url(settings), f"{base}/api/v1")


# --- Métadonnées ---


def _protected_resource(settings: Settings) -> dict:
    base = base_url(settings)
    return {
        "resource": resource_url(settings),
        "authorization_servers": [base],
        "scopes_supported": list(SCOPES),
        "bearer_methods_supported": ["header"],
        "resource_name": PRODUIT,
        "resource_documentation": f"{base}/api/v1/docs",
    }


@router.get("/.well-known/oauth-protected-resource", include_in_schema=False)
@router.get("/.well-known/oauth-protected-resource/mcp", include_in_schema=False)
def protected_resource(session: SystemSession, settings: SettingsDep) -> JSONResponse:
    if _closed(settings, session):
        raise _not_found()
    return JSONResponse(_protected_resource(settings))


@router.get("/.well-known/oauth-authorization-server", include_in_schema=False)
@router.get("/.well-known/oauth-authorization-server/mcp", include_in_schema=False)
def authorization_server(session: SystemSession, settings: SettingsDep) -> JSONResponse:
    if _closed(settings, session):
        raise _not_found()
    base = base_url(settings)
    return JSONResponse(
        {
            "issuer": base,
            "authorization_endpoint": f"{base}/oauth/authorize",
            "token_endpoint": f"{base}/oauth/token",
            "registration_endpoint": f"{base}/oauth/register",
            "revocation_endpoint": f"{base}/oauth/revoke",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": [
                "none",
                "client_secret_post",
                "client_secret_basic",
            ],
            "revocation_endpoint_auth_methods_supported": [
                "none",
                "client_secret_post",
                "client_secret_basic",
            ],
            "scopes_supported": list(SCOPES),
            "authorization_response_iss_parameter_supported": True,
            "service_documentation": f"{base}/api/v1/docs",
        }
    )


# --- Enregistrement (RFC 7591) ---


def _oauth_error(code: int, error: str, description: str) -> JSONResponse:
    return JSONResponse(
        {"error": error, "error_description": description}, status_code=code, headers=NO_STORE
    )


@router.post("/oauth/register", include_in_schema=False)
async def register(request: Request, session: SystemSession, settings: SettingsDep):
    """Une application s'enregistre seule : client public (PKCE, sans secret), rattaché à aucune
    organisation. Elle ne sert qu'une fois qu'une personne d'une organisation en « outils
    externes permis » y a consenti."""
    from app.identity.security import client_of

    if _closed(settings):
        raise _not_found()
    ip = client_of(request)[0] or "?"
    wait = rate_allow(f"oauth-register:{ip}", *REGISTER_RATE)
    if wait:
        return JSONResponse(
            {
                "error": "slow_down",
                "error_description": "Trop d'enregistrements : réessayez plus tard",
            },
            status_code=429,
            headers={"Retry-After": str(wait), **NO_STORE},
        )
    if len(await request.body()) > 8192:
        return _oauth_error(400, "invalid_client_metadata", "Description trop longue")
    try:
        body = await request.json()
    except ValueError:
        return _oauth_error(400, "invalid_client_metadata", "JSON illisible")
    if not isinstance(body, dict):
        return _oauth_error(400, "invalid_client_metadata", "Objet JSON attendu")
    # Enregistrement ouvert seulement si une organisation de l'instance accepte les outils externes
    external = session.scalar(
        select(Tenant.id).where(Tenant.api_policy == "external", Tenant.is_demo.is_(False)).limit(1)
    )
    if external is None:
        return _oauth_error(
            403,
            "access_denied",
            "Aucune organisation de ce serveur n'accepte les applications extérieures",
        )
    uris = body.get("redirect_uris")
    if not isinstance(uris, list) or not 1 <= len(uris) <= MAX_REDIRECTS:
        return _oauth_error(
            400, "invalid_redirect_uri", f"De une à {MAX_REDIRECTS} adresses de retour"
        )
    for uri in uris:
        problem = redirect_problem(uri) if isinstance(uri, str) else "Adresse de retour invalide"
        if problem:
            return _oauth_error(400, "invalid_redirect_uri", problem)
    grants = body.get("grant_types") or ["authorization_code"]
    responses = body.get("response_types") or ["code"]
    if (
        not isinstance(grants, list)
        or "authorization_code" not in grants
        or not set(grants) <= {"authorization_code", "refresh_token"}
        or responses != ["code"]
    ):
        return _oauth_error(
            400, "invalid_client_metadata", "Seul le code d'autorisation est accepté"
        )
    name = body.get("client_name")
    name = re.sub(r"[<>\x00-\x1f]", "", name).strip()[:80] if isinstance(name, str) else ""
    if _impersonates(name):
        # Nom qui se ferait passer pour l'outil lui-même au consentement (1.0.4, M4)
        return _oauth_error(400, "invalid_client_metadata", "Nom réservé : choisissez-en un autre")
    count = session.scalar(
        select(func.count()).select_from(OAuthClient).where(OAuthClient.kind == "dynamic")
    )
    if (count or 0) >= MAX_DYNAMIC_CLIENTS:
        return _oauth_error(
            503, "temporarily_unavailable", "Trop d'applications enregistrées sur ce serveur"
        )
    client = OAuthClient(
        client_id=CLIENT_PREFIX + secrets.token_urlsafe(24),
        name=name or "Application sans nom",
        redirect_uris=list(uris),
        kind="dynamic",
    )
    session.add(client)
    session.flush()
    host = urlsplit(uris[0]).hostname or urlsplit(uris[0]).scheme
    logger.info("oauth register %s (%s) depuis %s", client.client_id[:10], host, ip)
    return JSONResponse(
        {
            "client_id": client.client_id,
            "client_id_issued_at": int(client.created_at.timestamp())
            if client.created_at
            else int(now().timestamp()),
            "client_name": client.name,
            "redirect_uris": client.redirect_uris,
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
        },
        status_code=201,
        headers=NO_STORE,
    )


# --- Autorisation ---


class AuthorizeIn(BaseModel):
    """Demande d'autorisation, telle que l'application l'a faite (revérifiée à chaque étape)."""

    client_id: str = Field(max_length=64)
    redirect_uri: str = Field(max_length=500)
    code_challenge: str = Field(min_length=43, max_length=128)
    state: str | None = Field(default=None, max_length=500)
    scope: str | None = Field(default=None, max_length=60)
    resource: str | None = Field(default=None, max_length=300)


def _requested_scope(scope: str | None) -> str | None:
    """« read », « write », ou None si la portée demandée est inconnue."""
    words = set((scope or "read").split())
    if not words or not words <= set(SCOPES):
        return None
    return "write" if "write" in words else "read"


def _client(session, client_id: str) -> OAuthClient | None:
    return session.scalar(select(OAuthClient).where(OAuthClient.client_id == client_id))


def _check(session, settings: Settings, req: AuthorizeIn) -> tuple[OAuthClient, str]:
    """Client, adresse de retour, défi PKCE, portée et ressource ; sinon 400 (jamais de
    redirection vers une adresse non vérifiée)."""
    client = _client(session, req.client_id)
    if client is None or not redirect_matches(client.redirect_uris, req.redirect_uri):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Application ou adresse de retour inconnue"
        )
    if not CHALLENGE.match(req.code_challenge):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Défi PKCE invalide")
    scope = _requested_scope(req.scope)
    if scope is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Portée inconnue")
    if not _resource_ok(settings, req.resource):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ressource inconnue")
    return client, scope


@router.get("/oauth/authorize", include_in_schema=False)
def authorize(request: Request, session: SystemSession, settings: SettingsDep) -> RedirectResponse:
    """Premier pas, sans session : vérifie la demande puis ouvre l'écran de consentement de
    l'application (la connexion s'y fait d'abord si besoin)."""
    if _closed(settings, session):
        raise _not_found()
    q = request.query_params
    base = base_url(settings)
    page = f"{base}/#/autoriser"
    client = _client(session, q.get("client_id") or "")
    uri = q.get("redirect_uri") or ""
    if client is not None and not uri and len(client.redirect_uris) == 1:
        uri = client.redirect_uris[0]
    if client is None or not redirect_matches(client.redirect_uris, uri):
        # Jamais de redirection vers une adresse non vérifiée : l'erreur s'affiche ici
        return RedirectResponse(f"{page}?erreur=application", status_code=303)
    state = q.get("state")

    def fail(error: str, description: str) -> RedirectResponse:
        target = with_params(
            uri, {"error": error, "error_description": description, "state": state, "iss": base}
        )
        return RedirectResponse(target, status_code=303)

    if q.get("response_type") != "code":
        return fail("unsupported_response_type", "Seul le code d'autorisation est accepté")
    challenge = q.get("code_challenge") or ""
    if q.get("code_challenge_method") != "S256" or not CHALLENGE.match(challenge):
        return fail("invalid_request", "PKCE avec S256 obligatoire")
    if _requested_scope(q.get("scope")) is None:
        return fail("invalid_scope", "Portée inconnue (read, write)")
    if not _resource_ok(settings, q.get("resource")):
        return fail("invalid_target", "Ressource inconnue")
    if state is not None and len(state) > 500:
        return fail("invalid_request", "État trop long")
    params = {
        "client_id": client.client_id,
        "redirect_uri": uri,
        "code_challenge": challenge,
        "state": state,
        "scope": q.get("scope"),
        "resource": q.get("resource"),
    }
    return RedirectResponse(f"{page}?{urlencode({k: v for k, v in params.items() if v})}", 303)


class ConsentApp(BaseModel):
    name: str
    #: declared : déclarée par l'administration de l'organisation ; dynamic : enregistrée seule,
    #: nom non vérifié
    kind: Literal["declared", "dynamic"]
    #: Domaine de l'adresse de retour : là où l'accès sera envoyé
    redirect_host: str
    first_seen: datetime
    #: Personnes de l'organisation qui l'ont déjà autorisée
    users: int


class ConsentOut(BaseModel):
    app: ConsentApp
    organisation: str
    #: Autres organisations de la personne : l'accès ne vaut que pour celle affichée
    other_organisations: int
    scope: Literal["read", "write"]
    write_allowed: bool
    days: int
    #: Vide : la personne peut autoriser ; sinon pourquoi c'est refusé
    refusal: str | None


class ConsentIn(AuthorizeIn):
    allow: bool
    write: bool = False


class ConsentDone(BaseModel):
    #: Adresse de retour vers l'application, avec le code ou le refus
    redirect: str


def _host(uri: str) -> str:
    parts = urlsplit(uri)
    return parts.hostname or f"{parts.scheme}://"


def _grant_end(tenant: Tenant, membership: Membership) -> datetime:
    days = max(1, min(tenant.api_max_days or 90, 90))
    end = now() + timedelta(days=days)
    allowed = membership.api_allowed_until
    if allowed is not None:
        end = min(end, datetime.combine(allowed, time.max, UTC))
    return end


def _refusal(ctx, settings: Settings, client: OAuthClient) -> str | None:
    if _closed(settings):
        return "API fermée sur ce serveur"
    return token_refusal(ctx.tenant, ctx.membership, ctx.today, settings) or client_refusal(
        ctx.session, ctx.tenant, client
    )


def _consent_query(
    client_id: str,
    redirect_uri: str,
    code_challenge: str,
    state: str | None = None,
    scope: str | None = None,
    resource: str | None = None,
) -> AuthorizeIn:
    try:
        return AuthorizeIn(
            client_id=client_id,
            redirect_uri=redirect_uri,
            code_challenge=code_challenge,
            state=state,
            scope=scope,
            resource=resource,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Demande d'autorisation invalide") from exc


@router.get("/api/oauth/consent", response_model=ConsentOut)
def read_consent(
    req: Annotated[AuthorizeIn, Depends(_consent_query)], ctx: Ctx, settings: SettingsDep
) -> ConsentOut:
    """Ce que l'écran de consentement montre : l'application (nom non vérifié, domaine de
    retour), l'organisation, la portée, et le refus éventuel."""
    client, scope = _check(ctx.session, settings, req)
    users = ctx.session.scalar(
        select(func.count(func.distinct(OAuthGrant.user_id))).where(
            OAuthGrant.tenant_id == ctx.tenant.id,
            OAuthGrant.client_id == client.id,
            OAuthGrant.revoked_at.is_(None),
        )
    )
    refusal = _refusal(ctx, settings, client)
    if refusal == PENDING:
        _ask_approval(ctx, client)
    return ConsentOut(
        app=ConsentApp(
            name=client.name,
            kind="declared" if client.owner_tenant_id else "dynamic",
            redirect_host=_host(req.redirect_uri),
            first_seen=client.created_at,
            users=users or 0,
        ),
        organisation=ctx.tenant.name,
        other_organisations=max(0, len(ctx.organisations) - 1),
        scope=scope,  # type: ignore[arg-type]
        write_allowed=scope == "write" and not ctx.tenant.api_read_only,
        days=max(1, (_grant_end(ctx.tenant, ctx.membership) - now()).days),
        refusal=refusal,
    )


def _ask_approval(ctx, client: OAuthClient) -> None:
    """Demande d'approbation, une par application et par organisation : l'administration la
    voit dans Réglages › API, avec le domaine de retour et la date d'enregistrement."""
    known = ctx.session.scalar(
        select(OAuthApproval.id).where(
            OAuthApproval.tenant_id == ctx.tenant.id, OAuthApproval.client_id == client.id
        )
    )
    pending = ctx.session.scalar(
        select(func.count())
        .select_from(OAuthApproval)
        .where(OAuthApproval.tenant_id == ctx.tenant.id, OAuthApproval.approved_at.is_(None))
    )
    if known is None and (pending or 0) < MAX_PENDING_APPROVALS:
        ctx.session.add(OAuthApproval(tenant_id=ctx.tenant.id, client_id=client.id))
        ctx.log(
            "api",
            f"Assistants : approbation demandée pour « {client.name} » "
            f"({_host(client.redirect_uris[0]) if client.redirect_uris else '?'}) "
            f"par {ctx.user.name}",
        )
        ctx.session.flush()


@router.post("/api/oauth/consent", response_model=ConsentDone)
def give_consent(body: ConsentIn, ctx: Ctx, settings: SettingsDep) -> ConsentDone:
    """La personne autorise (ou refuse) : un code à usage unique part vers l'application."""
    client, scope = _check(ctx.session, settings, body)
    base = base_url(settings)
    if not body.allow:
        ctx.log("api", f"Assistants : accès refusé à « {client.name} » par {ctx.user.name}")
        ctx.session.flush()
        return ConsentDone(
            redirect=with_params(
                body.redirect_uri,
                {
                    "error": "access_denied",
                    "error_description": "Accès refusé par la personne",
                    "state": body.state,
                    "iss": base,
                },
            )
        )
    reason = _refusal(ctx, settings, client)
    if reason:
        raise HTTPException(status.HTTP_403_FORBIDDEN, reason)
    granted = (
        "write" if scope == "write" and body.write and not ctx.tenant.api_read_only else "read"
    )
    grant = ctx.session.scalar(
        select(OAuthGrant).where(
            OAuthGrant.tenant_id == ctx.tenant.id,
            OAuthGrant.user_id == ctx.user.id,
            OAuthGrant.client_id == client.id,
            OAuthGrant.revoked_at.is_(None),
        )
    )
    end = _grant_end(ctx.tenant, ctx.membership)
    if grant is None or aware(grant.expires_at) < now():
        grant = OAuthGrant(
            tenant_id=ctx.tenant.id,
            user_id=ctx.user.id,
            client_id=client.id,
            scope=granted,
            expires_at=end,
        )
        ctx.session.add(grant)
    else:
        grant.scope, grant.expires_at = granted, end
    ctx.session.flush()
    raw = secrets.token_urlsafe(32)
    ctx.session.add(
        OAuthCode(
            tenant_id=ctx.tenant.id,
            grant_id=grant.id,
            code_hash=digest(raw),
            challenge=body.code_challenge,
            redirect_uri=body.redirect_uri,
            resource=resource_url(settings),
            scope=granted,
            expires_at=now() + timedelta(minutes=CODE_MINUTES),
        )
    )
    client.last_seen_at = now()
    label = "lecture et écriture" if granted == "write" else "lecture"
    ctx.log(
        "api",
        f"Assistants : « {client.name} » ({_host(body.redirect_uri)}) autorisé par "
        f"{ctx.user.name} ({label}, jusqu'au {end:%d/%m/%Y})",
    )
    ctx.session.flush()
    return ConsentDone(
        redirect=with_params(body.redirect_uri, {"code": raw, "state": body.state, "iss": base})
    )


# --- Tâche quotidienne ---


def purge(session) -> dict[str, int]:
    """Applications enregistrées seules et jamais autorisées, codes passés."""
    from sqlalchemy import delete

    unused = session.execute(
        delete(OAuthClient).where(
            OAuthClient.kind == "dynamic",
            OAuthClient.created_at < now() - timedelta(days=UNUSED_CLIENT_DAYS),
            ~select(OAuthGrant.id).where(OAuthGrant.client_id == OAuthClient.id).exists(),
        )
    ).rowcount
    codes = session.execute(
        delete(OAuthCode).where(OAuthCode.expires_at < now() - timedelta(days=1))
    ).rowcount
    return {"oauth_clients": unused or 0, "oauth_codes": codes or 0}
