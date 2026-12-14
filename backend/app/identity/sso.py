"""Authentification unique (lot L11) : Entra ID, ProConnect, tout fournisseur OpenID Connect.

Flux « code d'autorisation » avec PKCE, état et nonce à usage unique. Le jeton d'identité est
vérifié avec les clés publiques du fournisseur (signature, émetteur, audience, nonce, expiration).
La personne est reconnue par le sujet stable du fournisseur (`sub`) une fois son identité liée
(SsoIdentity) ; la première liaison se fait par l'adresse de courriel, seulement si elle est
vérifiée (audit T-01). La création du compte à la première connexion est un choix de
l'administrateur, limité aux domaines qu'il indique, et ne donne que le rôle par défaut (lecture
des projets ouverts). Les adresses du fournisseur sont contrôlées avant tout appel (T-07).

Les droits ne changent pas : l'authentification unique dit qui est la personne, le moteur de
droits dit ce qu'elle voit.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import secrets
import threading
import time
import uuid
from datetime import date, timedelta
from typing import Annotated, Literal
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import (
    Ctx,
    SettingsDep,
    SystemSession,
    aware,
    digest,
    load_actor,
    now,
    open_session,
)
from app.core.config import Settings
from app.core.crypto import SecretMissing, decrypt, encrypt
from app.core.described import one_of
from app.core.outbound import TIMEOUT as OUTBOUND_TIMEOUT
from app.core.outbound import Fetched, Forbidden
from app.core.outbound import check as check_url
from app.core.outbound import fetch as outbound_fetch
from app.core.outbound import post as outbound_post
from app.identity.account import set_cookie
from app.identity.directory import SESSION_HOURS, apply_groups, bound_session, claimed_groups
from app.identity.security import record
from app.models import (
    AccountType,
    Company,
    Membership,
    SsoIdentity,
    SsoProvider,
    SsoState,
    Tenant,
    User,
)

logger = logging.getLogger("setline.sso")

router = APIRouter(prefix="/api")

KINDS = {
    "entra": "Microsoft Entra ID",
    "proconnect": "ProConnect",
    "oidc": "OpenID Connect",
}
DEFAULT_SCOPES = {
    "entra": "openid email profile",
    "proconnect": "openid email given_name usual_name",
    "oidc": "openid email profile",
}
STATE_MINUTES = 10
#: Délai commun des appels sortants courts (1.0.4)
TIMEOUT = OUTBOUND_TIMEOUT
#: Découverte et clés publiques gardées (s) : documents publics du fournisseur, sans donnée de
#: personne ; une clé inconnue fait relire le jeu tout de suite (rotation des clés)
CACHE_SECONDS = 600
_cache: dict[str, tuple[float, dict]] = {}
_cache_lock = threading.Lock()


def _cached(url: str) -> dict | None:
    with _cache_lock:
        hit = _cache.get(url)
    return hit[1] if hit and time.monotonic() - hit[0] < CACHE_SECONDS else None


def _keep(url: str, value: dict) -> dict:
    with _cache_lock:
        _cache[url] = (time.monotonic(), value)
    return value


def forget_cache() -> None:
    """Oublie découvertes et clés (réglage du fournisseur changé, tests)."""
    with _cache_lock:
        _cache.clear()


class SsoError(Exception):
    """Échec lisible (journal du serveur) ; la personne voit un message générique."""


# --- Protocole ---


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    return verifier, challenge.decode()


def _allowed(settings: Settings, url: str) -> str:
    try:
        return check_url(settings, url)
    except Forbidden as error:
        raise SsoError(str(error)) from error


#: Transport des appels au fournisseur ; remplacé par un faux fournisseur dans les tests
TRANSPORT: httpx.BaseTransport | None = None


def _fetch(settings: Settings, url: str, headers: dict[str, str] | None = None) -> Fetched:
    """GET au fournisseur par le client sortant contrôlé (une résolution, pas de redirection,
    autorités internes comprises, 1.0.2)."""
    try:
        return outbound_fetch(
            settings,
            url,
            headers=headers,
            allow_private=True,
            timeout=TIMEOUT,
            transport=TRANSPORT,
        )
    except Forbidden as error:
        raise SsoError(str(error)) from error


def _send_form(settings: Settings, url: str, data: dict[str, str]) -> Fetched:
    try:
        return outbound_post(
            settings,
            url,
            urlencode(data).encode(),
            headers={"content-type": "application/x-www-form-urlencoded"},
            allow_private=True,
            timeout=TIMEOUT,
            transport=TRANSPORT,
        )
    except Forbidden as error:
        raise SsoError(str(error)) from error


def _json(fetched: Fetched) -> dict:
    try:
        value = json.loads(fetched.body)
    except ValueError as error:
        raise SsoError("Réponse du fournisseur illisible") from error
    if not isinstance(value, dict):
        raise SsoError("Réponse du fournisseur illisible")
    return value


def discover(settings: Settings, issuer: str, fresh: bool = False) -> dict:
    url = _allowed(settings, issuer.rstrip("/") + "/.well-known/openid-configuration")
    known = None if fresh else _cached(url)
    if known is not None:
        return known
    try:
        response = _fetch(settings, url)
    except httpx.HTTPError as error:
        raise SsoError(f"Fournisseur injoignable : {error.__class__.__name__}") from error
    if response.status != 200:
        raise SsoError(f"Configuration OpenID introuvable ({response.status}) à {url}")
    config = _json(response)
    for key in ("authorization_endpoint", "token_endpoint", "jwks_uri", "issuer"):
        if not config.get(key):
            raise SsoError(f"Configuration OpenID incomplète : {key} manquant")
    # Les points appelés par le serveur suivent la même règle que l'adresse saisie
    for key in ("token_endpoint", "jwks_uri", "userinfo_endpoint"):
        if config.get(key):
            _allowed(settings, config[key])
    return _keep(url, config)


def _key_set(settings: Settings, jwks_uri: str, fresh: bool) -> jwt.PyJWKSet:
    known = None if fresh else _cached(jwks_uri)
    try:
        raw = known if known is not None else _json(_fetch(settings, jwks_uri))
        keys = jwt.PyJWKSet.from_dict(raw)
    except (httpx.HTTPError, jwt.PyJWKSetError) as error:
        raise SsoError("Clés publiques du fournisseur illisibles") from error
    if known is None:
        _keep(jwks_uri, raw)
    return keys


def signing_key(settings: Settings, jwks_uri: str, token: str):
    header = jwt.get_unverified_header(token)
    kid = header.get("kid")
    keys = _key_set(settings, jwks_uri, fresh=False)
    unknown = kid is not None and all(k.key_id != kid for k in keys.keys)
    if unknown or (kid is None and len(keys.keys) > 1):
        # Jeu gardé qui ne permet pas de choisir la clé : relu tout de suite (clés tournées)
        keys = _key_set(settings, jwks_uri, fresh=True)
    if kid is None and len(keys.keys) > 1:
        # Sans `kid`, rien ne dit quelle clé a signé : refusé dès que le jeu en a plusieurs
        # (vérification ADFS, 1.0.2)
        raise SsoError(
            "Jeton sans identifiant de clé (kid) alors que le fournisseur en a plusieurs"
        )
    for key in keys.keys:
        if key.key_id == kid or kid is None:
            return key, header.get("alg", "RS256")
    raise SsoError("Jeton signé avec une clé inconnue du fournisseur")


def verify_token(
    settings: Settings, config: dict, client_id: str, token: str, nonce: str | None
) -> dict:
    key, alg = signing_key(settings, config["jwks_uri"], token)
    if alg not in ("RS256", "RS384", "RS512", "ES256", "ES384", "PS256"):
        raise SsoError(f"Algorithme de signature refusé : {alg}")
    try:
        claims = jwt.decode(
            token,
            key=key.key,
            algorithms=[alg],
            audience=client_id,
            issuer=config["issuer"],
            leeway=60,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )
    except jwt.PyJWTError as error:
        raise SsoError(f"Jeton d'identité refusé : {error}") from error
    if nonce is not None and claims.get("nonce") != nonce:
        raise SsoError("Nonce différent : connexion rejouée ou falsifiée")
    return claims


MULTI_TENANT = ("/common", "/organizations", "/consumers")


def _true(value) -> bool:
    return value is True or str(value).lower() == "true"


def identity(
    settings: Settings, provider: SsoProvider, config: dict, tokens: dict, claims: dict
) -> tuple[str, str, bool]:
    """Courriel, nom, et si l'adresse est garantie par le fournisseur (audit T-01).

    Garantie : « email_verified » vrai ; ProConnect (adresses vérifiées par le fournisseur
    d'identité) ; Entra ID quand l'adresse vient de l'UPN d'un annuaire précis (pas d'un émetteur
    multi-annuaires) ou que le domaine est vérifié (« xms_edov ») ; un fournisseur déclaré fiable
    par l'administration (trust_email).
    """
    info = dict(claims)
    email = info.get("email") or info.get("preferred_username") or info.get("upn")
    if provider.kind == "entra":
        # Entra : l'UPN est vérifié dans l'annuaire ; le claim « email » ne l'est pas toujours
        email = info.get("preferred_username") or info.get("upn") or info.get("email")
    if (not email or "@" not in str(email)) and config.get("userinfo_endpoint"):
        response = _fetch(
            settings,
            config["userinfo_endpoint"],
            headers={"authorization": f"Bearer {tokens.get('access_token', '')}"},
        )
        if response.status == 200:
            if "jwt" in response.headers.get("content-type", ""):
                # ProConnect signe la réponse userinfo
                text = response.body.decode("utf-8", "replace").strip()
                info |= verify_token(settings, config, provider.client_id, text, None)
            else:
                info |= _json(response)
            email = info.get("email") or email
    if not email or "@" not in str(email):
        raise SsoError("Le fournisseur n'a pas transmis d'adresse de courriel")
    name = info.get("name") or " ".join(
        str(x)
        for x in (info.get("given_name"), info.get("usual_name") or info.get("family_name"))
        if x
    )
    verified = (
        _true(info.get("email_verified"))
        or provider.trust_email
        or provider.kind == "proconnect"
        or (
            provider.kind == "entra"
            and (
                _true(info.get("xms_edov"))
                or (
                    email in (info.get("preferred_username"), info.get("upn"))
                    and not provider.issuer.rstrip("/").endswith(MULTI_TENANT)
                    and not any(m + "/" in provider.issuer for m in MULTI_TENANT)
                )
            )
        )
    )
    return str(email).strip().lower(), (name or str(email).split("@")[0])[:120], verified


def remember_windows_name(
    session: Session, settings: Settings, membership: Membership, claims: dict
) -> None:
    """Dossier réseau (1.0.8) : nom Windows repris de l'UPN quand l'administration ne l'a pas
    saisi, et qu'aucun autre membre ne le porte. Jamais remplacé ensuite par la connexion."""
    from app.core.kerberos import windows_name

    if membership.kerberos_name:
        return
    name = windows_name(settings, claims)
    if name is None:
        return
    taken = session.scalar(
        select(Membership.id).where(
            Membership.tenant_id == membership.tenant_id,
            Membership.id != membership.id,
            func.lower(Membership.kerberos_name) == name.lower(),
        )
    )
    if taken is None:
        membership.kerberos_name = name


def domain_allowed(provider: SsoProvider, email: str) -> bool:
    domains = [d.strip().lower().lstrip("@") for d in (provider.allowed_domains or "").split(",")]
    domains = [d for d in domains if d]
    return not domains or email.rsplit("@", 1)[-1] in domains


def redirect_uri(settings: Settings) -> str:
    return f"{settings.public_url.rstrip('/')}/api/auth/sso/callback"


# --- Connexion ---


class SsoButton(BaseModel):
    id: uuid.UUID
    label: str
    kind: Annotated[str, one_of(*KINDS)]


def _domains(provider: SsoProvider) -> set[str]:
    return {
        d.strip().lower().lstrip("@")
        for d in (provider.allowed_domains or "").split(",")
        if d.strip()
    }


@router.get("/auth/sso", response_model=list[SsoButton])
def sso_buttons(session: SystemSession, email: str | None = None) -> list[SsoButton]:
    """Boutons de la page de connexion (sans session).

    Un serveur d'une seule organisation (démonstration mise à part) montre ses boutons d'emblée.
    Un serveur qui en héberge plusieurs ne montre que ceux du domaine de l'adresse saisie : la
    page de connexion ne dévoile pas la liste de ses clients (audit du 27 octobre, suite de T-01).
    """
    rows = list(
        session.scalars(select(SsoProvider).where(SsoProvider.enabled).order_by(SsoProvider.label))
    )
    domain = email.strip().lower().rsplit("@", 1)[-1] if email and "@" in email else None
    if domain:
        rows = [p for p in rows if domain in _domains(p)]
    elif (
        session.scalar(select(func.count()).select_from(Tenant).where(Tenant.is_demo.is_(False)))
        or 0
    ) > 1:
        rows = []
    return [SsoButton(id=p.id, label=p.label, kind=p.kind) for p in rows]


@router.get("/auth/sso/{provider_id}/start")
def sso_start(provider_id: uuid.UUID, session: SystemSession, settings: SettingsDep):
    base = settings.public_url.rstrip("/")
    provider = session.get(SsoProvider, provider_id)
    if provider is None or not provider.enabled:
        return RedirectResponse(f"{base}/#/connexion?sso=indisponible", status_code=303)
    try:
        config = discover(settings, provider.issuer)
    except SsoError as error:
        logger.warning("SSO %s : %s", provider.label, error)
        return RedirectResponse(f"{base}/#/connexion?sso=indisponible", status_code=303)
    state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    verifier, challenge = pkce_pair()
    session.add(
        SsoState(
            state_hash=digest(state),
            provider_id=provider.id,
            nonce=nonce,
            code_verifier=verifier,
            expires_at=now() + timedelta(minutes=STATE_MINUTES),
        )
    )
    session.commit()
    query = {
        "response_type": "code",
        "client_id": provider.client_id,
        "redirect_uri": redirect_uri(settings),
        "scope": provider.scopes or DEFAULT_SCOPES.get(provider.kind, "openid email"),
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if provider.kind == "proconnect":
        query["acr_values"] = "eidas1"
    out = RedirectResponse(
        f"{config['authorization_endpoint']}?{urlencode(query)}", status_code=303
    )
    # L'état est lié au navigateur qui a démarré la connexion (test d'intrusion 0.8.1, F4) : une
    # adresse de retour volée et envoyée à une autre personne ne la connecte pas
    out.set_cookie(
        STATE_COOKIE,
        state,
        max_age=STATE_MINUTES * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api/auth/sso",
    )
    return out


#: Cookie qui lie l'état de la connexion unique au navigateur (0.8.1, F4 ; 1.0.0)
STATE_COOKIE = "setline_sso_state"


@router.get("/auth/sso/callback")
def sso_callback(
    request: Request,
    session: SystemSession,
    settings: SettingsDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    base = settings.public_url.rstrip("/")

    provider_seen: list = []

    def fail(reason: str, detail: str = "") -> RedirectResponse:
        if detail:
            logger.warning("SSO refusé (%s) : %s", reason, detail)
        p = provider_seen[0] if provider_seen else None
        record(
            session,
            "failure",
            request=request,
            tenant_id=p.tenant_id if p else None,
            name=detail[:120] if "@" in detail else None,
            method=f"SSO {p.label}" if p else "SSO",
            detail=reason,
        )
        session.commit()
        return RedirectResponse(f"{base}/#/connexion?sso={reason}", status_code=303)

    if error or not code or not state:
        return fail("annule", error or "réponse sans code")
    if not secrets.compare_digest(
        request.cookies.get(STATE_COOKIE, "").encode(), state.encode("utf-8", "replace")
    ):
        return fail("erreur", "état démarré par un autre navigateur")
    row = session.scalar(select(SsoState).where(SsoState.state_hash == digest(state)))
    if row is None:
        return fail("erreur", "état inconnu ou déjà utilisé")
    session.delete(row)  # usage unique, qu'il réussisse ou non
    if aware(row.expires_at) < now():
        return fail("erreur", "état expiré")
    provider = session.get(SsoProvider, row.provider_id)
    if provider is not None:
        provider_seen.append(provider)
    if provider is None or not provider.enabled:
        return fail("indisponible")
    owner = session.get(Tenant, provider.tenant_id)
    if owner is None or owner.suspended_at is not None:
        return fail("indisponible", "organisation suspendue")
    try:
        config = discover(settings, provider.issuer)
        response = _send_form(
            settings,
            config["token_endpoint"],
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri(settings),
                "client_id": provider.client_id,
                "client_secret": decrypt(settings, provider.client_secret_enc) or "",
                "code_verifier": row.code_verifier,
            },
        )
        if response.status != 200:
            # Le corps d'un refus n'est jamais journalisé : il peut porter un jeton (1.0.2)
            raise SsoError(f"Échange du code refusé ({response.status})")
        tokens = _json(response)
        if not tokens.get("id_token"):
            raise SsoError("Pas de jeton d'identité dans la réponse")
        claims = verify_token(settings, config, provider.client_id, tokens["id_token"], row.nonce)
        email, name, verified = identity(settings, provider, config, tokens, claims)
    except (SsoError, httpx.HTTPError, ValueError) as problem:
        return fail("erreur", f"{provider.label} : {problem}")

    subject = str(claims["sub"])[:255]
    link = session.scalar(
        select(SsoIdentity).where(
            SsoIdentity.provider_id == provider.id, SsoIdentity.subject == subject
        )
    )
    if link is not None:
        # Identité déjà liée : le sujet fait foi, l'adresse transmise ne change rien
        user = session.get(User, link.user_id)
    else:
        if not domain_allowed(provider, email):
            return fail("domaine", email)
        if not verified:
            return fail("non_verifie", email)
        user = session.scalar(select(User).where(func.lower(User.email) == email))
        if user is not None and session.scalar(
            select(SsoIdentity).where(
                SsoIdentity.provider_id == provider.id, SsoIdentity.user_id == user.id
            )
        ):
            # Un autre compte du fournisseur porte la même adresse : pas de prise de place
            return fail("deja_lie", email)
    membership = (
        session.scalar(
            select(Membership).where(
                Membership.tenant_id == provider.tenant_id, Membership.user_id == user.id
            )
        )
        if user
        else None
    )
    if membership is None:
        # Création à la volée : un compte nouveau seulement. Un compte qui existe déjà (dans
        # une autre organisation) n'est rattaché que par l'administration de celle-ci : le
        # fournisseur ne prouve pas que l'adresse lui appartient (verrou entre organisations).
        if not provider.auto_create or user is not None:
            return fail("inconnu", email)
        user = User(email=email, name=name)
        session.add(user)
        session.flush()
        # Externes (0.6.1) : un fournisseur peut créer des invités ou des prestataires
        membership = Membership(
            tenant_id=provider.tenant_id,
            user_id=user.id,
            account_type=provider.account_type or AccountType.member,
            company_id=provider.company_id if provider.account_type == AccountType.vendor else None,
        )
        session.add(membership)
        session.flush()
        logger.info("SSO : compte créé pour %s", email)
    if not membership.active or not load_actor(session, membership).valid(date.today()):
        # Le fournisseur ne la reconnaît plus comme active : ses jetons de stockage partent (1.0.2)
        from app.core.doc_accounts import disconnect_all

        disconnect_all(session, provider.tenant_id, membership.user_id)
        return fail("expire", email)
    if link is None:
        session.add(
            SsoIdentity(
                tenant_id=provider.tenant_id,
                provider_id=provider.id,
                subject=subject,
                user_id=user.id,
            )
        )
    # Groupes de l'annuaire lus à la connexion, puis session bornée (fin d'accès sans SCIM, 0.6.1)
    apply_groups(session, provider, membership, claimed_groups(claims), "connexion")
    remember_windows_name(session, settings, membership, claims)
    cookie = open_session(session, settings, membership, request, f"SSO {provider.label}")
    bound_session(session, provider, cookie)
    session.commit()
    redirect = RedirectResponse(f"{base}/#/?accueil", status_code=303)
    set_cookie(redirect, settings, cookie)
    redirect.delete_cookie(STATE_COOKIE, path="/api/auth/sso")
    return redirect


# --- Réglages (administration) ---


class SsoOut(BaseModel):
    id: uuid.UUID
    kind: Annotated[str, one_of(*KINDS)]
    label: str
    issuer: str
    client_id: str
    has_secret: bool
    scopes: str
    allowed_domains: str | None
    auto_create: bool
    trust_email: bool
    required: bool
    enabled: bool
    updated_by: str | None
    session_hours: int
    account_type: Annotated[str, one_of(*[a.value for a in AccountType])]
    company_id: uuid.UUID | None


class SsoIn(BaseModel):
    kind: Literal["entra", "proconnect", "oidc"]
    label: str = Field(min_length=2, max_length=80)
    issuer: str = Field(min_length=8, max_length=300, pattern=r"^https?://")
    client_id: str = Field(min_length=1, max_length=200)
    client_secret: str | None = Field(default=None, max_length=500)
    scopes: str | None = Field(default=None, max_length=300)
    allowed_domains: str | None = Field(default=None, max_length=500)
    auto_create: bool = False
    #: Le fournisseur garantit les adresses (annuaire interne sans « email_verified »)
    trust_email: bool = False
    #: Connexion unique obligatoire pour les domaines acceptés : plus de lien par courriel
    required: bool = False
    enabled: bool = False
    #: Fin d'accès sans SCIM : durée d'une session ouverte par ce fournisseur, en heures
    session_hours: int = Field(default=12, ge=SESSION_HOURS[0], le=SESSION_HOURS[1])
    #: Comptes créés à la première connexion : membre, invité, ou prestataire de l'entreprise
    account_type: AccountType = AccountType.member
    company_id: uuid.UUID | None = None


class SsoSetup(BaseModel):
    providers: list[SsoOut]
    redirect_uri: str
    secret_ready: bool


def _out(p: SsoProvider) -> SsoOut:
    return SsoOut(
        id=p.id,
        kind=p.kind,
        label=p.label,
        issuer=p.issuer,
        client_id=p.client_id,
        has_secret=bool(p.client_secret_enc),
        scopes=p.scopes,
        allowed_domains=p.allowed_domains,
        auto_create=p.auto_create,
        trust_email=p.trust_email,
        required=p.required,
        enabled=p.enabled,
        updated_by=p.updated_by,
        session_hours=p.session_hours,
        account_type=(p.account_type or AccountType.member).value,
        company_id=p.company_id,
    )


def _setup(ctx, settings: Settings) -> SsoSetup:
    rows = ctx.session.scalars(
        select(SsoProvider)
        .where(SsoProvider.tenant_id == ctx.tenant.id)
        .order_by(SsoProvider.label)
    )
    return SsoSetup(
        providers=[_out(p) for p in rows],
        redirect_uri=redirect_uri(settings),
        secret_ready=bool(settings.secret_key),
    )


def _get(ctx, provider_id: uuid.UUID) -> SsoProvider:
    p = ctx.session.get(SsoProvider, provider_id)
    if p is None or p.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fournisseur introuvable")
    return p


def _apply(ctx, settings: Settings, p: SsoProvider, body: SsoIn) -> None:
    p.kind, p.label = body.kind, body.label.strip()
    p.issuer, p.client_id = body.issuer.strip().rstrip("/"), body.client_id.strip()
    p.scopes = (body.scopes or "").strip() or DEFAULT_SCOPES[body.kind]
    p.allowed_domains = (body.allowed_domains or "").strip() or None
    p.auto_create, p.enabled = body.auto_create, body.enabled
    p.trust_email, p.required = body.trust_email, body.required
    p.session_hours, p.account_type = body.session_hours, body.account_type
    p.company_id = None
    if body.account_type == AccountType.vendor:
        company = ctx.session.get(Company, body.company_id) if body.company_id else None
        if company is None or company.tenant_id != ctx.tenant.id:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Pour créer des prestataires, choisissez leur entreprise",
            )
        p.company_id = company.id
    p.updated_by = ctx.user.name
    if body.client_secret and body.client_secret.strip():
        try:
            p.client_secret_enc = encrypt(settings, body.client_secret.strip())
        except SecretMissing as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    try:
        check_url(settings, p.issuer)
    except Forbidden as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    if p.required and not p.allowed_domains:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Pour rendre la connexion unique obligatoire, indiquez les domaines concernés",
        )
    if p.auto_create and not p.allowed_domains:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Pour créer les comptes à la première connexion, indiquez les domaines acceptés",
        )


@router.get("/admin/sso", response_model=SsoSetup)
def read_sso(ctx: Ctx, settings: SettingsDep) -> SsoSetup:
    ctx.require_admin()
    return _setup(ctx, settings)


@router.post("/admin/sso", response_model=SsoSetup, status_code=201)
def create_sso(body: SsoIn, ctx: Ctx, settings: SettingsDep) -> SsoSetup:
    ctx.require_admin()
    p = SsoProvider(tenant_id=ctx.tenant.id)
    _apply(ctx, settings, p, body)
    ctx.session.add(p)
    ctx.log("sso", f"Connexion unique ajoutée : {p.label} ({KINDS[p.kind]})")
    ctx.session.commit()
    return _setup(ctx, settings)


@router.put("/admin/sso/{provider_id}", response_model=SsoSetup)
def update_sso(provider_id: uuid.UUID, body: SsoIn, ctx: Ctx, settings: SettingsDep) -> SsoSetup:
    ctx.require_admin()
    p = _get(ctx, provider_id)
    _apply(ctx, settings, p, body)
    ctx.log(
        "sso", f"Connexion unique modifiée : {p.label}, {'active' if p.enabled else 'inactive'}"
    )
    ctx.session.commit()
    return _setup(ctx, settings)


@router.delete("/admin/sso/{provider_id}", response_model=SsoSetup)
def delete_sso(provider_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> SsoSetup:
    ctx.require_admin()
    p = _get(ctx, provider_id)
    ctx.log("sso", f"Connexion unique supprimée : {p.label}")
    ctx.session.delete(p)
    ctx.session.commit()
    return _setup(ctx, settings)


class SsoCheck(BaseModel):
    ok: bool
    message: str


@router.post("/admin/sso/{provider_id}/check", response_model=SsoCheck)
def check_sso(provider_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> SsoCheck:
    """Lit la configuration publique du fournisseur : adresse et points d'accès joignables."""
    ctx.require_admin()
    p = _get(ctx, provider_id)
    try:
        config = discover(settings, p.issuer, fresh=True)  # la vérification relit toujours
    except SsoError as error:
        return SsoCheck(ok=False, message=str(error))
    if config["issuer"].rstrip("/") != p.issuer.rstrip("/"):
        return SsoCheck(
            ok=False,
            message=f"L'émetteur annoncé ({config['issuer']}) diffère de l'adresse saisie",
        )
    return SsoCheck(ok=True, message=f"Fournisseur joignable : {config['authorization_endpoint']}")
