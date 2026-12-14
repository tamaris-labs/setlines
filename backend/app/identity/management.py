"""Connexion de gestion (rc.22 « Console », lot CD de #177 ; étude console-plateforme § 2.4).

L'agent de la machine interroge l'instance par `/api/management/*` avec un jeton d'instance
(`Authorization: Management <jeton>`). Ce qu'il peut demander dépend des portées accordées :

- `observer` : version, schéma, santé, nombre d'organisations, antivirus, compteurs
  d'erreurs (0.8.1, `management_errors.py`) ;
- `alerter` : les incidents de l'instance (sauvegarde en retard, antivirus) ;
- `assister` : agrégats d'activité, bandeau de maintenance, retours des utilisateurs (#196,
  rc.23) ; sur la démonstration, l'état des liens personnels (assistant, révocations, modèle) et
  les compteurs de visites par lien (lot CF) ;
- `operer` : inscrire au journal une action que l'agent va lancer sur l'instance (sauvegarde,
  mise à jour, redémarrage, restauration) ; sans cette portée, l'agent la refuse.

Qui accorde : sur une installation de la plateforme (démo, essai : `SETLINE_PLATFORM_ADMINS` ou
`SETLINE_MANAGEMENT_SCOPES` renseignés, ou organisation de démonstration
ou d'essai), la configuration
(`SETLINE_MANAGEMENT_SCOPES`) ; partout ailleurs (kit, client), un administrateur, dans
Réglages › Hébergement, portée par portée, révocable, avec un journal qu'il voit. Par défaut :
rien.

Principes : des agrégats, jamais un contenu (aucune route ne lit un projet, un message, un
fichier), sauf les retours, que leurs auteurs adressent à l'éditeur ; jeton invalide = 401 ;
portée absente = 404, comme une ressource introuvable.
"""

from __future__ import annotations

import hmac
import logging
import secrets
import uuid
from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.auth import Context, Ctx, SettingsDep, SystemSession, aware, digest, now
from app.core.config import Settings
from app.core.refusals import Refusal, conflict, invalid
from app.models import (
    Feedback,
    MaintenanceNotice,
    ManagementEvent,
    ManagementGrant,
    ManagementToken,
    Membership,
    Project,
    Tenant,
    User,
    UserSession,
)
from app.organisation import sample_data
from app.platform import maintenance

router = APIRouter(prefix="/api/management", tags=["management"])
admin_router = APIRouter(prefix="/api/admin/hosting", tags=["management"])

Scope = Literal["observer", "alerter", "assister", "operer"]
SCOPES: tuple[str, ...] = ("observer", "alerter", "assister", "operer")
#: Actions que l'agent inscrit au journal avant de les lancer (portée operer)
ACTIONS = ("sauvegarde", "mise-a-jour", "redemarrer", "restauration")
#: Un appel refusé n'est inscrit qu'une fois par heure et par portée (l'agent repasse)
REQUEST_EVERY = timedelta(hours=1)
DENIED_EVERY = timedelta(hours=1)
#: Durée d'un jeton créé dans Réglages › Hébergement (B-08, rc.25, S-17) : au-delà, l'agent
#: reçoit 401 et l'administrateur en crée un autre. Le jeton de la configuration (.env, propre à
#: la machine et lu par l'agent sur place) n'expire pas : il se retire depuis le même écran.
TOKEN_DAYS = 90
JOURNAL_ROWS = 100
NOT_FOUND = "Introuvable"


def config_scopes(settings: Settings) -> set[str]:
    return {s.strip() for s in settings.management_scopes.split(",") if s.strip() in SCOPES}


def platform_managed(settings: Settings, tenant: Tenant | None = None) -> bool:
    """Installation de la plateforme : c'est la configuration qui accorde, pas une organisation."""
    if settings.platform_admins.strip() or config_scopes(settings):
        return True
    return tenant is not None and bool(tenant.is_demo or tenant.expires_at)


def _event(session, kind: str, scope: str | None = None, detail: str = "", user_id=None) -> None:
    session.add(ManagementEvent(kind=kind, scope=scope, detail=detail[:300], user_id=user_id))


def _grants(session) -> dict[str, ManagementGrant]:
    return {g.scope: g for g in session.scalars(select(ManagementGrant))}


def shared_install(session) -> bool:
    """Plusieurs organisations sur l'installation (#187) : aucune ne décide pour les autres ; les
    portées ne viennent alors que de la configuration du serveur (SETLINE_MANAGEMENT_SCOPES)."""
    return (session.scalar(select(func.count(Tenant.id))) or 0) > 1


def granted(session, settings: Settings) -> set[str]:
    if shared_install(session):
        return config_scopes(settings)
    rows = _grants(session)
    return config_scopes(settings) | {s for s, g in rows.items() if g.state == "granted"}


# --- Côté agent : jeton d'instance ---


class Agent:
    def __init__(self, session, settings: Settings, scopes: set[str]):
        self.session, self.settings, self.scopes = session, settings, scopes

    def need(self, scope: str) -> None:
        if scope in self.scopes:
            return
        last = self.session.scalar(
            select(func.max(ManagementEvent.at)).where(
                ManagementEvent.kind == "denied", ManagementEvent.scope == scope
            )
        )
        if last is None or aware(last) < now() - DENIED_EVERY:
            _event(self.session, "denied", scope, "Appel sans la portée accordée")
            self.session.commit()
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)


def _agent(
    session: SystemSession,
    settings: SettingsDep,
    authorization: Annotated[str | None, Header()] = None,
) -> Agent:
    scheme, _, token = (authorization or "").partition(" ")
    token = token.strip()
    if scheme != "Management" or len(token) < 32:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton de gestion attendu")
    hashed = digest(token)
    valid = (
        bool(settings.management_token)
        and hmac.compare_digest(hashed, digest(settings.management_token))
        and not _config_token_revoked(session, settings)
    )
    if not valid:
        row = session.scalar(
            select(ManagementToken).where(
                ManagementToken.token_hash == hashed, ManagementToken.revoked_at.is_(None)
            )
        )
        if row is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton de gestion inconnu")
        if aware(row.created_at) + timedelta(days=TOKEN_DAYS) < now():
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "Jeton de gestion expiré : créez-en un autre dans Réglages › Hébergement",
            )
        row.last_used_at = now()
        session.commit()
    return Agent(session, settings, granted(session, settings))


AgentDep = Annotated[Agent, Depends(_agent)]


class ConnectionOut(BaseModel):
    scopes: list[str]
    requested: list[str]
    #: platform : portées fixées par la configuration ; organisation : par l'administrateur
    managed_by: Literal["platform", "organisation"]


def _connection(agent: Agent) -> ConnectionOut:
    rows = _grants(agent.session)
    return ConnectionOut(
        scopes=[s for s in SCOPES if s in agent.scopes],
        requested=[s for s in SCOPES if s in rows and rows[s].state == "requested"],
        managed_by="platform"
        if platform_managed(agent.settings) or shared_install(agent.session)
        else "organisation",
    )


@router.get("/connection", response_model=ConnectionOut)
def connection(agent: AgentDep) -> ConnectionOut:
    """Les portées accordées et en attente : toujours lisible avec un jeton valide."""
    return _connection(agent)


class RequestIn(BaseModel):
    scope: Scope
    note: str | None = Field(default=None, max_length=300)


@router.post("/requests", response_model=ConnectionOut)
def request_scope(body: RequestIn, agent: AgentDep) -> ConnectionOut:
    """La console demande une portée ; l'administrateur l'accorde ou la refuse."""
    if platform_managed(agent.settings) or shared_install(agent.session):
        raise conflict("Portées fixées par la configuration de l'installation")
    if body.scope not in agent.scopes:
        rows = _grants(agent.session)
        row = rows.get(body.scope)
        # Une demande par portée et par heure au plus (#187) : le journal de l'administrateur ne
        # se remplit pas, même si l'agent insiste
        if row is not None and row.requested_at and aware(row.requested_at) > now() - REQUEST_EVERY:
            return _connection(agent)
        if row is None:
            row = ManagementGrant(scope=body.scope, state="requested")
            agent.session.add(row)
        if row.state != "requested":
            row.state, row.decided_at, row.decided_by_id = "requested", None, None
        note = (body.note or "").strip() or None
        row.note, row.requested_at = note, now()
        _event(agent.session, "request", body.scope, note or "Demande de la console")
        agent.session.commit()
    return _connection(agent)


class StatusOut(BaseModel):
    version: str
    build: str
    schema_version: str | None
    database: Literal["ok", "erreur"]
    organisations: int
    suspended: int
    people: int
    antivirus: str | None = None
    antivirus_up_to_date: bool | None = None
    #: Réglages de l'installation (0.1.1) : aucun secret, seulement ce qui est en place
    production: bool | None = None
    mail: Literal["smtp", "journal"] | None = None
    assistant: str | None = None


@router.get("/status", response_model=StatusOut)
def instance_status(agent: AgentDep) -> StatusOut:
    agent.need("observer")
    from sqlalchemy import text

    from app.core.version import BUILD, VERSION
    from app.platform.platform import _antivirus_view

    session = agent.session
    try:
        revision = session.scalar(text("SELECT version_num FROM alembic_version"))
        database = "ok"
    except Exception:  # base de test sans Alembic
        session.rollback()
        revision, database = None, "ok"
    tenants = session.scalars(select(Tenant)).all()
    av = _antivirus_view(session, agent.settings)
    return StatusOut(
        version=VERSION,
        build=BUILD,
        schema_version=revision,
        database=database,
        organisations=len(tenants),
        suspended=sum(1 for t in tenants if t.suspended_at),
        people=session.scalar(select(func.count(func.distinct(Membership.user_id)))) or 0,
        antivirus=av.state if av.managed else None,
        antivirus_up_to_date=av.up_to_date if av.managed else None,
        production=agent.settings.env == "production",
        mail="smtp" if agent.settings.smtp_host else "journal",
        assistant=agent.settings.ai_provider if agent.settings.ai_provider != "none" else None,
    )


class AlertOut(BaseModel):
    key: str
    message: str
    level: Literal["swell", "rough"]


def alerts_of(backups, antivirus) -> list[AlertOut]:
    """Module pur : incidents de l'instance, par clé stable, à partir des vues de la console."""
    out: list[AlertOut] = []
    if backups is not None and backups.tracked and backups.late:
        out.append(AlertOut(key="sauvegarde", message="Aucune sauvegarde récente", level="rough"))
    if antivirus is not None and antivirus.managed:
        if antivirus.organisations_enabled and antivirus.state not in ("marche", "demarrage"):
            out.append(
                AlertOut(
                    key="antivirus",
                    message="Antivirus demandé par une organisation mais arrêté",
                    level="rough",
                )
            )
        elif antivirus.up_to_date is False:
            out.append(
                AlertOut(
                    key="antivirus:signatures",
                    message="Signatures de l'antivirus à recharger",
                    level="swell",
                )
            )
    return out


@router.get("/alerts", response_model=list[AlertOut])
def instance_alerts(agent: AgentDep) -> list[AlertOut]:
    agent.need("alerter")
    from app.platform.platform import _antivirus_view, backups

    return alerts_of(
        backups(None, agent.settings),  # type: ignore[arg-type]
        _antivirus_view(agent.session, agent.settings),
    )


class ActivityOut(BaseModel):
    organisations: int
    people: int
    #: Personnes qui ont ouvert une session dans les 7 derniers jours
    active_people_7d: int
    projects: int
    open_feedback: int


@router.get("/activity", response_model=ActivityOut)
def instance_activity(agent: AgentDep) -> ActivityOut:
    """Agrégats d'activité de toute l'instance : des nombres, jamais un nom ni un contenu."""
    agent.need("assister")
    session = agent.session
    since = now() - timedelta(days=7)
    return ActivityOut(
        organisations=session.scalar(select(func.count()).select_from(Tenant)) or 0,
        people=session.scalar(select(func.count(func.distinct(Membership.user_id)))) or 0,
        active_people_7d=session.scalar(
            select(func.count(func.distinct(UserSession.user_id))).where(
                UserSession.created_at >= since
            )
        )
        or 0,
        projects=session.scalar(select(func.count()).select_from(Project)) or 0,
        open_feedback=session.scalar(
            select(func.count())
            .select_from(Feedback)
            .where(Feedback.status.not_in(["done", "rejected"]))
        )
        or 0,
    )


class NoticeIn(BaseModel):
    message: str = Field(min_length=5, max_length=300)
    message_en: str | None = Field(default=None, max_length=300)
    starts_at: datetime
    ends_at: datetime


@router.post("/notice", response_model=list[maintenance.NoticeOut], status_code=201)
def set_notice(body: NoticeIn, agent: AgentDep) -> list[maintenance.NoticeOut]:
    """Bandeau de maintenance posé par la console (mêmes règles que la console actuelle)."""
    agent.need("assister")
    starts, ends = aware(body.starts_at), aware(body.ends_at)
    if ends <= starts or ends <= now() or ends - starts > maintenance.MAX_DURATION:
        raise invalid("Dates du bandeau invalides (14 jours au plus)")
    message = body.message.strip()
    agent.session.add(
        MaintenanceNotice(
            message=message,
            message_en=(body.message_en or "").strip() or None,
            starts_at=starts,
            ends_at=ends,
            author="Console Setlines",
        )
    )
    _event(agent.session, "notice", "assister", f"Bandeau posé : {message[:200]}")
    agent.session.commit()
    return maintenance.current(agent.session)


@router.delete("/notice/{notice_id}", response_model=list[maintenance.NoticeOut])
def clear_notice(notice_id: uuid.UUID, agent: AgentDep) -> list[maintenance.NoticeOut]:
    agent.need("assister")
    notice = agent.session.get(MaintenanceNotice, notice_id)
    if notice is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    _event(agent.session, "notice", "assister", f"Bandeau retiré : {notice.message[:200]}")
    agent.session.delete(notice)
    agent.session.commit()
    return maintenance.current(agent.session)


# --- Démonstration sur demande, pilotée depuis la console (lot CF) ---


class DemoStateIn(BaseModel):
    ai: bool = True
    revoked: list[str] = Field(default_factory=list, max_length=5000)
    #: Modèle de l'assistant (#199), dans la liste fermée `demo_access.DEMO_MODELS` ; absent :
    #: celui de la configuration (SETLINE_AI_MODEL)
    model: str | None = Field(default=None, max_length=60)


class DemoStateOut(BaseModel):
    ai: bool
    revoked: int
    model: str | None = None


@router.put("/demo-state", response_model=DemoStateOut)
def set_demo_state(body: DemoStateIn, agent: AgentDep) -> DemoStateOut:
    """La console remplace l'état des liens personnels (interrupteur de l'assistant, liens
    révoqués) ; la démonstration l'écrit dans son propre fichier d'état, qu'elle lit déjà."""
    from app.identity import demo_access

    agent.need("assister")
    if not agent.settings.demo_state_file:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    if body.model is not None and body.model not in demo_access.DEMO_MODELS:
        raise invalid("Modèle hors de la liste de la démonstration")
    revoked = sorted({str(r)[:40] for r in body.revoked if str(r).strip()})
    try:
        demo_access.write_state(agent.settings, body.ai, revoked, model=body.model)
    except OSError as error:  # le chemin et le motif au journal du serveur, pas dans la réponse
        logging.getLogger("setline").warning("État de la démonstration non écrit : %s", error)
        raise Refusal(503, "management.state_not_written", "État non écrit") from error
    _event(
        agent.session,
        "demo-state",
        "assister",
        f"État de la démonstration : assistant "
        f"{'ouvert' if body.ai else 'coupé'}, {len(revoked)} lien(s) révoqué(s), modèle "
        f"{body.model or 'de la configuration'}",
    )
    agent.session.commit()
    return DemoStateOut(ai=body.ai, revoked=len(revoked), model=body.model)


class VisitDayOut(BaseModel):
    link_id: str
    day: date
    profile: str
    count: int
    first_at: datetime
    last_at: datetime


@router.get("/demo-visits", response_model=list[VisitDayOut])
def demo_visits(agent: AgentDep) -> list[VisitDayOut]:
    """Compteurs de visites par lien personnel, jour et profil depuis la dernière remise à zéro
    (table `demo_visit`) : des nombres et des identifiants de lien, aucun nom."""
    from app.models import DemoVisit

    agent.need("assister")
    rows = agent.session.scalars(
        select(DemoVisit).order_by(DemoVisit.day, DemoVisit.link_id, DemoVisit.profile)
    ).all()
    return [
        VisitDayOut(
            link_id=r.link_id,
            day=r.day,
            profile=r.profile,
            count=r.count,
            first_at=aware(r.first_at),
            last_at=aware(r.last_at),
        )
        for r in rows[-5000:]
    ]


#: Retours remis à la console : ceux des 30 derniers jours, 200 au plus (la console les garde)
FEEDBACK_DAYS = 30
FEEDBACK_ROWS = 200


class FeedbackItemOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    kind: str
    status: str
    title: str
    message: str
    page: str | None
    author: str | None
    organisation: str
    #: Lien personnel de démonstration de la session qui a écrit le retour (#196)
    link_id: str | None
    #: Ce que l'application joint déjà au retour : style, navigateur, version
    context: dict


@router.get("/feedback", response_model=list[FeedbackItemOut])
def instance_feedback(agent: AgentDep) -> list[FeedbackItemOut]:
    """Retours des utilisateurs de l'instance (#196) : la console les garde, au-delà de la remise à
    zéro de la démonstration, et les rattache au prospect par le lien personnel. Le texte est
    celui que la personne a adressé à l'éditeur ; rien d'autre de l'organisation n'est lu."""
    from app.collaboration.feedback import CONTEXT_KEYS

    agent.need("assister")
    rows = agent.session.execute(
        select(Feedback, Tenant.name)
        .join(Tenant, Tenant.id == Feedback.tenant_id)
        .where(Feedback.created_at >= now() - timedelta(days=FEEDBACK_DAYS))
        .order_by(Feedback.created_at.desc())
        .limit(FEEDBACK_ROWS)
    ).all()
    return [
        FeedbackItemOut(
            id=f.id,
            created_at=aware(f.created_at),
            kind=str(f.kind),
            status=str(f.status),
            title=f.title,
            message=f.message,
            page=f.page,
            author=f.author,
            organisation=name,
            link_id=f.link_id,
            context={k: v for k, v in (f.context or {}).items() if k in CONTEXT_KEYS},
        )
        for f, name in rows
    ]


class TrialIn(BaseModel):
    """Essai ouvert pour un prospect depuis la Console Setlines (rc.23)."""

    name: str = Field(min_length=2, max_length=200)
    admin_email: str = Field(min_length=3, max_length=254)
    admin_name: str = Field(min_length=2, max_length=120)
    days: int = Field(default=30, ge=1, le=90)
    #: Les jeux que l'instance sait charger, ceux que propose la console (0.9.4)
    dataset: sample_data.DatasetName | None = None


class TrialOut(BaseModel):
    tenant_id: uuid.UUID
    name: str
    expires_at: datetime | None
    #: Le lien de première connexion est parti par courriel ; sinon l'administrateur en demande
    #: un depuis la page de connexion (le lien ne quitte jamais l'instance)
    mailed: bool


@router.post("/trials", response_model=TrialOut, status_code=201)
def open_trial(body: TrialIn, agent: AgentDep, request: Request) -> TrialOut:
    """Ouvre une organisation d'essai, limitée dans le temps, et son administrateur (portée
    assister). Sur une installation de la plateforme seulement : une instance de client ne crée
    jamais d'organisation à la demande de la console."""
    from app.platform.platform import TenantIn, open_organisation

    agent.need("assister")
    if not platform_managed(agent.settings):
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    tenant, _link, mailed = open_organisation(
        agent.session,
        agent.settings,
        request,
        "Console Setlines",
        TenantIn(
            name=body.name,
            admin_email=body.admin_email,
            admin_name=body.admin_name,
            dataset=body.dataset,
            days=body.days,
        ),
    )
    _event(agent.session, "trial", "assister", f"Essai ouvert : {tenant.name} ({body.days} jours)")
    agent.session.commit()
    return TrialOut(
        tenant_id=tenant.id,
        name=tenant.name,
        expires_at=aware(tenant.expires_at) if tenant.expires_at else None,
        mailed=mailed,
    )


class ActionIn(BaseModel):
    name: Literal["sauvegarde", "mise-a-jour", "redemarrer", "restauration"]
    detail: str | None = Field(default=None, max_length=200)


@router.post("/actions", status_code=status.HTTP_204_NO_CONTENT)
def note_action(body: ActionIn, agent: AgentDep) -> None:
    """L'agent annonce une action avant de la lancer : elle entre au journal de l'instance.
    Sans la portée operer : 404, et l'agent ne lance rien."""
    agent.need("operer")
    detail = f"Action de la console : {body.name}"
    if body.detail:
        detail += f" ({body.detail.strip()})"
    _event(agent.session, "action", "operer", detail)
    agent.session.commit()


# --- Côté administrateur : Réglages › Hébergement ---


SCOPE_LABELS = {
    "observer": "Version, santé, nombre d'organisations, antivirus",
    "alerter": "Recevoir les alertes de l'instance (sauvegarde, antivirus)",
    "assister": "Agrégats d'activité, retours des utilisateurs, bandeau de maintenance",
    "operer": "Sauvegarde, mise à jour, redémarrage, restauration",
}


class GrantOut(BaseModel):
    scope: str
    description: str
    #: none, requested, granted, refused, revoked ; config : accordée par la configuration
    state: str
    note: str | None = None
    requested_at: datetime | None = None
    decided_at: datetime | None = None
    decided_by: str | None = None


class TokenOut(BaseModel):
    active: bool
    created_at: datetime | None = None
    created_by: str | None = None
    last_used_at: datetime | None = None
    #: Fin de validité d'un jeton créé à l'écran (B-08, rc.25)
    expires_at: datetime | None = None
    #: Un jeton fixé par la configuration de l'installation est aussi accepté
    from_config: bool = False


class EventOut(BaseModel):
    at: datetime
    kind: str
    scope: str | None
    detail: str
    by: str | None = None


class HostingOut(BaseModel):
    token: TokenOut
    scopes: list[GrantOut]
    journal: list[EventOut]


def _admin(ctx: Ctx, settings: SettingsDep, session: SystemSession) -> Context:
    ctx.require_admin()
    if platform_managed(settings, ctx.tenant) or shared_install(session):
        # Organisation hébergée par la plateforme : l'installation n'est pas la sienne
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return ctx


AdminDep = Annotated[Context, Depends(_admin)]


def _names(session, ids) -> dict:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {u.id: u.name for u in session.scalars(select(User).where(User.id.in_(ids)))}


def _config_token_revoked(session, settings: Settings) -> bool:
    """Le jeton écrit dans la configuration (.env) se retire aussi depuis Réglages › Hébergement :
    son empreinte est alors gardée, révoquée (revue de sécurité du lot CI, M3)."""
    if not settings.management_token:
        return False
    return (
        session.scalar(
            select(ManagementToken.id).where(
                ManagementToken.token_hash == digest(settings.management_token),
                ManagementToken.revoked_at.is_not(None),
            )
        )
        is not None
    )


def _revoke_config_token(session, settings: Settings, moment, user_id) -> bool:
    """Retire le jeton de la configuration : son empreinte entre en base, révoquée (revue M3)."""
    if not settings.management_token or _config_token_revoked(session, settings):
        return False
    hashed = digest(settings.management_token)
    row = session.scalar(select(ManagementToken).where(ManagementToken.token_hash == hashed))
    if row is None:
        session.add(ManagementToken(token_hash=hashed, revoked_at=moment, created_by_id=user_id))
    else:
        row.revoked_at = moment
    return True


def _active_token(session) -> ManagementToken | None:
    return session.scalar(
        select(ManagementToken)
        .where(ManagementToken.revoked_at.is_(None))
        .order_by(ManagementToken.created_at.desc())
    )


def hosting_view(session, settings: Settings) -> HostingOut:
    token = _active_token(session)
    rows = _grants(session)
    events = session.scalars(
        select(ManagementEvent).order_by(ManagementEvent.at.desc()).limit(JOURNAL_ROWS)
    ).all()
    names = _names(
        session,
        [token.created_by_id if token else None]
        + [g.decided_by_id for g in rows.values()]
        + [e.user_id for e in events],
    )
    fixed = config_scopes(settings)
    scopes = []
    for scope in SCOPES:
        g = rows.get(scope)
        state = "config" if scope in fixed else (g.state if g else "none")
        scopes.append(
            GrantOut(
                scope=scope,
                description=SCOPE_LABELS[scope],
                state=state,
                note=g.note if g else None,
                requested_at=aware(g.requested_at) if g and g.requested_at else None,
                decided_at=aware(g.decided_at) if g and g.decided_at else None,
                decided_by=names.get(g.decided_by_id, "Personne retirée")
                if g and g.decided_by_id
                else None,
            )
        )
    config_active = bool(settings.management_token) and not _config_token_revoked(session, settings)
    return HostingOut(
        token=TokenOut(
            active=token is not None or config_active,
            created_at=aware(token.created_at) if token else None,
            created_by=names.get(token.created_by_id) if token else None,
            last_used_at=aware(token.last_used_at) if token and token.last_used_at else None,
            expires_at=aware(token.created_at) + timedelta(days=TOKEN_DAYS) if token else None,
            from_config=config_active,
        ),
        scopes=scopes,
        journal=[
            EventOut(
                at=aware(e.at),
                kind=e.kind,
                scope=e.scope,
                detail=e.detail,
                by=names.get(e.user_id, "Personne retirée") if e.user_id else None,
            )
            for e in events
        ],
    )


@admin_router.get("", response_model=HostingOut | None)
def hosting(ctx: Ctx, session: SystemSession, settings: SettingsDep) -> HostingOut | None:
    """L'onglet Hébergement : rien (null) pour une organisation hébergée par la plateforme,
    plutôt qu'un 404 que Réglages relevait à chaque ouverture (R6, 0.2.1). Les actions gardent
    leur 404."""
    ctx.require_admin()
    if platform_managed(settings, ctx.tenant) or shared_install(session):
        return None
    return hosting_view(session, settings)


class NewTokenOut(BaseModel):
    #: Montré une seule fois : à donner à l'agent de la machine
    token: str
    hosting: HostingOut


@admin_router.post("/token", response_model=NewTokenOut, status_code=201)
def create_token(ctx: AdminDep, session: SystemSession, settings: SettingsDep) -> NewTokenOut:
    """Crée le jeton de l'instance ; l'ancien, s'il existe, cesse aussitôt de valoir."""
    moment = now()
    for row in session.scalars(select(ManagementToken).where(ManagementToken.revoked_at.is_(None))):
        row.revoked_at = moment
    _revoke_config_token(session, settings, moment, ctx.user.id)
    token = secrets.token_urlsafe(32)
    session.add(ManagementToken(token_hash=digest(token), created_by_id=ctx.user.id))
    _event(session, "token", None, "Jeton de gestion créé", ctx.user.id)
    session.commit()
    return NewTokenOut(token=token, hosting=hosting_view(session, settings))


@admin_router.post("/token/revoke", response_model=HostingOut)
def revoke_token(ctx: AdminDep, session: SystemSession, settings: SettingsDep) -> HostingOut:
    moment, any_row = now(), False
    for row in session.scalars(select(ManagementToken).where(ManagementToken.revoked_at.is_(None))):
        row.revoked_at, any_row = moment, True
    if _revoke_config_token(session, settings, moment, ctx.user.id):
        any_row = True
    if any_row:
        _event(session, "token_revoked", None, "Jeton de gestion retiré", ctx.user.id)
        session.commit()
    return hosting_view(session, settings)


class DecisionIn(BaseModel):
    decision: Literal["grant", "refuse", "revoke"]


DECISION_STATE = {"grant": "granted", "refuse": "refused", "revoke": "revoked"}
DECISION_TEXT = {
    "grant": "Portée accordée",
    "refuse": "Demande refusée",
    "revoke": "Portée retirée",
}


@admin_router.post("/scopes/{scope}", response_model=HostingOut)
def decide(
    scope: Scope, body: DecisionIn, ctx: AdminDep, session: SystemSession, settings: SettingsDep
) -> HostingOut:
    """Accorder (même sans demande), refuser une demande, retirer une portée accordée."""
    row = _grants(session).get(scope)
    current = row.state if row else "none"
    allowed = {
        "grant": {"none", "requested", "refused", "revoked"},
        "refuse": {"requested"},
        "revoke": {"granted"},
    }[body.decision]
    if current not in allowed:
        raise HTTPException(status.HTTP_409_CONFLICT, "Décision sans effet sur cette portée")
    if row is None:
        row = ManagementGrant(scope=scope, state="none")
        session.add(row)
    row.state, row.decided_at, row.decided_by_id = DECISION_STATE[body.decision], now(), ctx.user.id
    _event(session, body.decision, scope, DECISION_TEXT[body.decision], ctx.user.id)
    session.commit()
    return hosting_view(session, settings)
