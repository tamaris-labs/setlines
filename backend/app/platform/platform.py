"""Console de la plateforme : l'opérateur crée, suspend et supprime les organisations hébergées.

L'opérateur est désigné par la configuration (SETLINE_PLATFORM_ADMINS), jamais par une donnée
qu'une organisation pourrait modifier. Il ne lit pas le contenu des organisations : la console
ne montre que leur nom, leur administration et des compteurs. Une installation propre à une
seule organisation laisse la liste vide et n'expose pas la console.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import uuid
from datetime import date, datetime, timedelta
from email.utils import parseaddr
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from app.core.auth import SystemSession, aware, digest, login_link, now, send_mail
from app.core.config import Settings, get_settings
from app.core.i18n import lang_of, t
from app.core.refusals import Refusal, conflict
from app.models import (
    AccountType,
    AiSettings,
    AiUsage,
    Attachment,
    Feedback,
    FeedbackStatus,
    LoginEvent,
    MaintenanceNotice,
    Membership,
    Project,
    RoadmapItem,
    Role,
    RoleAssignment,
    Scope,
    SecurityNote,
    Tenant,
    User,
    UserSession,
)
from app.organisation import modules, sample_data
from app.organisation.modules import SIZE_LABEL, default_preset, hidden_of, preset_of
from app.platform import maintenance

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/platform")
SettingsDep = Annotated[Settings, Depends(get_settings)]


def platform_admins(settings: Settings) -> set[str]:
    return {e.strip().lower() for e in settings.platform_admins.split(",") if e.strip()}


def is_platform_admin(settings: Settings, email: str | None) -> bool:
    return bool(email) and email.strip().lower() in platform_admins(settings)


def platform_auditors(settings: Settings) -> set[str]:
    return {e.strip().lower() for e in settings.platform_auditors.split(",") if e.strip()}


def is_platform_auditor(settings: Settings, email: str | None) -> bool:
    """Auditeur de la console (lot AU3) : lit tout ce que lit un opérateur, ne change rien."""
    clean = (email or "").strip().lower()
    return (
        bool(clean)
        and clean in platform_auditors(settings)
        and clean not in platform_admins(settings)
    )


#: Facteurs forts qui ouvrent la console, à l'opérateur comme à l'auditeur (B-01, rc.25, #208) :
#: application d'authentification, code de secours ou passkey (vérification de la personne
#: exigée, 0.7.0). Jamais « pending » (session d'attente du second facteur), ni un lien seul.
AUDIT_FACTORS = {"totp", "recovery", "passkey"}
READ_ONLY = "Console en lecture seule pour l'audit"


class Operator(BaseModel):
    user_id: uuid.UUID
    name: str
    email: str
    #: Auditeur : lecture seule
    read_only: bool = False


def current_operator(
    request: Request,
    session: SystemSession,
    settings: SettingsDep,
    setline_session: Annotated[str | None, Cookie()] = None,
) -> Operator:
    """Session ouverte et adresse inscrite parmi les opérateurs. Sinon : introuvable.

    La session n'est pas restreinte à une organisation (RLS en accès système) : la console
    travaille sur la liste des organisations elle-même.
    """
    if not (platform_admins(settings) or platform_auditors(settings)) or not setline_session:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Introuvable")
    row = session.scalar(
        select(UserSession).where(UserSession.token_hash == digest(setline_session))
    )
    user = session.get(User, row.user_id) if row and aware(row.expires_at) >= now() else None
    demo = row is not None and (
        row.method == "démonstration"
        or bool(session.scalar(select(Tenant.is_demo).where(Tenant.id == row.tenant_id)))
    )
    # La console n'existe pas depuis la démonstration client, même pour un opérateur
    # Session passée par le second facteur, avant toute autre branche (B-01, rc.25, #208) : la
    # session « pending » d'un lien de connexion n'ouvre pas la console, même à un opérateur
    if user is None or demo or row.factor not in AUDIT_FACTORS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Introuvable")
    if is_platform_admin(settings, user.email):
        return Operator(user_id=user.id, name=user.name, email=user.email)
    # Auditeur (lot AU3) : lecture seule
    if not is_platform_auditor(settings, user.email):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Introuvable")
    if request.method not in ("GET", "HEAD"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, READ_ONLY)
    return Operator(user_id=user.id, name=user.name, email=user.email, read_only=True)


Op = Annotated[Operator, Depends(current_operator)]


class TenantOut(BaseModel):
    id: uuid.UUID
    name: str
    sector: str
    created_at: datetime | None
    suspended_at: datetime | None
    suspended_reason: str | None
    admins: list[str]
    members: int
    projects: int
    last_activity: datetime | None
    #: Préréglage des fonctions : equipe, structure, portefeuille ou personnalise
    preset: str = "portefeuille"
    #: Quotas et démonstration de prospect (lot CK)
    storage_mb: float = 0
    max_members: int | None = None
    max_storage_mb: int | None = None
    expires_at: datetime | None = None
    is_demo: bool = False
    #: Organisation d'essai (0.2.6) : jeux d'exemple chargeables et remise à zéro par son
    #: administrateur, indépendamment de la date de fin
    is_trial: bool = False
    #: Assistant sur 30 jours : des compteurs, jamais les questions
    ai_questions: int = 0
    ai_tokens: int = 0
    #: Limite mensuelle sur l'IA de la plateforme ; l'organisation a-t-elle ses propres réglages ?
    ai_monthly_questions: int | None = None
    ai_own_settings: bool = False
    #: Jeu d'exemple chargé ; « can_load » : l'organisation est vide, un jeu peut s'y charger
    sample_dataset: str | None = None
    can_load: bool = False


def _out(session, tenant: Tenant) -> TenantOut:
    t = tenant.id
    questions, tokens = session.execute(
        select(
            func.coalesce(func.sum(AiUsage.questions), 0),
            func.coalesce(func.sum(AiUsage.input_tokens + AiUsage.output_tokens), 0),
        ).where(
            AiUsage.tenant_id == t,
            AiUsage.day >= date.today() - timedelta(days=30),
            # Les lignes « @testeur » ne servent qu'à la limite de la démonstration
            ~AiUsage.expert.startswith("@"),
        )
    ).one()
    admins = session.scalars(
        select(User.email)
        .join(RoleAssignment, RoleAssignment.user_id == User.id)
        .where(
            RoleAssignment.tenant_id == t,
            RoleAssignment.scope == Scope.tenant,
            RoleAssignment.role == Role.admin,
        )
        .order_by(User.email)
    ).all()
    return TenantOut(
        id=t,
        name=tenant.name,
        sector=tenant.sector,
        created_at=tenant.created_at,
        suspended_at=tenant.suspended_at,
        suspended_reason=tenant.suspended_reason,
        admins=list(admins),
        members=session.scalar(select(func.count()).where(Membership.tenant_id == t)) or 0,
        projects=session.scalar(select(func.count()).where(Project.tenant_id == t)) or 0,
        preset=preset_of(hidden_of(tenant)),
        storage_mb=storage_mb(session, t),
        max_members=tenant.max_members,
        max_storage_mb=tenant.max_storage_mb,
        expires_at=tenant.expires_at,
        is_demo=tenant.is_demo,
        is_trial=bool(tenant.is_trial),
        ai_questions=questions,
        ai_tokens=tokens,
        ai_monthly_questions=tenant.ai_monthly_questions,
        ai_own_settings=session.scalar(select(AiSettings.id).where(AiSettings.tenant_id == t))
        is not None,
        sample_dataset=tenant.sample_dataset,
        can_load=not tenant.is_demo and sample_data.is_empty(session, tenant),
        last_activity=session.scalar(
            select(func.max(UserSession.last_seen_at)).where(UserSession.tenant_id == t)
        ),
    )


def _tenant(session, tenant_id: uuid.UUID) -> Tenant:
    tenant = session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organisation introuvable")
    return tenant


def _journal(session, request, op: Operator | str, tenant_id, detail: str) -> None:
    """La console écrit au journal de l'organisation concernée : elle sait qui l'a modifiée.
    `op` : l'opérateur de la console de l'essai, ou un nom (« Console Setlines », rc.23)."""
    from app.identity.security import client_of

    ip, agent = client_of(request)
    who = op if isinstance(op, str) else op.name
    session.add(
        LoginEvent(
            tenant_id=tenant_id,
            user_id=None,
            name=f"{who} (plateforme)",
            kind="platform",
            method="plateforme",
            detail=detail[:200],
            ip=ip,
            user_agent=agent,
        )
    )


@router.get("/tenants", response_model=list[TenantOut])
def list_tenants(op: Op, session: SystemSession) -> list[TenantOut]:
    tenants = session.scalars(select(Tenant).order_by(Tenant.name)).all()
    return [_out(session, t) for t in tenants]


class TenantIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    sector: Literal["public", "private"] = "public"
    admin_email: str = Field(min_length=3, max_length=254)
    admin_name: str = Field(min_length=2, max_length=120)
    admin_title: str | None = Field(default=None, max_length=120)
    #: Fonctions au départ (lot V), changées ensuite ; vide : selon le secteur (0.3.1)
    preset: Literal["equipe", "structure", "portefeuille"] | None = None
    headcount: int | None = Field(default=None, ge=1, le=1_000_000)  # taille proposée (P1)
    #: Démonstration pour un prospect (lot CK) : jeu d'exemple, accès limité dans le temps
    sample: bool = False
    #: Le jeu d'exemple à charger ; « sample » seul vaut le service numérique
    dataset: sample_data.DatasetName | None = None
    days: int | None = Field(default=None, ge=1, le=180)
    #: Organisation d'essai (0.2.6), même sans date de fin
    trial: bool = False


class CreatedOut(BaseModel):
    tenant: TenantOut
    #: Lien de première connexion, montré à l'opérateur si aucun courriel n'a pu partir
    link: str | None = None
    mailed: bool


@router.post("/tenants", response_model=CreatedOut, status_code=status.HTTP_201_CREATED)
def create_tenant(
    body: TenantIn, request: Request, op: Op, session: SystemSession, settings: SettingsDep
) -> CreatedOut:
    """Nouvelle organisation et son premier administrateur, qui reçoit son lien de connexion."""
    tenant, link, mailed = open_organisation(session, settings, request, op, body)
    logger.info("Plateforme : %s crée l'organisation %s", op.email, tenant.name)
    return CreatedOut(tenant=_out(session, tenant), link=None if mailed else link, mailed=mailed)


def open_organisation(
    session, settings: Settings, request, op: Operator | str, body: TenantIn
) -> tuple[Tenant, str, bool]:
    """Crée l'organisation et son administrateur, et lui envoie son lien de connexion ; rend
    l'organisation, le lien et s'il est parti. Sert à la console de l'essai et, depuis la rc.23,
    à la Console Setlines (essai ouvert pour un prospect, `/api/management/trials`)."""
    email = body.admin_email.strip().lower()
    if "@" not in email:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Adresse électronique invalide")
    name = body.name.strip()
    if session.scalar(select(Tenant).where(func.lower(Tenant.name) == name.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Une organisation porte déjà ce nom")
    user = session.scalar(select(User).where(func.lower(User.email) == email))
    if user is not None and session.scalar(select(Membership).where(Membership.user_id == user.id)):
        # Une personne n'appartient qu'à une organisation : on ne la détache pas en silence
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cette adresse est déjà rattachée à une autre organisation",
        )
    dataset = body.dataset or ("service" if body.sample else None)
    preset = body.preset or default_preset(body.sector, body.headcount)
    hidden = modules.initial_hidden(preset)
    tenant = Tenant(name=name, sector=body.sector, hidden_modules=hidden, size=preset)
    session.add(tenant)
    session.flush()
    if dataset:
        sample_data.load(session, tenant, dataset)
    else:
        from app.organisation.setup import first_portfolio

        first_portfolio(session, tenant)
    if body.days:
        tenant.expires_at = now() + timedelta(days=body.days)
    tenant.is_trial = body.trial
    session.flush()
    if user is None:
        user = User(email=email, name=body.admin_name.strip(), title=body.admin_title)
        session.add(user)
        session.flush()
    session.add(Membership(tenant_id=tenant.id, user_id=user.id, account_type=AccountType.member))
    session.add(
        RoleAssignment(tenant_id=tenant.id, user_id=user.id, scope=Scope.tenant, role=Role.admin)
    )
    _journal(
        session,
        request,
        op,
        tenant.id,
        f"Organisation créée (taille {SIZE_LABEL.get(preset, preset)}"
        + (f", jeu d'exemple {dataset}" if dataset else "")
        + (f", jusqu'au {tenant.expires_at.date():%d/%m/%Y}" if tenant.expires_at else "")
        + (", organisation d'essai" if body.trial else "")
        + f"), administration : {email}",
    )
    link = login_link(session, settings, user)
    session.commit()
    try:
        lang = lang_of(user)
        body = t(
            lang,
            "Bonjour {name},\n\nL'espace « {organisation} » vous attend sur Setlines. "
            "Vous en êtes l'administrateur.\n\nPour vous connecter (lien valable "
            "{minutes} minutes, une seule fois) :\n\n{link}\n\n"
            "Ensuite, demandez un nouveau lien depuis la page de connexion avec votre adresse.",
            name=user.name,
            organisation=tenant.name,
            minutes=settings.login_link_minutes,
            link=link,
        )
        # A8 (0.2.5) : sans quoi les liens suivants risquent les courriels indésirables
        sender = parseaddr(settings.smtp_from)[1]
        if sender:
            body += t(
                lang,
                "\n\nLes liens de connexion partent de l'adresse {sender} : ajoutez-la à "
                "vos expéditeurs autorisés, pour qu'ils n'arrivent pas dans les courriels "
                "indésirables.",
                sender=sender,
            )
        if tenant.expires_at and lang == "fr":
            # Essai (organisation à échéance) : la présentation filmée, en français seulement
            body += f"\n\nPour un premier aperçu, la présentation filmée (8 minutes) : {VIDEO}"
        mailed = send_mail(settings, email, t(lang, "Votre espace Setlines est prêt"), body)
    except OSError as error:  # serveur de courriel injoignable : l'opérateur transmet le lien
        logger.warning("Courriel de bienvenue non envoyé à %s : %s", email, error)
        mailed = False
    return tenant, link, mailed


class SuspendIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


@router.post("/tenants/{tenant_id}/suspend", response_model=TenantOut)
def suspend(
    tenant_id: uuid.UUID, body: SuspendIn, request: Request, op: Op, session: SystemSession
) -> TenantOut:
    """Plus aucune connexion ; les sessions ouvertes sont fermées ; les données restent."""
    tenant = _tenant(session, tenant_id)
    if tenant.suspended_at is None:
        tenant.suspended_at = now()
        tenant.suspended_reason = body.reason.strip()
        session.execute(delete(UserSession).where(UserSession.tenant_id == tenant.id))
        _journal(session, request, op, tenant.id, f"Organisation suspendue : {body.reason}")
        session.commit()
    return _out(session, tenant)


@router.post("/tenants/{tenant_id}/resume", response_model=TenantOut)
def resume(tenant_id: uuid.UUID, request: Request, op: Op, session: SystemSession) -> TenantOut:
    tenant = _tenant(session, tenant_id)
    if tenant.suspended_at is not None:
        tenant.suspended_at = None
        tenant.suspended_reason = None
        _journal(session, request, op, tenant.id, "Organisation réactivée")
        session.commit()
    return _out(session, tenant)


class DeleteIn(BaseModel):
    #: Le nom exact de l'organisation, retapé : on ne supprime pas par erreur
    confirm_name: str


@router.post("/tenants/{tenant_id}/delete", status_code=status.HTTP_204_NO_CONTENT)
def delete_tenant(
    tenant_id: uuid.UUID, body: DeleteIn, op: Op, session: SystemSession, settings: SettingsDep
) -> None:
    """Suppression définitive : données, fichiers déposés, et comptes qui n'existaient que là.

    Seule une organisation suspendue peut être supprimée, après son export (réversibilité).
    """
    tenant = _tenant(session, tenant_id)
    if tenant.suspended_at is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Suspendez d'abord l'organisation, puis exportez ses données"
        )
    if body.confirm_name.strip() != tenant.name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Le nom ne correspond pas")
    users = set(
        session.scalars(select(Membership.user_id).where(Membership.tenant_id == tenant_id))
    )
    name = tenant.name
    session.execute(delete(Tenant).where(Tenant.id == tenant_id))  # le reste suit (CASCADE)
    session.flush()
    for user_id in users:
        if session.scalar(select(Membership).where(Membership.user_id == user_id)) is None:
            session.execute(delete(User).where(User.id == user_id))
    session.commit()
    root = Path(settings.storage_dir)
    for folder in (root / str(tenant_id), root / "attachments" / str(tenant_id)):
        shutil.rmtree(folder, ignore_errors=True)
    logger.warning("Plateforme : %s supprime l'organisation %s (%s)", op.email, name, tenant_id)


# --- Lot CK : quotas, vue d'ensemble, retours, journal de sécurité ---


def storage_mb(session, tenant_id: uuid.UUID) -> float:
    used = session.scalar(
        select(func.coalesce(func.sum(Attachment.size), 0)).where(
            Attachment.tenant_id == tenant_id,
            Attachment.purged_at.is_(None),
            Attachment.source_ref.is_(None),
        )
    )
    return round((used or 0) / 1_048_576, 1)


class QuotasIn(BaseModel):
    max_members: int | None = Field(default=None, ge=1, le=100_000)
    max_storage_mb: int | None = Field(default=None, ge=10, le=10_000_000)
    #: Fin de l'accès (démonstration de prospect) ; vide : sans limite
    expires_at: datetime | None = None
    #: Questions par mois à l'IA de la plateforme ; 0 : fermée ; vide : selon l'installation
    ai_monthly_questions: int | None = Field(default=None, ge=0, le=1_000_000)


class TrialIn(BaseModel):
    trial: bool


@router.put("/tenants/{tenant_id}/trial", response_model=TenantOut)
def set_trial(
    tenant_id: uuid.UUID, body: TrialIn, request: Request, op: Op, session: SystemSession
) -> TenantOut:
    """Case « organisation d'essai » (0.2.6) : ouvre à son administrateur le chargement et la
    remise à zéro des jeux d'exemple (Paramétrage › Données), indépendamment de la date de fin.
    Jamais pour une démonstration."""
    tenant = _tenant(session, tenant_id)
    if tenant.is_demo and body.trial:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Une démonstration n'est pas une organisation d'essai"
        )
    tenant.is_trial = body.trial
    _journal(
        session,
        request,
        op,
        tenant.id,
        "Organisation d'essai : " + ("oui" if body.trial else "non"),
    )
    return _out(session, tenant)


@router.put("/tenants/{tenant_id}/quotas", response_model=TenantOut)
def set_quotas(
    tenant_id: uuid.UUID, body: QuotasIn, request: Request, op: Op, session: SystemSession
) -> TenantOut:
    tenant = _tenant(session, tenant_id)
    tenant.max_members = body.max_members
    tenant.max_storage_mb = body.max_storage_mb
    tenant.expires_at = body.expires_at
    tenant.ai_monthly_questions = body.ai_monthly_questions
    _journal(
        session,
        request,
        op,
        tenant.id,
        f"Quotas : {body.max_members or '∞'} personnes, {body.max_storage_mb or '∞'} Mo"
        + (f", fin le {body.expires_at:%d/%m/%Y}" if body.expires_at else "")
        + (
            f", IA {body.ai_monthly_questions} questions par mois"
            if body.ai_monthly_questions is not None
            else ""
        ),
    )
    session.commit()
    return _out(session, tenant)


class DatasetIn(BaseModel):
    dataset: sample_data.DatasetName


class ClearIn(BaseModel):
    #: Le nom exact de l'organisation, retapé : tout son contenu part
    confirm_name: str


def _not_public_demo(tenant: Tenant) -> None:
    if tenant.is_demo:
        raise HTTPException(status.HTTP_409_CONFLICT, "La démonstration publique a son propre jeu")


@router.post("/tenants/{tenant_id}/dataset", response_model=TenantOut)
def load_dataset(
    tenant_id: uuid.UUID, body: DatasetIn, request: Request, op: Op, session: SystemSession
) -> TenantOut:
    """Charge un jeu d'exemple dans une organisation vide, jamais à côté de vraies données."""
    tenant = _tenant(session, tenant_id)
    _not_public_demo(tenant)
    if not sample_data.is_empty(session, tenant):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cette organisation a déjà des données : un jeu ne se charge que si elle est vide",
        )
    sample_data.load(session, tenant, body.dataset)
    _journal(session, request, op, tenant.id, f"Jeu d'exemple chargé : {body.dataset}")
    session.commit()
    logger.info("Plateforme : %s charge le jeu %s dans %s", op.email, body.dataset, tenant.name)
    return _out(session, tenant)


@router.post("/tenants/{tenant_id}/dataset/clear", response_model=TenantOut)
def clear_dataset(
    tenant_id: uuid.UUID,
    body: ClearIn,
    request: Request,
    op: Op,
    session: SystemSession,
    settings: SettingsDep,
) -> TenantOut:
    """Retire le jeu : l'organisation repart vide, ce qu'on y a ajouté depuis disparaît aussi.

    Refusé sans jeu chargé : ce n'est pas un moyen de vider une organisation réelle."""
    tenant = _tenant(session, tenant_id)
    _not_public_demo(tenant)
    if not tenant.sample_dataset:
        raise HTTPException(status.HTTP_409_CONFLICT, "Aucun jeu d'exemple dans cette organisation")
    if body.confirm_name.strip() != tenant.name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Le nom ne correspond pas")
    dataset = tenant.sample_dataset
    sample_data.clear(session, tenant)
    _journal(session, request, op, tenant_id, f"Jeu d'exemple retiré : {dataset}")
    session.commit()
    root = Path(settings.storage_dir)
    for folder in (root / str(tenant_id), root / "attachments" / str(tenant_id)):
        shutil.rmtree(folder, ignore_errors=True)
    logger.warning("Plateforme : %s vide l'organisation %s", op.email, tenant_id)
    return _out(session, tenant)


class OverviewOut(BaseModel):
    version: str
    build: str
    database: str | None
    organisations: int
    suspended: int
    demos: int
    people: int
    storage_mb: float
    open_feedback: int


@router.get("/overview", response_model=OverviewOut)
def overview(op: Op, session: SystemSession) -> OverviewOut:
    from sqlalchemy import text

    from app.core.version import BUILD, VERSION

    tenants = session.scalars(select(Tenant)).all()
    try:
        revision = session.scalar(text("SELECT version_num FROM alembic_version"))
    except Exception:  # base de test sans Alembic
        session.rollback()
        revision = None
    return OverviewOut(
        version=VERSION,
        build=BUILD,
        database=revision,
        organisations=len(tenants),
        suspended=sum(1 for t in tenants if t.suspended_at),
        demos=sum(1 for t in tenants if t.is_demo or t.expires_at),
        people=session.scalar(select(func.count()).select_from(Membership)) or 0,
        storage_mb=round(sum(storage_mb(session, t.id) for t in tenants), 1),
        open_feedback=session.scalar(
            select(func.count())
            .select_from(Feedback)
            .where(Feedback.status.not_in(["done", "rejected"]))
        )
        or 0,
    )


class DemoUsageOut(BaseModel):
    day: date
    sessions: int = 0
    questions: int = 0
    tokens: int = 0
    web_searches: int = 0
    testers: dict[str, int] = {}
    #: Par lien personnel (rc.19) : visites, profils ouverts, première et dernière visite
    visitors: dict[str, dict] = {}


@router.get("/demo-usage", response_model=list[DemoUsageOut])
def demo_usage(op: Op, settings: SettingsDep) -> list[DemoUsageOut]:
    """Totaux de la démonstration publique, relevés chaque nuit avant sa remise à zéro
    (remise-a-zero-demo.sh) : elle a sa propre base, la console ne la lit pas. Récents d'abord."""
    path = Path(settings.demo_usage_file) if settings.demo_usage_file else None
    if path is None or not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines()[-30:]:
        try:
            rows.append(DemoUsageOut.model_validate_json(line))
        except ValueError:
            logger.warning("Relevé de la démonstration illisible : ligne ignorée")
    return rows[::-1]


#: Au-delà, la dernière sauvegarde quotidienne est en retard (même seuil que verifier.sh)
#: Présentation filmée de l'outil (page du site hors référencement), jointe au courriel
#: d'ouverture d'un essai en français
VIDEO = "https://setlines.fr/video.html"
BACKUP_MAX_HOURS = 26


class BackupsOut(BaseModel):
    #: Faux : cette installation ne fournit pas d'état à la console
    tracked: bool = False
    last_at: datetime | None = None
    size_bytes: int | None = None
    encrypted: bool | None = None
    archives: int | None = None
    keep_days: int | None = None
    late: bool = False
    #: Dernière copie hors du serveur ; None : aucune relevée
    remote_at: datetime | None = None
    remote_archives: int | None = None


def _state(folder: Path, name: str) -> dict:
    try:
        data = json.loads((folder / name).read_text(encoding="utf-8"))
    except OSError:
        return {}
    except ValueError:
        logger.warning("État des sauvegardes illisible : %s ignoré", name)
        return {}
    return data if isinstance(data, dict) else {}


@router.get("/backups", response_model=BackupsOut)
def backups(op: Op, settings: SettingsDep) -> BackupsOut:
    """État des sauvegardes, écrit par backup.sh et envoyer-sauvegardes.sh. La console n'a jamais
    accès aux archives : ce dossier d'état est le seul monté dans l'API."""
    return backup_state(settings)


def backup_state(settings) -> BackupsOut:
    """État des sauvegardes de l'installation, lu dans le dossier d'état (aussi montré à
    l'administration de l'organisation, E24)."""
    if not settings.backup_state_dir:
        return BackupsOut()
    folder = Path(settings.backup_state_dir)
    local, remote = _state(folder, "sauvegarde.json"), _state(folder, "copie.json")
    try:
        out = BackupsOut(
            tracked=True,
            last_at=local.get("date"),
            size_bytes=local.get("size_bytes"),
            encrypted=local.get("encrypted"),
            archives=local.get("archives"),
            keep_days=local.get("keep_days"),
            remote_at=remote.get("date"),
            remote_archives=remote.get("archives"),
        )
    except ValueError:
        logger.warning("État des sauvegardes illisible : ignoré")
        return BackupsOut(tracked=True, late=True)
    out.late = out.last_at is None or now() - aware(out.last_at) > timedelta(hours=BACKUP_MAX_HOURS)
    return out


# --- Surveillance de la machine (lot RG, rc.18) ---

#: Le relevé tourne chaque minute : au-delà de 5 minutes sans nouveau fichier, il est en retard
MACHINE_MAX_AGE = timedelta(minutes=5)


class MachineHost(BaseModel):
    mem_total: int = 0
    mem_available: int = 0
    swap_total: int = 0
    swap_free: int = 0
    load1: float = 0
    load5: float = 0
    load15: float = 0
    cores: int = 1
    uptime_s: int = 0
    boot_at: datetime | None = None
    docker_ok: bool = True


class MachineDisk(BaseModel):
    label: str
    mount: str
    total: int
    used: int
    percent: float


class MachineContainer(BaseModel):
    name: str
    service: str
    image: str | None = None
    state: str
    health: str | None = None
    restarts: int = 0
    started_at: datetime | None = None
    mem_bytes: int | None = None
    mem_limit: int | None = None
    cpu_percent: float | None = None


class MachineInstance(BaseModel):
    """Une pile docker compose de la machine : le frontal, une instance, ou autre chose."""

    name: str
    role: Literal["frontal", "instance", "other"] = "other"
    domain: str | None = None
    containers: list[MachineContainer] = []


class MachineNetwork(BaseModel):
    id: str
    label: str
    used_by: list[str] = []
    ok: bool
    ms: int | None = None


class MachinePoint(BaseModel):
    t: datetime
    mem: float
    disk: float
    load: float = 0


class MachineInterruption(BaseModel):
    kind: Literal["restart", "unhealthy", "stopped", "reboot", "network", "docker"]
    subject: str
    detail: str | None = None
    started_at: datetime
    ended_at: datetime | None = None
    duration_s: int = 0


class MachineOut(BaseModel):
    #: absent : relevé non installé (ou illisible) ; late : plus mis à jour ; ok : récent
    status: Literal["absent", "late", "ok"] = "absent"
    unreadable: bool = False
    date: datetime | None = None
    age_s: int | None = None
    host: MachineHost | None = None
    disks: list[MachineDisk] = []
    instances: list[MachineInstance] = []
    network: list[MachineNetwork] = []
    history: list[MachinePoint] = []
    interruptions: list[MachineInterruption] = []


@router.get("/machine", response_model=MachineOut)
def machine(op: Op, settings: SettingsDep) -> MachineOut:
    """État de la machine, écrit chaque minute par releve-machine.sh dans le dossier d'état.
    L'API n'accède ni au socket Docker ni au système : elle ne lit que ce fichier."""
    if not settings.backup_state_dir:
        return MachineOut()
    path = Path(settings.backup_state_dir) / "machine.json"
    if not path.is_file():
        return MachineOut()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("pas un objet")
        out = MachineOut.model_validate({**data, "status": "ok", "unreadable": False})
    except (OSError, ValueError) as error:  # ValidationError hérite de ValueError
        logger.warning("Relevé de la machine illisible : %s", str(error)[:200])
        return MachineOut(unreadable=True)
    if out.date is None:
        return MachineOut(unreadable=True)
    age = now() - aware(out.date)
    out.age_s = max(0, int(age.total_seconds()))
    if age > MACHINE_MAX_AGE:
        out.status = "late"
    return out


# --- Antivirus du serveur (rc.20, #159) ---
# La console n'accède ni à Docker ni au système : elle écrit une demande (demande.json) dans un
# dossier partagé avec le serveur ; deploy/ovh/antivirus.sh, lancé par systemd
# (setline-antivirus.path), démarre ou arrête le conteneur et écrit le résultat (etat.json).

#: Mémoire que prend ClamAV une fois les signatures chargées (relevé du VPS-1 : 0,95 à 1,3 Go)
ANTIVIRUS_MEMORY = 1300 * 1024 * 1024
#: En dessous, le démarrage est déconseillé (avertissement, confirmation demandée)
ANTIVIRUS_MIN_AVAILABLE = 1500 * 1024 * 1024
ANTIVIRUS_HISTORY = 10


class AntivirusEvent(BaseModel):
    at: datetime
    action: Literal["marche", "arret"]
    by: str


class AntivirusServerOut(BaseModel):
    #: Faux : antivirus non piloté depuis la console sur ce serveur (kit, installation propre)
    managed: bool = False
    state: Literal["marche", "arret", "demarrage", "arret_en_cours", "erreur", "inconnu"] = (
        "inconnu"
    )
    #: Demande écrite par la console, pas encore prise en compte par le serveur
    pending: Literal["marche", "arret"] | None = None
    date: datetime | None = None
    message: str | None = None
    signatures_loaded: str | None = None
    signatures_volume: str | None = None
    #: Signatures chargées identiques à celles du volume (None : non relevé)
    up_to_date: bool | None = None
    mem_bytes: int | None = None
    mem_needed: int = ANTIVIRUS_MEMORY
    mem_available: int | None = None
    low_memory: bool = False
    #: Organisations qui ont activé l'analyse : leurs dépôts seraient refusés à l'arrêt
    organisations_enabled: int = 0
    history: list[AntivirusEvent] = []


class AntivirusServerIn(BaseModel):
    action: Literal["marche", "arret"]
    #: Confirmation explicite : arrêt alors qu'une organisation l'utilise, ou mémoire trop basse
    confirm: bool = False


def _antivirus_folder(settings: Settings) -> Path:
    if not settings.antivirus_dir:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "L'antivirus de ce serveur ne se règle pas depuis la console",
        )
    return Path(settings.antivirus_dir)


def _antivirus_history(folder: Path) -> list[AntivirusEvent]:
    try:
        lines = (folder / "historique.jsonl").read_text("utf-8").splitlines()
    except OSError:
        return []
    out: list[AntivirusEvent] = []
    for line in reversed(lines):
        try:
            out.append(AntivirusEvent.model_validate_json(line))
        except ValueError:
            continue
        if len(out) >= ANTIVIRUS_HISTORY:
            break
    return out


def _text(value) -> str | None:
    return str(value)[:40] if value not in (None, "") else None


def _antivirus_view(session, settings: Settings) -> AntivirusServerOut:
    from app.organisation import antivirus

    enabled = session.scalar(
        select(func.count()).select_from(Tenant).where(Tenant.file_scan.is_(True))
    )
    out = AntivirusServerOut(organisations_enabled=enabled or 0)
    if not settings.antivirus_dir:
        return out
    folder = Path(settings.antivirus_dir)
    data = antivirus.server_state(settings)
    fields = {
        "managed": True,
        "organisations_enabled": enabled or 0,
        "state": data.get("state") if data.get("state") in antivirus.STATES else "inconnu",
        "date": data.get("date"),
        "message": str(data["message"])[:300] if data.get("message") else None,
        "signatures_loaded": _text(data.get("signatures_chargees")),
        "signatures_volume": _text(data.get("signatures_volume")),
    }
    try:
        out = AntivirusServerOut.model_validate(fields)
    except ValueError:
        out = AntivirusServerOut.model_validate({**fields, "date": None, "state": "inconnu"})
    if out.signatures_loaded and out.signatures_volume:
        out.up_to_date = out.signatures_loaded == out.signatures_volume
    try:
        request = json.loads((folder / "demande.json").read_text("utf-8"))
        if isinstance(request, dict) and request.get("action") in ("marche", "arret"):
            out.pending = request["action"]
    except (OSError, ValueError):
        pass
    # Mémoire : celle du relevé de la machine (aucune lecture du système par l'API)
    view = machine(None, settings)  # type: ignore[arg-type]
    if view.host:
        out.mem_available = view.host.mem_available
    for instance in view.instances:
        for container in instance.containers:
            if container.service == "clamav" and instance.name == "essai":
                out.mem_bytes = container.mem_bytes
    out.low_memory = (
        out.state not in ("marche", "demarrage")
        and out.mem_available is not None
        and out.mem_available < ANTIVIRUS_MIN_AVAILABLE
    )
    out.history = _antivirus_history(folder)
    return out


@router.get("/antivirus", response_model=AntivirusServerOut)
def antivirus_server(op: Op, session: SystemSession, settings: SettingsDep) -> AntivirusServerOut:
    return _antivirus_view(session, settings)


@router.post("/antivirus", response_model=AntivirusServerOut)
def antivirus_switch(
    body: AntivirusServerIn,
    request: Request,
    op: Op,
    session: SystemSession,
    settings: SettingsDep,
) -> AntivirusServerOut:
    """Démarrer ou arrêter l'antivirus du serveur : la console écrit la demande, le serveur
    l'applique. L'arrêt alors qu'une organisation l'utilise demande une confirmation (ses dépôts
    seraient refusés) ; le démarrage aussi, si la mémoire disponible est trop basse."""
    folder = _antivirus_folder(settings)
    view = _antivirus_view(session, settings)
    if view.pending:
        raise conflict("Une demande est déjà en cours : attendez qu'elle aboutisse")
    if body.action == "arret" and view.organisations_enabled and not body.confirm:
        raise Refusal(
            status.HTTP_409_CONFLICT,
            "platform.antivirus_in_use",
            "{organisations_enabled} organisation(s) utilisent l'antivirus : leurs dépôts seront "
            "refusés tant qu'il est arrêté. Confirmez l'arrêt.",
            {"organisations_enabled": view.organisations_enabled},
        )
    if body.action == "marche" and view.low_memory and not body.confirm:
        raise conflict(
            "Mémoire disponible trop basse pour démarrer l'antivirus (environ 1,3 Go). "
            "Confirmez pour le démarrer quand même."
        )
    at = now()
    event = AntivirusEvent(at=at, action=body.action, by=op.name)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / ".demande.tmp"
        tmp.write_text(
            json.dumps({"action": body.action, "by": op.name, "at": at.isoformat()}), "utf-8"
        )
        tmp.replace(folder / "demande.json")
        with (folder / "historique.jsonl").open("a", encoding="utf-8") as history:
            history.write(event.model_dump_json() + "\n")
    except OSError as error:
        logger.warning("Demande d'antivirus non écrite : %s", str(error)[:200])
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "La demande n'a pas pu être écrite sur le serveur",
        ) from error
    # Les organisations qui l'utilisent le voient dans leur journal
    if body.action == "arret":
        for tenant in session.scalars(select(Tenant).where(Tenant.file_scan.is_(True))):
            _journal(session, request, op, tenant.id, "Antivirus du serveur arrêté")
    session.commit()
    logger.info("Antivirus du serveur : %s demandé par %s", body.action, op.name)
    return _antivirus_view(session, settings)


class SuiviDocument(BaseModel):
    id: str
    group: Literal["suivi", "versions", "etudes"]
    title: str


class SuiviDocumentText(SuiviDocument):
    text: str


class SuiviOut(BaseModel):
    commit: str | None = None
    copied_at: datetime | None = None
    pending: list[str] = []
    documents: list[SuiviDocument] = []


def _natural(name: str) -> list[int | str]:
    """« v0.1.0-rc.15 » après « v0.1.0-rc.9 » : les nombres se comparent comme des nombres."""
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", name)]


def _suivi_files(root: Path) -> dict[str, tuple[str, Path]]:
    """Les seuls fichiers lisibles, par identifiant : une adresse ne désigne jamais un chemin."""
    files = {
        name: ("suivi", root / f"{name}.md")
        for name in (
            "reste-a-faire",
            "feuille-de-route",
            "feuille-de-route-historique",
            "fonctionnalites",
        )
        if (root / f"{name}.md").is_file()
    }
    versions = sorted(
        (root / "versions").glob("*.md"), key=lambda p: _natural(p.stem), reverse=True
    )
    studies = sorted((root / "etudes").glob("*.md"), key=lambda p: p.stem)
    for group, paths in (("versions", versions), ("etudes", studies)):
        files |= {f"{group}/{p.stem}": (group, p) for p in paths if p.is_file()}
    return files


def _suivi_title(path: Path, default: str) -> str:
    with path.open(encoding="utf-8") as f:
        first = f.readline().strip()
    return first.lstrip("# ").strip() or default


@router.get("/suivi", response_model=SuiviOut)
def suivi(op: Op, settings: SettingsDep) -> SuiviOut:
    """Suivi interne : une copie en lecture seule des documents du dépôt (copier-suivi.sh)."""
    root = Path(settings.suivi_dir) if settings.suivi_dir else None
    if root is None or not (root / "copie.txt").is_file():
        return SuiviOut()
    commit, _, copied = (root / "copie.txt").read_text(encoding="utf-8").strip().partition(" ")
    try:
        copied_at = datetime.fromisoformat(copied)
    except ValueError:
        copied_at = None
    waiting = root / "attente.txt"
    pending = waiting.read_text(encoding="utf-8").splitlines() if waiting.is_file() else []
    documents = [
        SuiviDocument(id=key, group=group, title=_suivi_title(path, key))
        for key, (group, path) in _suivi_files(root).items()
    ]
    return SuiviOut(
        commit=commit or None,
        copied_at=copied_at,
        pending=[line for line in pending if line.strip()],
        documents=documents,
    )


@router.get("/suivi/document", response_model=SuiviDocumentText)
def suivi_document(id: str, op: Op, settings: SettingsDep) -> SuiviDocumentText:
    found = _suivi_files(Path(settings.suivi_dir)).get(id) if settings.suivi_dir else None
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document introuvable")
    group, path = found
    return SuiviDocumentText(
        id=id, group=group, title=_suivi_title(path, id), text=path.read_text(encoding="utf-8")
    )


SYNTHESE_TYPES = ("Fonction", "Correction", "Idée", "Version", "Backlog", "Demande")
# États (docs/methode-de-travail.md) : « Prévu » = dans une version numérotée, « Backlog » = retenu
# sans version, « Idée » = pas décidé (0.2.2 : la console les filtre et les colore)
SYNTHESE_STATES = (
    "Livré", "En cours", "À publier", "Prévu", "Backlog", "Idée", "À décider", "Écarté",
)  # fmt: skip


class SyntheseRow(BaseModel):
    type: str
    element: str
    state: str
    version: str
    ref: str


def parse_synthese(text: str) -> list[SyntheseRow]:
    """Lignes de la table de docs/synthese.md ; une ligne mal formée est ignorée, sans erreur."""
    rows: list[SyntheseRow] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("|") or not line.endswith("|"):
            continue
        cells = [c.strip() for c in line[1:-1].split("|")]
        if len(cells) != 5 or cells[0] not in SYNTHESE_TYPES or not cells[1] or not cells[2]:
            continue  # en-tête, séparateur ou ligne incomplète
        kind, element, state, version, ref = cells
        rows.append(SyntheseRow(type=kind, element=element, state=state, version=version, ref=ref))
    return rows


@router.get("/suivi/synthese", response_model=list[SyntheseRow])
def suivi_synthese(op: Op, settings: SettingsDep) -> list[SyntheseRow]:
    """Suivi en quelques mots : la table de docs/synthese.md, copiée avec le suivi."""
    path = Path(settings.suivi_dir) / "synthese.md" if settings.suivi_dir else None
    if path is None or not path.is_file():
        return []
    return parse_synthese(path.read_text(encoding="utf-8"))


class FeedbackRow(BaseModel):
    id: uuid.UUID
    tenant: str
    created_at: datetime
    kind: str
    status: str
    title: str
    #: Lot SE (rc.21.1) : l'issue GitHub ouverte depuis ce retour, s'il y en a une
    github_issue_url: str | None = None


def _feedback_row(f: Feedback, names: dict) -> FeedbackRow:
    url = f.github_issue_url if (f.github_issue_url or "").startswith("https://") else None
    return FeedbackRow(
        id=f.id,
        tenant=names.get(f.tenant_id, "?"),
        created_at=f.created_at,
        kind=str(getattr(f.kind, "value", f.kind)),
        status=str(getattr(f.status, "value", f.status)),
        title=f.title,
        github_issue_url=url,
    )


@router.get("/feedback", response_model=list[FeedbackRow])
def all_feedback(
    op: Op, session: SystemSession, status_: Annotated[str | None, Query(alias="status")] = None
) -> list[FeedbackRow]:
    """Retours de toutes les organisations, les plus récents d'abord (sans le détail personnel).
    Filtre par état (lot SE, rc.21.1)."""
    names = {t.id: t.name for t in session.scalars(select(Tenant))}
    query = select(Feedback).order_by(Feedback.created_at.desc()).limit(200)
    if status_:
        if status_ not in FeedbackStatus.__members__:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "État inconnu")
        query = query.where(Feedback.status == FeedbackStatus(status_))
    return [_feedback_row(f, names) for f in session.scalars(query)]


class FeedbackStatusIn(BaseModel):
    status: Literal["triaged", "done", "rejected", "new"]


@router.post("/feedback/{feedback_id}/status", response_model=FeedbackRow)
def set_feedback_status(
    feedback_id: uuid.UUID,
    body: FeedbackStatusIn,
    request: Request,
    op: Op,
    session: SystemSession,
) -> FeedbackRow:
    """« Marquer traité » depuis la console (lot SE, rc.21.1), noté au journal de l'organisation."""
    f = session.get(Feedback, feedback_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Retour introuvable")
    f.status = FeedbackStatus(body.status)
    _journal(session, request, op, f.tenant_id, f"Retour marqué {body.status} : {f.title}")
    session.commit()
    names = {t.id: t.name for t in session.scalars(select(Tenant))}
    return _feedback_row(f, names)


# --- Journal des actions de la console (lot SE, rc.21.1, point 14) ---


class JournalEntry(BaseModel):
    at: datetime
    who: str | None
    action: str
    detail: str | None
    tenant: str | None


class JournalOut(BaseModel):
    actions: list[str]
    entries: list[JournalEntry]


def _action_of(detail: str | None) -> str:
    return (detail or "").split(" :")[0].strip() or "—"


@router.get("/journal", response_model=JournalOut)
def console_journal(
    op: Op, session: SystemSession, action: str | None = None, limit: int = 200
) -> JournalOut:
    """Qui a fait quoi depuis la console, quand, et sur quelle organisation."""
    names = {t.id: t.name for t in session.scalars(select(Tenant))}
    rows = session.scalars(
        select(LoginEvent)
        .where(LoginEvent.kind == "platform")
        .order_by(LoginEvent.created_at.desc())
        .limit(1000)
    ).all()
    actions = sorted({_action_of(r.detail) for r in rows})
    entries = [
        JournalEntry(
            at=r.created_at,
            who=(r.name or "").removesuffix(" (plateforme)") or None,
            action=_action_of(r.detail),
            detail=r.detail,
            tenant=names.get(r.tenant_id) if r.tenant_id else None,
        )
        for r in rows
        if not action or _action_of(r.detail) == action
    ]
    return JournalOut(actions=actions, entries=entries[: max(1, min(limit, 500))])


# --- Activité par organisation (lot SE, rc.21.1, point 16) : des agrégats, aucun contenu ---

#: Un essai sans passage depuis ce délai « s'endort »
ASLEEP_DAYS = 7


class ActivityRow(BaseModel):
    id: uuid.UUID
    name: str
    trial: bool
    suspended: bool
    members: int
    active_7: int
    active_30: int
    last_seen: datetime | None
    storage_mb: float
    ai_questions_30: int
    asleep: bool


@router.get("/activity", response_model=list[ActivityRow])
def activity(op: Op, session: SystemSession) -> list[ActivityRow]:
    """Personnes actives sur 7 et 30 jours, dernier passage, stockage, questions à l'assistant.
    Comptées d'après les sessions et le journal des connexions : jamais un contenu."""
    today = now()
    out = []
    tenants = session.scalars(select(Tenant).where(Tenant.is_demo.is_(False)).order_by(Tenant.name))

    def active(days: int, tenant_id: uuid.UUID) -> int:
        since = today - timedelta(days=days)
        seen = set(
            session.scalars(
                select(UserSession.user_id).where(
                    UserSession.tenant_id == tenant_id,
                    func.coalesce(UserSession.last_seen_at, UserSession.created_at) >= since,
                )
            )
        )
        seen |= {
            u
            for u in session.scalars(
                select(LoginEvent.user_id).where(
                    LoginEvent.tenant_id == tenant_id,
                    LoginEvent.kind == "login",
                    LoginEvent.created_at >= since,
                )
            )
            if u
        }
        return len(seen)

    for org in tenants:
        last = [
            session.scalar(
                select(
                    func.max(func.coalesce(UserSession.last_seen_at, UserSession.created_at))
                ).where(UserSession.tenant_id == org.id)
            ),
            session.scalar(
                select(func.max(LoginEvent.created_at)).where(
                    LoginEvent.tenant_id == org.id, LoginEvent.kind == "login"
                )
            ),
        ]
        last_seen = max((aware(x) for x in last if x), default=None)
        questions = session.scalar(
            select(func.coalesce(func.sum(AiUsage.questions), 0)).where(
                AiUsage.tenant_id == org.id,
                AiUsage.day >= date.today() - timedelta(days=30),
                ~AiUsage.expert.startswith("@"),
            )
        )
        trial = org.expires_at is not None or bool(org.is_trial)
        suspended = org.suspended_at is not None
        out.append(
            ActivityRow(
                id=org.id,
                name=org.name,
                trial=trial,
                suspended=suspended,
                members=session.scalar(select(func.count()).where(Membership.tenant_id == org.id))
                or 0,
                active_7=active(7, org.id),
                active_30=active(30, org.id),
                last_seen=last_seen,
                storage_mb=storage_mb(session, org.id),
                ai_questions_30=questions or 0,
                asleep=trial
                and not suspended
                and (last_seen is None or today - last_seen > timedelta(days=ASLEEP_DAYS)),
            )
        )
    return out


# --- Sessions d'opérateur (lot SE, rc.21.1, point 22) ---


class OperatorSession(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    role: Literal["operateur", "auditeur"]
    method: str | None
    created_at: datetime
    last_seen_at: datetime | None
    expires_at: datetime
    ip: str | None
    browser: str | None
    current: bool


def _short_agent(agent: str | None) -> str | None:
    if not agent:
        return None
    for name in ("Edg", "Firefox", "Chrome", "Safari"):
        if name in agent:
            return {"Edg": "Edge"}.get(name, name)
    return agent[:40]


def _session_rows(session, settings: Settings, current_hash: str | None) -> list[OperatorSession]:
    emails = platform_admins(settings) | platform_auditors(settings)
    if not emails:
        return []
    rows = session.execute(
        select(UserSession, User)
        .join(User, User.id == UserSession.user_id)
        .where(func.lower(User.email).in_(emails), UserSession.expires_at > now())
        .order_by(UserSession.created_at.desc())
    ).all()
    return [
        OperatorSession(
            id=s.id,
            name=u.name,
            email=u.email,
            role="operateur" if is_platform_admin(settings, u.email) else "auditeur",
            method=s.method,
            created_at=s.created_at,
            last_seen_at=s.last_seen_at,
            expires_at=s.expires_at,
            ip=s.ip,
            browser=_short_agent(s.user_agent),
            current=s.token_hash == current_hash,
        )
        for s, u in rows
        # La démonstration n'ouvre jamais la console : ses sessions ne sont pas des connexions
        if s.method != "démonstration"
    ]


@router.get("/sessions", response_model=list[OperatorSession])
def operator_sessions(
    op: Op,
    session: SystemSession,
    settings: SettingsDep,
    setline_session: Annotated[str | None, Cookie()] = None,
) -> list[OperatorSession]:
    """Connexions ouvertes des opérateurs et des auditeurs de la console."""
    current = digest(setline_session) if setline_session else None
    return _session_rows(session, settings, current)


@router.post("/sessions/{session_id}/revoke", response_model=list[OperatorSession])
def revoke_operator_session(
    session_id: uuid.UUID,
    request: Request,
    op: Op,
    session: SystemSession,
    settings: SettingsDep,
    setline_session: Annotated[str | None, Cookie()] = None,
) -> list[OperatorSession]:
    """Fermer une connexion d'opérateur (appareil perdu, session oubliée). La sienne se ferme par
    « Se déconnecter »."""
    current = digest(setline_session) if setline_session else None
    target = {s.id: s for s in _session_rows(session, settings, current)}.get(session_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session introuvable")
    if target.current:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "C'est votre session : fermez-la par « Se déconnecter »"
        )
    row = session.get(UserSession, session_id)
    from app.identity.security import client_of

    ip, agent = client_of(request)
    session.add(
        LoginEvent(
            tenant_id=row.tenant_id,
            user_id=row.user_id,
            name=f"{op.name} (plateforme)",
            kind="platform",
            method="plateforme",
            detail=f"Session révoquée : {target.name}",
            ip=ip,
            user_agent=agent,
        )
    )
    session.delete(row)
    session.commit()
    logger.info("Plateforme : %s révoque une session de %s", op.email, target.email)
    return _session_rows(session, settings, current)


class NoteOut(BaseModel):
    id: uuid.UUID
    published_on: str
    version: str | None
    kind: str
    title: str
    detail: str


def _note(n: SecurityNote) -> NoteOut:
    return NoteOut(
        id=n.id,
        published_on=n.published_on.isoformat(),
        version=n.version,
        kind=n.kind,
        title=n.title,
        detail=n.detail,
    )


def notes(session) -> list[NoteOut]:
    rows = session.scalars(
        select(SecurityNote).order_by(SecurityNote.published_on.desc(), SecurityNote.created_at)
    )
    return [_note(n) for n in rows]


@router.get("/security-notes", response_model=list[NoteOut])
def list_notes(op: Op, session: SystemSession) -> list[NoteOut]:
    return notes(session)


@router.delete("/security-notes/{note_id}", response_model=list[NoteOut])
def delete_note(note_id: uuid.UUID, op: Op, session: SystemSession) -> list[NoteOut]:
    n = session.get(SecurityNote, note_id)
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Note introuvable")
    session.delete(n)
    session.commit()
    return notes(session)


# --- Feuille de route du produit (lot CO) ---
# Depuis la rc.21.1 (lot SB, D2), elle se tient dans le dépôt (app/publie/) : la console ne fait
# plus que lire et retirer les éléments saisis avant, une fois reportés dans le fichier.


class RoadmapOut(BaseModel):
    id: uuid.UUID
    title: str
    detail: str | None
    status: str
    horizon: str | None


STATUS_ORDER = {"in_progress": 0, "planned": 1, "released": 2}


def roadmap(session) -> list[RoadmapOut]:
    rows = list(session.scalars(select(RoadmapItem)))
    rows.sort(key=lambda r: (STATUS_ORDER.get(r.status, 9), r.position, r.created_at))
    return [
        RoadmapOut(id=r.id, title=r.title, detail=r.detail, status=r.status, horizon=r.horizon)
        for r in rows
    ]


@router.get("/roadmap", response_model=list[RoadmapOut])
def list_roadmap(op: Op, session: SystemSession) -> list[RoadmapOut]:
    return roadmap(session)


@router.delete("/roadmap/{item_id}", response_model=list[RoadmapOut])
def delete_roadmap(item_id: uuid.UUID, op: Op, session: SystemSession) -> list[RoadmapOut]:
    item = session.get(RoadmapItem, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément introuvable")
    session.delete(item)
    session.commit()
    return roadmap(session)


# --- Exploitation depuis la console (rc.21.1, lot SD de #172, décision D4) ---
# Même mécanisme que l'antivirus : la console écrit une demande (demande.json) dans un dossier
# partagé, appliquée par deploy/ovh/exploitation.sh (systemd, setline-exploitation.path), qui
# écrit resultats.json et controle.json. L'API ne touche ni Docker, ni archives, ni système.

OPERATION_LABEL = {
    "sauvegarde": "Sauvegarde de l'essai",
    "remise-demo": "Remise à zéro de la démonstration",
    "controle": "Contrôle de la plateforme",
}
#: Une demande que le serveur n'a pas prise au bout de ce délai est signalée bloquée
OPERATION_STUCK = timedelta(minutes=2)


class OperationResult(BaseModel):
    action: str
    ok: bool
    message: str
    date: datetime | None = None
    by: str | None = None
    details: dict | None = None


class ControlInstance(BaseModel):
    name: str
    version: str | None = None
    build: str | None = None
    schema_: str | None = Field(default=None, alias="schema")
    database: str | None = None

    model_config = {"populate_by_name": True}


class ControlOut(BaseModel):
    date: datetime | None = None
    instances: list[ControlInstance] = []
    antivirus_wanted: str | None = None
    antivirus_state: str | None = None
    machine_date: datetime | None = None
    #: Résumé de verifier.sh : lignes « ok », « KO », « -- »
    verification_date: datetime | None = None
    verification: list[str] = []
    problems: list[str] = []


class OperationsOut(BaseModel):
    #: Faux : pas d'exploitation depuis la console sur ce serveur (kit, installation propre)
    managed: bool = False
    pending: str | None = None
    running: str | None = None
    stuck: bool = False
    results: dict[str, OperationResult] = {}
    history: list[OperationResult] = []
    control: ControlOut = ControlOut()


class OperationIn(BaseModel):
    action: Literal["sauvegarde", "remise-demo", "controle"]
    #: La remise à zéro efface les données de la démonstration : confirmation explicite
    confirm: bool = False


def _read_json(path: Path):
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def _control(folder: Path) -> ControlOut:
    raw = _read_json(folder / "controle.json") or {}
    verif = _read_json(folder / "verification.json") or {}
    av = raw.get("antivirus") if isinstance(raw.get("antivirus"), dict) else {}
    av_state = av.get("etat") if isinstance(av.get("etat"), dict) else {}
    fields = {
        "date": raw.get("date"),
        "instances": [i for i in raw.get("instances") or [] if isinstance(i, dict)],
        "antivirus_wanted": av.get("voulu"),
        "antivirus_state": av_state.get("state"),
        "machine_date": raw.get("machine_date"),
        "verification_date": verif.get("date"),
        "verification": [str(x)[:300] for x in verif.get("lines") or []][:60],
        "problems": [str(x)[:300] for x in verif.get("problems") or []][:30],
    }
    try:
        return ControlOut.model_validate(fields)
    except ValueError:
        logger.warning("Relevé du contrôle illisible : ignoré")
        return ControlOut()


def operations_view(settings: Settings) -> OperationsOut:
    if not settings.operations_dir:
        return OperationsOut()
    folder = Path(settings.operations_dir)
    out = OperationsOut(managed=True, control=_control(folder))
    raw = _read_json(folder / "resultats.json")
    if isinstance(raw, dict):
        for key, value in raw.items():
            try:
                out.results[key] = OperationResult.model_validate(value)
            except ValueError:
                continue
    try:
        lines = (folder / "historique.jsonl").read_text("utf-8").splitlines()
    except OSError:
        lines = []
    for line in reversed(lines[-10:]):
        try:
            out.history.append(OperationResult.model_validate_json(line))
        except ValueError:
            continue
    request = _read_json(folder / "demande.json")
    if isinstance(request, dict) and request.get("action") in OPERATION_LABEL:
        out.pending = request["action"]
        try:
            at = aware(datetime.fromisoformat(str(request.get("at"))))
            out.stuck = now() - at > OPERATION_STUCK
        except ValueError:
            pass
    running = _read_json(folder / "en-cours.json")
    if isinstance(running, dict) and running.get("action") in OPERATION_LABEL:
        out.running = running["action"]
    return out


@router.get("/operations", response_model=OperationsOut)
def operations(op: Op, settings: SettingsDep) -> OperationsOut:
    return operations_view(settings)


@router.post("/operations", response_model=OperationsOut)
def request_operation(
    body: OperationIn, request: Request, op: Op, session: SystemSession, settings: SettingsDep
) -> OperationsOut:
    """Sauvegarder l'essai, remettre la démonstration à zéro ou relancer le contrôle : la
    console dépose la demande, le serveur l'applique (quelques secondes à quelques minutes)."""
    if not settings.operations_dir:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "L'exploitation ne se pilote pas depuis la console ici"
        )
    view = operations_view(settings)
    if view.pending or view.running:
        raise conflict("Une demande est déjà en cours : attendez qu'elle aboutisse")
    if body.action == "remise-demo" and not body.confirm:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "La remise à zéro efface tout ce qui a été fait dans la démonstration depuis la nuit. "
            "Confirmez.",
        )
    folder = Path(settings.operations_dir)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / ".demande.tmp"
        payload = {"action": body.action, "by": op.name, "at": now().isoformat()}
        tmp.write_text(json.dumps(payload), "utf-8")
        tmp.replace(folder / "demande.json")
    except OSError as error:
        logger.warning("Demande d'exploitation non écrite : %s", str(error)[:200])
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "La demande n'a pas pu être écrite sur le serveur"
        ) from error
    # Au journal de la console, sans organisation : l'action porte sur la plateforme
    _journal(session, request, op, None, f"{OPERATION_LABEL[body.action]} : demandée")
    session.commit()
    logger.info("Plateforme : %s demande « %s »", op.email, OPERATION_LABEL[body.action])
    return operations_view(settings)


# --- Bandeau de maintenance (rc.21.1, lot SF de #172) ---


class MaintenanceIn(BaseModel):
    message: str = Field(min_length=5, max_length=300)
    message_en: str | None = Field(default=None, max_length=300)
    starts_at: datetime
    ends_at: datetime


@router.get("/maintenance", response_model=list[maintenance.NoticeOut])
def list_maintenance(op: Op, session: SystemSession) -> list[maintenance.NoticeOut]:
    return maintenance.current(session)


@router.post(
    "/maintenance", response_model=list[maintenance.NoticeOut], status_code=status.HTTP_201_CREATED
)
def add_maintenance(
    body: MaintenanceIn, request: Request, op: Op, session: SystemSession, settings: SettingsDep
) -> list[maintenance.NoticeOut]:
    """Annoncer une maintenance : affichée dès maintenant, jusqu'à sa fin, partout."""
    starts, ends = aware(body.starts_at), aware(body.ends_at)
    if ends <= starts:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "La fin précède le début")
    if ends <= now():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Cette maintenance est finie")
    if ends - starts > maintenance.MAX_DURATION:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Une maintenance dure 14 jours au plus"
        )
    session.add(
        MaintenanceNotice(
            message=body.message.strip(),
            message_en=(body.message_en or "").strip() or None,
            starts_at=starts,
            ends_at=ends,
            author=op.name,
        )
    )
    _journal(session, request, op, None, f"Bandeau de maintenance : {body.message.strip()[:120]}")
    session.commit()
    return maintenance.current(session)


@router.delete("/maintenance/{notice_id}", response_model=list[maintenance.NoticeOut])
def delete_maintenance(
    notice_id: uuid.UUID, request: Request, op: Op, session: SystemSession, settings: SettingsDep
) -> list[maintenance.NoticeOut]:
    n = session.get(MaintenanceNotice, notice_id)
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Message introuvable")
    _journal(session, request, op, None, f"Bandeau de maintenance retiré : {n.message[:120]}")
    session.delete(n)
    session.commit()
    return maintenance.current(session)
