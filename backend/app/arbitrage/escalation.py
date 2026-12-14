"""Demande d'arbitrage hiérarchique : une décision demandée à un supérieur sans attendre le Copil.

Le responsable du projet pose une question à une personne qui peut lire le projet (pilote,
directeur, DGS, élu), avec deux à quatre options et leur impact (délai, coût, charge), sa
recommandation et une échéance. Le destinataire tranche — la réponse entre alors au registre des
décisions, hors séance — ou renvoie la question en instance : elle s'inscrit à l'ordre du jour du
prochain Copil du projet, comme une décision attendue.

Droits (mêmes règles que le projet) :
- demander : le responsable du projet (ou plus) ;
- répondre : le destinataire seul ; retirer : le demandeur ou le responsable ;
- lire : qui lit le projet, sauf les prestataires ; un projet invisible reste introuvable ;
- l'impact sur le coût n'apparaît qu'à qui peut voir les montants.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select

from app.arbitrage.investment import Kind, asked, investment_terms
from app.collaboration.notify import access_of, notify
from app.core import links
from app.core.access import Access, Place
from app.core.access import access as access_for
from app.core.auth import Context, Ctx, Directory, SettingsDep, load_actor
from app.core.extensions import hook
from app.core.richtext import plain
from app.governance.instances import DecisionIn, _decide, project_read
from app.models import (
    AccountType,
    ActivityLog,
    ArbitrationRequest,
    ArbitrationStatus,
    Meeting,
    MeetingKind,
    MeetingStatus,
    Membership,
    Project,
    Role,
    RoleAssignment,
    Scope,
)
from app.projects.projects import forbidden, log

router = APIRouter(prefix="/api", tags=["arbitrages"])

STATUS_LABEL = {
    ArbitrationStatus.pending: "en attente",
    ArbitrationStatus.decided: "tranchée",
    ArbitrationStatus.deferred: "renvoyée en instance",
    ArbitrationStatus.withdrawn: "retirée",
}


# --- Schémas ---


class OptionIn(BaseModel):
    label: str = Field(min_length=1, max_length=300)
    delay: str | None = Field(default=None, max_length=300)
    cost: str | None = Field(default=None, max_length=300)
    load: str | None = Field(default=None, max_length=300)


class ArbitrationIn(BaseModel):
    #: Une personne, ou une instance (0.5.3, option `bodies_enabled`) : l'un ou l'autre
    recipient_id: uuid.UUID | None = None
    body_id: uuid.UUID | None = None
    #: « investment » : demande d'investissement, montant demandé obligatoire (0.8.2)
    kind: Kind = "decision"
    amount: float | None = Field(default=None, gt=0, le=1e12)
    question: str = Field(min_length=5, max_length=10_000)
    options: list[OptionIn] = Field(min_length=2, max_length=4)
    recommended: int | None = Field(default=None, ge=0, le=3)
    rationale: str | None = Field(default=None, max_length=10_000)
    due_date: date

    @model_validator(mode="after")
    def _recommended_exists(self):
        fixed, self.amount = investment_terms(self.kind, self.amount)
        if fixed:  # demande d'investissement : engager, différer, refuser
            self.options = [OptionIn(label=label) for label in fixed]
        if self.recommended is not None and self.recommended >= len(self.options):
            raise ValueError("La recommandation doit désigner une des options")
        return self


class AnswerIn(BaseModel):
    outcome: Literal["decided", "deferred"]
    option: int | None = Field(default=None, ge=0, le=3)
    answer: str | None = Field(default=None, max_length=3000)


class OptionOut(BaseModel):
    label: str
    delay: str | None = None
    cost: str | None = None
    load: str | None = None


class ArbitrationOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    project: str
    requester: str
    recipient: str
    recipient_id: uuid.UUID | None
    #: Adressé à une instance (0.5.3) : `recipient` est son nom ; il se rend en séance
    body_id: uuid.UUID | None = None
    #: Demande d'investissement (0.8.2) et son montant, vide pour qui ne voit pas les montants
    kind: Kind = "decision"
    amount: float | None = None
    question: str
    options: list[OptionOut]
    recommended: int | None
    rationale: str | None
    due_date: date
    late: bool
    status: ArbitrationStatus
    chosen: int | None
    answer: str | None
    answered_at: datetime | None
    decision_id: uuid.UUID | None
    meeting_id: uuid.UUID | None
    created_at: datetime
    can_answer: bool
    can_withdraw: bool
    #: Changer de destinataire (0.6.1) : mêmes personnes que pour retirer, une personne seulement
    can_reassign: bool = False
    #: Suppléance (0.6.1, Pro) : « indisponible jusqu'au 12/12, remplacé par X », jamais le type
    #: d'absence ; et, une fois rendu par le suppléant, « rendu par X pour Y »
    unavailable: str | None = None
    on_behalf: str | None = None


class RecipientOut(BaseModel):
    id: uuid.UUID
    name: str
    title: str | None


# --- Aides ---


def covers(ctx: Context, r: ArbitrationRequest) -> bool:
    """La personne rend-elle cet arbitrage à la place du destinataire absent (suppléance, Pro) ?
    Sans la version Pro, sans licence ou module coupé : non. La fonction Pro revérifie à chaque
    appel l'absence du jour, la désignation et que la personne lit toujours le projet."""
    check = hook("deputy_covers")
    return bool(check and check(ctx, r))


def arbitration_out(
    ctx: Context, r: ArbitrationRequest, project: Project, access: Access
) -> ArbitrationOut:
    amounts = access.can_see_amounts
    options = [
        OptionOut(**{**o, "cost": o.get("cost") if amounts else None}) for o in r.options or []
    ]
    pending = r.status == ArbitrationStatus.pending
    mine = r.requester_id is not None and r.requester_id == ctx.user.id
    return ArbitrationOut(
        id=r.id,
        project_id=r.project_id,
        project=project.name,
        requester=r.requester_name,
        recipient=r.recipient_name,
        recipient_id=r.recipient_id,
        body_id=r.body_id,
        kind="investment" if r.kind == "investment" else "decision",
        amount=float(r.amount) if r.amount is not None and amounts else None,
        question=r.question,
        options=options,
        recommended=r.recommended,
        rationale=r.rationale,
        due_date=r.due_date,
        late=pending and r.due_date < ctx.today,
        status=r.status,
        chosen=r.chosen,
        answer=r.answer,
        answered_at=r.answered_at,
        decision_id=r.decision_id,
        meeting_id=r.meeting_id,
        created_at=r.created_at,
        can_answer=pending and (r.recipient_id == ctx.user.id or covers(ctx, r)),
        can_withdraw=pending and (mine or access.can_edit),
        can_reassign=pending and r.body_id is None and (mine or access.can_edit),
        unavailable=_say(hook("deputy_note"), ctx, r) if pending else None,
        on_behalf=_say(hook("on_behalf_text"), ctx, r),
    )


def _say(fn, ctx: Context, r: ArbitrationRequest) -> str | None:
    return fn(ctx, r) if fn is not None else None


def project_with(
    ctx: Context,
    project_id: uuid.UUID,
    edit: bool = False,
    refused: str = "Seul le responsable du projet demande un arbitrage",
) -> tuple[Project, Access]:
    """Le projet, introuvable pour un prestataire même en écriture ; puis le droit de demander."""
    project, access = project_read(ctx, project_id)
    if edit and not access.can_edit:
        raise forbidden(refused)
    return project, access


def request_for(ctx: Context, request_id: uuid.UUID) -> tuple[ArbitrationRequest, Project, Access]:
    r = ctx.session.get(ArbitrationRequest, request_id)
    if r is None or r.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Arbitrage introuvable")
    a = ctx.access(r.project_id)
    if not a.can_read or a.vendor_view:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Arbitrage introuvable")
    if not a.can_see_risks and ctx.user.id not in (r.requester_id, r.recipient_id):
        # Délibéré interne, comme les risques : pas pour l'invité client (Q3 ; profils, 0.6.9)
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Arbitrage introuvable")
    return r, ctx.session.get(Project, r.project_id), a


def can_receive(ctx: Context, user_id: uuid.UUID, project_id: uuid.UUID) -> bool:
    """Peut recevoir une demande : lit le projet et n'est pas prestataire."""
    a = access_of(ctx, user_id, project_id)
    return a is not None and a.can_read and not a.vendor_view


def next_copil(ctx: Context, project_id: uuid.UUID) -> Meeting | None:
    return upcoming_copil(ctx.session, project_id)


def upcoming_copil(session, project_id: uuid.UUID) -> Meeting | None:
    """Prochain Copil prévu du projet, ou rien."""
    return session.scalar(
        select(Meeting)
        .where(
            Meeting.project_id == project_id,
            Meeting.kind == MeetingKind.copil,
            Meeting.status == MeetingStatus.planned,
            Meeting.scheduled_at >= datetime.now(UTC),
        )
        .order_by(Meeting.scheduled_at)
        .limit(1)
    )


def agenda_item(r: ArbitrationRequest) -> dict:
    return {"title": f"Arbitrage demandé : {plain(r.question)[:170]}", "kind": "decision"}


def put_on_agenda(r: ArbitrationRequest, meeting: Meeting) -> None:
    meeting.agenda = [*(meeting.agenda or []), agenda_item(r)]
    r.meeting_id = meeting.id


def attach_deferred(ctx: Context, meeting: Meeting) -> None:
    """À la création d'un Copil : les arbitrages renvoyés en instance, pas encore inscrits."""
    if meeting.kind != MeetingKind.copil:
        return
    rows = ctx.session.scalars(
        select(ArbitrationRequest)
        .where(
            ArbitrationRequest.project_id == meeting.project_id,
            ArbitrationRequest.status == ArbitrationStatus.deferred,
            ArbitrationRequest.meeting_id.is_(None),
        )
        .order_by(ArbitrationRequest.answered_at)
    )
    for r in rows:
        put_on_agenda(r, meeting)


def _link(project_id: uuid.UUID, arbitration_id: uuid.UUID) -> str:
    """L'arbitrage lui-même, dans l'onglet Gouvernance de son projet (lot SJ, rc.19)."""
    return links.arbitration(project_id, arbitration_id)


# --- Arbitrage qui tarde (lot ED, rc.12) ---
#
# La veille quotidienne (`watch.daily`, chaque matin) relit les arbitrages en attente :
# - échéance dépassée (lendemain de l'échéance) : le décideur (urgent) et le demandeur sont
#   prévenus, une seule fois (clé `arbitration-late:<id>`) ;
# - `ESCALATE_AFTER_DAYS` jours plus tard sans réponse : les pilotes du niveau au-dessus du
#   décideur (portefeuille, puis directions de proche en proche, puis organisation) sont
#   prévenus, une seule fois (clé `arbitration-escalated:<id>`). Le demandeur est alors averti
#   que la question remonte. Personne n'est prévenu d'un projet qu'il ne peut pas lire.
# - au même moment (0.1.2, #164), la question remonte d'elle-même à l'instance suivante :
#   renvoyée en instance comme si le décideur l'avait fait, inscrite à l'ordre du jour du
#   prochain Copil prévu, ou du premier qu'on prépare ; elle n'est plus attendue hors séance.

#: Délai après l'échéance (jours calendaires) avant de remonter au niveau au-dessus
ESCALATE_AFTER_DAYS = 7


def lateness(due_date: date, today: date) -> Literal["on_time", "late", "escalate"]:
    """Où en est un arbitrage en attente : dans les temps, en retard, à remonter (pur)."""
    if due_date >= today:
        return "on_time"
    if (today - due_date).days >= ESCALATE_AFTER_DAYS:
        return "escalate"
    return "late"


Level = tuple[Scope, uuid.UUID | None]


def upper_levels(place: Place) -> list[Level]:
    """Niveaux au-dessus d'un projet, du plus proche au plus haut : portefeuille, directions
    (de la plus proche à la plus large), organisation (pur)."""
    levels: list[Level] = []
    if place.portfolio_id is not None:
        levels.append((Scope.portfolio, place.portfolio_id))
    levels += [(Scope.org_unit, u) for u in place.org_unit_ids]
    levels.append((Scope.tenant, None))
    return levels


def escalation_start(levels: list[Level], recipient_grants: list[Level]) -> int:
    """Premier niveau à prévenir : celui juste au-dessus du plus haut niveau où le décideur est
    déjà pilote ; le plus proche s'il n'en tient aucun (pur). Au-delà de la liste : personne."""
    held = [i for i, level in enumerate(levels) if level in recipient_grants]
    return max(held) + 1 if held else 0


def _pilot_levels(session, tenant_id: uuid.UUID, user_id: uuid.UUID | None) -> list[Level]:
    if user_id is None:
        return []
    rows = session.execute(
        select(RoleAssignment.scope, RoleAssignment.scope_id).where(
            RoleAssignment.tenant_id == tenant_id,
            RoleAssignment.user_id == user_id,
            RoleAssignment.role.in_((Role.pilot, Role.admin)),
            RoleAssignment.scope != Scope.project,
        )
    ).all()
    return [(scope, scope_id) for scope, scope_id in rows]


def _reader(session, tenant_id, user_id, place: Place, today: date) -> bool:
    """La personne lit-elle le projet (membre actif, pas prestataire) ? Mêmes règles que l'API."""
    membership = session.scalar(
        select(Membership).where(
            Membership.tenant_id == tenant_id,
            Membership.user_id == user_id,
            Membership.active.is_(True),
        )
    )
    if membership is None:
        return False
    a = access_for(load_actor(session, membership), place, today)
    return a.can_read and not a.vendor_view


def upper_pilots(
    session,
    tenant_id: uuid.UUID,
    place: Place,
    today: date,
    *,
    below: uuid.UUID | None = None,
    exclude=(),
) -> list[uuid.UUID]:
    """Pilotes (ou administrateurs) du premier niveau au-dessus de `below` (le plus proche du
    projet s'il n'en est pas un) qui ait quelqu'un pour lire le projet, hors `exclude`. Sert à
    l'arbitrage qui tarde et à la remontée du résumé du lundi (0.6.1)."""
    levels = upper_levels(place)
    start = escalation_start(levels, _pilot_levels(session, tenant_id, below))
    for scope, scope_id in levels[start:]:
        query = select(RoleAssignment.user_id).where(
            RoleAssignment.tenant_id == tenant_id,
            RoleAssignment.scope == scope,
            RoleAssignment.role.in_((Role.pilot, Role.admin)),
            RoleAssignment.user_id.is_not(None),
        )
        if scope_id is not None:
            query = query.where(RoleAssignment.scope_id == scope_id)
        people = sorted(set(session.scalars(query)) - set(exclude), key=str)
        people = [u for u in people if _reader(session, tenant_id, u, place, today)]
        if people:
            return people
    return []


def _upper_people(session, r: ArbitrationRequest, place: Place, today: date) -> list[uuid.UUID]:
    """Pilotes (ou administrateurs) du premier niveau au-dessus du décideur qui ait quelqu'un
    pour lire le projet ; ni le décideur ni le demandeur."""
    return upper_pilots(
        session,
        r.tenant_id,
        place,
        today,
        below=r.recipient_id,
        exclude={r.recipient_id, r.requester_id},
    )


def defer_to_next_meeting(session, r: ArbitrationRequest, project: Project) -> Meeting | None:
    """Renvoi en instance fait par la veille (0.1.2) : statut, ordre du jour, journal du projet."""
    r.status, r.answered_at = ArbitrationStatus.deferred, datetime.now(UTC)
    r.answer = (
        f"Renvoyé en instance par la veille : sans réponse {ESCALATE_AFTER_DAYS} jours "
        "après l'échéance."
    )
    copil = upcoming_copil(session, project.id)
    if copil is not None:
        put_on_agenda(r, copil)
    session.add(
        ActivityLog(
            tenant_id=r.tenant_id,
            project_id=project.id,
            action="arbitration",
            summary=f"Arbitrage renvoyé en instance, sans réponse : {plain(r.question)[:150]}"[
                :300
            ],
            before={"status": "pending"},
            after={"status": "deferred", "meeting_id": str(copil.id) if copil else None},
            author="Veille de Setlines",
            user_id=None,
        )
    )
    return copil


def late_arbitrations(session, settings, today: date) -> dict:
    """Veille quotidienne : retard, puis remontée d'un niveau et renvoi en instance. Renvoie les
    notifications créées et le nombre de questions renvoyées en instance."""
    late = escalated = deferred = 0
    directories: dict = {}
    rows = session.scalars(
        select(ArbitrationRequest)
        .where(
            ArbitrationRequest.status == ArbitrationStatus.pending,
            ArbitrationRequest.due_date < today,
        )
        .order_by(ArbitrationRequest.due_date)
    )
    for r in rows:
        project = session.get(Project, r.project_id)
        if project is None:
            continue
        if r.tenant_id not in directories:
            directories[r.tenant_id] = Directory(session, r.tenant_id)
        place = directories[r.tenant_id].place(r.project_id)
        due = f"{r.due_date:%d/%m/%Y}"
        if r.recipient_id and _reader(session, r.tenant_id, r.recipient_id, place, today):
            made = notify(
                session,
                settings,
                r.tenant_id,
                r.recipient_id,
                key=f"arbitration-late:{r.id}",
                kind="arbitration",
                title=f"Arbitrage en retard : {plain(r.question)[:150]}",
                body=f"{project.name} · demandé par {r.requester_name} · attendu le {due}",
                link=_link(project.id, r.id),
                urgent=True,
                project_id=project.id,
            )
            late += made is not None
        if r.requester_id and _reader(session, r.tenant_id, r.requester_id, place, today):
            made = notify(
                session,
                settings,
                r.tenant_id,
                r.requester_id,
                key=f"arbitration-late:{r.id}",
                kind="arbitration",
                title=f"Arbitrage toujours attendu : {plain(r.question)[:150]}",
                body=f"{project.name} · {r.recipient_name} n'a pas répondu, attendu le {due}",
                link=_link(project.id, r.id),
                project_id=project.id,
            )
            late += made is not None
        if lateness(r.due_date, today) != "escalate":
            continue
        uppers = _upper_people(session, r, place, today)
        copil = defer_to_next_meeting(session, r, project)
        deferred += 1
        where = (
            f"inscrit au Copil du {copil.scheduled_at:%d/%m/%Y}"
            if copil is not None
            else "à inscrire au prochain Copil"
        )
        for user_id in uppers:
            made = notify(
                session,
                settings,
                r.tenant_id,
                user_id,
                key=f"arbitration-escalated:{r.id}",
                kind="arbitration",
                title=f"Arbitrage en souffrance : {plain(r.question)[:150]}",
                body=f"{project.name} · attendu de {r.recipient_name} depuis le {due}, "
                f"demandé par {r.requester_name} · {where}",
                link=_link(project.id, r.id),
                urgent=True,
                project_id=project.id,
            )
            escalated += made is not None
        if r.requester_id:
            notify(
                session,
                settings,
                r.tenant_id,
                r.requester_id,
                key=f"arbitration-escalated:{r.id}",
                kind="arbitration",
                title=f"Arbitrage renvoyé en instance : {plain(r.question)[:150]}",
                body=f"{project.name} · sans réponse {ESCALATE_AFTER_DAYS} jours après le {due}"
                f" · {where}" + (" · le niveau au-dessus est prévenu" if uppers else ""),
                link=_link(project.id, r.id),
                project_id=project.id,
            )
    return {"late": late, "escalated": escalated, "deferred": deferred}


ARBITRATION_REFUSAL = (
    "Les arbitrages de ce projet sont réservés à son équipe et à ceux qui en suivent les risques"
)


# --- Routes ---


@router.get("/projects/{project_id}/arbitrations", response_model=list[ArbitrationOut])
def list_arbitrations(project_id: uuid.UUID, ctx: Ctx) -> list[ArbitrationOut]:
    project, access = project_read(ctx, project_id)
    if not access.can_see_risks:
        # Un arbitrage est un délibéré interne, comme les risques : l'invité client ne le lit
        # pas (décision Q3 du 17 novembre ; vérification par profils, 0.6.9)
        raise HTTPException(status.HTTP_403_FORBIDDEN, ARBITRATION_REFUSAL)
    rows = ctx.session.scalars(
        select(ArbitrationRequest)
        .where(ArbitrationRequest.project_id == project.id)
        .order_by(ArbitrationRequest.created_at.desc())
    )
    return [arbitration_out(ctx, r, project, access) for r in rows]


@router.get("/projects/{project_id}/arbitrations/recipients", response_model=list[RecipientOut])
def recipients(project_id: uuid.UUID, ctx: Ctx) -> list[RecipientOut]:
    """Qui peut recevoir une demande sur ce projet : les personnes qui le lisent."""
    project, _ = project_with(ctx, project_id, edit=True)
    memberships = ctx.session.scalars(
        select(Membership).where(
            Membership.tenant_id == ctx.tenant.id,
            Membership.active.is_(True),
            Membership.account_type != AccountType.vendor,
            Membership.user_id != ctx.user.id,
        )
    ).all()
    out = [
        RecipientOut(id=m.user.id, name=m.user.name, title=m.user.title)
        for m in memberships
        if can_receive(ctx, m.user_id, project.id)
    ]
    return sorted(out, key=lambda p: p.name)


@router.post("/projects/{project_id}/arbitrations", response_model=ArbitrationOut, status_code=201)
def create_arbitration(
    project_id: uuid.UUID, body: ArbitrationIn, ctx: Ctx, settings: SettingsDep
) -> ArbitrationOut:
    project, access = project_with(ctx, project_id, edit=True)
    if body.kind == "investment" and not access.can_see_amounts:
        # Une demande d'investissement porte un montant : réservée à qui voit ceux du projet
        raise forbidden("Les montants de ce projet ne sont pas visibles pour votre rôle")
    if (body.recipient_id is None) == (body.body_id is None):  # après les droits sur le projet
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Adressez l'arbitrage à une personne ou à une instance",
        )
    if body.body_id is not None:
        from app.governance.bodies import ask_body

        return ask_body(ctx, project, access, body)
    if body.recipient_id == ctx.user.id:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Un arbitrage se demande à une autre personne"
        )
    recipient = ctx.session.scalar(
        select(Membership).where(
            Membership.tenant_id == ctx.tenant.id, Membership.user_id == body.recipient_id
        )
    )
    if recipient is None or not can_receive(ctx, recipient.user_id, project.id):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Le destinataire n'a pas accès au projet"
        )
    r = new_request(ctx, project, body, recipient.user_id, recipient.user.name)
    log(
        ctx,
        project,
        "arbitration",
        f"{asked(r)} à {r.recipient_name} : {plain(r.question)[:150]}",
    )
    ctx.session.flush()
    notify(
        ctx.session,
        settings,
        ctx.tenant.id,
        recipient.user_id,
        key=f"arbitration:{r.id}",
        kind="arbitration",
        title=f"Arbitrage à rendre : {plain(r.question)[:150]}",
        body=f"{project.name} · demandé par {ctx.user.name} · pour le {r.due_date:%d/%m/%Y}",
        link=_link(project.id, r.id),
        urgent=True,
        project_id=project.id,
    )
    # Destinataire absent, suppléant déclaré (Pro) : il est prévenu aussi, s'il lit le projet
    named = hook("deputy_of")
    deputy = named(ctx.session, ctx.tenant.id, recipient.user_id, ctx.today) if named else None
    if deputy and can_receive(ctx, deputy, project.id):
        notify(
            ctx.session,
            settings,
            ctx.tenant.id,
            deputy,
            key=f"arbitration:{r.id}:deputy",
            kind="arbitration",
            title=f"Arbitrage à rendre en remplacement : {plain(r.question)[:130]}",
            body=f"{project.name} · demandé par {ctx.user.name} · pour le {r.due_date:%d/%m/%Y}",
            link=_link(project.id, r.id),
            urgent=True,
            project_id=project.id,
        )
    ctx.session.flush()
    return arbitration_out(ctx, r, project, access)


def new_request(
    ctx: Context, project: Project, body: ArbitrationIn, recipient_id, name: str, body_id=None
) -> ArbitrationRequest:
    """La demande d'arbitrage, à une personne ou à une instance (0.5.3), ajoutée à la session."""
    if body.due_date < ctx.today:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "L'échéance ne peut pas être passée"
        )
    r = ArbitrationRequest(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        project_id=project.id,
        requester_id=ctx.user.id,
        requester_name=ctx.user.name,
        recipient_id=recipient_id,
        recipient_name=name,
        body_id=body_id,
        kind=body.kind,
        amount=body.amount,
        question=body.question.strip(),
        options=[
            {k: (v.strip() if isinstance(v, str) else v) or None for k, v in o.model_dump().items()}
            for o in body.options
        ],
        recommended=body.recommended,
        rationale=(body.rationale or "").strip() or None,
        due_date=body.due_date,
        status=ArbitrationStatus.pending,
    )
    ctx.session.add(r)
    return r


def settle(
    ctx: Context, r: ArbitrationRequest, project: Project, option: int | None, note, prefix=""
):
    """Arbitrage rendu : l'option retenue entre au registre du projet. `prefix` : au nom d'une
    instance (« Décision du Bureau municipal du 03/12/2026 : », 0.5.3)."""
    if option is None or option >= len(r.options):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Choisissez une des options proposées"
        )
    r.status, r.chosen = ArbitrationStatus.decided, option
    text = f"{prefix or 'Arbitrage : '}{plain(r.question)} → {r.options[option]['label']}"
    if note:
        text += f". {note}"
    decision = _decide(ctx, project, None, DecisionIn(text=text[:5000]))
    ctx.session.flush()
    r.decision_id = decision.id
    from app.projects.sponsor import after_answer

    after_answer(project, r)
    return decision


@router.post("/arbitrations/{request_id}/answer", response_model=ArbitrationOut)
def answer_arbitration(
    request_id: uuid.UUID, body: AnswerIn, ctx: Ctx, settings: SettingsDep
) -> ArbitrationOut:
    r, project, access = request_for(ctx, request_id)
    if r.body_id is not None:
        raise forbidden("Cet arbitrage se rend en séance, au nom de son instance")
    instead = r.recipient_id != ctx.user.id
    if instead and not covers(ctx, r):
        raise forbidden("Seul le destinataire rend cet arbitrage")
    if r.status != ArbitrationStatus.pending:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cet arbitrage n'est plus en attente")
    note = (body.answer or "").strip() or None
    r.answer, r.answered_at = note, datetime.now(UTC)
    if instead:
        # Rendu par un suppléant (Pro) : « rendu par X pour Y », au registre et au journal
        record = hook("deputy_record")
        if record is not None:
            record(ctx, r)
    if body.outcome == "decided":
        prefix = (
            f"Arbitrage rendu par {ctx.user.name} pour {r.recipient_name} : " if instead else ""
        )
        settle(ctx, r, project, body.option, note, prefix)  # refuse une option absente
        title = f"Arbitrage rendu : {r.options[r.chosen or 0]['label'][:120]}"
    else:
        r.status = ArbitrationStatus.deferred
        copil = next_copil(ctx, project.id)
        if copil is not None:
            put_on_agenda(r, copil)
        log(
            ctx,
            project,
            "arbitration",
            f"Arbitrage renvoyé en instance : {plain(r.question)[:150]}",
        )
        title = f"Arbitrage renvoyé en instance : {plain(r.question)[:120]}"
    if r.requester_id and r.requester_id != ctx.user.id:
        notify(
            ctx.session,
            settings,
            ctx.tenant.id,
            r.requester_id,
            key=f"arbitration:{r.id}:answer",
            kind="arbitration",
            title=title,
            body=f"{project.name} · par {ctx.user.name}"
            + (f" pour {r.recipient_name}" if instead else "")
            + (f" · {note[:200]}" if note else ""),
            link=_link(project.id, r.id),
            project_id=project.id,
        )
    if instead and r.recipient_id:
        notify(
            ctx.session,
            settings,
            ctx.tenant.id,
            r.recipient_id,
            key=f"arbitration:{r.id}:on-behalf",
            kind="arbitration",
            title=f"Arbitrage rendu pour vous par {ctx.user.name} : {plain(r.question)[:120]}",
            body=project.name,
            link=_link(project.id, r.id),
            project_id=project.id,
        )
    ctx.session.flush()
    return arbitration_out(ctx, r, project, access)


@router.post("/arbitrations/{request_id}/withdraw", response_model=ArbitrationOut)
def withdraw_arbitration(request_id: uuid.UUID, ctx: Ctx) -> ArbitrationOut:
    r, project, access = request_for(ctx, request_id)
    if not arbitration_out(ctx, r, project, access).can_withdraw:
        if r.status != ArbitrationStatus.pending:
            raise HTTPException(status.HTTP_409_CONFLICT, "Cet arbitrage n'est plus en attente")
        raise forbidden("Le demandeur ou le responsable du projet retire la demande")
    r.status, r.answered_at = ArbitrationStatus.withdrawn, datetime.now(UTC)
    log(ctx, project, "arbitration", f"Arbitrage retiré : {plain(r.question)[:150]}")
    ctx.session.flush()
    return arbitration_out(ctx, r, project, access)


@router.get("/me/arbitrations", response_model=list[ArbitrationOut])
def my_arbitrations(ctx: Ctx) -> list[ArbitrationOut]:
    """Arbitrages à rendre : ceux qui m'attendent, sur des projets que je peux encore lire, et ceux
    du collègue absent que je remplace (suppléance, Pro, revérifiée projet par projet)."""
    replaced = hook("deputy_for_ids")
    covered = replaced(ctx) if replaced else set()
    rows = ctx.session.scalars(
        select(ArbitrationRequest)
        .where(
            ArbitrationRequest.tenant_id == ctx.tenant.id,
            ArbitrationRequest.recipient_id.in_({ctx.user.id, *covered}),
            ArbitrationRequest.status == ArbitrationStatus.pending,
        )
        .order_by(ArbitrationRequest.due_date)
    )
    out = []
    for r in rows:
        a = ctx.access(r.project_id)
        if a.can_read and not a.vendor_view and (r.recipient_id == ctx.user.id or covers(ctx, r)):
            out.append(arbitration_out(ctx, r, ctx.session.get(Project, r.project_id), a))
    return out
