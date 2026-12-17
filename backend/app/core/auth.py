"""Connexion et contexte de droits de chaque requête.

Connexion par lien envoyé par courriel (aucun mot de passe à gérer) ; en démonstration, choix
direct d'un profil. Le navigateur garde un jeton de session dans un cookie HttpOnly ; la base
n'en garde que l'empreinte.
"""

from __future__ import annotations

import hashlib
import logging
import math
import secrets
import smtplib
import ssl
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from email.message import EmailMessage
from typing import Annotated, NoReturn
from zoneinfo import ZoneInfo

from fastapi import Cookie, Depends, HTTPException, Request, status
from sqlalchemy import Row, select
from sqlalchemy.orm import Session

from app.core.access import NO_ACCESS, Access, Actor, Place, access, strictest

# Lecture des droits (1.1.1) : réexportée, les domaines l'importent d'ici
from app.core.actors import load_actor, load_actors, membership_valid  # noqa: F401
from app.core.api_policy import (
    client_refusal,
    network_refusal,
    personal_tokens_refusal,
    token_refusal,
)
from app.core.config import Settings, get_settings
from app.core.db import get_session, get_system_session, scope
from app.core.extensions import licence_allows
from app.core.mail_oauth import MailTokenError, access_token, auth_mode, xoauth2
from app.models import (
    ActivityLog,
    ApiToken,
    ApiUsage,
    LoginToken,
    Membership,
    OrgUnit,
    Portfolio,
    Project,
    ProjectStatus,
    Team,
    TeamMember,
    Tenant,
    User,
    UserSession,
    Visibility,
)

COOKIE = "setline_session"
logger = logging.getLogger("setline.auth")

#: Envois (courriels, canaux) retenus pendant une écriture de l'assistant (app/ai/actions.py) :
#: fonctions à rejouer une fois l'écriture faite ; None : envoi direct
HELD_SENDS: ContextVar[list | None] = ContextVar("held_sends", default=None)

DbSession = Annotated[Session, Depends(get_session)]
#: Accès système, sans filtre d'organisation : connexion, plateforme (voir db.SYSTEM_USES)
SystemSession = Annotated[Session, Depends(get_system_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def now() -> datetime:
    return datetime.now(UTC)


def aware(moment: datetime) -> datetime:
    """SQLite rend des dates sans fuseau : on les considère en UTC."""
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def org_today(settings: Settings | None = None, moment: datetime | None = None) -> date:
    """Date du jour dans le fuseau de l'organisation (Europe/Paris par défaut), pas celui du
    serveur : le 26 à 23 h 30 UTC, un serveur en UTC est encore le 26 alors qu'il est déjà
    0 h 30 le 27 à Paris (audit du 30 octobre, A03)."""
    zone = ZoneInfo((settings or get_settings()).timezone)
    return aware(moment or now()).astimezone(zone).date()


def day_bounds(start: date, end: date, zone: str | None = None) -> tuple[datetime, datetime]:
    """Bornes d'une période de jours entiers dans le fuseau de l'organisation, en UTC : minuit
    local du premier jour, minuit local du lendemain du dernier (exclu). Une story terminée le
    1er juillet à 0 h 30 à Paris tombe dans l'incrément de juillet ; deux périodes contiguës n'ont
    ni trou ni double compte, changement d'heure compris (B20, 1.1.7)."""
    tz = ZoneInfo(zone or get_settings().timezone)

    def midnight(day: date) -> datetime:
        return datetime(day.year, day.month, day.day, tzinfo=tz).astimezone(UTC)

    return midnight(start), midnight(end + timedelta(days=1))


# --- Chargement de la personne et de ses rôles ---


class Directory:
    """Situation de chaque projet de l'organisation, chargée une fois par requête."""

    def __init__(self, session: Session, tenant_id: uuid.UUID) -> None:
        rows = session.execute(
            select(
                Project.id,
                Project.parent_id,
                Project.portfolio_id,
                Project.visibility,
                Project.status,
                Project.sponsor_id,
            ).where(Project.tenant_id == tenant_id)
        ).all()
        self.projects = {r.id: r for r in rows}
        self.portfolio_unit = dict(
            session.execute(
                select(Portfolio.id, Portfolio.org_unit_id).where(Portfolio.tenant_id == tenant_id)
            ).all()
        )
        self.unit_parent = dict(
            session.execute(
                select(OrgUnit.id, OrgUnit.parent_id).where(OrgUnit.tenant_id == tenant_id)
            ).all()
        )

    def place(self, project_id: uuid.UUID) -> Place:
        chain, current = [], self.projects.get(project_id)
        while current is not None and len(chain) < 50:
            chain.append(current)
            current = self.projects.get(current.parent_id) if current.parent_id else None
        portfolio_id = next((p.portfolio_id for p in chain if p.portfolio_id), None)
        units, unit = [], self.portfolio_unit.get(portfolio_id)
        while unit is not None and len(units) < 50:
            units.append(unit)
            unit = self.unit_parent.get(unit)
        return Place(
            project_ids=tuple(p.id for p in chain),
            portfolio_id=portfolio_id,
            org_unit_ids=tuple(units),
            sponsor_ids=tuple(p.sponsor_id for p in chain if p.sponsor_id),
            closed=bool(chain) and chain[0].status in (ProjectStatus.done, ProjectStatus.stopped),
            # En préparation (rc.27, option B) : son équipe, les pilotes et l'administration
            # seulement, comme un projet restreint
            visibility=strictest(
                [p.visibility for p in chain]
                + [Visibility.restricted for p in chain if p.status == ProjectStatus.draft]
            ),
        )


@dataclass
class Context:
    """Qui fait la requête, et ce qu'il peut faire projet par projet."""

    session: Session
    tenant: Tenant
    user: User
    membership: Membership
    actor: Actor
    today: date = field(default_factory=date.today)
    #: Organisations de la personne (identifiant, nom), lues avant le cloisonnement (T-05)
    organisations: list[tuple] = field(default_factory=list)
    #: Second facteur passé par cette session (lot EK) : « totp », « recovery », « sso » ou vide
    factor: str | None = None
    #: Administration refusée tant que la session n'a pas passé le second facteur exigé
    second_factor_due: bool = False
    #: Double facteur exigé de toute l'organisation et pas encore posé (0.2.6, S2) : la session
    #: n'ouvre que sa mise en place (ENROLL_PATHS)
    second_factor_enroll_due: bool = False
    #: Jeton d'accès personnel (0.3.2) qui porte la requête, et sa ligne au journal d'usage
    token: ApiToken | None = None
    usage: ApiUsage | None = None
    _directory: Directory | None = None
    _cache: dict = field(default_factory=dict)

    @property
    def directory(self) -> Directory:
        if self._directory is None:
            self._directory = Directory(self.session, self.tenant.id)
        return self._directory

    def access(self, project_id: uuid.UUID) -> Access:
        if project_id not in self._cache:
            if project_id not in self.directory.projects:
                self._cache[project_id] = NO_ACCESS
            else:
                place = self.directory.place(project_id)
                if (
                    self.token is not None
                    and self.tenant.api_exclude_confidential
                    and place.visibility == Visibility.confidential
                ):
                    # Projets confidentiels exclus de l'API et des assistants (0.3.3) : ici, au
                    # point unique de visibilité, pour qu'aucune route ni aucun outil ne l'oublie
                    self._cache[project_id] = NO_ACCESS
                else:
                    self._cache[project_id] = access(self.actor, place, self.today)
        return self._cache[project_id]

    def reset(self) -> None:
        """Après un changement de droits : relire les rôles et la situation des projets."""
        self._cache.clear()
        self._directory = None
        self.actor = load_actor(self.session, self.membership)

    def log(
        self,
        action: str,
        summary: str,
        project: Project | None = None,
        before: dict | None = None,
        after: dict | None = None,
    ) -> None:
        """Journal : chaque entrée porte son auteur et son type de compte."""
        self.session.add(
            ActivityLog(
                tenant_id=self.tenant.id,
                project_id=project.id if project else None,
                action=action,
                summary=summary[:300],
                before=before or {},
                after=after or {},
                author=self.user.name,
                user_id=self.user.id,
                account_type=self.membership.account_type.value,
            )
        )

    def require_admin(self) -> None:
        if not self.actor.is_admin:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Réservé à l'administrateur")
        if self.second_factor_due:
            raise HTTPException(status.HTTP_403_FORBIDDEN, SECOND_FACTOR_DUE)

    def require_member(self) -> None:
        if not self.actor.is_member:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Réservé aux membres de l'organisation")


SECOND_FACTOR_DUE = (
    "Double facteur requis pour administrer l'organisation : activez-le dans « Mes sessions », "
    "ou reconnectez-vous avec votre code"
)
SECOND_FACTOR_PENDING = "Second facteur requis : saisissez le code de votre application"
SECOND_FACTOR_ENROLL = (
    "Votre organisation exige le double facteur : activez-le pour continuer "
    "(application d'authentification sur votre téléphone)"
)
#: Seules routes ouvertes à une session qui doit encore poser son second facteur
ENROLL_PATHS = ("/api/auth/me", "/api/auth/logout", "/api/auth/organisation")
#: Mise en place permise : application d'authentification ou passkey (0.7.0)
ENROLL_PREFIX = ("/api/me/second-factor", "/api/me/passkeys")


def unauthenticated() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "Connexion requise")


def current_context(
    request: Request,
    session: SystemSession,
    settings: SettingsDep,
    setline_session: Annotated[str | None, Cookie()] = None,
    setline_invite: Annotated[str | None, Cookie()] = None,
) -> Context:
    if not setline_session:
        raise unauthenticated()
    from app.identity.invitations import demo_closed

    # Démonstration sur invitation : une session ne vaut pas sans invitation en vigueur
    if demo_closed(settings, setline_invite):
        raise unauthenticated()
    # Session, adhésions de la personne et leurs organisations en une requête jointe (1.2.0,
    # profilage : deux requêtes à chaque appel). Rien n'est gardé d'une requête à l'autre.
    joined = session.execute(
        select(UserSession, Membership, Tenant)
        .join(Membership, Membership.user_id == UserSession.user_id)
        .join(Tenant, Tenant.id == Membership.tenant_id)
        .where(UserSession.token_hash == digest(setline_session))
        .order_by(Tenant.name)
    ).all()
    row = joined[0][0] if joined else None
    if row is None or aware(row.expires_at) < now():
        raise unauthenticated()
    idle = settings.session_idle_hours
    if idle and row.last_seen_at and aware(row.last_seen_at) < now() - timedelta(hours=idle):
        raise unauthenticated()
    if row.factor == "pending":
        # Code attendu : la session n'ouvre rien d'autre que sa vérification (account.py)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, SECOND_FACTOR_PENDING)
    places = [(m, t) for _, m, t in joined]
    membership, tenant = next(((m, t) for m, t in places if t.id == row.tenant_id), (None, None))
    if membership is None or tenant is None:
        raise unauthenticated()
    if tenant.suspended_at is not None or (
        tenant.expires_at is not None and aware(tenant.expires_at) < now()
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Organisation suspendue")
    ended = membership.assisted_until
    if ended is not None and (ended if ended.tzinfo else ended.replace(tzinfo=UTC)) <= now():
        # Accès accompagné (0.2.6, G13) : à sa fin, ou retiré, la session ne vaut plus
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Accès accompagné terminé")
    actor = load_actor(session, membership)
    if not actor.valid(date.today()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Accès expiré ou retiré")
    # Dernière activité de la session (au plus toutes les cinq minutes)
    if row.last_seen_at is None or aware(row.last_seen_at) < now() - timedelta(minutes=5):
        row.last_seen_at = now()
        session.commit()
    organisations = organisations_of(session, membership.user_id, places)
    from app.identity.second_factor import admin_due, enroll_due

    due = admin_due(settings, tenant, actor.is_admin, row.factor)
    enroll = enroll_due(settings, tenant, membership.user, row.factor, row.created_at)
    path = request.url.path
    path = path[path.find("/api/") :] if "/api/" in path else path
    if enroll and path not in ENROLL_PATHS and not path.startswith(ENROLL_PREFIX):
        raise HTTPException(status.HTTP_403_FORBIDDEN, SECOND_FACTOR_ENROLL)
    # À partir d'ici, la base ne montre plus que cette organisation (RLS)
    scope(session, tenant.id)
    return Context(
        session=session,
        tenant=tenant,
        user=membership.user,
        membership=membership,
        actor=actor,
        today=org_today(),
        organisations=organisations,
        factor=row.factor,
        second_factor_due=due,
        second_factor_enroll_due=enroll,
    )


Ctx = Annotated[Context, Depends(current_context)]


# --- Sessions et liens de connexion ---


def open_session(
    session: Session,
    settings: Settings,
    membership: Membership,
    request=None,
    method: str | None = None,
    factor: str | None = None,
) -> str:
    """Ouvre une session. `factor="pending"` : session d'attente du second facteur (dix
    minutes, rien d'autre que la saisie du code), sans entrée de connexion au journal."""
    from app.identity.security import client_of, record

    token = secrets.token_urlsafe(32)
    ip, agent = client_of(request)
    if factor is None and method and method.startswith("SSO"):
        factor = "sso"
    pending = factor == "pending"
    lasts = timedelta(minutes=10) if pending else timedelta(days=settings.session_days)
    session.add(
        UserSession(
            tenant_id=membership.tenant_id,
            user_id=membership.user_id,
            token_hash=digest(token),
            expires_at=now() + lasts,
            method=method,
            ip=ip,
            user_agent=agent,
            last_seen_at=now(),
            factor=factor,
        )
    )
    if pending:
        return token
    if membership.active:  # première connexion : l'invitation est prise (1.0.4)
        membership.invited_at = None
    record(
        session,
        "login",
        request=request,
        tenant_id=membership.tenant_id,
        user=membership.user,
        method=method,
    )
    session.add(
        ActivityLog(
            tenant_id=membership.tenant_id,
            action="login",
            summary=f"Connexion : {membership.user.name}",
            before={},
            after={},
            author=membership.user.name,
            user_id=membership.user_id,
            account_type=membership.account_type.value,
        )
    )
    return token


def login_link(session: Session, settings: Settings, user: User) -> str:
    token = secrets.token_urlsafe(32)
    session.add(
        LoginToken(
            user_id=user.id,
            token_hash=digest(token),
            expires_at=now() + timedelta(minutes=settings.login_link_minutes),
        )
    )
    return f"{settings.public_url.rstrip('/')}/api/auth/verify?token={token}"


class MailConfigError(ValueError):
    """Réglage de la messagerie refusé (mode de connexion inconnu, ou sans chiffrement hors réseau
    local) ; le message dit quoi corriger."""


SMTP_SECURITY = ("starttls", "ssl", "none", "aucun")


def is_local_host(host: str) -> bool:
    """Adresse locale : boucle, réseau privé, nom de machine sans point ou en .local, .lan,
    .internal. Seule où l'on accepte un courriel sans chiffrement (relais interne)."""
    import ipaddress

    name = host.strip().strip("[]").lower()
    try:
        ip = ipaddress.ip_address(name)
    except ValueError:
        return "." not in name or name.endswith((".local", ".lan", ".internal", ".localdomain"))
    return ip.is_loopback or ip.is_private or ip.is_link_local


def open_smtp(settings: Settings) -> smtplib.SMTP:
    """Connexion au serveur de messagerie selon `smtp_security` (A6), prête à envoyer ; à fermer
    par `with`. Le mot de passe n'est pas présenté ici."""
    mode = (settings.smtp_security or "starttls").strip().lower()
    host = settings.smtp_host or ""
    if mode not in SMTP_SECURITY:
        raise MailConfigError(
            f"SETLINE_SMTP_SECURITY « {settings.smtp_security} » inconnu : starttls, ssl ou aucun"
        )
    if mode == "aucun":
        mode = "none"  # nom français du kit (SETLINE_SMTP_SECURITY=aucun)
    if mode == "none" and not is_local_host(host):
        raise MailConfigError(
            "SETLINE_SMTP_SECURITY=aucun n'est accepté que pour un serveur du réseau local : "
            "utilisez starttls ou ssl"
        )
    # Certificat du relais vérifié (nom et autorité), en TLS direct comme en STARTTLS (#299) :
    # sans contexte, smtplib chiffre sans rien vérifier. Un échec de la négociation n'envoie rien
    context = ssl.create_default_context()
    if mode == "ssl":
        return smtplib.SMTP_SSL(host, settings.smtp_port, timeout=10, context=context)
    smtp = smtplib.SMTP(host, settings.smtp_port, timeout=10)
    if mode == "starttls":
        try:
            smtp.starttls(context=context)
        except BaseException:
            smtp.close()
            raise
    return smtp


def smtp_login(smtp: smtplib.SMTP, settings: Settings) -> None:
    """Présente l'identité au serveur SMTP : jeton XOAUTH2 (Microsoft 365, 0.6.0), ou
    identifiant et mot de passe s'ils sont réglés, ou rien (relais interne)."""
    if auth_mode(settings) == "oauth2":
        token = access_token(settings)
        smtp.ehlo_or_helo_if_needed()
        smtp.auth("XOAUTH2", lambda challenge=None: xoauth2(str(settings.smtp_user), token))
        return
    if settings.smtp_user:
        smtp.login(settings.smtp_user, settings.smtp_password or "")


#: Erreurs d'envoi attendues (réseau, serveur, réglage, jeton refusé)
MAIL_ERRORS = (OSError, smtplib.SMTPException, MailConfigError, MailTokenError)


#: Pièce jointe d'un courriel : (nom du fichier, type « principal/sous-type », contenu)
Attachment = tuple[str, str, bytes]


def send_mail(
    settings: Settings,
    to: str,
    subject: str,
    body: str,
    reply_to: str | None = None,
    attachments: list[Attachment] | None = None,
) -> bool:
    """Envoie un courriel ; sans serveur SMTP configuré, l'écrit au journal du serveur (des
    pièces jointes, seulement leur nom)."""
    held = HELD_SENDS.get()
    if held is not None:
        # Assistant (rc.23) : vérification à blanc (rien ne part) ou lot validé (envoi après
        # l'écriture effective, jamais pour un lot refusé)
        held.append(lambda: send_mail(settings, to, subject, body, reply_to, attachments))
        return False
    if not settings.smtp_host:
        joined = ", ".join(name for name, _, _ in attachments or [])
        logger.warning(
            "Courriel non envoyé (SMTP non configuré) à %s : %s\n%s%s",
            to,
            subject,
            body,
            f"\n[pièces jointes : {joined}]" if joined else "",
        )
        return False
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = settings.smtp_from, to, subject
    if reply_to:
        message["Reply-To"] = reply_to
    message.set_content(body)
    for name, mime, content in attachments or []:
        main, _, sub = mime.partition("/")
        message.add_attachment(content, maintype=main, subtype=sub or "octet-stream", filename=name)
    try:
        with open_smtp(settings) as smtp:
            smtp_login(smtp, settings)
            smtp.send_message(message)
    except MAIL_ERRORS as exc:
        # Repère stable, compté par l'agent de la console (0.1.1) ; sans destinataire ni contenu
        logger.error("Courriel en échec : %s", type(exc).__name__)
        raise
    return True


def organisations_of(
    session: Session,
    user_id,
    places: Sequence[Row[Membership, Tenant]] | Sequence[tuple[Membership, Tenant]] | None = None,
) -> list[tuple]:
    """Organisations où la personne peut se connecter : accès en cours, organisation active.
    `places` : ses adhésions et organisations, déjà lues par la requête (1.1.1). Un accès en cours
    ne dépend pas des rôles : ils ne sont pas lus."""
    rows = (
        places
        if places is not None
        else session.execute(
            select(Membership, Tenant)
            .join(Tenant, Tenant.id == Membership.tenant_id)
            .where(Membership.user_id == user_id)
            .order_by(Tenant.name)
        ).all()
    )
    today = date.today()
    return [
        (t.id, t.name) for m, t in rows if t.suspended_at is None and membership_valid(m, today)
    ]


def membership_for(session: Session, user: User) -> Membership | None:
    """Première organisation de la personne, les accès ouverts avant une invitation (1.0.4)."""
    query = select(Membership).where(Membership.user_id == user.id)
    return session.scalar(query.order_by(Membership.active.desc(), Membership.created_at))


def teams_of(session: Session, user_id: uuid.UUID) -> list[Team]:
    return list(
        session.scalars(
            select(Team)
            .join(TeamMember, TeamMember.team_id == Team.id)
            .where(TeamMember.user_id == user_id)
        )
    )


# --- Jetons d'accès personnels : API publique et assistants extérieurs (0.3.2) ---
#
# Un jeton agit au nom d'une personne, par le même contexte de droits que sa session : mêmes
# fonctions, même cloisonnement (RLS), mêmes montants et risques retirés. Il ne vaut que si
# l'organisation a activé l'API, si l'administrateur a autorisé la personne (jusqu'à une date)
# et si elle a accepté la charte ; jamais pour un invité ni un prestataire, jamais dans une
# organisation de démonstration, jamais pour administrer. Chaque usage est inscrit au journal.

TOKEN_PREFIX = "stl_"
#: Débit par jeton et par organisation (par processus ; le frontal limite aussi par adresse)
TOKEN_RATE = (120, 60.0)
TENANT_RATE = (600, 60.0)
_hits: dict[str, deque] = defaultdict(deque)
_windows: dict[str, float] = {}
_swept = [time.monotonic()]


def rate_allow(key: str, limit: int, window: float) -> int:
    """0 si la requête passe, sinon les secondes à attendre (en-tête Retry-After). Les clés sans
    essai récent sont purgées chaque minute (test d'intrusion 0.8.1, F5)."""
    t = time.monotonic()
    if t - _swept[0] > 60.0:
        for k in [k for k, q in _hits.items() if not q or t - q[-1] > _windows.get(k, 0.0)]:
            _hits.pop(k, None)
            _windows.pop(k, None)
        _swept[0] = t
    _windows[key] = max(window, _windows.get(key, 0.0))
    q = _hits[key]
    while q and t - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        return max(1, math.ceil(window - (t - q[0])))
    q.append(t)
    return 0


def reset_rates() -> None:
    _hits.clear()
    _windows.clear()


#: Jetons OAuth (0.3.3) : accès court et renouvellement, préfixes distincts du jeton personnel,
#: pour que les analyseurs de secrets les reconnaissent
ACCESS_PREFIX = "sto_"
REFRESH_PREFIX = "str_"


def bearer_of(request: Request) -> str | None:
    header = request.headers.get("authorization") or ""
    kind, _, value = header.partition(" ")
    value = value.strip()
    if kind.lower() != "bearer" or not value.startswith((TOKEN_PREFIX, ACCESS_PREFIX)):
        return None
    return value


def resource_url(settings: Settings) -> str:
    """Ressource protégée de l'instance (RFC 8707, RFC 9728) : son serveur MCP."""
    return f"{settings.public_url.rstrip('/')}/mcp"


def challenge(settings: Settings) -> dict:
    """En-tête d'un 401 : où trouver comment obtenir un jeton (RFC 9728, MCP)."""
    base = settings.public_url.rstrip("/")
    meta = f"{base}/.well-known/oauth-protected-resource/mcp"
    return {"WWW-Authenticate": f'Bearer resource_metadata="{meta}"'}


def _usage(session: Session, token: ApiToken, request: Request, refused: str | None):
    path = request.url.path
    channel = "mcp" if path.startswith("/mcp") else "api"
    row = ApiUsage(
        tenant_id=token.tenant_id,
        token_id=token.id,
        user_id=token.user_id,
        channel=channel,
        method=request.method[:8],
        path=path[:200],
        refused=refused[:120] if refused else None,
    )
    session.add(row)
    return row


def token_context(request: Request, session: SystemSession, settings: SettingsDep) -> Context:
    """Contexte de droits d'une requête portant `Authorization: Bearer stl_…` (jeton personnel)
    ou `Bearer sto_…` (accès délivré par OAuth à une application, 0.3.3)."""
    from app.identity.security import client_of
    from app.models import OAuthClient, OAuthGrant

    if not settings.api_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API fermée sur ce serveur")
    raw = bearer_of(request)
    if raw is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Jeton d'accès requis (Authorization: Bearer …)",
            headers=challenge(settings),
        )
    # Seule lecture hors cloisonnement : l'empreinte du jeton, unique
    token = session.scalar(select(ApiToken).where(ApiToken.token_hash == digest(raw)))
    oauth = raw.startswith(ACCESS_PREFIX)
    if (
        token is None
        or token.revoked_at is not None
        or aware(token.expires_at) < now()
        or (token.kind == "oauth") != oauth
    ):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Jeton inconnu, révoqué ou expiré",
            headers=challenge(settings),
        )
    tenant = session.get(Tenant, token.tenant_id)
    membership = session.scalar(
        select(Membership).where(
            Membership.tenant_id == token.tenant_id, Membership.user_id == token.user_id
        )
    )
    today = org_today()

    def refuse(code: int, reason: str, headers: dict | None = None) -> NoReturn:
        scope(session, token.tenant_id)
        _usage(session, token, request, reason)
        session.commit()  # commit volontaire : refus journalisé
        raise HTTPException(code, reason, headers=headers)

    if (
        tenant is None
        or tenant.suspended_at is not None
        or (tenant.expires_at is not None and aware(tenant.expires_at) < now())
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Organisation suspendue")
    reason = token_refusal(tenant, membership, today, settings)
    grant = None
    if reason is None and oauth:
        grant = session.get(OAuthGrant, token.grant_id) if token.grant_id else None
        if grant is None or grant.revoked_at is not None or aware(grant.expires_at) < now():
            refuse(
                status.HTTP_401_UNAUTHORIZED,
                "Accès retiré ou expiré : reconnectez l'application",
                challenge(settings),
            )
        if token.audience != resource_url(settings):
            refuse(status.HTTP_401_UNAUTHORIZED, "Jeton émis pour une autre ressource")
        reason = client_refusal(session, tenant, session.get(OAuthClient, grant.client_id))
    elif reason is None:
        reason = personal_tokens_refusal(tenant)
    if reason is None:
        internal_tool = not oauth and tenant.api_policy == "internal"
        reason = network_refusal(tenant, client_of(request)[0], required=internal_tool)
    if reason:
        refuse(status.HTTP_403_FORBIDDEN, reason)
    assert membership is not None
    actor = load_actor(session, membership)
    if not actor.valid(date.today()) or membership.assisted_until is not None:
        refuse(status.HTTP_403_FORBIDDEN, "Accès expiré ou retiré")
    wait = rate_allow(f"token:{token.id}", *TOKEN_RATE) or rate_allow(
        f"tenant:{tenant.id}", *TENANT_RATE
    )
    if wait:
        refuse(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Débit dépassé : réessayez dans un instant",
            {"Retry-After": str(wait)},
        )
    scope(session, tenant.id)
    usage = _usage(session, token, request, None)
    token.last_used_at = now()
    if grant is not None:
        grant.last_used_at = token.last_used_at
    session.commit()  # commit volontaire : usage du jeton journalisé avant la route
    return Context(
        session=session,
        tenant=tenant,
        user=membership.user,
        membership=membership,
        actor=actor,
        today=today,
        organisations=[(tenant.id, tenant.name)],
        factor="token",
        # Un jeton n'administre jamais : les routes d'administration le refusent
        second_factor_due=True,
        token=token,
        usage=usage,
    )


TokenCtx = Annotated[Context, Depends(token_context)]


def write_refusal(tenant: Tenant, token: ApiToken) -> str | None:
    """Écriture par l'API (version Pro) : jeton de portée « write », organisation qui ne l'a pas
    limitée à la lecture, jamais par un outil interne sans OAuth ; licence qui ouvre l'écriture
    (0.6.0 : sans `app/pro/`, jamais)."""
    if not licence_allows("api_write", tenant):
        return "Écriture réservée à la version Pro"
    if token.scope != "write":
        return "Jeton en lecture seule"
    if tenant.api_read_only:
        return "Votre organisation n'autorise que la lecture"
    if token.kind != "oauth" and tenant.api_policy == "internal":
        return "Outil interne sans OAuth : lecture seule"
    return None


def require_write(ctx: Context) -> None:
    """Écriture par l'API ou un assistant : refus journalisé si la portée ou la politique ne le
    permet pas."""
    if ctx.token is None:
        return
    reason = write_refusal(ctx.tenant, ctx.token)
    if reason:
        if ctx.usage is not None:
            ctx.usage.refused = reason
        ctx.session.commit()  # commit volontaire : refus journalisé
        raise HTTPException(status.HTTP_403_FORBIDDEN, reason)
