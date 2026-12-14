"""Sécurité (V1) : journal des connexions, sessions actives, limitation des tentatives, en-têtes.

- Chaque connexion, échec, déconnexion et révocation est inscrit au journal (adresse IP et
  navigateur), conservé un an puis effacé.
- Chacun voit ses sessions ouvertes et peut fermer les autres ; l'administration voit celles de
  l'organisation et peut en révoquer.
- La demande de lien de connexion est limitée par adresse IP et par adresse de courriel.
- Rafale d'échecs (lot EK, rc.12) : à partir de BURST_ACCOUNT échecs pour un même compte, ou de
  BURST_ORGANISATION pour l'organisation, dans une fenêtre fixe de BURST_MINUTES minutes, les
  administrateurs sont prévenus (une fois par fenêtre), sans adresse ni secret dans le message.
"""

from __future__ import annotations

import math
import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.auth import COOKIE, Ctx, SettingsDep, digest, now
from app.models import ApiUsage, LoginAttempt, LoginEvent, Membership, User, UserSession

router = APIRouter(prefix="/api")

RETENTION_DAYS = 365
SEEN_EVERY = timedelta(minutes=5)

#: Rafale d'échecs de connexion : seuils (atteints) sur une fenêtre fixe
BURST_MINUTES = 15
BURST_ACCOUNT = 5
BURST_ORGANISATION = 20


# --- Contexte de la requête ---


def client_of(request: Request | None) -> tuple[str | None, str | None]:
    if request is None:
        return None, None
    # nginx pose X-Real-IP après avoir écarté les en-têtes fournis par le poste lui-même
    real = request.headers.get("x-real-ip", "").strip()
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    ip = real or forwarded or (request.client.host if request.client else None)
    return (ip or None), (request.headers.get("user-agent") or "")[:300] or None


def record(
    session,
    kind: str,
    *,
    request: Request | None = None,
    tenant_id=None,
    user: User | None = None,
    name: str | None = None,
    method: str | None = None,
    detail: str | None = None,
) -> None:
    ip, agent = client_of(request)
    session.add(
        LoginEvent(
            tenant_id=tenant_id,
            user_id=user.id if user else None,
            name=(user.name if user else name),
            kind=kind,
            method=method,
            detail=(detail or "")[:200] or None,
            ip=ip,
            user_agent=agent,
        )
    )
    if kind == "failure" and tenant_id is not None:
        session.flush()
        watch_burst(session, tenant_id, user)


# --- Rafale d'échecs ---


def _window(moment: datetime) -> tuple[int, datetime]:
    """Fenêtre fixe de BURST_MINUTES minutes : numéro et début."""
    size = BURST_MINUTES * 60
    number = int(_aware(moment).timestamp() // size)
    return number, datetime.fromtimestamp(number * size, UTC)


def _failures(session, tenant_id, since: datetime, user_id=None) -> int:
    q = (
        select(func.count())
        .select_from(LoginEvent)
        .where(
            LoginEvent.tenant_id == tenant_id,
            LoginEvent.kind == "failure",
            LoginEvent.created_at >= since,
        )
    )
    if user_id is not None:
        q = q.where(LoginEvent.user_id == user_id)
    return session.scalar(q) or 0


def admins_of(session, tenant_id) -> list[uuid.UUID]:
    """Administrateurs de l'organisation (rôle à l'échelle de l'organisation, accès actif)."""
    from app.models import Role, RoleAssignment, Scope

    ids = session.scalars(
        select(RoleAssignment.user_id).where(
            RoleAssignment.tenant_id == tenant_id,
            RoleAssignment.scope == Scope.tenant,
            RoleAssignment.role == Role.admin,
            RoleAssignment.user_id.is_not(None),
        )
    ).all()
    active = set(
        session.scalars(
            select(Membership.user_id).where(
                Membership.tenant_id == tenant_id, Membership.active.is_(True)
            )
        ).all()
    )
    return sorted({i for i in ids if i in active}, key=str)


def watch_burst(session, tenant_id, user: User | None, settings=None) -> list[str]:
    """Après un échec : prévient les administrateurs si un seuil est atteint dans la fenêtre.

    Clé idempotente par fenêtre (et par compte) : une seule notification par administrateur.
    Renvoie les clés des notifications créées.
    """
    from app.collaboration.notify import notify
    from app.core.config import get_settings

    number, start = _window(now())
    alerts: list[tuple[str, str, str]] = []
    if user is not None:
        count = _failures(session, tenant_id, start, user.id)
        if count >= BURST_ACCOUNT:
            alerts.append(
                (
                    f"login-burst:account:{user.id}:{number}",
                    f"Échecs de connexion répétés sur le compte de {user.name}",
                    f"{count} échecs en moins de {BURST_MINUTES} minutes. Si ce n'est pas "
                    f"{user.name}, fermez ses sessions depuis Réglages › Sécurité.",
                )
            )
    total = _failures(session, tenant_id, start)
    if total >= BURST_ORGANISATION:
        alerts.append(
            (
                f"login-burst:organisation:{number}",
                "Échecs de connexion inhabituels dans l'organisation",
                f"{total} échecs en moins de {BURST_MINUTES} minutes. Le détail est dans "
                "Réglages › Sécurité.",
            )
        )
    if not alerts:
        return []
    settings = settings or get_settings()
    sent = []
    for admin_id in admins_of(session, tenant_id):
        for key, title, body in alerts:
            n = notify(
                session,
                settings,
                tenant_id,
                admin_id,
                key=key,
                kind="security",
                title=title,
                body=body,
                link="#/parametrage?onglet=securite",
                urgent=True,
            )
            if n is not None:
                session.flush()
                sent.append(key)
    return sent


def bursts(events) -> list[dict]:
    """Rafales parmi les événements lus (Réglages › Sécurité), par compte et pour l'organisation."""
    by_window: dict[int, list] = defaultdict(list)
    for e in events:
        if e.kind == "failure":
            by_window[_window(e.created_at)[0]].append(e)
    out = []
    for number, items in sorted(by_window.items(), reverse=True):
        start = datetime.fromtimestamp(number * BURST_MINUTES * 60, UTC)
        per_user: dict = defaultdict(list)
        for e in items:
            if e.user_id is not None:
                per_user[e.user_id].append(e)
        for rows in per_user.values():
            if len(rows) >= BURST_ACCOUNT:
                out.append(
                    {"scope": "account", "name": rows[0].name, "count": len(rows), "start": start}
                )
        if len(items) >= BURST_ORGANISATION:
            out.append({"scope": "organisation", "name": None, "count": len(items), "start": start})
    return out


# --- Limitation des tentatives : en mémoire (rapide), puis dans la base (partagée) ---


#: Purge des clés sans essai récent (test d'intrusion 0.8.1, F5), au plus une fois par minute
SWEEP_EVERY = 60.0


def sweep(hits: dict[str, deque], windows: dict[str, float], t: float) -> None:
    """Retire les clés dont le dernier essai a passé sa fenêtre : sans cela, un robot qui varie
    la clé (jeton fourni au hasard) fait grossir le dictionnaire sans fin."""
    for key in [k for k, q in hits.items() if not q or t - q[-1] > windows.get(k, 0.0)]:
        hits.pop(key, None)
        windows.pop(key, None)


class RateLimiter:
    def __init__(self) -> None:
        self.hits: dict[str, deque] = defaultdict(deque)
        self.windows: dict[str, float] = {}
        self.swept = time.monotonic()

    def allow(self, key: str, limit: int, window: float) -> bool:
        t = time.monotonic()
        if t - self.swept > SWEEP_EVERY:
            sweep(self.hits, self.windows, t)
            self.swept = t
        self.windows[key] = max(window, self.windows.get(key, 0.0))
        q = self.hits[key]
        while q and t - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(t)
        return True

    def blocked(self, key: str, limit: int, window: float) -> bool:
        """Vrai si `key` a déjà atteint sa limite, sans compter un essai de plus."""
        t = time.monotonic()
        return sum(1 for x in self.hits.get(key) or () if t - x <= window) >= limit

    def retry_after(self, key: str, window: float) -> int:
        """Secondes avant qu'une place se libère (au moins 1) : valeur de l'en-tête Retry-After."""
        q = self.hits.get(key)
        if not q:
            return 1
        return max(1, math.ceil(window - (time.monotonic() - q[0])))

    def reset(self) -> None:
        self.hits.clear()
        self.windows.clear()


limiter = RateLimiter()


def shared_allow(session, key: str, limit: int, window: float) -> bool:
    """Même règle, comptée dans la base : vaut pour tous les processus et serveurs (T-06)."""
    since = now() - timedelta(seconds=window)
    hashed = digest(key)
    count = session.scalar(
        select(func.count())
        .select_from(LoginAttempt)
        .where(LoginAttempt.key_hash == hashed, LoginAttempt.at > since)
    )
    if (count or 0) >= limit:
        return False
    session.add(LoginAttempt(key_hash=hashed))
    session.flush()
    return True


def purge_login_attempts(session) -> int:
    """Veille quotidienne : les demandes de plus d'un jour ne servent plus à rien."""
    rows = session.execute(delete(LoginAttempt).where(LoginAttempt.at < now() - timedelta(days=1)))
    return rows.rowcount or 0


def check_login_rate(request: Request, email: str, session=None) -> None:
    ip, _ = client_of(request)
    rules = ((f"ip:{ip}", 30, 3600), (f"mail:{email}", 5, 600))
    # Seuils des demandes de lien de connexion par courriel : 30 par heure et par adresse IP, 5 par
    # dix minutes et par courriel. Rien ici ne compte /api/auth/demo ni /api/auth/me (rc.25, B-04) :
    # la salle de démonstration n'est pas limitée par l'application ; le 429 vu à la présentation
    # vient du frontal (zone « connexion » de deploy/ovh/frontal/Caddyfile : 30 requêtes par minute
    # et par adresse sur /api/auth/*), qui répond avec Retry-After.
    wait = 0
    for k, n, w in rules:
        if not limiter.allow(k, n, w):
            wait = limiter.retry_after(k, w)
            break
    if not wait and session is not None:
        for k, n, w in rules:
            if not shared_allow(session, k, n, w):
                wait = w
                break
        session.commit()  # compté même si l'adresse est inconnue
    if wait:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Trop de demandes de connexion : réessayez dans quelques minutes",
            headers={"Retry-After": str(wait)},
        )


# --- Sessions ---


class SessionOut(BaseModel):
    id: uuid.UUID
    user: str
    method: str | None
    ip: str | None
    user_agent: str | None
    created_at: datetime
    last_seen_at: datetime | None
    expires_at: datetime
    current: bool


def _sessions(
    session, tenant_id, user_id=None, current_hash: str | None = None
) -> list[SessionOut]:
    q = (
        select(UserSession, User)
        .join(User, User.id == UserSession.user_id)
        .where(UserSession.tenant_id == tenant_id, UserSession.expires_at > now())
    )
    if user_id:
        q = q.where(UserSession.user_id == user_id)
    rows = session.execute(q.order_by(UserSession.created_at.desc())).all()
    return [
        SessionOut(
            id=s.id,
            user=u.name,
            method=s.method,
            ip=s.ip,
            user_agent=s.user_agent,
            created_at=s.created_at,
            last_seen_at=s.last_seen_at,
            expires_at=s.expires_at,
            current=s.token_hash == current_hash,
        )
        for s, u in rows
    ]


@router.get("/me/sessions", response_model=list[SessionOut])
def my_sessions(request: Request, ctx: Ctx) -> list[SessionOut]:
    token = request.cookies.get(COOKIE)
    return _sessions(ctx.session, ctx.tenant.id, ctx.user.id, digest(token) if token else None)


def _close(ctx, request: Request, target: UserSession, by_admin: bool) -> None:
    user = ctx.session.get(User, target.user_id)
    record(
        ctx.session,
        "revoked",
        request=request,
        tenant_id=ctx.tenant.id,
        user=user,
        method="administration" if by_admin else "personne",
        detail=f"Session fermée par {ctx.user.name}",
    )
    ctx.session.delete(target)


@router.delete("/me/sessions/{session_id}", response_model=list[SessionOut])
def close_my_session(session_id: uuid.UUID, request: Request, ctx: Ctx) -> list[SessionOut]:
    s = ctx.session.get(UserSession, session_id)
    if s is None or s.user_id != ctx.user.id or s.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session introuvable")
    _close(ctx, request, s, by_admin=False)
    ctx.session.commit()
    return my_sessions(request, ctx)


class BurstOut(BaseModel):
    scope: str  # account, organisation
    name: str | None
    count: int
    start: datetime


class SecondFactorPolicy(BaseModel):
    #: Réglage de l'organisation : obligatoire pour l'administration hors connexion unique
    required: bool
    #: Administrateurs sans double facteur actif (ils ne peuvent pas administrer)
    admins_without: list[str]
    #: Démonstration : le réglage ne s'applique pas
    exempt: bool
    #: Installation d'évaluation : le double facteur est facultatif, quel que soit le réglage
    evaluation: bool = False
    #: Double facteur exigé de toute l'organisation (0.2.6, S2)
    everyone: bool = False
    #: Personnes de l'organisation sans second facteur actif (elles le poseront à la connexion)
    members_without: int = 0


class SecurityOut(BaseModel):
    sessions: list[SessionOut]
    events: list[dict]
    failures_24h: int
    #: Rafales d'échecs sur la période (lot EK) et seuils appliqués
    bursts: list[BurstOut] = []
    burst_rule: dict = {}
    second_factor: SecondFactorPolicy | None = None
    #: Dernière sauvegarde de l'installation et sa copie hors du serveur (E24) ; vide si
    #: l'installation ne les relève pas
    backup: BackupBrief | None = None
    #: Certificat HTTPS relevé chaque jour par le kit (etat/certificat.json) ; vide si absent
    certificate: CertificateBrief | None = None
    #: Fichiers à macros refusés au dépôt (0.2.6, S3), réglage de l'organisation
    macro_files_refused: bool = False


CERTIFICATE_WARN_DAYS = 30


class CertificateBrief(BaseModel):
    mode: str | None = None
    name: str | None = None
    expires_at: datetime | None = None
    days: int | None = None
    #: Moins de 30 jours : l'écran avertit (0.2.3)
    warn: bool = False


class BackupBrief(BaseModel):
    #: Faux : l'hébergement ne relève pas la sauvegarde (l'écran le dit au lieu de se taire)
    tracked: bool = True
    last_at: datetime | None = None
    late: bool = False
    remote_at: datetime | None = None
    #: Relevé fait mais aucune copie hors du serveur : l'écran avertit (0.2.3, A17)
    no_copy: bool = False


def _certificate_brief(settings) -> CertificateBrief | None:
    """Certificat relevé par le kit dans le dossier d'état ; absent ou illisible : rien à montrer.
    Les jours sont recalculés d'après la date d'expiration, le fichier pouvant dater d'hier."""
    import json
    from pathlib import Path

    if not settings.backup_state_dir:
        return None
    try:
        data = json.loads((Path(settings.backup_state_dir) / "certificat.json").read_text("utf-8"))
        expires = datetime.fromisoformat(str(data["expire_le"]).replace("Z", "+00:00"))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    days = (_aware(expires) - now()).days
    return CertificateBrief(
        mode=data.get("mode"),
        name=data.get("nom"),
        expires_at=expires,
        days=days,
        warn=days < CERTIFICATE_WARN_DAYS,
    )


def _backup_brief(settings, tenant=None) -> BackupBrief:
    """Sauvegarde relevée ; sur la démonstration, un état fictif plausible (hier à 3 h, copie hors
    du serveur quarante minutes plus tard) ; ailleurs, `tracked` est faux si rien n'est relevé."""
    from app.platform.platform import backup_state

    state = backup_state(settings)
    if not state.tracked:
        if tenant is not None and tenant.is_demo:
            last = (now() - timedelta(days=1)).replace(hour=3, minute=0, second=0, microsecond=0)
            return BackupBrief(last_at=last, remote_at=last + timedelta(minutes=40))
        return BackupBrief(tracked=False)
    return BackupBrief(
        last_at=state.last_at,
        late=state.late,
        remote_at=state.remote_at,
        no_copy=state.remote_at is None,
    )


def _policy(ctx, settings) -> SecondFactorPolicy:
    from app.identity.second_factor import evaluation, exempt

    ids = admins_of(ctx.session, ctx.tenant.id)
    users = ctx.session.scalars(select(User).where(User.id.in_(ids))).all() if ids else []
    members = ctx.session.scalars(
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.tenant_id == ctx.tenant.id, User.totp_enabled_at.is_(None))
    ).all()
    return SecondFactorPolicy(
        required=bool(ctx.tenant.admin_second_factor),
        admins_without=sorted(u.name for u in users if u.totp_enabled_at is None),
        exempt=exempt(settings, ctx.tenant),
        evaluation=evaluation(settings),
        everyone=ctx.tenant.second_factor_all_since is not None,
        members_without=len(members),
    )


@router.get("/admin/security", response_model=SecurityOut)
def security_view(request: Request, ctx: Ctx, settings: SettingsDep, days: int = 30) -> SecurityOut:
    ctx.require_admin()
    since = now() - timedelta(days=max(1, min(days, RETENTION_DAYS)))
    token = request.cookies.get(COOKIE)
    events = ctx.session.scalars(
        select(LoginEvent)
        .where(LoginEvent.tenant_id == ctx.tenant.id, LoginEvent.created_at >= since)
        .order_by(LoginEvent.created_at.desc())
        .limit(500)
    ).all()
    day_ago = now() - timedelta(days=1)
    return SecurityOut(
        sessions=_sessions(ctx.session, ctx.tenant.id, None, digest(token) if token else None),
        events=[
            {
                "id": str(e.id),
                "kind": e.kind,
                "name": e.name,
                "method": e.method,
                "detail": e.detail,
                "ip": e.ip,
                "user_agent": e.user_agent,
                "created_at": e.created_at,
            }
            for e in events
        ],
        failures_24h=sum(
            1 for e in events if e.kind == "failure" and _aware(e.created_at) >= day_ago
        ),
        bursts=[BurstOut(**b) for b in bursts(events)],
        backup=_backup_brief(settings, ctx.tenant),
        certificate=_certificate_brief(settings),
        burst_rule={
            "minutes": BURST_MINUTES,
            "account": BURST_ACCOUNT,
            "organisation": BURST_ORGANISATION,
        },
        second_factor=_policy(ctx, settings),
        macro_files_refused=bool(ctx.tenant.macro_files_refused),
    )


class MacroFilesIn(BaseModel):
    enabled: bool


@router.put("/admin/security/macro-files", response_model=dict)
def set_macro_files(body: MacroFilesIn, ctx: Ctx) -> dict:
    """Refus des fichiers à macros au dépôt (0.2.6, S3) : désactivé par défaut. Les fichiers déjà
    déposés ne sont pas touchés."""
    ctx.require_admin()
    before = bool(ctx.tenant.macro_files_refused)
    if body.enabled != before:
        ctx.tenant.macro_files_refused = body.enabled
        ctx.log(
            "settings",
            "Fichiers à macros " + ("refusés au dépôt" if body.enabled else "acceptés au dépôt"),
            before={"macro_files_refused": before},
            after={"macro_files_refused": body.enabled},
        )
    return {"macro_files_refused": body.enabled}


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


@router.delete("/admin/sessions/{session_id}", response_model=SecurityOut)
def revoke(session_id: uuid.UUID, request: Request, ctx: Ctx, settings: SettingsDep) -> SecurityOut:
    ctx.require_admin()
    s = ctx.session.get(UserSession, session_id)
    if s is None or s.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session introuvable")
    _close(ctx, request, s, by_admin=True)
    ctx.session.commit()
    return security_view(request, ctx, settings)


@router.post("/admin/people/{membership_id}/sessions/revoke", response_model=SecurityOut)
def revoke_person(
    membership_id: uuid.UUID, request: Request, ctx: Ctx, settings: SettingsDep
) -> SecurityOut:
    """Fermer toutes les sessions d'une personne (départ, appareil perdu)."""
    ctx.require_admin()
    m = ctx.session.get(Membership, membership_id)
    if m is None or m.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Personne introuvable")
    for s in ctx.session.scalars(
        select(UserSession).where(
            UserSession.tenant_id == ctx.tenant.id, UserSession.user_id == m.user_id
        )
    ):
        _close(ctx, request, s, by_admin=True)
    # Départ ou appareil perdu : plus rien chez la source en son nom (1.0.2)
    from app.core.doc_accounts import disconnect_all

    disconnect_all(ctx.session, ctx.tenant.id, m.user_id)
    ctx.session.commit()
    return security_view(request, ctx, settings)


# --- Tâche quotidienne ---


def purge(session) -> dict:
    """Journal au-delà d'un an, sessions expirées, défis des passkeys échus."""
    from app.identity.passkeys import purge_challenges

    old = session.execute(
        delete(LoginEvent).where(LoginEvent.created_at < now() - timedelta(days=RETENTION_DAYS))
    ).rowcount
    expired = session.execute(delete(UserSession).where(UserSession.expires_at < now())).rowcount
    # Journal d'usage de l'API (0.3.2) : un an, comme celui des connexions
    api = session.execute(
        delete(ApiUsage).where(ApiUsage.at < now() - timedelta(days=RETENTION_DAYS))
    ).rowcount
    return {
        "login_events": old or 0,
        "sessions": expired or 0,
        "login_attempts": purge_login_attempts(session),
        "webauthn_challenges": purge_challenges(session),
        "api_usage": api or 0,
    }


# --- En-têtes de sécurité ---


class SecurityHeaders(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        h = response.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "same-origin")
        h.setdefault("Permissions-Policy", "camera=(), geolocation=(), microphone=(self)")
        if request.url.path.startswith("/api/"):
            h.setdefault("Cache-Control", "no-store")
        return response
