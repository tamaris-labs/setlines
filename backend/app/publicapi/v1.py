"""API publique, version 1 (0.3.2) : petite, documentée, stable.

Chaque route reçoit le contexte de droits du jeton (`core/auth.token_context`) et appelle la même
fonction que l'écran : un projet invisible est introuvable, montants et risques sont retirés
selon le rôle, un projet confidentiel vu d'au-dessus n'est pas listé. Aucune requête directe en
base ici. Lecture dans le socle ; écriture (créer une action, commenter un projet, déposer une
demande) en version Pro, avec un jeton de portée « write » ; jamais une suppression ni un montant.

Promesse de stabilité : les noms des schémas (`Public…`) et des champs ne changent pas ; un champ
peut s'ajouter ; un changement incompatible ouvrira `/api/v2`, la v1 restant servie.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Query
from fastapi.openapi.utils import get_openapi
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from app.core.auth import TokenCtx
from app.core.extensions import REGISTRY
from app.core.refusals import document_errors
from app.core.version import VERSION

router = APIRouter(prefix="/api/v1", tags=["v1"])

Weather = Literal["calm", "swell", "rough"]


# --- Schémas publics (noms stables) ---


class WhoAmI(BaseModel):
    """La personne au nom de qui le jeton agit."""

    user_id: uuid.UUID
    name: str
    organisation: str
    token: str
    scope: Literal["read", "write"]
    expires_at: datetime
    today: date


class PublicProject(BaseModel):
    """Un projet visible par la personne. Montants vides si elle n'a pas à les voir."""

    id: uuid.UUID
    code: str | None = Field(default=None, description="Code lisible : P-12")
    parent_id: uuid.UUID | None
    name: str
    kind: str
    status: str
    method: str
    weather: Weather | None = Field(description="État de la mer : calm, swell ou rough")
    progress: int | None = Field(description="Avancement en %")
    manager: str | None
    portfolio: str | None
    start_date: date | None
    end_date: date | None
    budget_planned: float | None
    budget_committed: float | None
    budget_spent: float | None
    protected_milestone_at_risk: bool


class PublicMilestone(BaseModel):
    id: uuid.UUID
    code: str | None = Field(default=None, description="Code lisible : T-40")
    name: str
    due_date: date
    planned_date: date
    done: bool
    protected: bool
    late: bool = Field(description="Date protégée menacée par le planning")
    overdue: bool = Field(description="Non atteint, date passée")


class PublicRisk(BaseModel):
    id: uuid.UUID
    code: str | None = Field(default=None, description="Code lisible : R-7")
    label: str
    severity: str
    criticality: int
    state: str
    action: str | None
    due_date: date | None
    closed: bool


class PublicWeatherReport(BaseModel):
    weather: Weather
    comment: str | None
    author: str | None
    reported_at: datetime


class PublicProjectDetail(PublicProject):
    objective: str | None
    milestones: list[PublicMilestone]
    #: Vide pour qui n'a pas à voir les risques du projet
    risks: list[PublicRisk]
    weather_history: list[PublicWeatherReport]


class PublicAction(BaseModel):
    id: uuid.UUID
    code: str | None = Field(default=None, description="Code lisible : A-3")
    project_id: uuid.UUID
    project: str
    text: str
    owner: str | None
    due_date: date | None
    done: bool
    late: bool


class PublicDecision(BaseModel):
    id: uuid.UUID
    code: str | None = Field(default=None, description="Code lisible : DC-5")
    project_id: uuid.UUID
    text: str
    decided_on: date
    meeting: str | None
    replaced: bool


class PublicPortfolio(BaseModel):
    """Indicateurs du portefeuille visible. Montants vides sans le droit de les voir."""

    projects: int
    weather: dict[str, int]
    budget_planned: float | None
    budget_committed: float | None
    budget_spent: float | None
    progress_weighted: int
    protected_milestones_at_risk: int
    #: Projets que la personne ne lit pas : les totaux sont alors partiels
    hidden: int


class PublicActionIn(BaseModel):
    text: str = Field(min_length=3, max_length=2000)
    owner_id: uuid.UUID | None = Field(default=None, description="Porteur, membre du projet")
    due_date: date | None = None


class PublicCommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=10_000)


class PublicRequestIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    need: str = Field(min_length=10, max_length=10_000)
    benefits: str | None = Field(default=None, max_length=10_000)
    urgency: Literal["low", "normal", "high", "critical"] = "normal"
    desired_date: date | None = None


class PublicCreated(BaseModel):
    id: uuid.UUID
    #: Numéro de la demande déposée ; vide sinon
    number: int | None = None


# --- Passage des schémas de l'écran aux schémas publics ---


def _project(p) -> dict:
    return {
        "id": p.id,
        "code": p.code,
        "parent_id": p.parent_id,
        "name": p.name,
        "kind": str(p.kind),
        "status": str(p.status),
        "method": str(p.method),
        "weather": p.weather,
        "progress": p.progress,
        "manager": p.manager,
        "portfolio": p.portfolio.name if p.portfolio else None,
        "start_date": p.start_date,
        "end_date": p.end_date,
        "budget_planned": p.budget_planned,
        "budget_committed": p.budget_committed,
        "budget_spent": p.budget_spent,
        "protected_milestone_at_risk": p.protected_milestone_at_risk,
    }


def _flat(items) -> list:
    out = []
    for p in items:
        out.append(p)
        out.extend(_flat(p.children))
    return out


def _action(a) -> PublicAction:
    return PublicAction(
        id=a.id,
        code=a.code,
        project_id=a.project_id,
        project=a.project,
        text=a.text,
        owner=a.owner,
        due_date=a.due_date,
        done=a.done,
        late=a.late,
    )


def _detail(ctx, project_id: uuid.UUID) -> PublicProjectDetail:
    from app.projects.projects import read_project

    d = read_project(project_id, ctx)
    return PublicProjectDetail(
        **_project(d),
        objective=d.objective,
        milestones=[
            PublicMilestone(
                id=m.id,
                code=m.code,
                name=m.name,
                due_date=m.due_date,
                planned_date=m.planned_date,
                done=m.done,
                protected=m.protected,
                late=m.late,
                overdue=m.overdue,
            )
            for m in d.milestones
        ],
        risks=[
            PublicRisk(
                id=r.id,
                code=r.code,
                label=r.label,
                severity=str(r.severity),
                criticality=r.criticality,
                state=str(r.state),
                action=r.action,
                due_date=r.due_date,
                closed=r.closed,
            )
            for r in d.risks
        ],
        weather_history=[
            PublicWeatherReport(
                weather=w.weather, comment=w.comment, author=w.author, reported_at=w.created_at
            )
            for w in d.weather_history
        ],
    )


# --- Lecture (socle) ---


@router.get("/me", response_model=WhoAmI, summary="La personne au nom de qui le jeton agit")
def who_am_i(ctx: TokenCtx) -> WhoAmI:
    assert ctx.token is not None
    return WhoAmI(
        user_id=ctx.user.id,
        name=ctx.user.name,
        organisation=ctx.tenant.name,
        token=ctx.token.name,
        scope=ctx.token.scope,  # type: ignore[arg-type]
        expires_at=ctx.token.expires_at,
        today=ctx.today,
    )


@router.get("/projects", response_model=list[PublicProject], summary="Projets visibles")
def list_projects(
    ctx: TokenCtx,
    search: str | None = Query(default=None, max_length=100, description="Morceau du nom"),
    status: str | None = Query(default=None, max_length=20, description="État du projet"),
    weather: Weather | None = None,
) -> list[PublicProject]:
    """Projets et sous-projets que la personne lit, à plat (`parent_id` dit la hiérarchie). Un
    projet confidentiel vu d'au-dessus n'est pas listé."""
    from app.portfolio.api import list_projects as screen

    rows = [p for p in _flat(screen(ctx)) if not p.masked]
    needle = (search or "").strip().lower()
    if needle:
        rows = [p for p in rows if needle in p.name.lower()]
    if status:
        rows = [p for p in rows if str(p.status) == status]
    if weather:
        rows = [p for p in rows if p.weather == weather]
    return [PublicProject(**_project(p)) for p in rows]


@router.get(
    "/projects/{project_id}", response_model=PublicProjectDetail, summary="Fiche d'un projet"
)
def read_project(project_id: uuid.UUID, ctx: TokenCtx) -> PublicProjectDetail:
    """Fiche, jalons, risques (selon le rôle) et historique de la météo."""
    return _detail(ctx, project_id)


@router.get(
    "/projects/{project_id}/milestones",
    response_model=list[PublicMilestone],
    summary="Jalons d'un projet",
)
def milestones(project_id: uuid.UUID, ctx: TokenCtx) -> list[PublicMilestone]:
    return _detail(ctx, project_id).milestones


@router.get(
    "/projects/{project_id}/risks",
    response_model=list[PublicRisk],
    summary="Risques d'un projet (selon le rôle)",
)
def risks(project_id: uuid.UUID, ctx: TokenCtx) -> list[PublicRisk]:
    return _detail(ctx, project_id).risks


@router.get(
    "/projects/{project_id}/weather",
    response_model=list[PublicWeatherReport],
    summary="Historique de la météo d'un projet",
)
def weather_history(project_id: uuid.UUID, ctx: TokenCtx) -> list[PublicWeatherReport]:
    return _detail(ctx, project_id).weather_history


@router.get(
    "/projects/{project_id}/actions",
    response_model=list[PublicAction],
    summary="Actions d'un projet",
)
def project_actions(project_id: uuid.UUID, ctx: TokenCtx) -> list[PublicAction]:
    from app.governance.instances import project_actions as screen

    return [_action(a) for a in screen(project_id, ctx)]


@router.get(
    "/projects/{project_id}/decisions",
    response_model=list[PublicDecision],
    summary="Registre des décisions d'un projet",
)
def project_decisions(project_id: uuid.UUID, ctx: TokenCtx) -> list[PublicDecision]:
    from app.governance.instances import register

    return [
        PublicDecision(
            id=d.id,
            code=d.code,
            project_id=d.project_id,
            text=d.text,
            decided_on=d.decided_on,
            meeting=d.meeting,
            replaced=d.replaced,
        )
        for d in register(project_id, ctx)
    ]


@router.get("/me/actions", response_model=list[PublicAction], summary="Mes actions ouvertes")
def my_actions(ctx: TokenCtx) -> list[PublicAction]:
    from app.governance.instances import my_actions as screen

    return [_action(a) for a in screen(ctx)]


@router.get(
    "/portfolio", response_model=PublicPortfolio, summary="Indicateurs du portefeuille visible"
)
def portfolio(ctx: TokenCtx) -> PublicPortfolio:
    from app.portfolio.api import portfolio_summary

    s = portfolio_summary(ctx)
    return PublicPortfolio(
        projects=s.projects,
        weather={str(k): v for k, v in s.weather.items()},
        budget_planned=s.budget_planned,
        budget_committed=s.budget_committed,
        budget_spent=s.budget_spent,
        progress_weighted=s.progress_weighted,
        protected_milestones_at_risk=s.protected_milestones_at_risk,
        hidden=s.hidden,
    )


# --- Écriture : version Pro (`app/pro/api_write.py`, 0.6.0), inscrite au registre ---


# --- Documentation servie par l'instance, sans ressource extérieure ---

_SPEC: dict = {}


def spec() -> dict:
    """OpenAPI de la v1 seulement (les routes internes n'y sont pas)."""
    if not _SPEC:
        # Les routes d'écriture de la Pro, si elle est là, sous le même préfixe
        extra = [
            r
            for pro in REGISTRY.routers
            for r in pro.routes
            if getattr(r, "path", "").startswith("/api/v1/")
        ]
        routes = [r for r in [*router.routes, *extra] if getattr(r, "include_in_schema", False)]
        out = get_openapi(
            title="API Setlines",
            version=f"1 (Setlines {VERSION})",
            description=(
                "API publique de Setlines, version 1. Chaque requête porte un jeton personnel "
                "(`Authorization: Bearer stl_…`) créé dans Mes sessions : elle agit au nom de la "
                "personne, avec ses droits et rien de plus. Lecture dans le socle ; écriture en "
                "version Pro, avec un jeton de portée « write ». Débit : 120 requêtes par minute "
                "et par jeton. Stabilité : un champ peut s'ajouter ; un changement incompatible "
                "ouvrira /api/v2."
            ),
            routes=routes,
        )
        out.setdefault("components", {})["securitySchemes"] = {
            "jeton": {"type": "http", "scheme": "bearer", "bearerFormat": "stl_…"}
        }
        out["security"] = [{"jeton": []}]
        _SPEC.update(document_errors(out))  # corps des refus et codes stables (0.8.1)
    return _SPEC


@router.get("/openapi.json", include_in_schema=False)
def openapi_v1() -> JSONResponse:
    return JSONResponse(spec())


@router.get("/docs", include_in_schema=False, response_class=HTMLResponse)
def docs_v1() -> HTMLResponse:
    from app.publicapi.reference import PAGE

    return HTMLResponse(
        PAGE,
        headers={
            "Cache-Control": "no-cache",
            # Rien d'extérieur : la page ne lit que la spécification de l'instance
            "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; "
            "style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'none'",
        },
    )
