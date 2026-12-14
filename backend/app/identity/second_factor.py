"""Second facteur de connexion (lot EK, rc.12) : application d'authentification (TOTP).

- Codes à six chiffres renouvelés toutes les 30 secondes (RFC 6238, HMAC-SHA1), comme le
  produisent les applications courantes ; un décalage d'un pas est toléré, un code ne sert
  qu'une fois.
- Enrôlement depuis « Mes sessions » : clé (ou QR code), vérification d'un premier code, dix codes
  de secours à usage unique (gardés par leur seule empreinte). Désactivation avec un code.
- Obligatoire pour l'administration d'une organisation qui ne se connecte pas par connexion
  unique (réglage d'organisation, activé par défaut) : tant que la session n'a pas passé le
  second facteur, les routes d'administration sont refusées ; le reste de l'application reste
  ouvert (choix prudent : on ne coupe pas l'accès aux projets d'un administrateur non enrôlé).
- Jamais en démonstration, ni pour une session ouverte par connexion unique.
- Passkeys (0.7.0, `passkeys.py`) : une passkey vaut second facteur (vérification de la personne
  exigée). Une personne « équipée » a le TOTP ou au moins une passkey ; ses codes de secours
  (mêmes colonnes) valent tant qu'elle garde l'un ou l'autre.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import secrets
import struct
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import object_session

from app.core.auth import COOKIE, Context, Ctx, SettingsDep, digest, now
from app.core.config import Settings
from app.core.crypto import SecretMissing, decrypt, encrypt
from app.core.produit import PRODUIT
from app.models import LoginAttempt, Passkey, Tenant, User, UserSession

router = APIRouter(prefix="/api", tags=["sécurité"])

STEP = 30
DIGITS = 6
ISSUER = PRODUIT
RECOVERY_COUNT = 10
#: Facteurs qui valent second facteur pour une session
STRONG = ("totp", "recovery", "sso", "passkey")
#: Tentatives de code : cinq par compte sur dix minutes (même limitation que les connexions)
ATTEMPTS = (5, 600)


# --- TOTP (RFC 4226 et 6238) ---


def hotp(key: bytes, counter: int, digits: int = DIGITS, algorithm=hashlib.sha1) -> str:
    mac = hmac.new(key, struct.pack(">Q", counter), algorithm).digest()
    offset = mac[-1] & 0x0F
    value = struct.unpack(">I", mac[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**digits).zfill(digits)


def totp(
    key: bytes, at: float, step: int = STEP, digits: int = DIGITS, algorithm=hashlib.sha1
) -> str:
    return hotp(key, int(at // step), digits, algorithm)


def new_secret() -> str:
    """Clé de 160 bits en base 32, sans remplissage (format des applications)."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _key(secret: str) -> bytes:
    clean = secret.replace(" ", "").upper()
    return base64.b32decode(clean + "=" * (-len(clean) % 8))


def check(secret: str, code: str, at: float, last_step: int | None, drift: int = 1) -> int | None:
    """Pas de temps du code s'il est valable (à ±`drift` pas) et pas encore utilisé, sinon None."""
    code = "".join(ch for ch in code if ch.isdigit())
    if len(code) != DIGITS:
        return None
    key, current = _key(secret), int(at // STEP)
    for step in range(current - drift, current + drift + 1):
        if hmac.compare_digest(hotp(key, step), code) and (last_step is None or step > last_step):
            return step
    return None


def otpauth_uri(secret: str, account: str, issuer: str = ISSUER) -> str:
    label = quote(f"{issuer}:{account}")
    return (
        f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}"
        f"&algorithm=SHA1&digits={DIGITS}&period={STEP}"
    )


def qr_svg(text: str) -> str:
    import segno

    out = io.BytesIO()
    # Toujours sombre sur clair, quel que soit le thème : les lecteurs de QR code l'exigent
    qr = segno.make(text, error="m")
    qr.save(out, kind="svg", scale=5, border=2, xmldecl=False, dark="#000", light="#fff")
    return out.getvalue().decode()


# --- Codes de secours ---

_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def _normal(code: str) -> str:
    return "".join(ch for ch in code.lower() if ch.isalnum())


def recovery_codes(count: int = RECOVERY_COUNT) -> list[str]:
    def one() -> str:
        raw = "".join(secrets.choice(_ALPHABET) for _ in range(8))
        return f"{raw[:4]}-{raw[4:]}"

    return [one() for _ in range(count)]


def hash_codes(codes: list[str]) -> list[str]:
    return [digest(_normal(c)) for c in codes]


def use_recovery(user: User, code: str) -> bool:
    """Consomme un code de secours : vrai s'il était valable (il ne l'est plus ensuite)."""
    hashed = digest(_normal(code))
    left = list(user.totp_recovery_hash or [])
    match = next((h for h in left if hmac.compare_digest(h, hashed)), None)
    if match is None or not _normal(code):
        return False
    left.remove(match)
    user.totp_recovery_hash = left
    return True


# --- Règle : qui doit passer le second facteur ---


def exempt(settings: Settings, tenant: Tenant, factor: str | None = None) -> bool:
    """Démonstration (serveur ou organisation) et connexion unique : jamais de second facteur."""
    if tenant.is_demo or factor == "sso":
        return True
    return settings.demo_login and not settings.allow_demo_with_real_data


def enrolled(user: User) -> bool:
    """Application d'authentification (TOTP) active ; les passkeys n'en font pas partie."""
    return user.totp_enabled_at is not None and bool(user.totp_secret_enc)


def passkey_count(user: User) -> int:
    session = object_session(user)
    if session is None:
        return 0
    return session.scalar(select(func.count()).where(Passkey.user_id == user.id)) or 0


def equipped(user: User) -> bool:
    """Second facteur posé : TOTP ou au moins une passkey (0.7.0)."""
    return enrolled(user) or passkey_count(user) > 0


def asked_at_login(settings: Settings, tenant: Tenant, user: User) -> bool:
    """Connexion par lien : le second facteur (code ou passkey) est demandé à quiconque l'a posé."""
    return equipped(user) and not exempt(settings, tenant)


def possible(settings: Settings) -> bool:
    """Le serveur sait chiffrer la clé TOTP. Sans SETLINE_SECRET_KEY (installation d'essai par
    `docker compose` ; refusée en production), personne ne peut l'activer : l'exiger fermerait les
    Réglages à l'administrateur, sans issue (audit équipe de développement, 16 novembre 2026)."""
    return bool(settings.secret_key)


def evaluation(settings: Settings) -> bool:
    """Installation d'évaluation (SETLINE_ENV autre que « production », 0.2.3, A9) : le double
    facteur de l'administrateur est proposé, jamais exigé pour ouvrir les Réglages."""
    return settings.env != "production"


def admin_due(settings: Settings, tenant: Tenant, is_admin: bool, factor: str | None) -> bool:
    """Administrateur dont la session n'a pas passé le second facteur alors qu'il est exigé."""
    return (
        is_admin
        and not evaluation(settings)
        and possible(settings)
        and bool(tenant.admin_second_factor)
        and not exempt(settings, tenant, factor)
        and factor not in STRONG
    )


def everyone(settings: Settings, tenant: Tenant) -> bool:
    """Double facteur exigé de toute l'organisation (0.2.6, S2) : réglé par l'administrateur,
    désactivé par défaut ; jamais en démonstration ni sans clé de chiffrement du serveur."""
    return (
        tenant.second_factor_all_since is not None
        and possible(settings)
        and not exempt(settings, tenant)
    )


def enroll_due(
    settings: Settings, tenant: Tenant, user: User, factor: str | None, opened_at: datetime | None
) -> bool:
    """Personne sans second facteur dont la session a été ouverte depuis que l'organisation
    l'exige : elle le pose avant tout autre écran. Les sessions plus anciennes continuent
    jusqu'à la connexion suivante ; la connexion unique (SSO) en est exemptée."""
    if not everyone(settings, tenant) or factor in STRONG or equipped(user):
        return False
    if opened_at is None:
        return True
    return _aware(opened_at) >= _aware(tenant.second_factor_all_since)


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def verify_code(settings: Settings, user: User, code: str, *, recovery: bool = True) -> str | None:
    """« totp » ou « recovery » si le code est bon (il est alors consommé), sinon None."""
    # Clé du serveur changée : le secret ne se lit plus, les codes de secours valent encore
    secret = decrypt(settings, user.totp_secret_enc)
    step = check(secret, code, time.time(), user.totp_last_step) if secret else None
    if step is not None:
        user.totp_last_step = step
        return "totp"
    if recovery and use_recovery(user, code):
        return "recovery"
    return None


def _attempt_key(user: User) -> str:
    return digest(f"second-factor:{user.id}")


def attempt(session, request: Request | None, user: User) -> None:
    """Limite les codes erronés par compte (cinq sur dix minutes), dans la base comme les demandes
    de lien (T-06) : valable pour tous les processus. Les codes justes ne comptent pas."""
    limit, window = ATTEMPTS
    since = now() - timedelta(seconds=window)
    count = session.scalar(
        select(func.count())
        .select_from(LoginAttempt)
        .where(LoginAttempt.key_hash == _attempt_key(user), LoginAttempt.at > since)
    )
    if (count or 0) >= limit:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Trop de codes erronés : réessayez dans quelques minutes",
            headers={"Retry-After": str(window)},
        )


def refuse(session, request: Request | None, tenant_id, user: User, detail: str) -> None:
    """Code erroné : compté pour la limitation, inscrit au journal (et à l'alerte de rafale)."""
    from app.identity.security import record

    session.add(LoginAttempt(key_hash=_attempt_key(user)))
    record(
        session,
        "failure",
        request=request,
        tenant_id=tenant_id,
        user=user,
        method="second facteur",
        detail=detail,
    )
    session.commit()
    raise HTTPException(status.HTTP_400_BAD_REQUEST, "Code incorrect")


# --- Routes : le second facteur de la personne connectée ---


class StatusOut(BaseModel):
    enabled: bool
    enabled_at: datetime | None
    #: Exigé pour cette personne (administration, réglage de l'organisation)
    required: bool
    #: Cette session a passé le second facteur (ou la connexion unique)
    satisfied: bool
    #: Démonstration : le second facteur ne s'applique pas
    exempt: bool
    recovery_left: int
    #: Passkeys de la personne (0.7.0) : elles valent second facteur
    passkeys: int = 0


class StartOut(BaseModel):
    secret: str
    uri: str
    qr_svg: str


class CodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=20)


class ConfirmOut(BaseModel):
    status: StatusOut
    #: Montrés une seule fois
    recovery_codes: list[str]


def status_of(ctx: Context, settings: Settings) -> StatusOut:
    user, tenant = ctx.user, ctx.tenant
    return StatusOut(
        enabled=enrolled(user),
        enabled_at=user.totp_enabled_at,
        required=(
            bool(tenant.admin_second_factor)
            and ctx.actor.is_admin
            and not evaluation(settings)
            and possible(settings)
            and not exempt(settings, tenant, ctx.factor)
        )
        or (everyone(settings, tenant) and ctx.factor != "sso"),
        satisfied=ctx.factor in STRONG,
        exempt=exempt(settings, tenant),
        recovery_left=len(user.totp_recovery_hash or []) if equipped(user) else 0,
        passkeys=passkey_count(user),
    )


def _current_row(ctx: Context, request: Request) -> UserSession | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    return ctx.session.scalar(select(UserSession).where(UserSession.token_hash == digest(token)))


def _no_demo(ctx: Context, settings: Settings) -> None:
    if exempt(settings, ctx.tenant):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Le double facteur ne s'applique pas à la démonstration"
        )


def _fresh(ctx: Context) -> None:
    """Personne à passkey : poser l'application ferait de cette session une session forte, donc
    la session doit avoir passé le second facteur (panel sécurité d'avant publication, 0.7.0)."""
    if passkey_count(ctx.user) and ctx.factor not in STRONG:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Pour activer l'application, reconnectez-vous avec votre passkey : "
            "cette session n'a pas passé le second facteur",
        )


@router.get("/me/second-factor", response_model=StatusOut)
def my_status(ctx: Ctx, settings: SettingsDep) -> StatusOut:
    return status_of(ctx, settings)


@router.post("/me/second-factor/start", response_model=StartOut)
def start(ctx: Ctx, settings: SettingsDep) -> StartOut:
    """Nouvelle clé, en attente du premier code. Rendue ici seulement, jamais ensuite."""
    _no_demo(ctx, settings)
    _fresh(ctx)
    user = ctx.user
    if enrolled(user):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Le double facteur est déjà actif : désactivez-le d'abord"
        )
    secret = new_secret()
    try:
        user.totp_secret_enc = encrypt(settings, secret)
    except SecretMissing as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    user.totp_enabled_at, user.totp_last_step = None, None
    if not passkey_count(user):
        user.totp_recovery_hash = None
    ctx.session.commit()
    uri = otpauth_uri(secret, user.email)
    return StartOut(secret=secret, uri=uri, qr_svg=qr_svg(uri))


@router.post("/me/second-factor/confirm", response_model=ConfirmOut)
def confirm(body: CodeIn, request: Request, ctx: Ctx, settings: SettingsDep) -> ConfirmOut:
    """Premier code : le double facteur devient actif, et cette session l'a passé."""
    _no_demo(ctx, settings)
    _fresh(ctx)
    user = ctx.user
    if enrolled(user) or not user.totp_secret_enc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Commencez par afficher une nouvelle clé")
    attempt(ctx.session, request, user)
    if verify_code(settings, user, body.code, recovery=False) is None:
        refuse(ctx.session, request, ctx.tenant.id, user, "code d'enrôlement incorrect")
    codes = recovery_codes()
    user.totp_enabled_at = now()
    user.totp_recovery_hash = hash_codes(codes)
    row = _current_row(ctx, request)
    if row is not None:
        row.factor = "totp"
    ctx.factor = "totp"
    ctx.log("second_factor", f"Double facteur activé : {user.name}")
    ctx.session.commit()
    return ConfirmOut(status=status_of(ctx, settings), recovery_codes=codes)


@router.post("/me/second-factor/recovery", response_model=ConfirmOut)
def renew_recovery(body: CodeIn, request: Request, ctx: Ctx, settings: SettingsDep) -> ConfirmOut:
    """Nouveaux codes de secours (les anciens ne valent plus), contre un code de l'application."""
    user = ctx.user
    if not enrolled(user):
        raise HTTPException(status.HTTP_409_CONFLICT, "Le double facteur n'est pas actif")
    attempt(ctx.session, request, user)
    if verify_code(settings, user, body.code, recovery=False) is None:
        refuse(ctx.session, request, ctx.tenant.id, user, "code incorrect (codes de secours)")
    codes = recovery_codes()
    user.totp_recovery_hash = hash_codes(codes)
    ctx.log("second_factor", f"Codes de secours renouvelés : {user.name}")
    ctx.session.commit()
    return ConfirmOut(status=status_of(ctx, settings), recovery_codes=codes)


@router.post("/me/second-factor/disable", response_model=StatusOut)
def disable(body: CodeIn, request: Request, ctx: Ctx, settings: SettingsDep) -> StatusOut:
    """Désactiver avec un code (de l'application ou de secours). Pour un administrateur à qui il
    est exigé, l'administration se ferme aussitôt jusqu'au prochain enrôlement."""
    user = ctx.user
    if not enrolled(user):
        raise HTTPException(status.HTTP_409_CONFLICT, "Le double facteur n'est pas actif")
    attempt(ctx.session, request, user)
    if verify_code(settings, user, body.code) is None:
        refuse(ctx.session, request, ctx.tenant.id, user, "code incorrect (désactivation)")
    user.totp_secret_enc = None
    user.totp_enabled_at = None
    user.totp_last_step = None
    # Passkeys restantes (0.7.0) : les codes de secours valent encore pour elles
    keep = passkey_count(user) > 0
    if not keep:
        user.totp_recovery_hash = None
    # Les sessions qui l'avaient passé ne valent plus second facteur
    dropped = ("totp",) if keep else ("totp", "recovery")
    for s in ctx.session.scalars(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.factor.in_(dropped))
    ):
        s.factor = None
    ctx.factor = None
    ctx.log("second_factor", f"Double facteur désactivé : {user.name}")
    ctx.session.commit()
    return status_of(ctx, settings)


# --- Réglage de l'organisation ---


class PolicyIn(BaseModel):
    admin_second_factor: bool


@router.put("/admin/security/second-factor", response_model=dict)
def set_policy(body: PolicyIn, ctx: Ctx) -> dict:
    ctx.require_admin()
    before = bool(ctx.tenant.admin_second_factor)
    ctx.tenant.admin_second_factor = body.admin_second_factor
    ctx.log(
        "settings",
        "Double facteur des administrateurs : "
        + ("obligatoire" if body.admin_second_factor else "facultatif"),
        before={"admin_second_factor": before},
        after={"admin_second_factor": body.admin_second_factor},
    )
    ctx.session.commit()
    return {"admin_second_factor": body.admin_second_factor}


class EveryoneIn(BaseModel):
    enabled: bool


@router.put("/admin/security/second-factor-all", response_model=dict)
def set_everyone(body: EveryoneIn, ctx: Ctx, settings: SettingsDep) -> dict:
    """Double facteur pour toute l'organisation (0.2.6, S2). Activé, les personnes sans second
    facteur le posent à leur connexion suivante ; les sessions en cours ne sont pas coupées."""
    ctx.require_admin()
    if body.enabled and exempt(settings, ctx.tenant):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Le double facteur ne s'applique pas à la démonstration"
        )
    if body.enabled and not possible(settings):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Le serveur n'a pas de clé de chiffrement (SETLINE_SECRET_KEY) : "
            "le double facteur ne peut pas être exigé",
        )
    before = ctx.tenant.second_factor_all_since is not None
    if body.enabled != before:
        ctx.tenant.second_factor_all_since = now() if body.enabled else None
        ctx.log(
            "settings",
            "Double facteur pour toute l'organisation : "
            + ("exigé à la connexion suivante" if body.enabled else "facultatif"),
            before={"second_factor_all": before},
            after={"second_factor_all": body.enabled},
        )
    return {"second_factor_all": body.enabled}
