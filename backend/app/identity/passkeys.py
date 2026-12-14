"""Passkeys (WebAuthn) dans l'application (0.7.0) : enregistrement, connexion sans lien ni code,
passkey comme second facteur.

Règles (plan de la 0.7.0, panel sécurité et back du 03/12) :
- Une passkey appartient à la personne, pas à une organisation (comme le TOTP) : user handle =
  identifiant de la personne, jamais son adresse. Toute lecture filtre sur la personne connectée,
  sauf l'identification à la connexion, par l'identifiant de la clé.
- Vérification de la personne exigée (biométrie ou code de l'appareil) : une passkey vaut second
  facteur (`STRONG`, `AUDIT_FACTORS`).
- Ajouter ou retirer une passkey : si la personne a déjà un second facteur, la session doit l'avoir
  passé. Courriel à chaque ajout et retrait. À la première passkey d'une personne sans TOTP, dix
  codes de secours (les mêmes que le TOTP) : sinon un appareil perdu fermerait le compte, le
  lien demandant désormais le second facteur.
- Un retrait ferme les autres sessions ouvertes par passkey ; la dernière passkey retirée sans
  TOTP efface les codes de secours.
- Connexion : mêmes refus que le lien (accès expiré, organisation suspendue, connexion unique
  obligatoire, démonstration) ; à l'écran toujours « Passkey refusée », le motif au journal.
- Jamais en démonstration (ajout, connexion, second facteur).
- Défis à usage unique, deux minutes, consommés atomiquement, purgés chaque jour.
"""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from app.core.auth import (
    COOKIE,
    Context,
    Ctx,
    SettingsDep,
    SystemSession,
    aware,
    digest,
    load_actor,
    now,
    open_session,
    send_mail,
)
from app.core.config import Settings
from app.core.i18n import lang_of, t
from app.core.produit import PRODUIT
from app.core.refusals import Refusal
from app.identity.account import me_out, pending_session, set_cookie, sso_required_for, usable
from app.identity.invitations import InviteCookie, demo_closed
from app.identity.schemas import MeOut
from app.identity.second_factor import (
    STRONG,
    ConfirmOut,
    attempt,
    enrolled,
    equipped,
    exempt,
    hash_codes,
    recovery_codes,
    status_of,
)
from app.identity.security import client_of, record, shared_allow
from app.identity.webauthn import (
    ALGORITHMS,
    WebAuthnError,
    b64url,
    unb64url,
    verify_assertion,
    verify_registration,
)
from app.models import Membership, Passkey, Tenant, User, UserSession, WebauthnChallenge

router = APIRouter(prefix="/api", tags=["sécurité"])

CHALLENGE_TTL = 120
MAX_PASSKEYS = 10
#: Connexions sans lien : vingt cérémonies par adresse IP sur dix minutes (comme la console)
PER_IP = (20, 600)
REFUSED = "Passkey refusée"
EXPIRED = "Le défi a expiré : recommencez"
FRESH = (
    "Pour modifier vos passkeys, reconnectez-vous avec votre second facteur (code ou passkey) : "
    "cette session ne l'a pas passé"
)


# --- Partie de confiance : tirée de SETLINE_PUBLIC_URL, jamais de la requête ---


def relying_party(settings: Settings) -> tuple[str, str] | None:
    """(domaine, origine) des passkeys, ou None si l'adresse publique n'en permet pas."""
    parts = urlsplit(settings.public_url)
    host = (parts.hostname or "").lower()
    if not host or parts.scheme not in ("http", "https"):
        return None
    # WebAuthn n'accepte http que pour localhost (développement, évaluation)
    if parts.scheme == "http" and host != "localhost":
        return None
    default = {"http": 80, "https": 443}[parts.scheme]
    port = f":{parts.port}" if parts.port and parts.port != default else ""
    return host, f"{parts.scheme}://{host}{port}"


def _party(settings: Settings) -> tuple[str, str]:
    party = relying_party(settings)
    if party is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Les passkeys demandent une adresse publique en https (SETLINE_PUBLIC_URL)",
        )
    return party


# --- Défis ---


def _challenge(session, purpose: str, user: User | None) -> WebauthnChallenge:
    row = WebauthnChallenge(
        purpose=purpose,
        challenge=b64url(secrets.token_bytes(32)),
        user_id=user.id if user else None,
        expires_at=now() + timedelta(seconds=CHALLENGE_TTL),
    )
    session.add(row)
    session.flush()
    return row


def _take(session, challenge_id: str, purpose: str, user: User | None) -> str:
    """Consomme le défi (une seule requête le gagne) et rend sa valeur ; 400 sinon."""
    try:
        key = uuid.UUID(challenge_id)
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, EXPIRED) from None
    row = session.get(WebauthnChallenge, key)
    if (
        row is None
        or row.purpose != purpose
        or aware(row.expires_at) <= now()
        or row.user_id != (user.id if user else None)
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, EXPIRED)
    value = row.challenge
    taken = session.execute(
        delete(WebauthnChallenge)
        .where(WebauthnChallenge.id == key)
        .execution_options(synchronize_session=False)
    )
    if taken.rowcount != 1:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, EXPIRED)
    session.expunge(row)
    return value


def exported(session, user: User) -> list[dict]:
    """Passkeys dans l'export de la personne (`/me/export`) : nom, dates, algorithme ; ni
    identifiant ni clé publique, du bruit pour elle."""
    return [
        {
            "name": p.name,
            "created_at": p.created_at.isoformat(),
            "last_used_at": p.last_used_at.isoformat() if p.last_used_at else None,
            "algorithm": p.algorithm,
        }
        for p in session.scalars(
            select(Passkey).where(Passkey.user_id == user.id).order_by(Passkey.created_at)
        )
    ]


def purge_challenges(session) -> int:
    """Veille quotidienne : les défis échus (ceux qui ont servi sont déjà effacés)."""
    gone = session.execute(delete(WebauthnChallenge).where(WebauthnChallenge.expires_at < now()))
    return gone.rowcount or 0


# --- Modèles ---


class PasskeyOut(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime
    last_used_at: datetime | None
    algorithm: int


class PasskeysOut(BaseModel):
    items: list[PasskeyOut]
    #: Ajouter une passkey est possible ici (ni démonstration, ni adresse publique inadaptée)
    available: bool
    #: Cette session a passé le second facteur : ajouter ou retirer ne demande rien de plus
    fresh: bool
    maximum: int = MAX_PASSKEYS


class RelyingPartyOut(BaseModel):
    id: str
    name: str


class UserEntityOut(BaseModel):
    #: Identifiant de la personne en base64url, jamais son adresse
    id: str
    name: str
    displayName: str  # noqa: N815 (nom imposé par WebAuthn)


class CredentialParamOut(BaseModel):
    type: Literal["public-key"] = "public-key"
    alg: int


class CredentialRefOut(BaseModel):
    type: Literal["public-key"] = "public-key"
    id: str


class SelectionOut(BaseModel):
    residentKey: Literal["required"] = "required"  # noqa: N815
    requireResidentKey: bool = True  # noqa: N815
    userVerification: Literal["required"] = "required"  # noqa: N815


class CreationOut(BaseModel):
    challenge: str
    rp: RelyingPartyOut
    user: UserEntityOut
    pubKeyCredParams: list[CredentialParamOut]  # noqa: N815
    excludeCredentials: list[CredentialRefOut]  # noqa: N815
    authenticatorSelection: SelectionOut  # noqa: N815
    attestation: Literal["none"] = "none"
    timeout: int = CHALLENGE_TTL * 1000


class RequestOut(BaseModel):
    challenge: str
    rpId: str  # noqa: N815
    allowCredentials: list[CredentialRefOut]  # noqa: N815
    userVerification: Literal["required"] = "required"  # noqa: N815
    timeout: int = CHALLENGE_TTL * 1000


class RegisterOptionsOut(BaseModel):
    challenge_id: str
    publicKey: CreationOut  # noqa: N815


class LoginOptionsOut(BaseModel):
    challenge_id: str
    publicKey: RequestOut  # noqa: N815


class AttestationIn(BaseModel):
    clientDataJSON: str = Field(max_length=4000)  # noqa: N815
    attestationObject: str = Field(max_length=20000)  # noqa: N815


class AssertionIn(BaseModel):
    clientDataJSON: str = Field(max_length=4000)  # noqa: N815
    authenticatorData: str = Field(max_length=4000)  # noqa: N815
    signature: str = Field(max_length=2000)
    userHandle: str | None = Field(default=None, max_length=200)  # noqa: N815


class CreatedCredentialIn(BaseModel):
    id: str = Field(max_length=1400)
    rawId: str = Field(max_length=1400)  # noqa: N815
    type: Literal["public-key"]
    response: AttestationIn


class AssertedCredentialIn(BaseModel):
    id: str = Field(max_length=1400)
    rawId: str = Field(max_length=1400)  # noqa: N815
    type: Literal["public-key"]
    response: AssertionIn


class RegisterIn(BaseModel):
    challenge_id: str = Field(max_length=64)
    name: str = Field(min_length=1, max_length=80)
    credential: CreatedCredentialIn


class AssertIn(BaseModel):
    challenge_id: str = Field(max_length=64)
    credential: AssertedCredentialIn


class RegisteredOut(BaseModel):
    passkeys: PasskeysOut
    #: Codes de secours, montrés une seule fois (première passkey d'une personne sans TOTP)
    recovery_codes: list[str]


class RemovedOut(BaseModel):
    passkeys: PasskeysOut
    #: Sessions fermées sur les autres appareils ouverts par passkey
    closed_sessions: int


# --- La personne connectée : ses passkeys ---


def _mine(ctx: Context) -> list[Passkey]:
    return list(
        ctx.session.scalars(
            select(Passkey).where(Passkey.user_id == ctx.user.id).order_by(Passkey.created_at)
        )
    )


def _view(ctx: Context, settings: Settings) -> PasskeysOut:
    return PasskeysOut(
        items=[
            PasskeyOut(
                id=p.id,
                name=p.name,
                created_at=p.created_at,
                last_used_at=p.last_used_at,
                algorithm=p.algorithm,
            )
            for p in _mine(ctx)
        ],
        available=relying_party(settings) is not None and not exempt(settings, ctx.tenant),
        fresh=ctx.factor != "sso" and (ctx.factor in STRONG or not equipped(ctx.user)),
    )


def _changeable(ctx: Context, settings: Settings) -> None:
    if exempt(settings, ctx.tenant):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Les passkeys ne s'appliquent pas à la démonstration"
        )
    if ctx.token is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Réservé à une session ouverte")
    # Second facteur déjà posé : la session doit l'avoir passé (sinon un lien volé suffirait).
    # Une connexion unique ne vaut que pour l'organisation de son fournisseur : elle ne touche pas
    # aux facteurs du compte, qui ouvrent toutes ses organisations (verrou entre organisations)
    if ctx.factor == "sso" or (equipped(ctx.user) and ctx.factor not in STRONG):
        raise HTTPException(status.HTTP_403_FORBIDDEN, FRESH)


def _current_row(ctx: Context, request: Request) -> UserSession | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    return ctx.session.scalar(select(UserSession).where(UserSession.token_hash == digest(token)))


ADDED = "Une passkey « {key} » a été ajoutée à votre compte Setlines."
REMOVED = "La passkey « {key} » a été retirée de votre compte Setlines."


def _notify(settings: Settings, user: User, subject: str, what: str, key: str) -> None:
    """Courriel texte seul, sans lien d'action : renvoi vers « Mes sessions »."""
    lang = lang_of(user)
    send_mail(
        settings,
        user.email,
        t(lang, subject),
        t(
            lang,
            "Bonjour {name},\n\n{what}\n\nSi vous n'êtes pas à l'origine de ce changement, "
            "ouvrez Setlines, retirez la passkey inconnue et fermez vos sessions dans "
            "« Mes sessions ».",
            name=user.name,
            what=t(lang, what, key=key),
        ),
    )


@router.get("/me/passkeys", response_model=PasskeysOut)
def my_passkeys(ctx: Ctx, settings: SettingsDep) -> PasskeysOut:
    return _view(ctx, settings)


@router.post("/me/passkeys/options", response_model=RegisterOptionsOut)
def register_options(ctx: Ctx, settings: SettingsDep) -> RegisterOptionsOut:
    """Défi d'enregistrement : passkey découvrable, vérification de la personne exigée."""
    _changeable(ctx, settings)
    rp_id, _ = _party(settings)
    mine = _mine(ctx)
    if len(mine) >= MAX_PASSKEYS:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "10 passkeys au plus : retirez-en une avant d'en ajouter",
        )
    row = _challenge(ctx.session, "register", ctx.user)
    return RegisterOptionsOut(
        challenge_id=str(row.id),
        publicKey=CreationOut(
            challenge=row.challenge,
            rp=RelyingPartyOut(id=rp_id, name=PRODUIT),
            user=UserEntityOut(
                id=b64url(ctx.user.id.bytes), name=ctx.user.email, displayName=ctx.user.name
            ),
            pubKeyCredParams=[CredentialParamOut(alg=a) for a in ALGORITHMS],
            excludeCredentials=[CredentialRefOut(id=p.credential_id) for p in mine],
            authenticatorSelection=SelectionOut(),
        ),
    )


@router.post("/me/passkeys", response_model=RegisteredOut)
def register(body: RegisterIn, request: Request, ctx: Ctx, settings: SettingsDep) -> RegisteredOut:
    _changeable(ctx, settings)
    rp_id, origin = _party(settings)
    challenge = _take(ctx.session, body.challenge_id, "register", ctx.user)
    try:
        made = verify_registration(
            body.credential.model_dump(), challenge=challenge, origin=origin, rp_id=rp_id
        )
    except WebAuthnError as exc:
        record(
            ctx.session,
            "failure",
            request=request,
            tenant_id=ctx.tenant.id,
            user=ctx.user,
            method="passkey",
            detail=f"enregistrement refusé : {exc}",
        )
        ctx.session.commit()  # commit volontaire : refus compté malgré l'erreur
        raise Refusal(
            status.HTTP_400_BAD_REQUEST,
            "passkey.registration_refused",
            "Passkey refusée : {exc}",  # le texte de REFUSED, dans le gabarit pour être traduit
            {"exc": exc},
        ) from exc
    credential_id = b64url(made.credential_id)
    if ctx.session.scalar(select(Passkey.id).where(Passkey.credential_id == credential_id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette passkey est déjà enregistrée")
    if len(_mine(ctx)) >= MAX_PASSKEYS:
        raise HTTPException(status.HTTP_409_CONFLICT, "10 passkeys au plus")
    first = not equipped(ctx.user)
    name = " ".join(body.name.split())[:80] or "Passkey"
    ctx.session.add(
        Passkey(
            user_id=ctx.user.id,
            credential_id=credential_id,
            public_key=b64url(made.public_key),
            algorithm=made.algorithm,
            sign_count=made.sign_count,
            name=name,
        )
    )
    try:
        ctx.session.flush()
    except IntegrityError as exc:
        # Deux ajouts simultanés de la même passkey : la contrainte unique tranche
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette passkey est déjà enregistrée") from exc
    codes: list[str] = []
    if first:
        # Premier second facteur de la personne : des codes de secours pour un appareil perdu
        codes = recovery_codes()
        ctx.user.totp_recovery_hash = hash_codes(codes)
    # La passkey vient d'être prouvée sur cet appareil : cette session vaut second facteur,
    # comme à l'activation du TOTP
    row = _current_row(ctx, request)
    if row is not None and row.factor not in STRONG:
        row.factor = "passkey"
        ctx.factor = "passkey"
    ctx.log("second_factor", f"Passkey ajoutée : {ctx.user.name} ({name})")
    ctx.session.commit()  # commit volontaire : durable avant le courriel
    _notify(settings, ctx.user, "Passkey ajoutée à votre compte", ADDED, name)
    return RegisteredOut(passkeys=_view(ctx, settings), recovery_codes=codes)


@router.delete("/me/passkeys/{passkey_id}", response_model=RemovedOut)
def remove(passkey_id: uuid.UUID, request: Request, ctx: Ctx, settings: SettingsDep) -> RemovedOut:
    """Retire une passkey de la personne (introuvable pour une autre). Les autres sessions
    ouvertes par passkey sont fermées : un appareil perdu ou volé ne garde pas sa session."""
    key = ctx.session.scalar(
        select(Passkey).where(Passkey.id == passkey_id, Passkey.user_id == ctx.user.id)
    )
    if key is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Passkey introuvable")
    _changeable(ctx, settings)
    name = key.name
    ctx.session.delete(key)
    ctx.session.flush()
    current = _current_row(ctx, request)
    closed = 0
    # Plus aucun second facteur : les codes de secours tombent, et les sessions qu'ils ont ouvertes
    factors = ("passkey",) if equipped(ctx.user) else ("passkey", "recovery")
    for s in ctx.session.scalars(
        select(UserSession).where(
            UserSession.user_id == ctx.user.id, UserSession.factor.in_(factors)
        )
    ):
        if current is not None and s.id == current.id:
            continue
        ctx.session.delete(s)
        closed += 1
    if not equipped(ctx.user):
        # Plus aucun second facteur : les codes de secours n'ont plus d'objet
        ctx.user.totp_recovery_hash = None
        if current is not None and current.factor in ("passkey", "recovery"):
            current.factor = None
            ctx.factor = None
    ctx.log("second_factor", f"Passkey retirée : {ctx.user.name} ({name})")
    ctx.session.commit()  # commit volontaire : durable avant le courriel
    _notify(settings, ctx.user, "Passkey retirée de votre compte", REMOVED, name)
    return RemovedOut(passkeys=_view(ctx, settings), closed_sessions=closed)


@router.post("/me/passkeys/recovery", response_model=ConfirmOut)
def renew_recovery(ctx: Ctx, settings: SettingsDep) -> ConfirmOut:
    """Nouveaux codes de secours pour qui n'a que des passkeys (avec le TOTP, ils se renouvellent
    contre un code de l'application) : la session doit avoir passé le second facteur."""
    if enrolled(ctx.user) or not _mine(ctx):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Les codes de secours se renouvellent depuis le double facteur",
        )
    _changeable(ctx, settings)
    codes = recovery_codes()
    ctx.user.totp_recovery_hash = hash_codes(codes)
    ctx.log("second_factor", f"Codes de secours renouvelés : {ctx.user.name}")
    return ConfirmOut(status=status_of(ctx, settings), recovery_codes=codes)


# --- Connexion ---


def _ip_allowed(session, request: Request) -> None:
    ip, _ = client_of(request)
    if not shared_allow(session, f"passkey:{ip}", *PER_IP):
        session.commit()  # commit volontaire : tentative comptée malgré le refus
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Trop de tentatives : réessayez dans quelques minutes",
            headers={"Retry-After": str(PER_IP[1])},
        )


def _assert(
    session,
    settings: Settings,
    body: AssertIn,
    purpose: str,
    user: User | None,
) -> tuple[Passkey | None, str | None]:
    """(passkey, None) si l'assertion vaut ; (passkey ou None, motif) sinon. Le défi est consommé
    dans tous les cas ; le motif ne va qu'au journal."""
    rp_id, origin = _party(settings)
    challenge = _take(session, body.challenge_id, purpose, user)
    credential = body.credential
    try:
        raw_id = unb64url(credential.rawId)
    except WebAuthnError:
        return None, "réponse illisible"
    if credential.id != b64url(raw_id):
        return None, "identifiant de clé incohérent"
    key = session.scalar(select(Passkey).where(Passkey.credential_id == b64url(raw_id)))
    if key is None:
        return None, "passkey inconnue"
    if user is not None and key.user_id != user.id:
        return key, "passkey d'une autre personne"
    handle = credential.response.userHandle
    if user is None and not handle:
        # Connexion sans lien : la passkey découvrable dit à qui elle appartient
        return key, "identifiant de personne absent"
    if handle:
        try:
            if unb64url(handle) != key.user_id.bytes:
                return key, "identifiant de personne inattendu"
        except WebAuthnError:
            return key, "identifiant de personne illisible"
    try:
        count = verify_assertion(
            credential.model_dump(),
            challenge=challenge,
            origin=origin,
            rp_id=rp_id,
            public_key=unb64url(key.public_key),
            sign_count=key.sign_count,
        )
    except WebAuthnError as exc:
        return key, str(exc)
    moved = session.execute(
        update(Passkey)
        .where(Passkey.id == key.id, Passkey.sign_count == key.sign_count)
        .values(sign_count=count, last_used_at=now())
        .execution_options(synchronize_session="fetch")
    )
    if not moved.rowcount:  # type: ignore[attr-defined]
        return key, "compteur modifié entre-temps (assertions simultanées)"
    return key, None


def _refuse(session, request: Request, user: User | None, detail: str, code: int = 401):
    from app.core.auth import membership_for

    membership = membership_for(session, user) if user else None
    record(
        session,
        "failure",
        request=request,
        tenant_id=membership.tenant_id if membership else None,
        user=user,
        method="passkey",
        detail=detail,
    )
    session.commit()  # commit volontaire : refus compté malgré l'erreur
    raise HTTPException(code, REFUSED)


def _first_usable(session, user: User) -> Membership | None:
    """Première organisation où la personne peut se connecter (une suspendue ne bloque pas les
    autres, panel back du 03/12)."""
    for m in session.scalars(
        select(Membership).where(Membership.user_id == user.id).order_by(Membership.created_at)
    ):
        if usable(session, m):
            return m
    return None


def _demo_refused(settings: Settings, tenant: Tenant | None) -> bool:
    return tenant is None or exempt(settings, tenant)


def _me(session, settings: Settings, membership: Membership, factor: str) -> MeOut:
    from app.core.auth import organisations_of

    tenant = session.get(Tenant, membership.tenant_id)
    actor = load_actor(session, membership)
    ctx = Context(
        session=session,
        tenant=tenant,
        user=membership.user,
        membership=membership,
        actor=actor,
        factor=factor,
        organisations=organisations_of(session, membership.user_id),
    )
    return me_out(ctx, settings)


@router.post("/auth/passkey/options", response_model=LoginOptionsOut)
def login_options(
    request: Request, session: SystemSession, settings: SettingsDep, invite: InviteCookie = None
) -> LoginOptionsOut:
    """Défi de connexion sans lien : aucune personne nommée, la passkey découvrable la donne."""
    if demo_closed(settings, invite):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Démonstration sur invitation")
    rp_id, _ = _party(settings)
    _ip_allowed(session, request)
    row = _challenge(session, "login", None)
    return LoginOptionsOut(
        challenge_id=str(row.id),
        publicKey=RequestOut(challenge=row.challenge, rpId=rp_id, allowCredentials=[]),
    )


@router.post("/auth/passkey", response_model=MeOut)
def login(
    body: AssertIn,
    request: Request,
    response: Response,
    session: SystemSession,
    settings: SettingsDep,
    invite: InviteCookie = None,
) -> MeOut:
    """Connexion par passkey : ouvre une session qui a passé le second facteur. Mêmes refus que
    le lien ; plusieurs organisations : l'interface ouvre ensuite le choix."""
    if demo_closed(settings, invite):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Démonstration sur invitation")
    # Limite par adresse déjà comptée au défi (un défi par essai, à usage unique)
    key, why = _assert(session, settings, body, "login", None)
    user = session.get(User, key.user_id) if key else None
    if why is not None:
        _refuse(session, request, user, why)
    assert key is not None and user is not None
    membership = _first_usable(session, user)
    if membership is None:
        _refuse(session, request, user, "accès expiré ou retiré")
    assert membership is not None
    tenant = session.get(Tenant, membership.tenant_id)
    if _demo_refused(settings, tenant):
        _refuse(session, request, user, "démonstration")
    if sso_required_for(session, settings, membership, user.email):
        _refuse(session, request, user, "connexion unique obligatoire", status.HTTP_403_FORBIDDEN)
    cookie = open_session(session, settings, membership, request, "passkey", factor="passkey")
    set_cookie(response, settings, cookie)
    return _me(session, settings, membership, "passkey")


# --- Second facteur après un lien ---


@router.post("/auth/second-factor/passkey/options", response_model=LoginOptionsOut)
def second_factor_options(
    request: Request, session: SystemSession, settings: SettingsDep
) -> LoginOptionsOut:
    """Après un lien : défi pour les passkeys de la personne de la session d'attente."""
    _row, user, _membership = pending_session(session, request)
    rp_id, _ = _party(settings)
    keys = session.scalars(select(Passkey.credential_id).where(Passkey.user_id == user.id)).all()
    if not keys:
        raise HTTPException(status.HTTP_409_CONFLICT, "Aucune passkey pour ce compte")
    challenge = _challenge(session, "second-factor", user)
    return LoginOptionsOut(
        challenge_id=str(challenge.id),
        publicKey=RequestOut(
            challenge=challenge.challenge,
            rpId=rp_id,
            allowCredentials=[CredentialRefOut(id=k) for k in keys],
        ),
    )


@router.post("/auth/second-factor/passkey", response_model=MeOut)
def second_factor(
    body: AssertIn,
    request: Request,
    response: Response,
    session: SystemSession,
    settings: SettingsDep,
) -> MeOut:
    """Fin de la connexion par lien : la passkey remplace le code. Même limite par compte que
    le code, pour qu'alterner les deux ne la contourne pas."""
    row, user, membership = pending_session(session, request)
    attempt(session, request, user)
    _key, why = _assert(session, settings, body, "second-factor", user)
    if why is not None:
        from app.identity.second_factor import refuse

        try:
            refuse(session, request, row.tenant_id, user, f"passkey : {why}")
        except HTTPException as exc:
            if exc.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
                raise  # blocage du compte : dit tel quel, comme pour le code
            raise HTTPException(status.HTTP_400_BAD_REQUEST, REFUSED) from None
    session.delete(row)
    cookie = open_session(
        session, settings, membership, request, "lien par courriel + passkey", factor="passkey"
    )
    set_cookie(response, settings, cookie)
    return _me(session, settings, membership, "passkey")
