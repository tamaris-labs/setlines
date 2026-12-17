"""Accord du commanditaire au-delà d'un seuil (0.1.2, #164, option A « accord après coup »).

Le commanditaire est la personne qui a demandé le projet et en répond (élu, DGS, directeur). Une
fois le projet lancé, un écart à la référence se fait toujours avec un motif (`lifecycle`). Si
l'organisation l'active, un écart qui dépasse un seuil (jours de décalage de la fin ou d'un jalon,
hausse du budget prévu en %) ouvre de lui-même une demande d'arbitrage au commanditaire :
« Accepter l'écart » ou « Revenir à la référence ». Le changement est déjà appliqué ; rien ne se
défait tout seul. La demande suit le circuit ordinaire : échéance, relance, remontée, renvoi au
Copil, registre des décisions.

Sans commanditaire désigné (ou s'il est l'auteur de l'écart), la demande va aux pilotes du premier
niveau au-dessus du projet qui le lisent, comme une remontée.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.auth import Context, Ctx
from app.models import (
    AccountType,
    ArbitrationRequest,
    ArbitrationStatus,
    Membership,
    Project,
    Role,
    RoleAssignment,
    Tenant,
    User,
)

router = APIRouter(prefix="/api")

ANSWER_DAYS = 7
ACCEPT = "Accepter l'écart"
REVERT = "Revenir à la référence"


# --- Calcul (pur) ---


def gap_now(project: Project) -> tuple[int, float]:
    """Le plus grand recul de la fin ou d'un jalon de la référence (jours), et la hausse du
    budget prévu par rapport à la référence (%). Une avance ou une baisse compte pour zéro."""
    from app.projects.lifecycle import milestone_reference

    ref = project.reference or {}
    days = 0
    if ref.get("end_date") and project.end_date:
        days = max(days, (project.end_date - date.fromisoformat(ref["end_date"])).days)
    for m in project.milestones:
        was, when = milestone_reference(project, m.id), m.due_date or m.start_date
        if was and when:
            days = max(days, (when - date.fromisoformat(was)).days)
    base = float(ref.get("budget_planned") or 0)
    pct = (float(project.budget_planned or 0) - base) * 100 / base if base > 0 else 0.0
    return days, round(max(pct, 0.0), 1)


def beyond(days: int, pct: float, limit_days: int, limit_pct: int, last: dict | None) -> bool:
    """L'écart passe-t-il le seuil ? Après une demande, il faut le dépasser encore d'un seuil
    entier au-delà de l'écart déjà soumis : pas une demande par jour de glissement."""
    last = last or {}
    return days > last.get("days", 0) + limit_days or pct > last.get("pct", 0) + limit_pct


def question_of(days: int, pct: float, limit_days: int, limit_pct: int) -> str:
    """Sans montant : la demande est lue par l'équipe du projet, qui ne voit pas tous les
    montants. Le pourcentage dit seulement que le seuil est franchi."""
    parts = []
    if days > limit_days:
        parts.append(f"fin ou jalon reculé de {days} jours")
    if pct > limit_pct:
        parts.append(f"budget prévu en hausse de plus de {limit_pct} %")
    return "Accord du commanditaire sur l'écart à la référence : " + ", ".join(parts)


# --- Demande ---


def _pilots(ctx: Context, project: Project) -> list[User]:
    from app.arbitrage.escalation import can_receive, upper_levels

    for scope, scope_id in upper_levels(ctx.directory.place(project.id)):
        query = select(RoleAssignment.user_id).where(
            RoleAssignment.tenant_id == ctx.tenant.id,
            RoleAssignment.scope == scope,
            RoleAssignment.role.in_((Role.pilot, Role.admin)),
            RoleAssignment.user_id.is_not(None),
        )
        if scope_id is not None:
            query = query.where(RoleAssignment.scope_id == scope_id)
        ids = set(ctx.session.scalars(query)) - {ctx.user.id}
        people = [ctx.session.get(User, u) for u in ids if can_receive(ctx, u, project.id)]
        if people:
            return sorted(people, key=lambda p: p.name)
    return []


def recipient_of(ctx: Context, project: Project) -> User | None:
    from app.arbitrage.escalation import can_receive

    if (
        project.sponsor_id
        and project.sponsor_id != ctx.user.id
        and can_receive(ctx, project.sponsor_id, project.id)
    ):
        return ctx.session.get(User, project.sponsor_id)
    pilots = _pilots(ctx, project)
    return pilots[0] if pilots else None


def _pending(ctx: Context, project: Project) -> bool:
    request_id = (project.sponsor_gap or {}).get("request")
    if not request_id:
        return False
    r = ctx.session.get(ArbitrationRequest, uuid.UUID(request_id))
    return r is not None and r.status == ArbitrationStatus.pending


def after_gap(ctx: Context, project: Project, reason: str) -> ArbitrationRequest | None:
    """Appelé après chaque écart à la référence écrit au journal. Ouvre la demande d'accord si
    l'organisation l'a activée, que le seuil est franchi et qu'aucune n'attend déjà."""
    tenant: Tenant = ctx.tenant
    if not tenant.sponsor_check or not project.reference:
        return None
    days, pct = gap_now(project)
    limit_days, limit_pct = tenant.sponsor_days or 30, tenant.sponsor_budget_pct or 10
    if not beyond(days, pct, limit_days, limit_pct, project.sponsor_gap) or _pending(ctx, project):
        return None
    recipient = recipient_of(ctx, project)
    if recipient is None:
        return None
    from app.arbitrage.escalation import _link
    from app.collaboration.notify import notify
    from app.core.config import get_settings
    from app.projects.projects import log

    r = ArbitrationRequest(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        project_id=project.id,
        requester_id=ctx.user.id,
        requester_name=ctx.user.name,
        recipient_id=recipient.id,
        recipient_name=recipient.name,
        question=question_of(days, pct, limit_days, limit_pct),
        options=[
            {"label": ACCEPT, "delay": None, "cost": None, "load": None},
            {"label": REVERT, "delay": None, "cost": None, "load": None},
        ],
        recommended=None,
        rationale=f"Motif donné : {reason}"[:2000],
        due_date=ctx.today + timedelta(days=ANSWER_DAYS),
        status=ArbitrationStatus.pending,
    )
    ctx.session.add(r)
    project.sponsor_gap = {"days": days, "pct": pct, "request": str(r.id)}
    log(ctx, project, "arbitration", f"Accord demandé à {recipient.name} : écart au-delà du seuil")
    ctx.session.flush()
    notify(
        ctx.session,
        get_settings(),
        tenant.id,
        recipient.id,
        key=f"arbitration:{r.id}",
        kind="arbitration",
        title=f"Accord demandé : {project.name}",
        body=f"Écart à la référence au-delà du seuil · motif : {reason[:200]}",
        link=_link(project.id, r.id),
        urgent=True,
        project_id=project.id,
        code=project.code,
    )
    return r


def alert_sponsor(
    session,
    settings,
    project: Project,
    place,
    today: date,
    *,
    key: str,
    title: str,
    body: str,
    author_id: uuid.UUID | None = None,
    code: str | None = None,
) -> bool:
    """Prévient le commanditaire d'un de ses projets (météo en grosse mer, date protégée qui
    glisse) : cloche et courriel urgent. Jamais s'il est l'auteur du changement, ni s'il ne peut
    pas lire le projet (mêmes règles que l'API : une notification ne dit rien d'illisible)."""
    from app.arbitrage.escalation import _reader
    from app.collaboration.notify import notify

    sponsor_id = project.sponsor_id
    if sponsor_id is None or sponsor_id == author_id:
        return False
    if not _reader(session, project.tenant_id, sponsor_id, place, today):
        return False
    made = notify(
        session,
        settings,
        project.tenant_id,
        sponsor_id,
        key=key,
        kind="sponsor-alert",
        title=title,
        body=body,
        link=f"#/projets/{project.id}",
        urgent=True,
        project_id=project.id,
        # Objet du courriel : le code de l'objet en cause (jalon), sinon celui du projet (1.2.0)
        code=code or project.code,
    )
    return made is not None


def after_answer(project: Project, r: ArbitrationRequest) -> None:
    """« Revenir à la référence » : le prochain écart au-delà du seuil redemande l'accord."""
    gap = project.sponsor_gap or {}
    if gap.get("request") == str(r.id) and r.chosen == 1:
        project.sponsor_gap = None


# --- Routes ---


class SponsorSettings(BaseModel):
    enabled: bool = False
    #: Recul de la fin ou d'un jalon, en jours, au-delà duquel l'accord est demandé
    days: int = Field(default=30, ge=1, le=365)
    #: Hausse du budget prévu, en %, au-delà de laquelle l'accord est demandé
    budget_pct: int = Field(default=10, ge=1, le=100)


def _settings_of(tenant: Tenant) -> SponsorSettings:
    return SponsorSettings(
        enabled=bool(tenant.sponsor_check),
        days=tenant.sponsor_days or 30,
        budget_pct=tenant.sponsor_budget_pct or 10,
    )


@router.get("/admin/sponsor", response_model=SponsorSettings)
def read_sponsor_settings(ctx: Ctx) -> SponsorSettings:
    ctx.require_admin()
    return _settings_of(ctx.tenant)


@router.put("/admin/sponsor", response_model=SponsorSettings)
def write_sponsor_settings(body: SponsorSettings, ctx: Ctx) -> SponsorSettings:
    ctx.require_admin()
    before = _settings_of(ctx.tenant)
    ctx.tenant.sponsor_check = body.enabled
    ctx.tenant.sponsor_days = body.days
    ctx.tenant.sponsor_budget_pct = body.budget_pct
    if body != before:
        state = "activé" if body.enabled else "désactivé"
        ctx.log(
            "settings",
            f"Accord du commanditaire {state} : au-delà de {body.days} jours ou de "
            f"{body.budget_pct} % de budget",
            before=before.model_dump(),
            after=body.model_dump(),
        )
    ctx.session.flush()
    return _settings_of(ctx.tenant)


class SponsorIn(BaseModel):
    #: Vide pour retirer le commanditaire
    user_id: uuid.UUID | None = None


class SponsorOut(BaseModel):
    sponsor_id: uuid.UUID | None
    sponsor_name: str | None


@router.put("/projects/{project_id}/sponsor", response_model=SponsorOut)
def set_sponsor(project_id: uuid.UUID, body: SponsorIn, ctx: Ctx) -> SponsorOut:
    """Désigner le commanditaire : par qui modifie le projet, parmi les membres de
    l'organisation, qui le lisent dès lors (D9)."""
    from app.arbitrage.escalation import project_with
    from app.projects.projects import log

    project, _ = project_with(
        ctx,
        project_id,
        edit=True,
        refused="Seul le responsable du projet désigne son commanditaire",
    )
    user = None
    if body.user_id is not None:
        member = ctx.session.scalar(
            select(Membership).where(
                Membership.tenant_id == ctx.tenant.id,
                Membership.user_id == body.user_id,
                Membership.active.is_(True),
            )
        )
        # Tout membre de l'organisation : désigné, il lit le projet (D9)
        if member is None or member.account_type != AccountType.member:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Le commanditaire doit être membre de l'organisation",
            )
        user = member.user
    if project.sponsor_id != (user.id if user else None):
        project.sponsor_id = user.id if user else None
        log(
            ctx,
            project,
            "update",
            f"Commanditaire : {user.name}" if user else "Commanditaire retiré",
        )
        ctx.session.flush()
    return SponsorOut(sponsor_id=project.sponsor_id, sponsor_name=user.name if user else None)
