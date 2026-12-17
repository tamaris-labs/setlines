"""Demandes (lot L6b, cahier des charges section 8 sexies).

Une demande est une idée ou une expression de besoin, avant qu'elle devienne (ou non) un projet.

Qui fait quoi :
- déposer : tout membre de l'organisation, lecteur compris (pas les invités ni les prestataires) ;
- voir : le demandeur ses demandes ; l'instructeur celles de son périmètre ; la direction toutes ;
- instruire (orienter, estimer, noter, changer le statut, créer le projet) : un responsable ou
  plus sur le portefeuille visé, sa direction ou l'organisation — les mêmes personnes qui peuvent
  y créer un projet ; une demande sans portefeuille est instruite au niveau de l'organisation ;
- modifier le contenu : le demandeur tant que la demande est déposée ; la retirer, tant qu'elle
  n'est pas décidée ;
- régler les critères de priorisation : l'administrateur.

Une demande invisible est « introuvable » (404), une action interdite est refusée (403).
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import timedelta

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from app.collaboration.notify import notify
from app.core.access import LEVEL
from app.core.auth import Context, Ctx, SettingsDep, load_actor
from app.core.refusals import Refusal, invalid
from app.core.switches import module_off, require_module
from app.models import (
    AccountType,
    Membership,
    OrgUnit,
    Portfolio,
    ProjectType,
    Request,
    RequestCriterion,
    RequestEvent,
    RequestScore,
    RequestStatus,
    Risk,
    RiskState,
    Role,
    RoleAssignment,
    Scope,
    Team,
    Theme,
    User,
)
from app.projects.create import _apply, _template, creatable_portfolios, new_project
from app.projects.projects import detail, log
from app.requests.completeness import missing, require_complete
from app.requests.scoring import DEFAULT_CRITERIA, PRIVATE_CRITERIA
from app.schemas import (
    CriterionIn,
    CriterionOut,
    LineupOptions,
    NamedRef,
    PortfolioRef,
    ProjectCreate,
    ProjectDetail,
    RequestCommentIn,
    RequestDetail,
    RequestEventOut,
    RequestIn,
    RequestOut,
    RequestPatch,
    RequestProjectIn,
    RequestStatusIn,
)

router = APIRouter(prefix="/api/requests", tags=["demandes"])

STATUS_LABEL = {
    RequestStatus.submitted: "déposée",
    RequestStatus.review: "en instruction",
    RequestStatus.arbitration: "à arbitrer",
    RequestStatus.accepted: "acceptée",
    RequestStatus.rejected: "refusée",
    RequestStatus.on_hold: "en attente",
    RequestStatus.withdrawn: "retirée",
}
#: Statuts qu'un instructeur peut donner
INSTRUCTOR_STATUSES = {
    RequestStatus.review,
    RequestStatus.arbitration,
    RequestStatus.accepted,
    RequestStatus.rejected,
    RequestStatus.on_hold,
}
#: Une décision s'explique au demandeur
NEEDS_COMMENT = {RequestStatus.rejected, RequestStatus.on_hold}
DECIDED = {RequestStatus.accepted, RequestStatus.rejected, RequestStatus.withdrawn}


# --- Score (pur) ---


def score_of(values: dict, criteria: list[RequestCriterion]) -> tuple[int | None, int]:
    """Score sur 100 : moyenne des notes (0 à 5) pondérée par le poids des critères actifs.

    Seuls les critères notés comptent ; sans aucune note, pas de score. Renvoie aussi le nombre
    de critères notés, pour dire si la notation est complète.
    """
    from app.requests.scoring import weighted

    rated = [(c.weight, values[c.id]) for c in criteria if c.active and c.id in values]
    return weighted(rated), len(rated)


# --- Droits ---


def _direction(ctx: Context) -> bool:
    """Pilote ou administrateur sur toute l'organisation : voit et instruit toutes les demandes."""
    role = ctx.actor.tenant_role()
    return role is not None and LEVEL[role] >= LEVEL[Role.pilot]


def _instructed(ctx: Context) -> set:
    key = "lineup:instructed"
    if key not in ctx._cache:
        ctx._cache[key] = {p.id for p in creatable_portfolios(ctx)}
    return ctx._cache[key]


def can_instruct(ctx: Context, r: Request) -> bool:
    if not ctx.actor.is_member:
        return False
    if _direction(ctx):
        return True
    if r.portfolio_id is None:
        role = ctx.actor.tenant_role()
        return role is not None and LEVEL[role] >= LEVEL[Role.manager]
    return r.portfolio_id in _instructed(ctx)


def sees_estimate(ctx: Context, r: Request) -> bool:
    """Le montant estimé d'une demande suit la règle des montants (R4, 0.2.1)."""
    return can_instruct(ctx, r) or (
        ctx.actor.is_member
        and any(g.role == Role.reader and g.scope != Scope.project for g in ctx.actor.grants)
    )


def instructors(ctx: Context, r: Request) -> list[uuid.UUID]:
    """Qui prévenir d'une demande : les responsables du portefeuille visé, à défaut les pilotes
    et l'administration de l'organisation (audit demandeur du 12 novembre). Jamais l'auteur."""
    portfolio, direction = _instructor_split(ctx, r)
    return portfolio or direction


def _instructor_split(ctx: Context, r: Request) -> tuple[list[uuid.UUID], list[uuid.UUID]]:
    """Responsables du portefeuille visé, et direction (pilotes, administration)."""
    members = ctx.session.scalars(
        select(Membership).where(Membership.tenant_id == ctx.tenant.id, Membership.active.is_(True))
    )
    direction, portfolio = [], []
    for m in members:
        if m.user_id == ctx.user.id:
            continue
        actor = load_actor(ctx.session, m)
        role = actor.tenant_role()
        if role is not None and LEVEL[role] >= LEVEL[Role.pilot]:
            direction.append(m.user_id)
        elif r.portfolio_id is not None and actor.is_member:
            other = replace(ctx, actor=actor, user=m.user, membership=m, _cache={})
            if r.portfolio_id in {p.id for p in creatable_portfolios(other)}:
                portfolio.append(m.user_id)
    return portfolio, direction


def _instructed_by(ctx: Context, r: Request) -> tuple[list[str], bool]:
    """Pour le demandeur (E20) : qui instruit sa demande, par leur nom, et si c'est la direction
    faute de portefeuille ou de responsable de portefeuille."""
    portfolio, direction = _instructor_split(ctx, r)
    ids = portfolio or direction
    names = sorted(u.name for u in ctx.session.scalars(select(User).where(User.id.in_(ids))))
    return names[:3], not portfolio


def can_edit_request(ctx: Context, r: Request) -> bool:
    """Modifier le contenu : le demandeur tant que la demande est déposée, l'instructeur tant
    qu'elle n'est pas décidée."""
    mine = r.requester_id == ctx.user.id
    return (mine and r.status == RequestStatus.submitted) or (
        can_instruct(ctx, r) and r.status not in DECIDED
    )


def can_see(ctx: Context, r: Request) -> bool:
    return ctx.actor.is_member and (r.requester_id == ctx.user.id or can_instruct(ctx, r))


def _get(ctx: Context, request_id: uuid.UUID) -> Request:
    ctx.require_member()
    r = ctx.session.get(Request, request_id)
    if r is None or r.tenant_id != ctx.tenant.id or not can_see(ctx, r):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Demande introuvable")
    return r


def _forbidden(message: str) -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, message)


def _check_ref(ctx: Context, model, value, label: str, field: str) -> None:
    if value is None:
        return
    row = ctx.session.get(model, value)
    if row is None or row.tenant_id != ctx.tenant.id:
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "request.value_unknown",
            "{label} inconnu(e)",
            {"label": label},
            field=field,
        )


# --- Restitution ---


def _criteria(ctx: Context, active_only: bool = False) -> list[RequestCriterion]:
    rows = list(
        ctx.session.scalars(
            select(RequestCriterion)
            .where(RequestCriterion.tenant_id == ctx.tenant.id)
            .order_by(RequestCriterion.sort_order, RequestCriterion.name)
        )
    )
    return [c for c in rows if c.active] if active_only else rows


def _named(ctx: Context, model, value) -> NamedRef | None:
    row = ctx.session.get(model, value) if value else None
    return NamedRef(id=row.id, name=row.name) if row else None


def _row(ctx: Context, r: Request, criteria) -> dict:
    score, scored = score_of({s.criterion_id: s.value for s in r.scores}, criteria)
    if module_off(ctx.tenant, "scoring"):  # notation coupée (0.5.3) : notes retirées
        score, scored = None, 0
    mine, instruct = r.requester_id == ctx.user.id, can_instruct(ctx, r)
    return {
        "id": r.id,
        "number": r.number,
        "code": r.code,
        "title": r.title,
        "requester_name": r.requester_name,
        "mine": mine,
        "org_unit": _named(ctx, OrgUnit, r.org_unit_id),
        "portfolio": _named(ctx, Portfolio, r.portfolio_id),
        "type": _named(ctx, ProjectType, r.type_id),
        "theme": _named(ctx, Theme, r.theme_id),
        "urgency": r.urgency,
        "desired_date": r.desired_date,
        "status": r.status,
        "score": score,
        "scored": scored,
        # Montant estimé : à qui instruit la demande et à la lecture de direction, pas au lecteur
        # ni au contributeur qui l'a déposée (R4, 0.2.1)
        "estimate_budget": float(r.estimate_budget)
        if r.estimate_budget is not None and sees_estimate(ctx, r)
        else None,
        "project_id": r.project_id,
        "created_at": r.created_at,
        "updated_at": r.updated_at or r.created_at,
        "can_instruct": instruct,
        # À compléter (P2, 0.6.5) : vu du déposant et de l'instructeur seulement
        "missing": missing(ctx, r) if mine or instruct else [],
    }


def request_out(ctx: Context, r: Request) -> RequestOut:
    return RequestOut(**_row(ctx, r, _criteria(ctx)))


#: Nombre de demandes tranchées nécessaires pour annoncer un délai habituel
MIN_DECIDED_FOR_DELAY = 3


def typical_delay_days(ctx: Context) -> int | None:
    """Délai habituel d'instruction (0.1.12, N42) : médiane, en jours, entre le dépôt et la
    première décision (acceptée ou refusée) des demandes de l'organisation. Un nombre seul, sans
    contenu de demande : le demandeur sait sous quel délai attendre une réponse."""
    rows = ctx.session.execute(
        select(Request.id, Request.created_at, func.min(RequestEvent.created_at))
        .join(RequestEvent, RequestEvent.request_id == Request.id)
        .where(
            Request.tenant_id == ctx.tenant.id,
            RequestEvent.status.in_([RequestStatus.accepted, RequestStatus.rejected]),
        )
        .group_by(Request.id, Request.created_at)
    ).all()
    days = sorted(max(0, (decided - created).days) for _, created, decided in rows)
    if len(days) < MIN_DECIDED_FOR_DELAY:
        return None
    return days[len(days) // 2]


def request_detail(ctx: Context, r: Request) -> RequestDetail:
    row = _row(ctx, r, _criteria(ctx))
    instruct = row["can_instruct"]
    mine = row["mine"]
    by, by_direction = _instructed_by(ctx, r) if mine and r.status not in DECIDED else ([], False)
    delay = typical_delay_days(ctx) if mine and r.status not in DECIDED else None
    return RequestDetail(
        typical_delay_days=delay,
        instructed_by=by,
        instructed_by_direction=by_direction,
        **row,
        need=r.need,
        benefits=r.benefits,
        estimate_team=_named(ctx, Team, r.estimate_team_id),
        estimate_days_per_month=r.estimate_days_per_month,
        estimate_months=r.estimate_months,
        decision_note=r.decision_note,
        scores={} if row["score"] is None else {str(s.criterion_id): s.value for s in r.scores},
        events=[
            RequestEventOut(
                created_at=e.created_at, author=e.author, status=e.status, comment=e.comment
            )
            for e in r.events
        ],
        can_edit=can_edit_request(ctx, r),
        can_withdraw=mine and r.status not in DECIDED,
        can_create_project=instruct
        and r.status == RequestStatus.accepted
        and r.project_id is None
        and r.portfolio_id is not None
        and r.portfolio_id in {p.id for p in creatable_portfolios(ctx)},
    )


def _event(ctx: Context, r: Request, new_status=None, comment: str | None = None) -> None:
    r.events.append(
        RequestEvent(
            id=uuid.uuid4(),
            author=ctx.user.name,
            user_id=ctx.user.id,
            status=new_status,
            comment=(comment or "").strip() or None,
        )
    )


def _notify(ctx: Context, settings, r: Request, subject: str, body: str) -> None:
    """Prévient le demandeur d'une décision qui ne vient pas de lui : centre de notifications et
    résumé quotidien (lot L8), pas de courriel immédiat."""
    if r.requester_id is None or r.requester_id == ctx.user.id:
        return
    notify(
        ctx.session,
        settings,
        ctx.tenant.id,
        r.requester_id,
        key=f"request:{r.id}:{subject}",
        kind="request",
        title=f"{r.code} : {subject}",
        body=body,
        link=f"#/demandes/{r.id}",
        project_id=r.project_id,
        thread=("request", r.id),
    )


# --- Routes ---


@router.get("/options", response_model=LineupOptions)
def options(ctx: Ctx) -> LineupOptions:
    """Listes pour déposer et instruire : directions, portefeuilles, types, thèmes, équipes."""
    ctx.require_member()
    session, t = ctx.session, ctx.tenant.id

    def named(model):
        rows = session.scalars(select(model).where(model.tenant_id == t).order_by(model.name))
        return [NamedRef(id=x.id, name=x.name) for x in rows]

    units = {u.id: u for u in session.scalars(select(OrgUnit).where(OrgUnit.tenant_id == t))}
    refs: dict = {u.id: NamedRef(id=u.id, name=u.name) for u in units.values()}
    portfolios = session.scalars(
        select(Portfolio).where(Portfolio.tenant_id == t).order_by(Portfolio.name)
    )
    return LineupOptions(
        org_units=named(OrgUnit),
        portfolios=[
            PortfolioRef(
                id=p.id,
                name=p.name,
                org_unit=refs.get(p.org_unit_id),
                code=p.code,
            )
            for p in portfolios
        ],
        types=named(ProjectType),
        themes=named(Theme),
        teams=named(Team),
        criteria=[CriterionOut.model_validate(c, from_attributes=True) for c in _criteria(ctx)],
        instructs=_direction(ctx) or bool(_instructed(ctx)),
        can_configure=ctx.actor.is_admin,
        my_org_unit_id=_my_org_unit(ctx),
    )


def _my_org_unit(ctx: Context) -> uuid.UUID | None:
    """La direction de la personne, pour pré-remplir le dépôt (E21) : celle de son équipe, puis
    celle d'un de ses rôles, puis celle de sa dernière demande."""
    from app.models import TeamMember

    unit = ctx.session.scalar(
        select(Team.org_unit_id)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .where(
            Team.tenant_id == ctx.tenant.id,
            TeamMember.user_id == ctx.user.id,
            Team.org_unit_id.is_not(None),
        )
        .limit(1)
    )
    if unit is None:
        unit = ctx.session.scalar(
            select(RoleAssignment.scope_id)
            .where(
                RoleAssignment.tenant_id == ctx.tenant.id,
                RoleAssignment.user_id == ctx.user.id,
                RoleAssignment.scope == Scope.org_unit,
            )
            .limit(1)
        )
    if unit is None:
        unit = ctx.session.scalar(
            select(Request.org_unit_id)
            .where(
                Request.tenant_id == ctx.tenant.id,
                Request.requester_id == ctx.user.id,
                Request.org_unit_id.is_not(None),
            )
            .order_by(Request.created_at.desc())
            .limit(1)
        )
    return unit


@router.put("/criteria", response_model=list[CriterionOut])
def set_criteria(body: list[CriterionIn], ctx: Ctx) -> list[CriterionOut]:
    """Critères de priorisation de l'organisation : on garde les notes des critères conservés."""
    ctx.require_admin()
    require_module(ctx.tenant, "scoring")
    if not body or len(body) > 12:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Entre 1 et 12 critères")
    existing = {c.id: c for c in _criteria(ctx)}
    kept = set()
    for i, item in enumerate(body):
        c = existing.get(item.id) if item.id else None
        if c is None:
            c = RequestCriterion(id=uuid.uuid4(), tenant_id=ctx.tenant.id)
            ctx.session.add(c)
        c.name, c.description = item.name.strip(), (item.description or "").strip() or None
        c.weight, c.active, c.sort_order = item.weight, item.active, i
        kept.add(c.id)
    for cid, c in existing.items():
        if cid not in kept:
            ctx.session.delete(c)
    ctx.log("criteria", "Critères de priorisation des demandes modifiés")
    ctx.session.flush()
    return [CriterionOut.model_validate(c, from_attributes=True) for c in _criteria(ctx)]


@router.get("", response_model=list[RequestOut])
def list_requests(ctx: Ctx) -> list[RequestOut]:
    ctx.require_member()
    criteria = _criteria(ctx)
    rows = ctx.session.scalars(
        select(Request).where(Request.tenant_id == ctx.tenant.id).order_by(Request.number.desc())
    )
    return [RequestOut(**_row(ctx, r, criteria)) for r in rows if can_see(ctx, r)]


@router.post("", response_model=RequestDetail, status_code=status.HTTP_201_CREATED)
def submit(body: RequestIn, ctx: Ctx, settings: SettingsDep) -> RequestDetail:
    """Déposer une demande : ouvert à tous les membres."""
    ctx.require_member()
    _check_ref(ctx, OrgUnit, body.org_unit_id, "Direction", "org_unit_id")
    _check_ref(ctx, Portfolio, body.portfolio_id, "Portefeuille", "portfolio_id")
    _check_ref(ctx, ProjectType, body.type_id, "Type de projet", "type_id")
    _check_ref(ctx, Theme, body.theme_id, "Thème", "theme_id")
    # Numéro donné à l'écriture par le compteur de l'organisation (0.8.4, app/core/codes.py) :
    # le `max()+1` d'avant donnait le même numéro à deux dépôts simultanés
    r = Request(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        title=body.title.strip(),
        need=body.need.strip(),
        benefits=(body.benefits or "").strip() or None,
        requester_id=ctx.user.id,
        requester_name=ctx.user.name,
        org_unit_id=body.org_unit_id,
        portfolio_id=body.portfolio_id,
        type_id=body.type_id,
        theme_id=body.theme_id,
        urgency=body.urgency,
        desired_date=body.desired_date,
        status=RequestStatus.submitted,
    )
    ctx.session.add(r)
    ctx.session.flush()
    _event(ctx, r, RequestStatus.submitted)
    ctx.log("request", f"Demande {r.code} déposée : {r.title}")
    ctx.session.flush()
    for uid in instructors(ctx, r):
        notify(
            ctx.session,
            settings,
            ctx.tenant.id,
            uid,
            key=f"request:{r.id}:submitted:{uid}",
            kind="request",
            title=f"{r.code} : nouvelle demande",
            body=f"{ctx.user.name} dépose « {r.title} »",
            link=f"#/demandes/{r.id}",
            thread=("request", r.id),
        )
    return request_detail(ctx, r)


@router.get("/{request_id}", response_model=RequestDetail)
def read_request(request_id: uuid.UUID, ctx: Ctx) -> RequestDetail:
    return request_detail(ctx, _get(ctx, request_id))


CONTENT = {"title", "need", "benefits", "org_unit_id", "type_id", "theme_id", "desired_date"}
ORIENTATION = {"portfolio_id", "urgency"}
ESTIMATE = {"estimate_budget", "estimate_team_id", "estimate_days_per_month", "estimate_months"}


@router.patch("/{request_id}", response_model=RequestDetail)
def update_request(request_id: uuid.UUID, body: RequestPatch, ctx: Ctx) -> RequestDetail:
    r = _get(ctx, request_id)
    changes = body.model_dump(exclude_unset=True)
    instruct = can_instruct(ctx, r)
    mine = r.requester_id == ctx.user.id
    if r.status in DECIDED:
        raise _forbidden("Une demande décidée ne se modifie plus")
    allowed = set()
    if mine and r.status == RequestStatus.submitted:
        allowed |= CONTENT | ORIENTATION
    if instruct:
        allowed |= CONTENT | ORIENTATION | ESTIMATE
    refused = set(changes) - allowed
    if refused:
        raise _forbidden(
            "Seul l'instructeur estime une demande"
            if refused & ESTIMATE
            else "La demande est en instruction : seul l'instructeur peut la modifier"
        )
    _check_ref(ctx, OrgUnit, changes.get("org_unit_id"), "Direction", "org_unit_id")
    _check_ref(ctx, Portfolio, changes.get("portfolio_id"), "Portefeuille", "portfolio_id")
    _check_ref(ctx, ProjectType, changes.get("type_id"), "Type de projet", "type_id")
    _check_ref(ctx, Theme, changes.get("theme_id"), "Thème", "theme_id")
    _check_ref(ctx, Team, changes.get("estimate_team_id"), "Équipe", "estimate_team_id")
    for key, value in changes.items():
        if key in ("title", "need", "benefits") and isinstance(value, str):
            value = value.strip() or None
        if key in ("title", "need") and value is None:
            continue
        setattr(r, key, value)
    # Réorientée vers un portefeuille que la personne n'instruit pas, la demande passe à
    # l'instructeur de ce portefeuille (elle reste visible du demandeur).
    ctx.session.flush()
    return request_detail(ctx, r)


@router.put("/{request_id}/scores", response_model=RequestDetail)
def rate(request_id: uuid.UUID, body: dict[uuid.UUID, int], ctx: Ctx) -> RequestDetail:
    """Notes de 0 à 5 par critère ; une note absente du corps est retirée."""
    r = _get(ctx, request_id)
    require_module(ctx.tenant, "scoring")
    if not can_instruct(ctx, r):
        raise _forbidden("Seul l'instructeur note une demande")
    if r.status in DECIDED:
        raise _forbidden("Une demande décidée ne se note plus")
    criteria = {c.id: c for c in _criteria(ctx)}
    if any(cid not in criteria for cid in body):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Critère inconnu")
    if any(not 0 <= v <= 5 for v in body.values()):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Les notes vont de 0 à 5")
    r.scores = [RequestScore(criterion_id=cid, value=v) for cid, v in body.items()]
    if r.status == RequestStatus.submitted and not missing(ctx, r):
        r.status = RequestStatus.review
        _event(ctx, r, RequestStatus.review, "Notation commencée")
    ctx.session.flush()
    return request_detail(ctx, r)


@router.post("/{request_id}/comments", response_model=RequestDetail)
def comment(
    request_id: uuid.UUID, body: RequestCommentIn, ctx: Ctx, settings: SettingsDep
) -> RequestDetail:
    """Un message dans le fil de la demande (0.5.3), même réponse qu'avant pour l'API."""
    from app.collaboration.request_thread import post_message

    r = _get(ctx, request_id)
    post_message(ctx, settings, r.id, body.comment)
    return request_detail(ctx, r)


@router.post("/{request_id}/status", response_model=RequestDetail)
def change_status(
    request_id: uuid.UUID, body: RequestStatusIn, ctx: Ctx, settings: SettingsDep
) -> RequestDetail:
    r = _get(ctx, request_id)
    target = body.status
    if r.project_id is not None:
        raise _forbidden("La demande est devenue un projet : son statut ne change plus")
    if target == RequestStatus.withdrawn:
        if r.requester_id != ctx.user.id:
            raise _forbidden("Seul le demandeur peut retirer sa demande")
        if r.status in DECIDED:
            raise _forbidden("Une demande décidée ne se retire plus")
    else:
        if not can_instruct(ctx, r):
            raise _forbidden("Seul l'instructeur change le statut d'une demande")
        if target not in INSTRUCTOR_STATUSES:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Statut non autorisé")
        if r.status == RequestStatus.withdrawn:
            raise _forbidden("Le demandeur a retiré sa demande")
        if target == RequestStatus.accepted and r.portfolio_id is None:
            raise invalid(
                "Choisissez le portefeuille qui portera le projet avant d'accepter",
                field="portfolio_id",
            )
        require_complete(ctx, r, target)
    if target in NEEDS_COMMENT and not (body.comment or "").strip():
        raise invalid("Expliquez la décision au demandeur", field="comment")
    if target == r.status:
        return request_detail(ctx, r)
    r.status = target
    if target in NEEDS_COMMENT | {RequestStatus.accepted}:
        r.decision_note = (body.comment or "").strip() or r.decision_note
    _event(ctx, r, target, body.comment)
    label = STATUS_LABEL[target]
    ctx.log("request", f"Demande {r.code} {label} : {r.title}")
    ctx.session.commit()  # commit volontaire : durable avant la notification
    _notify(
        ctx,
        settings,
        r,
        f"demande {label}",
        f"Votre demande « {r.title} » est maintenant {label}"
        + (f".\n\n{body.comment.strip()}" if (body.comment or "").strip() else "."),
    )
    ctx.session.flush()
    return request_detail(ctx, r)


@router.post("/{request_id}/project", response_model=ProjectDetail, status_code=201)
def make_project(
    request_id: uuid.UUID, body: RequestProjectIn, ctx: Ctx, settings: SettingsDep
) -> ProjectDetail:
    """Take-off depuis une demande acceptée : le projet reprend titre, besoin, type, thème,
    budget estimé, premier risque et bénéfices attendus ; le demandeur le suit en lecture."""
    r = _get(ctx, request_id)
    if not can_instruct(ctx, r):
        raise _forbidden("Seul l'instructeur crée le projet d'une demande")
    if r.status != RequestStatus.accepted or r.project_id is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Seule une demande acceptée, sans projet, devient un projet"
        )
    template = _template(ctx, body.template_id)
    # Durée : celle de l'estimation de la demande, à défaut celle du modèle (audit demandeur)
    span = (
        timedelta(days=round(float(r.estimate_months) * 30.44))
        if r.estimate_months
        else timedelta(weeks=template.weeks)
    )
    end = body.end_date or body.start_date + span - timedelta(days=1)
    create = ProjectCreate(
        name=body.name or r.title,
        template_id=body.template_id,
        start_date=body.start_date,
        end_date=end,
        portfolio_id=r.portfolio_id,
        type_id=r.type_id,
        theme_ids=[r.theme_id] if r.theme_id else [],
        team_id=body.team_id or r.estimate_team_id,
        objective=r.need[:10_000],
        budget_planned=float(r.estimate_budget) if r.estimate_budget is not None else None,
        visibility=body.visibility,
        # Une demande acceptée crée un projet en préparation (rc.27, option B) : son responsable
        # le monte, puis le lance, ou l'arbitrage validé le lance
        draft=True,
    )
    manager = _member(ctx, body.manager_id) if body.manager_id else None
    if body.manager_id and (manager is None or manager.account_type != AccountType.member):
        raise invalid("Le responsable doit être membre de l'organisation", field="manager_id")
    project = new_project(ctx, create, template.method, body.start_date, end)
    _apply(ctx, project, template, body.start_date, end)

    def grant(user_id: uuid.UUID, role: Role) -> None:
        ctx.session.add(
            RoleAssignment(
                tenant_id=ctx.tenant.id,
                user_id=user_id,
                scope=Scope.project,
                scope_id=project.id,
                role=role,
            )
        )

    # D10 : le responsable choisi monte le projet ; le demandeur en est le référent métier
    # (contributeur) ou le lecteur, et son commanditaire s'il est membre
    if manager is not None and manager.user_id != ctx.user.id:
        grant(manager.user_id, Role.manager)
        project.manager = manager.user.name
    follows = "Vous pouvez le suivre dans Setlines."
    if r.requester_id and r.requester_id not in (ctx.user.id, body.manager_id):
        requester = _member(ctx, r.requester_id)
        member = requester is not None and requester.account_type == AccountType.member
        referent = member and body.requester_role == "contributor"
        grant(r.requester_id, Role.contributor if referent else Role.reader)
        if referent:
            follows = "Vous en êtes le référent métier : vous suivez ce projet pour le métier, " + (
                "vous lisez son budget et écrivez dans ses échanges."
                if body.requester_sponsor
                else "vous écrivez dans ses échanges."
            )
        else:
            follows = "Vous le suivez en lecture."
    if body.requester_sponsor and r.requester_id:
        requester = _member(ctx, r.requester_id)
        if requester is not None and requester.account_type == AccountType.member:
            project.sponsor_id = r.requester_id
    r.project_id = project.id
    _event(ctx, r, None, f"Projet créé : {project.name}")
    log(ctx, project, "create", f"Projet créé depuis la demande {r.code}")
    first_risk(ctx, r, project)
    # Bénéfices attendus (lot EC) : ils suivent le projet
    from app.portfolio.benefits import follow_request

    follow_request(ctx, r, project)
    from app.requests.carry import carry_over

    carry_over(ctx, settings, r, project)
    ctx.session.commit()  # commit volontaire : durable avant la notification
    ctx.reset()
    _notify(
        ctx,
        settings,
        r,
        "le projet est créé",
        f"Votre demande « {r.title} » est devenue le projet « {project.name} », en préparation. "
        + follows,
    )
    ctx.session.flush()
    return detail(ctx, project)


def risk_criterion(criteria: list[RequestCriterion]) -> RequestCriterion | None:
    """Le critère « risque » des critères de l'organisation (réglables) : le premier actif dont
    le nom parle de risque (« Risque à ne rien faire » par défaut)."""
    for c in sorted(criteria, key=lambda c: c.sort_order):
        if c.active and "risque" in c.name.lower():
            return c
    return None


def risk_place(note: int) -> tuple[int, int]:
    """Note du critère (0 à 5) → probabilité × impact. La note dit la gravité des conséquences,
    pas leur probabilité : impact 1 à 4 (1 → 1, 2 et 3 → 2, 4 → 3, 5 → 4), probabilité
    « possible » (2), à revoir par le chef de projet."""
    return 2, max(1, min(4, round(note * 4 / 5)))


def first_risk(ctx: Context, r: Request, project) -> Risk | None:
    """Take-off (rc.10, lot R4) : le critère « risque » de la demande devient le premier risque
    du projet, s'il est noté et non nul. État identifié, sans porteur ni échéance inventés."""
    criterion = risk_criterion(_criteria(ctx))
    if criterion is None:
        return None
    note = next((s.value for s in r.scores if s.criterion_id == criterion.id), None)
    if not note:
        return None
    probability, impact = risk_place(note)
    label = f"{criterion.name} (demande {r.code}, note {note}/5)"
    if criterion.description:
        label += f" : {criterion.description}"
    risk = Risk(
        tenant_id=ctx.tenant.id,
        project_id=project.id,
        label=label[:300],
        probability=probability,
        impact=impact,
        state=RiskState.identified,
    )
    ctx.session.add(risk)
    ctx.session.flush()
    log(
        ctx,
        project,
        "risk",
        f"Risque repris de la demande {r.code} : {criterion.name} (P{probability} × I{impact})",
    )
    return risk


def seed_criteria(session, tenant_id, sector: str = "public") -> None:
    """Critères par défaut d'une organisation (démonstration et nouvelle organisation)."""
    criteria = PRIVATE_CRITERIA if sector == "private" else DEFAULT_CRITERIA
    for i, (name, description, weight) in enumerate(criteria):
        row = {"name": name, "description": description, "weight": weight, "sort_order": i}
        session.add(RequestCriterion(tenant_id=tenant_id, **row))


def _member(ctx: Context, user_id: uuid.UUID | None) -> Membership | None:
    """Appartenance active de cette personne à l'organisation, ou rien."""
    if user_id is None:
        return None
    return ctx.session.scalar(
        select(Membership).where(
            Membership.tenant_id == ctx.tenant.id,
            Membership.user_id == user_id,
            Membership.active.is_(True),
        )
    )
