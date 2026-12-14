import asyncio
import logging
import math
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

import app.planning.task_history as _task_history  # noqa: F401  (historique des tâches, lot CG)
from app.agile.backlog_import import router as backlog_import_router
from app.agile.features import router as features_router
from app.agile.flow_metrics import router as flow_router
from app.agile.metrics import router as metrics_router
from app.agile.poker import router as poker_router
from app.agile.retro import router as retro_router
from app.agile.scale import router as scale_router
from app.agile.sprint_planning import router as planning_router
from app.agile.sprints import router as sprints_router
from app.agile.steering import router as steering_router
from app.agile.work_items import router as work_items_router
from app.ai.expert_admin import router as expert_admin_router
from app.ai.routes import router as ai_router
from app.arbitrage.arbitrage import router as peak_router
from app.arbitrage.escalation import router as escalation_router
from app.arbitrage.reassign import router as reassign_router
from app.arbitrage.replay import router as replay_router
from app.budget.authorisation import router as authorisation_router
from app.budget.budget import router as budget_router
from app.budget.budget_import import router as budget_import_router
from app.budget.credits import router as credits_router
from app.budget.funding import router as funding_router
from app.budget.programme_budget import router as programme_budget_router
from app.budget.workbook import router as budget_workbook_router
from app.collaboration.channels import router as channels_router
from app.collaboration.context import router as context_router
from app.collaboration.discussion import router as discussion_router
from app.collaboration.docauth import router as docauth_router
from app.collaboration.exchanges import router as exchanges_router
from app.collaboration.feedback import router as feedback_router
from app.collaboration.files import public as share_public_router
from app.collaboration.files import router as files_router
from app.collaboration.handover import router as handover_router
from app.collaboration.help import router as help_router
from app.collaboration.inbound import router as inbound_router
from app.collaboration.mailbox import router as mailbox_router
from app.collaboration.network_folder import router as network_folder_router
from app.collaboration.notify import router as notify_router
from app.collaboration.storage import router as storage_router
from app.collaboration.storage_admin import router as storage_admin_router
from app.collaboration.thread import router as thread_router
from app.collaboration.vendor_folders import router as vendor_folders_router
from app.collaboration.work import router as work_router
from app.compliance.routes import router as compliance_router
from app.core import (
    background,
    doc_accounts,  # noqa: F401  (écouteur des départs, 1.0.2)
    kerberos,
    refusals,
)
from app.core.bodylimit import BodyLimit
from app.core.checks import check, check_database_account
from app.core.config import get_settings
from app.core.db import Admission, SessionLocal, UnitOfWork, system
from app.core.exports import router as exports_router
from app.core.extensions import REGISTRY, load_pro
from app.core.i18n import REQUEST_LANG, clean
from app.core.observability import RequestLog, flush_periodically
from app.core.observability import flush as flush_error_tally
from app.core.origin import OriginCheck
from app.core.privacy import router as privacy_router
from app.core.version import VERSION
from app.governance import committee_session  # noqa: F401  (routes du comité en séance)
from app.governance.agenda import public as calendar_public_router
from app.governance.agenda import router as agenda_router
from app.governance.bodies import router as bodies_router
from app.governance.committee import router as committee_router
from app.governance.committee_pdf import router as committee_pdf_router
from app.governance.instances import router as instances_router
from app.governance.recordings import router as recordings_router
from app.identity.account import ensure_admin
from app.identity.account import router as account_router
from app.identity.api_access import router as api_access_router
from app.identity.assisted import router as assisted_router
from app.identity.backup_phrase import router as backup_phrase_router
from app.identity.directory import router as directory_router
from app.identity.invitations import router as invitations_router
from app.identity.invited import router as invited_router
from app.identity.mailtest import router as mailtest_router
from app.identity.management import admin_router as hosting_router
from app.identity.management import router as management_router
from app.identity.management_errors import router as management_errors_router
from app.identity.oauth import router as oauth_router
from app.identity.oauth_admin import router as oauth_admin_router
from app.identity.oauth_tokens import router as oauth_tokens_router
from app.identity.passkeys import router as passkeys_router
from app.identity.second_factor import router as second_factor_router
from app.identity.security import SecurityHeaders
from app.identity.security import router as security_router
from app.identity.sso import router as sso_router
from app.identity.training import router as training_router
from app.models import Tenant
from app.organisation.antivirus import router as antivirus_router
from app.organisation.bulk_import import router as bulk_import_router
from app.organisation.crew import router as crew_router
from app.organisation.dashboard_layout import router as dashboard_layout_router
from app.organisation.favorites import router as favorites_router
from app.organisation.labels import router as labels_router
from app.organisation.modules import router as modules_router
from app.organisation.setup import router as setup_router
from app.organisation.suggestions import router as suggestions_router
from app.organisation.trial_data import router as trial_data_router
from app.planning.batch import router as task_batch_router
from app.planning.imports import router as import_router
from app.planning.plan import router as plan_router
from app.platform.maintenance import router as maintenance_router
from app.platform.platform import router as platform_router
from app.portfolio import week  # noqa: F401  (déclare /api/portfolio/week)
from app.portfolio.alerts import router as alerts_router
from app.portfolio.api import router
from app.portfolio.benefits import router as benefits_router
from app.portfolio.dashboard_pdf import router as dashboard_pdf_router
from app.portfolio.indicators import router as indicators_router
from app.portfolio.priorities import router as priorities_router
from app.portfolio.programme_benefits import router as programme_benefits_router
from app.portfolio.project_links import router as project_links_router
from app.portfolio.roadmap import router as roadmap_router
from app.portfolio.sites import router as sites_router
from app.portfolio.views import router as views_router
from app.projects.attach import router as attach_router
from app.projects.codes import router as codes_router
from app.projects.create import router as create_router
from app.projects.dossier import router as dossier_router
from app.projects.projection import router as projection_router
from app.projects.projects import router as projects_router
from app.projects.quality import router as quality_router
from app.projects.relations import router as relations_router
from app.projects.sponsor import router as sponsor_router
from app.projects.trash import router as trash_router
from app.publicapi.mcp import router as mcp_router
from app.publicapi.v1 import router as v1_router
from app.requests.lineup import router as lineup_router
from app.requests.project_scores import router as project_scores_router
from app.resources.absence_import import router as absence_import_router
from app.resources.approvals import router as approvals_router
from app.resources.charge import router as charge_router
from app.resources.demand import router as demand_router
from app.resources.teams import router as teams_router
from app.resources.timesheet import router as timesheet_router
from app.risks.cross_risks import router as cross_risks_router
from demo.seed import seed_demo


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    with system(SessionLocal()) as session:  # démarrage : accès système (db.SYSTEM_USES)
        check_database_account(session, settings)
        # Plusieurs processus (SETLINE_WORKERS) démarrent ensemble : un seul à la fois prépare
        # les données, les autres attendent et les trouvent faites
        locked = session.get_bind().dialect.name == "postgresql"
        if locked:
            session.execute(text("select pg_advisory_lock(727001)"))
        try:
            if settings.seed_demo:
                seed_demo(session)
            ensure_admin(session, settings)
        finally:
            if locked:
                session.commit()  # commit volontaire : démarrage, hors requête
                session.execute(text("select pg_advisory_unlock(727001)"))
                session.commit()  # commit volontaire : démarrage, verrou rendu
        try:
            real = session.scalar(select(func.count()).where(Tenant.is_demo.is_(False))) or 0
        except SQLAlchemyError:  # base pas encore migrée (tests) : rien à contrôler
            real = 0
    logging.getLogger("setline").info("Setlines %s", VERSION)
    check(settings, real)
    # Dossier réseau (1.0.8) : krb5.conf et table de clés de ce processus, si réglé sans défaut
    kerberos.start(settings)
    # Compteurs d'erreurs versés chaque minute, même sans trafic (1.0.0)
    ticker = asyncio.create_task(flush_periodically())
    try:
        yield
    finally:
        ticker.cancel()
    # Envois en cours (courriels, canaux) : jusqu'à 25 s pour finir, sous les 30 s que Docker
    # laisse à l'API avant de la couper (1.0.6, E9 de l'audit 1.0.5)
    await asyncio.to_thread(background.drain)
    # Compteurs d'erreurs pas encore versés (0.8.1, lot 4d) : avant que le processus s'arrête
    try:
        flush_error_tally()
    except Exception:  # base déjà fermée ou pas migrée (tests) : rien de plus à faire
        logging.getLogger("setline").warning("Compteurs d'erreurs non versés à l'arrêt")


# Documentation interactive de l'API en développement seulement (B-08, rc.25)
_docs = get_settings().env == "development"
app = FastAPI(
    title="Setlines API",
    version=VERSION,
    lifespan=lifespan,
    docs_url="/docs" if _docs else None,
    redoc_url="/redoc" if _docs else None,
    openapi_url="/openapi.json" if _docs else None,
)
# Innermost: one commit per request, just before the response is sent (B-16, rc.26)
app.add_middleware(UnitOfWork)
app.add_middleware(SecurityHeaders)


class RequestLanguage:
    """Langue de l'écran qui fait la requête (en-tête `X-Setline-Lang`, lot LB) : notifications
    lues et courriels composés pendant la requête la suivent à défaut de langue du compte."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.inner(scope, receive, send)
        value = dict(scope.get("headers") or []).get(b"x-setline-lang", b"").decode("latin-1")
        token = REQUEST_LANG.set(clean(value))
        try:
            await self.inner(scope, receive, send)
        finally:
            REQUEST_LANG.reset(token)


app.add_middleware(RequestLanguage)


def _printable(value):
    """Une saisie NaN ou infinie ne se sérialise pas en JSON : elle est rendue en texte."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {k: _printable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_printable(v) for v in value]
    return value


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Comme la réponse 422 de FastAPI, mais sans erreur 500 sur une valeur non finie (U03)."""
    detail = jsonable_encoder(_printable(exc.errors()))
    body = {"detail": detail, "code": "validation.failed"}
    field = _first_field(exc.errors())
    if field:
        body["field"] = field
    refusals.notify(422, "validation.failed")
    return JSONResponse(status_code=422, content=body)


def _first_field(errors) -> str | None:
    """Le premier champ désigné par une erreur de validation (`loc`, sans « body »)."""
    for error in errors:
        names = [x for x in error.get("loc", ()) if isinstance(x, str) and x != "body"]
        if names:
            return names[-1]
    return None


@app.exception_handler(StarletteHTTPException)
async def refusal(request: Request, exc: StarletteHTTPException) -> Response:
    """Tout refus de l'API (0.8.1) : `detail` inchangé, plus son `code` stable et son champ."""
    headers = getattr(exc, "headers", None)
    if exc.status_code in (204, 304):
        return Response(status_code=exc.status_code, headers=headers)
    return JSONResponse(refusals.body_of(exc), status_code=exc.status_code, headers=headers)


app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_credentials=True,
    # En-têtes nommés (B-08, rc.25) : ceux que l'interface envoie, rien d'autre
    allow_headers=["Content-Type", "X-Setline-Lang", "If-Match"],
)
# Ajouté en dernier, donc le plus extérieur : l'attente se fait avant toute connexion à la base
app.add_middleware(Admission)
# Écritures par cookie venues d'un autre site refusées (1.0.0 ; intrusion 0.8.1, F3)
app.add_middleware(OriginCheck)
# Corps de requête plafonné avant l'attente et toute lecture (1.0.0 ; intrusion 0.8.1, M2)
app.add_middleware(BodyLimit)
# Plus extérieur encore (0.8.1, lot 4d ; seul ServerErrorMiddleware de Starlette l'entoure) :
# identifiant de requête, journal d'une ligne par requête et erreur 500 en JSON, attente à
# l'admission comprise dans la durée
app.add_middleware(RequestLog)
app.include_router(router)
app.include_router(create_router)
app.include_router(attach_router)
# Dossiers et tableau de bord en PDF, alertes ciblées (0.3.0) : une inscription
for extra_router in (
    dossier_router,
    committee_pdf_router,
    dashboard_pdf_router,
    alerts_router,
    funding_router,
):
    app.include_router(extra_router)
app.include_router(peak_router)
app.include_router(indicators_router)
app.include_router(lineup_router)
app.include_router(project_scores_router)
app.include_router(compliance_router)
app.include_router(priorities_router)
app.include_router(exports_router)
app.include_router(instances_router)
app.include_router(escalation_router)
app.include_router(reassign_router)
app.include_router(handover_router)
app.include_router(sponsor_router)
app.include_router(roadmap_router)
app.include_router(work_router)
# Avant les équipes : « /api/teams/demand » ne doit pas être lu comme un identifiant
app.include_router(demand_router)
app.include_router(teams_router)
app.include_router(charge_router)
app.include_router(thread_router)
app.include_router(timesheet_router)
app.include_router(approvals_router)
app.include_router(absence_import_router)
app.include_router(views_router)
app.include_router(modules_router)
app.include_router(suggestions_router)
app.include_router(project_links_router)
app.include_router(replay_router)
app.include_router(work_items_router)
app.include_router(trash_router)
app.include_router(flow_router)
app.include_router(files_router)
app.include_router(docauth_router)
app.include_router(storage_router)
app.include_router(network_folder_router)
app.include_router(storage_admin_router)
app.include_router(favorites_router)
app.include_router(dashboard_layout_router)
app.include_router(context_router)
app.include_router(labels_router)
app.include_router(sites_router)
app.include_router(share_public_router)
app.include_router(agenda_router)
app.include_router(calendar_public_router)
app.include_router(inbound_router)
app.include_router(mailbox_router)
app.include_router(planning_router)
app.include_router(scale_router)
app.include_router(features_router)
app.include_router(steering_router)
app.include_router(notify_router)
app.include_router(recordings_router)
app.include_router(sprints_router)
app.include_router(backlog_import_router)
app.include_router(retro_router)
app.include_router(metrics_router)
app.include_router(poker_router)
app.include_router(ai_router)
app.include_router(expert_admin_router)
app.include_router(invitations_router)
app.include_router(sso_router)
app.include_router(directory_router)
app.include_router(training_router)
app.include_router(api_access_router)
app.include_router(oauth_admin_router)
app.include_router(invited_router)
app.include_router(vendor_folders_router)
app.include_router(oauth_router)
app.include_router(oauth_tokens_router)
app.include_router(v1_router)
app.include_router(mcp_router)
app.include_router(channels_router)
app.include_router(budget_router)
app.include_router(credits_router)
app.include_router(budget_workbook_router)
app.include_router(programme_budget_router)
app.include_router(authorisation_router)
app.include_router(budget_import_router)
app.include_router(maintenance_router)
app.include_router(management_router)
app.include_router(management_errors_router)
app.include_router(hosting_router)
app.include_router(discussion_router)
app.include_router(exchanges_router)
app.include_router(security_router)
app.include_router(second_factor_router)
app.include_router(passkeys_router)
app.include_router(assisted_router)
app.include_router(antivirus_router)
app.include_router(mailtest_router)
app.include_router(backup_phrase_router)
app.include_router(trial_data_router)
app.include_router(platform_router)
app.include_router(privacy_router)
app.include_router(help_router)
app.include_router(quality_router)
app.include_router(setup_router)
app.include_router(projection_router)
app.include_router(bulk_import_router)
app.include_router(import_router)
app.include_router(account_router)
app.include_router(crew_router)
app.include_router(cross_risks_router)
app.include_router(programme_benefits_router)
app.include_router(benefits_router)
app.include_router(feedback_router)
app.include_router(relations_router)
app.include_router(codes_router)
app.include_router(committee_router)
app.include_router(bodies_router)
app.include_router(projects_router)
app.include_router(task_batch_router)
app.include_router(plan_router)
# Version Pro (0.6.0, lot 1) : ses routes s'ajoutent si `app.pro` est dans l'image ; sans lui,
# le socle démarre seul et ces adresses répondent 404
load_pro()
for pro_router in REGISTRY.routers:
    app.include_router(pro_router)
