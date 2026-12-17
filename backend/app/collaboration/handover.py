"""« À reprendre » : ce qui reste au nom d'une personne partie ou désactivée (0.6.1, étude
personnes défaillantes § 5 C2), et « Confier à… » en un geste.

La liste n'est pas stockée : elle se calcule à chaque lecture, avec les droits de la personne qui
la lit. Une personne qui n'a pas les droits d'écriture sur un projet ne le voit pas dans la liste
(omis, pas compté) :
- l'administration reprend tout ce qu'elle lit en écriture, tous projets confondus ;
- un responsable de projet reprend ce qui est sur son projet ;
- une personne sans responsabilité de projet obtient une liste vide ; invités et prestataires
  n'y ont pas accès.

Sortes de lignes : tâches ouvertes, actions ouvertes, arbitrages à rendre, rôle de responsable sur
un projet (tous confiables) ; semaines de temps non envoyées (sans geste : seule la personne
envoie sa semaine). Les rôles de pilote restent dans Paramétrage › Personnes.

Chaque reprise passe par les mêmes règles que l'écran de la sorte de ligne (destinataire d'un
arbitrage revérifié, droit de donner un rôle), est tentée ligne par ligne (une ligne refusée
n'arrête pas les autres, son motif est rendu) et s'écrit au journal du projet, avec son auteur.
La personne qui reçoit est prévenue une fois.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select

from app.arbitrage.escalation import can_arbitrate
from app.arbitrage.reassign import reassign
from app.collaboration.notify import access_of, notify
from app.collaboration.timesheet_reminders import unsent_weeks
from app.core import links
from app.core.auth import Ctx, SettingsDep
from app.core.described import one_of
from app.models import (
    Action,
    ArbitrationRequest,
    ArbitrationStatus,
    Membership,
    Project,
    ProjectStatus,
    Role,
    RoleAssignment,
    Scope,
    Task,
    TaskAssignment,
    TaskKind,
)
from app.organisation.crew import add_to_crew, remove_from_crew
from app.organisation.schemas import CrewIn
from app.planning.assignments import follow_assignee
from app.projects.projects import log

router = APIRouter(prefix="/api", tags=["reprise"])

Kind = Literal["task", "action", "arbitration", "role", "week"]
KIND_LABEL = {
    "task": "tâche",
    "action": "action",
    "arbitration": "arbitrage",
    "role": "rôle de responsable",
    "week": "semaine de temps",
}


class LeftoverLine(BaseModel):
    kind: Annotated[str, one_of("task", "action", "arbitration", "role", "week")]
    #: Tâche, action, arbitrage ou affectation de rôle ; le projet pour une semaine de temps
    id: uuid.UUID
    title: str
    project_id: uuid.UUID
    project: str
    due: str | None = None
    #: Une ligne sans geste (semaine de temps) se lit seulement
    can_hand_over: bool = True
    link: str | None = None


class LeftoversOut(BaseModel):
    person: str
    active: bool
    lines: list[LeftoverLine]


class ItemRef(BaseModel):
    kind: Annotated[str, one_of("task", "action", "arbitration", "role")]
    id: uuid.UUID


class HandoverIn(BaseModel):
    to_user_id: uuid.UUID
    #: Les lignes à confier : l'exception par ligne se fait en ne les envoyant pas
    items: list[ItemRef] = Field(min_length=1, max_length=200)


class Refused(BaseModel):
    kind: str
    id: uuid.UUID
    reason: str


class HandoverOut(BaseModel):
    done: int
    refused: list[Refused]
    #: Ce qui reste, relu avec les mêmes droits
    left: LeftoversOut


def _target(ctx, membership_id: uuid.UUID) -> Membership:
    m = ctx.session.get(Membership, membership_id)
    if m is None or m.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Personne inconnue")
    return m


def _leftovers(ctx, m: Membership) -> LeftoversOut:
    """Ce qui reste au nom de la personne, sur les projets que le lecteur peut modifier."""
    session, uid = ctx.session, m.user_id
    projects: dict[tuple[uuid.UUID, bool], Project | None] = {}

    def editable(project_id: uuid.UUID, mine_ok: bool = False) -> Project | None:
        key = (project_id, mine_ok)
        if key not in projects:
            a = ctx.access(project_id)
            project = session.get(Project, project_id) if a.can_read else None
            if project is not None and project.status != ProjectStatus.active:
                project = None
            allowed = project is not None and (a.can_edit or mine_ok)
            projects[key] = project if allowed else None
        return projects[key]

    lines: list[LeftoverLine] = []

    def add(kind, id_, title, project: Project, due=None, **kw):
        lines.append(
            LeftoverLine(
                kind=kind,
                id=id_,
                title=title[:200],
                project_id=project.id,
                project=project.name,
                due=due.isoformat() if due else None,
                **kw,
            )
        )

    if not ctx.actor.is_member:
        return LeftoversOut(person=m.user.name, active=m.active, lines=[])
    shared = select(TaskAssignment.task_id).where(TaskAssignment.user_id == uid)
    for t in session.scalars(
        select(Task)
        .where(
            Task.tenant_id == ctx.tenant.id,
            Task.kind == TaskKind.task,
            Task.progress < 100,
            or_(Task.assignee_id == uid, Task.id.in_(shared)),
        )
        .order_by(Task.end_date)
    ):
        if (p := editable(t.project_id)) is not None:
            add("task", t.id, t.name, p, t.end_date, link=f"#/projets/{p.id}/planning?tache={t.id}")
    for a in session.scalars(
        select(Action)
        .where(Action.tenant_id == ctx.tenant.id, Action.owner_id == uid, Action.done.is_(False))
        .order_by(Action.due_date)
    ):
        if (p := editable(a.project_id)) is not None:
            add("action", a.id, a.text, p, a.due_date, link=links.action(p.id, a.id))
    for r in session.scalars(
        select(ArbitrationRequest)
        .where(
            ArbitrationRequest.tenant_id == ctx.tenant.id,
            ArbitrationRequest.recipient_id == uid,
            ArbitrationRequest.status == ArbitrationStatus.pending,
            ArbitrationRequest.body_id.is_(None),
        )
        .order_by(ArbitrationRequest.due_date)
    ):
        mine = r.requester_id == ctx.user.id
        if (p := editable(r.project_id, mine_ok=mine)) is not None:
            add(
                "arbitration",
                r.id,
                r.question,
                p,
                r.due_date,
                link=links.arbitration(p.id, r.id),
            )
    for ra in session.scalars(
        select(RoleAssignment).where(
            RoleAssignment.tenant_id == ctx.tenant.id,
            RoleAssignment.user_id == uid,
            RoleAssignment.scope == Scope.project,
            RoleAssignment.role == Role.manager,
        )
    ):
        if (p := editable(ra.scope_id)) is not None:
            add("role", ra.id, "Responsable du projet", p, link=f"#/projets/{p.id}")
    # Semaines de temps non envoyées : sans geste, seule la personne envoie sa semaine
    ids = [pid for pid in ctx.directory.projects if editable(pid) is not None]
    monday = ctx.today - timedelta(days=ctx.today.weekday())
    for week in (monday - timedelta(days=7), monday - timedelta(days=14)):
        for (_, user_id), pids in unsent_weeks(session, ids, week).items():
            if user_id != uid:
                continue
            for pid in sorted(pids, key=str):
                if (p := editable(pid)) is not None and p.time_validation:
                    add(
                        "week",
                        p.id,
                        f"Semaine du {week:%d/%m/%Y} non envoyée",
                        p,
                        week,
                        can_hand_over=False,
                    )
    return LeftoversOut(person=m.user.name, active=m.active, lines=lines)


@router.get("/handover/{membership_id}", response_model=LeftoversOut)
def leftovers(membership_id: uuid.UUID, ctx: Ctx) -> LeftoversOut:
    """Ce qui reste au nom d'une personne (tâches, actions, arbitrages, rôles, semaines)."""
    ctx.require_member()
    return _leftovers(ctx, _target(ctx, membership_id))


def _receiver(ctx, to_user_id: uuid.UUID, giver: uuid.UUID) -> Membership:
    to = ctx.session.scalar(
        select(Membership).where(
            Membership.tenant_id == ctx.tenant.id,
            Membership.user_id == to_user_id,
            Membership.active.is_(True),
        )
    )
    if to is None or to.user_id == giver:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Choisissez une autre personne de l'organisation"
        )
    return to


def _refuse(msg: str):
    return HTTPException(status.HTTP_403_FORBIDDEN, msg)


def _reads(ctx, to: Membership, project_id: uuid.UUID) -> None:
    a = access_of(ctx, to.user_id, project_id)
    if a is None or not a.can_read or a.vendor_view:
        raise _refuse(f"{to.user.name} n'a pas accès à ce projet")


def _give(ctx, settings, item: ItemRef, giver: Membership, to: Membership, allowed: dict) -> None:
    """Confie une ligne ; lève une HTTPException au motif du refus. `allowed` : lignes lues."""
    session = ctx.session
    line = allowed.get((item.kind, item.id))
    if line is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Introuvable")
    project = session.get(Project, line.project_id)
    if item.kind == "task":
        task = session.get(Task, item.id)
        _reads(ctx, to, project.id)
        before = task.assignee_id
        if before == giver.user_id:
            task.assignee_id = to.user_id
            follow_assignee(session, task, before)
        shared = session.scalar(
            select(TaskAssignment).where(
                TaskAssignment.task_id == task.id, TaskAssignment.user_id == giver.user_id
            )
        )
        if shared is not None:
            twin = session.scalar(
                select(TaskAssignment).where(
                    TaskAssignment.task_id == task.id, TaskAssignment.user_id == to.user_id
                )
            )
            if twin is None:
                shared.user_id = to.user_id
            else:
                session.delete(shared)
            if task.assignee_id == giver.user_id:
                task.assignee_id = to.user_id
        title = f"tâche « {task.name} »"
    elif item.kind == "action":
        action = session.get(Action, item.id)
        _reads(ctx, to, project.id)
        action.owner_id, action.owner_name = to.user_id, to.user.name
        title = f"action « {action.text[:80]} »"
    elif item.kind == "arbitration":
        r = session.get(ArbitrationRequest, item.id)
        if to.user_id == r.requester_id or not can_arbitrate(ctx, to.user_id, project.id):
            raise _refuse(f"{to.user.name} ne peut pas recevoir cet arbitrage")
        reassign(ctx, settings, r, project, to)
        title = f"arbitrage « {r.question[:80]} »"
    else:
        row = session.get(RoleAssignment, item.id)
        crew = CrewIn(user_id=to.user_id, role=Role.manager)
        add_to_crew(project.id, crew, ctx)
        remove_from_crew(project.id, row.id, ctx)
        if project.manager == giver.user.name:
            project.manager = to.user.name
        title = "rôle de responsable"
    log(
        ctx,
        project,
        "handover",
        f"Repris de {giver.user.name} pour {to.user.name} : {title}"[:300],
        before={"from": giver.user.name},
        after={"to": to.user.name},
    )


@router.post("/handover/{membership_id}", response_model=HandoverOut)
def hand_over(
    membership_id: uuid.UUID, body: HandoverIn, ctx: Ctx, settings: SettingsDep
) -> HandoverOut:
    """Confier des lignes de la liste à une autre personne, chacune avec les règles de son écran."""
    ctx.require_member()
    giver = _target(ctx, membership_id)
    to = _receiver(ctx, body.to_user_id, giver.user_id)
    allowed = {(line.kind, line.id): line for line in _leftovers(ctx, giver).lines}
    done, refused, projects = 0, [], {}
    for item in body.items:
        try:
            with ctx.session.begin_nested():
                _give(ctx, settings, item, giver, to, allowed)
            done += 1
            projects[allowed[(item.kind, item.id)].project_id] = True
        except HTTPException as exc:
            ctx.reset()
            refused.append(Refused(kind=item.kind, id=item.id, reason=str(exc.detail)))
    if done:
        notify(
            ctx.session,
            settings,
            ctx.tenant.id,
            to.user_id,
            key=f"handover:{giver.user_id}:{uuid.uuid4().hex[:8]}",
            kind="handover",
            title=f"{done} élément{'s' if done > 1 else ''} repris de {giver.user.name}",
            body=f"Confié{'s' if done > 1 else ''} par {ctx.user.name} : à retrouver dans "
            "Mon travail.",
            link="#/travail",
        )
    ctx.session.flush()
    return HandoverOut(done=done, refused=refused, left=_leftovers(ctx, giver))
