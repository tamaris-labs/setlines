"""Fiche projet en écriture (lot L2) : modification en place, météo, rang, jalons, risques.

Chaque modification va au journal (« qui a changé quoi ») ; « Annuler » renvoie l'état précédent."""

import uuid
from dataclasses import replace
from datetime import date
from decimal import Decimal
from enum import Enum

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, defer, lazyload, selectinload

from app.core.access import Access, strictest
from app.core.access import access as compute_access
from app.core.auth import Context, Ctx, SettingsDep, now
from app.core.concurrency import Seen, expect, lock_ranking
from app.core.holidays import work_calendar
from app.core.i18n import lang_of, translate
from app.core.refusals import invalid, refuse_masked
from app.governance.programme import activity_summary, hidden_names, weather_history
from app.models import (
    Action,
    ActivityLog,
    Method,
    MilestoneKind,
    Notification,
    Project,
    ProjectKind,
    ProjectStatus,
    ProjectType,
    Risk,
    RiskState,
    Task,
    TaskKind,
    Visibility,
    Weather,
    WeatherReport,
)
from app.planning.schedule import (
    follow_milestones,
    milestone_late,
    propagate,
    remove_task,
    sync_project,
)
from app.portfolio.alerts import fire as fire_alerts
from app.portfolio.api import PortfolioIndex, to_out
from app.projects.client import check_client_changes
from app.projects.lifecycle import (
    check_status,
    gap_summary,
    launch,
    needs_reason,
    reason_text,
    reference_of,
    settle,
    watch,
)
from app.projects.sponsor import alert_sponsor
from app.schemas import (
    ActivityOut,
    AttentionAction,
    AttentionArbitration,
    BreadcrumbRef,
    ChildAttention,
    MilestoneIn,
    MilestoneOut,
    MilestonePatch,
    NamedRef,
    ProgrammeTimeline,
    ProjectAttention,
    ProjectDetail,
    ProjectPatch,
    RankIn,
    ReasonIn,
    RiskIn,
    RiskOut,
    RiskPatch,
    TimelineMilestone,
    TimelineRow,
    WeatherIn,
)

router = APIRouter(prefix="/api", tags=["projets"])

FIELD_LABEL = {
    "name": "nom",
    "objective": "objectif",
    "manager": "chef de projet",
    "progress": "avancement",
    "budget_planned": "budget prévu",
    "budget_committed": "budget engagé",
    "start_date": "début",
    "end_date": "fin prévue",
    "method": "méthode",
    "status": "statut",
    "type_id": "type",
    "visibility": "visibilité",
    "plan_tier": "place dans le plan",
    "time_required": "saisie des temps obligatoire",
    "time_validation": "temps validés par le responsable",
    "icon": "icône",
    "client_name": "client",
    "contract_ref": "contrat",
    "revenue_planned": "chiffre d'affaires prévu",
    "revenue_actual": "chiffre d'affaires réalisé",
    "margin_planned": "marge prévue",
    "margin_actual": "marge réalisée",
    "margin_mode": "mode de la marge",
    "sold_days": "jours vendus",
    "deadline": "date butoir",
}
WEATHER_LABEL = {"calm": "calme", "swell": "houle", "rough": "grosse mer"}


def _plain(value):
    """Valeur sérialisable pour le journal."""
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, uuid.UUID)):
        return str(value)
    return value


def log(ctx: Context, project: Project, action: str, summary: str, before=None, after=None):
    """Journal du projet : l'auteur et son type de compte sont ceux de la personne connectée."""
    ctx.log(action, summary, project, before, after)


def get_project(
    session: Session, tenant_id: uuid.UUID, project_id: uuid.UUID, options=()
) -> Project:
    project = session.get(Project, project_id, options=options)
    if project is None or project.tenant_id != tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Projet introuvable")
    return project


def forbidden(message: str = "Vos droits sur ce projet ne le permettent pas") -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, message)


def _light():
    """Lecture de la fiche (0.1.16) : ni les étiquettes des tâches, décodées une à une, ni les
    liens du planning, que la fiche ne montre pas ; chargés à la demande s'il le faut."""
    return [
        selectinload(Project.tasks).defer(Task.labels),
        lazyload(Project.dependencies),
    ]


#: Fiche d'un projet et de ses sous-projets, sans ce qu'elle ne montre pas. Les petits-enfants
#: sont nommés : sans quoi chaque sous-projet relisait les siens, un par un (25 lectures pour un
#: programme de 25 sous-projets)
FICHE = [
    *_light(),
    selectinload(Project.children).options(
        *_light(), selectinload(Project.children).options(*_light())
    ),
]

#: Frise d'un programme (#381) : de ses sous-projets, la ligne seule ; leurs jalons protégés sont
#: lus ensuite en une requête, sans charger leurs tâches (25 sous-projets et 1 500 tâches :
#: 118 → 36 ms)
_BARE = [lazyload(r) for r in (Project.tasks, Project.dependencies, Project.risks, Project.themes)]
FRISE = [*_BARE, selectinload(Project.children).options(*_BARE, lazyload(Project.children))]
#: Lecture par défaut (1.1.1, profilage) : chaque relation lue à son premier usage, pas d'office
SEUL = [*_BARE, lazyload(Project.children)]


#: Refus sur un projet clos (CL, 0.1.20) : le dire, et comment en sortir
CLOSED_REFUSAL = "Projet terminé ou arrêté : lecture seule. Rouvrez-le pour le modifier"


def project_for(
    ctx: Context, project_id: uuid.UUID, need: str = "read", options=()
) -> tuple[Project, Access]:
    """Le projet et les droits de la personne. Un projet invisible est « introuvable ».
    `options` : chargement réduit (`FICHE`), seulement à la première lecture du projet (`SEUL`)."""
    project = get_project(ctx.session, ctx.tenant.id, project_id, options or SEUL)
    a = ctx.access(project.id)
    if not a.can_read:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Projet introuvable")
    allowed = {
        "read": True,
        "progress": a.can_update_progress,
        "edit": a.can_edit,
        "rank": a.can_rank,
        "team": a.can_manage_team,
        "closeout": a.can_close_out,
    }[need]
    if not allowed:
        if a.closed and need in ("progress", "edit", "team"):
            raise forbidden(CLOSED_REFUSAL)
        raise forbidden()
    return project, a


def milestone_overdue(task: Task, today: date) -> bool:
    """Jalon non atteint dont la date est passée : la date prévue par le planning, ou la date due
    d'un jalon protégé si elle tombe plus tôt. Même règle que « En retard » dans les lots."""
    if task.done:
        return False
    when = task.start_date
    if task.protected and task.due_date and task.due_date < when:
        when = task.due_date
    return when < today


def open_threats(project: Project) -> dict[uuid.UUID, int]:
    """Nombre de risques ouverts qui menacent chaque jalon ou tâche (rc.10, lot R2). À ne
    montrer qu'à qui voit les risques du projet (`can_see_risks`)."""
    out: dict[uuid.UUID, int] = {}
    for r in project.risks:
        if r.task_id and not r.closed:
            out[r.task_id] = out.get(r.task_id, 0) + 1
    return out


def milestone_out(
    task: Task,
    project: Project,
    today: date | None = None,
    threats: dict[uuid.UUID, int] | None = None,
) -> MilestoneOut:
    return MilestoneOut(
        open_risks=None if threats is None else threats.get(task.id, 0),
        id=task.id,
        name=task.name,
        code=task.code,
        due_date=task.due_date if task.protected and task.due_date else task.start_date,
        planned_date=task.start_date,
        kind=task.milestone_kind or MilestoneKind.internal,
        done=task.done,
        protected=task.protected,
        late=milestone_late(task, project),
        # Un projet en préparation n'a pas encore de retard : ses dates bougent librement (audit
        # demandeur 0.1.11, M1)
        overdue=milestone_overdue(task, today)
        if today and project.status != ProjectStatus.draft
        else False,
    )


def attention(ctx: Context, project: Project, a: Access) -> ProjectAttention:
    """« À traiter » : actions RIDA échues et arbitrages en attente, avec les mêmes règles que
    l'onglet Gouvernance (`instances.action_out`, `escalation.arbitration_out`). Un prestataire
    n'y a pas accès : ces contrôles ne sont pas faits pour lui, et la réponse le dit."""
    from app.arbitrage.escalation import arbitration_out
    from app.governance.instances import action_out
    from app.models import Action, ArbitrationRequest, ArbitrationStatus

    checked = ["milestones"]
    if a.can_see_risks:
        checked.insert(0, "risks")
    actions: list[AttentionAction] = []
    arbitrations: list[AttentionArbitration] = []
    if not a.vendor_view:
        checked += ["actions", "arbitrations"] if a.can_see_risks else ["actions"]
        rows = ctx.session.scalars(
            select(Action)
            .where(
                Action.tenant_id == ctx.tenant.id,
                Action.project_id == project.id,
                Action.done.is_(False),
                Action.due_date.is_not(None),
                Action.due_date < ctx.today,
            )
            .order_by(Action.due_date, Action.created_at)
        )
        for row in rows:
            out = action_out(ctx, row)
            if out.late:
                actions.append(
                    AttentionAction(
                        id=out.id,
                        text=out.text,
                        owner=out.owner,
                        due_date=out.due_date,
                        meeting_id=out.meeting_id,
                    )
                )
        pending = ctx.session.scalars(
            select(ArbitrationRequest)
            .where(
                ArbitrationRequest.tenant_id == ctx.tenant.id,
                ArbitrationRequest.project_id == project.id,
                ArbitrationRequest.status == ArbitrationStatus.pending,
            )
            .order_by(ArbitrationRequest.due_date)
        )
        # Délibéré interne : l'invité client n'en voit pas (comme les risques, 0.6.9)
        for row in pending if a.can_see_risks else []:
            out = arbitration_out(ctx, row, project, a)
            arbitrations.append(
                AttentionArbitration(
                    id=out.id,
                    question=out.question,
                    recipient=out.recipient,
                    due_date=out.due_date,
                    late=out.late,
                )
            )
    return ProjectAttention(
        today=ctx.today,
        checked=checked,
        overdue_actions=actions,
        pending_arbitrations=arbitrations,
    )


def children_attention(ctx: Context, project: Project) -> list[ChildAttention]:
    """Ce qui attend dans les sous-projets d'un programme (0.1.18) : sa fiche ne dit plus « rien
    n'attend » quand un de ses projets a un arbitrage en retard. Chaque sous-projet est lu avec
    les droits de la personne sur lui : un sous-projet qu'elle ne lit pas, masqué, ou qu'elle
    voit comme prestataire n'apporte rien ; les risques suivent `can_see_risks`."""
    from app.portfolio.api import visible_children

    out: list[ChildAttention] = []

    def walk(node: Project) -> None:
        for child in visible_children(ctx, node):
            a = ctx.access(child.id)
            if child.children:
                walk(child)
                continue
            if (
                a.masked
                or a.vendor_view
                or child.status
                in (
                    ProjectStatus.done,
                    ProjectStatus.stopped,
                )
            ):
                continue
            threats = open_threats(child)
            last = ctx.session.scalar(
                select(WeatherReport.created_at)
                .where(WeatherReport.project_id == child.id)
                .order_by(WeatherReport.created_at.desc())
                .limit(1)
            )
            out.append(
                ChildAttention(
                    id=child.id,
                    name=child.name,
                    status=child.status,
                    can_see_risks=a.can_see_risks,
                    milestones=[
                        milestone_out(m, child, ctx.today, threats if a.can_see_risks else None)
                        for m in child.milestones
                    ],
                    risks=[RiskOut.model_validate(r) for r in child.risks]
                    if a.can_see_risks
                    else [],
                    attention=attention(ctx, child, a),
                    last_news=last or child.launched_at,
                )
            )

    walk(project)
    return out


PLAN_DRIVEN = {"start_date", "end_date", "progress"}


def _reference(project: Project, a: Access) -> dict | None:
    """Référence figée au lancement (rc.27) ; le budget suit le droit de voir les montants."""
    if not project.reference:
        return None
    if a.can_see_amounts:
        return project.reference
    return {k: v for k, v in project.reference.items() if k != "budget_planned"}


def detail(ctx: Context, project: Project) -> ProjectDetail:
    from app.projects.deadline import overrun

    session = ctx.session
    index = PortfolioIndex(session, project.tenant_id)
    a = ctx.access(project.id)
    breadcrumb: list[BreadcrumbRef] = []
    parent_id = project.parent_id
    while parent_id and (parent := session.get(Project, parent_id)) is not None:
        # Un niveau que la personne ne voit pas n'apparaît pas dans son fil d'Ariane
        if ctx.access(parent.id).can_read:
            breadcrumb.insert(0, BreadcrumbRef(id=parent.id, name=parent.name, code=parent.code))
        parent_id = parent.parent_id
    history = session.scalars(
        select(WeatherReport)
        .where(WeatherReport.project_id == project.id)
        .order_by(WeatherReport.created_at.desc())
        .limit(10)
    ).all()
    base = to_out(project, index, ctx).model_dump()
    threats = open_threats(project)
    return ProjectDetail(
        **base,
        version=project.version,
        breadcrumb=breadcrumb,
        milestones=[
            milestone_out(m, project, ctx.today, threats if a.can_see_risks else None)
            for m in project.milestones
        ],
        risks=[RiskOut.model_validate(r) for r in project.risks] if a.can_see_risks else [],
        # Un prestataire ne lit ni le rang ni les météos passées et leurs commentaires (I5, N27)
        # ni l'invité qui ne mène pas le projet, client par exemple (Q3, 0.2.1)
        weather_history=weather_history(ctx, project, history) if a.can_see_risks else [],
        attention=attention(ctx, project, a),
        children_attention=[] if a.vendor_view else children_attention(ctx, project),
        unread_exchange_ids=[]
        if a.vendor_view
        else ctx.session.scalars(
            select(Notification.id).where(
                Notification.tenant_id == ctx.tenant.id,
                Notification.user_id == ctx.user.id,
                Notification.thread_type == "project",
                Notification.thread_id == project.id,
                Notification.read_at.is_(None),
            )
        ).all(),
        launched_at=project.launched_at,
        agile_scale=project.agile_scale,
        deadline=project.deadline,
        deadline_overrun=overrun(ctx, project),
        reference=_reference(project, a),
        sponsor_id=project.sponsor_id,
        sponsor_name=sponsor.name if (sponsor := _sponsor(ctx, project)) else None,
        simple=project.method == Method.waterfall
        and project.kind != ProjectKind.program
        and sum(1 for t in project.tasks if t.kind == TaskKind.phase) <= 1,
    )


def _sponsor(ctx: Context, project: Project):
    from app.models import User

    return ctx.session.get(User, project.sponsor_id) if project.sponsor_id else None


def _check_visibility(ctx: Context, project: Project, visibility: Visibility) -> None:
    """Changer la visibilité ne doit pas retirer l'accès à celui qui la change."""
    place = ctx.directory.place(project.id)
    parents = [ctx.directory.projects[p].visibility for p in place.project_ids[1:]]
    after = replace(place, visibility=strictest([visibility, *parents]))
    if not compute_access(ctx.actor, after, ctx.today).can_edit:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Vous perdriez l'accès à ce projet : ajoutez-vous d'abord à son équipe",
        )


@router.get("/projects/{project_id}", response_model=ProjectDetail)
def read_project(project_id: uuid.UUID, ctx: Ctx):
    refuse_masked(ctx, project_id)
    project, _ = project_for(ctx, project_id, "read", FICHE)
    return detail(ctx, project)


@router.get("/projects/{project_id}/timeline", response_model=ProgrammeTimeline)
def programme_timeline(project_id: uuid.UUID, ctx: Ctx):
    """Frise d'un programme (0.1.16, #381) : une barre par sous-projet que la personne lit, sa
    météo, sa référence et ses jalons protégés. Un sous-projet confidentiel qu'elle ne voit que
    masqué n'y figure pas ; un sous-projet invisible laisse paraître ses propres enfants."""
    from datetime import date as day

    from app.portfolio.api import visible_children

    project, _ = project_for(ctx, project_id, "read", FRISE)
    shown, hidden = [], 0
    for child in visible_children(ctx, project):
        if ctx.access(child.id).can_read:
            shown.append(child)
        else:
            hidden += 1
    protected: dict[uuid.UUID, list[Task]] = {}
    if shown:
        for m in ctx.session.scalars(
            select(Task)
            .options(defer(Task.labels))
            .where(
                Task.project_id.in_([c.id for c in shown]),
                Task.kind == TaskKind.milestone,
                # « Protégé » (Task.protected) : un jalon d'un type autre qu'interne
                Task.milestone_kind.is_not(None),
                Task.milestone_kind != MilestoneKind.internal,
            )
        ):
            protected.setdefault(m.project_id, []).append(m)
    rows = []
    for child in shown:
        ref = child.reference or {}
        rows.append(
            TimelineRow(
                id=child.id,
                name=child.name,
                kind=child.kind.value,
                status=child.status.value,
                weather=child.weather,
                progress=child.progress or 0,
                start_date=child.start_date,
                end_date=child.end_date,
                ref_start=day.fromisoformat(ref["start_date"]) if ref.get("start_date") else None,
                ref_end=day.fromisoformat(ref["end_date"]) if ref.get("end_date") else None,
                milestones=[
                    TimelineMilestone(
                        name=m.name,
                        date=m.start_date,
                        done=m.done,
                        late=milestone_late(m, child),
                    )
                    for m in sorted(protected.get(child.id, []), key=lambda m: m.start_date)
                    if m.start_date
                ],
            )
        )
    rows.sort(key=lambda r: (r.start_date or day.max, r.name))
    return ProgrammeTimeline(rows=rows, hidden=hidden)


@router.patch("/projects/{project_id}", response_model=ProjectDetail)
def update_project(project_id: uuid.UUID, body: ProjectPatch, ctx: Ctx, seen: Seen = None):
    session, tenant = ctx.session, ctx.tenant
    project, access = project_for(ctx, project_id, "edit")
    expect(session, project, seen)
    changes = body.model_dump(exclude_unset=True)
    driven = PLAN_DRIVEN & changes.keys()
    if project.has_plan and driven:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Dates et avancement sont calculés à partir du planning : modifiez le Gantt",
        )
    if {"budget_planned", "budget_committed"} & changes.keys():
        from app.budget.budget import order_facts

        lines, orders = order_facts(session, project.id)
        if "budget_planned" in changes and lines:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Le prévu est la somme des lignes de budget : modifiez-les dans le panneau Budget",
            )
        if "budget_committed" in changes and orders:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "L'engagé est la somme des commandes : modifiez-les dans le panneau Budget",
            )
    check_client_changes(project, access, changes)
    for text_field in ("client_name", "contract_ref"):
        if text_field in changes and changes[text_field] is not None:
            changes[text_field] = changes[text_field].strip() or None
    if "type_id" in changes and changes["type_id"] is not None:
        kind = session.get(ProjectType, changes["type_id"])
        if kind is None or kind.tenant_id != tenant.id:
            raise invalid("Type de projet inconnu", field="type_id")
    start = changes.get("start_date", project.start_date)
    end = changes.get("end_date", project.end_date)
    if start and end and end < start:
        raise invalid("La fin prévue ne peut pas précéder le début", field="end_date")
    if "visibility" in changes and changes["visibility"] != project.visibility:
        _check_visibility(ctx, project, changes["visibility"])
    if "method" in changes and changes["method"] != project.method and not ctx.actor.is_admin:
        # La méthode se choisit à la création ; la changer est réservé à l'administrateur,
        # depuis les réglages, après l'aperçu de la conversion (décision du 30 octobre)
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Changer la méthode d'un projet est réservé à l'administrateur",
        )
    if "status" in changes and changes["status"] != project.status:
        # Cycle de vie (rc.27, option B) et porte de clôture (0.5.3) : `lifecycle.check_status`
        check_status(ctx, project, changes["status"])
    # Écart à la référence (rc.27, option C) : un projet lancé garde sa référence, et tout
    # changement de son début, de sa fin ou de son budget prévu dit pourquoi
    reason = changes.pop("reason", None)
    moved = [
        f
        for f in needs_reason(project, changes)
        if _plain(getattr(project, f)) != _plain(changes[f])
    ]
    if moved:
        reason = reason_text(reason)
    before, after = {}, {}
    for field, value in changes.items():
        if field == "name" and not value:
            continue
        old = getattr(project, field)
        if _plain(old) == _plain(value):
            continue
        before[field], after[field] = _plain(old), _plain(value)
        setattr(project, field, value)
    if after:
        fields = ", ".join(FIELD_LABEL[f] for f in after)
        log(ctx, project, "update", f"Modification : {fields}", before, after)
        if moved:
            summary = gap_summary(project, moved, reason)
            log(ctx, project, "gap", summary, None, {"reason": reason})
            from app.projects.sponsor import after_gap

            after_gap(ctx, project, reason)
        session.flush()
        if "status" in after:
            # Clos ou rouvert : la fiche renvoyée dit tout de suite « lecture seule » (0.2.1, F1)
            ctx.reset()
    return detail(ctx, project)


@router.post("/projects/{project_id}/launch", response_model=ProjectDetail)
def launch_project(project_id: uuid.UUID, ctx: Ctx, seen: Seen = None):
    """Lancer le projet (rc.27, option B) : il quitte « En préparation », sa référence est figée."""
    project, _ = project_for(ctx, project_id, "edit")
    expect(ctx.session, project, seen)
    if project.status != ProjectStatus.draft:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce projet est déjà lancé")
    launch(ctx, project, "son responsable")
    ctx.session.flush()
    ctx.reset()
    return detail(ctx, project)


@router.post("/projects/{project_id}/reference", response_model=ProjectDetail)
def set_reference(project_id: uuid.UUID, body: ReasonIn, ctx: Ctx, seen: Seen = None):
    """Poser la référence à tout moment (audit 0.1.18, P1) : un projet créé actif n'en avait pas, ni
    écart, ni trait dans le Gantt. La première se pose sans motif ; la reposer remplace la
    précédente, avec un motif gardé au journal (« Référence 2 »)."""
    project, _ = project_for(ctx, project_id, "edit")
    expect(ctx.session, project, seen)
    if project.status == ProjectStatus.draft:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Projet en préparation : sa référence se pose au lancement"
        )
    if project.status not in (ProjectStatus.active, ProjectStatus.suspended):
        raise HTTPException(status.HTTP_409_CONFLICT, "Projet terminé : sa référence ne bouge plus")
    previous = project.reference
    number = int(previous.get("number") or 1) + 1 if previous else 1
    reason = reason_text(body.reason) if previous else (body.reason or "").strip() or None
    project.reference = {**reference_of(project), "number": number}
    if project.launched_at is None:
        project.launched_at = now()
    summary = f"Référence {number} posée" + (f" · motif : {reason}" if reason else "")
    log(ctx, project, "reference", summary, None, {"number": number, "reason": reason})
    ctx.session.flush()
    ctx.reset()
    return detail(ctx, project)


@router.post("/projects/{project_id}/weather", response_model=ProjectDetail)
def set_weather(project_id: uuid.UUID, body: WeatherIn, ctx: Ctx, settings: SettingsDep):
    session, tenant = ctx.session, ctx.tenant
    project, access = project_for(ctx, project_id, "edit")
    previous = project.weather
    project.weather = body.weather
    session.add(
        WeatherReport(
            tenant_id=tenant.id,
            project_id=project.id,
            weather=body.weather,
            comment=(body.comment or "").strip() or None,
            author=ctx.user.name,
        )
    )
    # Même météo redonnée : une confirmation, pas « houle → houle » (audit 0.1.18, chef de projet)
    summary = (
        f"Météo confirmée : {WEATHER_LABEL[body.weather.value]}"
        if previous == body.weather
        else f"Météo : {WEATHER_LABEL[previous.value]} → {WEATHER_LABEL[body.weather.value]}"
    )
    summary += f" ({body.comment.strip()})" if body.comment else ""
    log(
        ctx,
        project,
        "weather",
        summary,
        {"weather": previous.value},
        {"weather": body.weather.value},
    )
    if previous != body.weather and body.weather == Weather.rough:
        alert_sponsor(
            session,
            settings,
            project,
            ctx.directory.place(project.id),
            ctx.today,
            key=f"sponsor-rough:{project.id}:{ctx.today}",
            title=f"Grosse mer : {project.name}",
            body=f"La météo du projet est passée de « {WEATHER_LABEL[previous.value]} » à "
            f"« grosse mer » (par {ctx.user.name}).",
            author_id=ctx.user.id,
        )
    fire_alerts(ctx, settings, project, previous, body.weather)  # alertes ciblées (P32)
    session.commit()  # commit volontaire : durable avant l'envoi aux canaux
    if previous != body.weather:
        from app.collaboration.channels import dispatch, safely

        safely(
            dispatch,
            session,
            settings,
            project,
            "weather",
            f"{project.name} · {WEATHER_LABEL[body.weather.value]}",
            f"Météo passée de « {WEATHER_LABEL[previous.value]} » à "
            f"« {WEATHER_LABEL[body.weather.value]} » par {ctx.user.name}.",
        )
    return detail(ctx, project)


@router.post("/projects/{project_id}/rank", response_model=ProjectDetail)
def set_rank(project_id: uuid.UUID, body: RankIn, ctx: Ctx):
    """Change le rang d'un projet de premier niveau ; les autres se renumérotent."""
    session, tenant = ctx.session, ctx.tenant
    project, access = project_for(ctx, project_id, "rank")
    lock_ranking(session, tenant.id)
    if project.parent_id is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Seuls les projets de premier niveau sont classés",
        )
    ranked = list(
        session.scalars(
            select(Project)
            .where(Project.tenant_id == tenant.id, Project.parent_id.is_(None))
            .order_by(Project.rank.nulls_last(), Project.name)
        )
    )
    previous = project.rank
    ranked.remove(project)
    target = min(body.rank, len(ranked) + 1)
    ranked.insert(target - 1, project)
    for position, item in enumerate(ranked, start=1):
        item.rank = position
    if previous != target:
        log(
            ctx,
            project,
            "rank",
            f"Rang : {previous} → {target}",
            {"rank": previous},
            {"rank": target},
        )
    session.flush()
    return detail(ctx, project)


@router.get("/projects/{project_id}/activity", response_model=list[ActivityOut])
def project_activity(project_id: uuid.UUID, ctx: Ctx):
    project, access = project_for(ctx, project_id, "read")
    query = select(ActivityLog).where(ActivityLog.project_id == project.id)
    if access.vendor_view:  # un prestataire ne lit que ses propres actions dans le journal
        query = query.where(ActivityLog.user_id == ctx.user.id)
    if not access.can_see_amounts:  # budget, commandes, factures, financements (vérif. 0.3.0)
        from app.core.exports import BUDGET_EXPORTS  # et les exports du budget (1.1.3)

        query = query.where(~ActivityLog.summary.contains("€"))
        query = query.where(ActivityLog.summary.not_in(BUDGET_EXPORTS))
    if not access.can_see_risks:  # règle Q3 : ni risques ni arbitrages (panel 0.6.9)
        query = query.where(
            ActivityLog.action != "arbitration", ~ActivityLog.action.startswith("risk")
        )
    rows = ctx.session.scalars(query.order_by(ActivityLog.created_at.desc()).limit(30)).all()
    lang = lang_of(ctx.user)  # journal écrit en français, relu dans la langue de chacun (0.2.1)
    hidden = hidden_names(ctx, project)  # programme lu en partie (décision « A », 1.0.0)
    return [
        ActivityOut.model_validate(r).model_copy(
            update={"summary": translate(activity_summary(r, hidden), lang)}
        )
        for r in rows
    ]


# Jalons : vues de la fiche sur les jalons du planning


@router.post(
    "/projects/{project_id}/milestones",
    response_model=MilestoneOut,
    status_code=status.HTTP_201_CREATED,
)
def add_milestone(project_id: uuid.UUID, body: MilestoneIn, ctx: Ctx):
    session, tenant = ctx.session, ctx.tenant
    project, access = project_for(ctx, project_id, "edit")
    protected = body.kind != MilestoneKind.internal
    milestone = Task(
        tenant_id=tenant.id,
        project_id=project.id,
        kind=TaskKind.milestone,
        name=body.name,
        start_date=body.due_date,
        end_date=body.due_date,
        milestone_kind=body.kind,
        due_date=body.due_date if protected else None,
        progress=0,
        done=False,
        vendor=False,
        sort_order=max((t.sort_order for t in project.tasks), default=0) + 10,
    )
    project.tasks.append(milestone)
    log(ctx, project, "milestone", f"Jalon ajouté : {body.name} ({body.due_date:%d/%m/%Y})")
    session.flush()
    return milestone_out(milestone, project, ctx.today)


def _milestone(ctx: Context, milestone_id: uuid.UUID) -> tuple[Task, Project, Access]:
    milestone = ctx.session.get(Task, milestone_id)
    if (
        milestone is None
        or milestone.tenant_id != ctx.tenant.id
        or milestone.kind != TaskKind.milestone
        or not ctx.access(milestone.project_id).can_read
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Jalon introuvable")
    project = ctx.session.get(Project, milestone.project_id)
    return milestone, project, ctx.access(project.id)


@router.patch("/milestones/{milestone_id}", response_model=MilestoneOut)
def update_milestone(milestone_id: uuid.UUID, body: MilestonePatch, ctx: Ctx):
    milestone, project, access = _milestone(ctx, milestone_id)
    changes = body.model_dump(exclude_unset=True)
    # Cocher « atteint » : contributeur membre ; tout autre changement : responsable du projet
    if set(changes) - {"done"} and not access.can_edit:
        raise forbidden()
    if "done" in changes and not (access.can_edit or access.can_check_milestones):
        raise forbidden()
    # Jalon de la référence d'un projet lancé (rc.27, option C) : sa date change avec un motif ;
    # la fin qu'il emporte aussi (N14), avec la notification de la fin qui recule
    reason = changes.pop("reason", None)
    ref_before = watch(project)
    if changes.get("name"):
        milestone.name = changes["name"]
    if changes.get("kind") is not None:
        milestone.milestone_kind = changes["kind"]
        milestone.due_date = milestone.start_date if milestone.protected else None
    if changes.get("due_date") is not None:
        when = changes["due_date"]
        if milestone.protected:
            # On renégocie la date due ; sans planning, la date prévue suit
            milestone.due_date = when
            if not project.has_plan:
                milestone.start_date = milestone.end_date = when
        else:
            milestone.start_date = milestone.end_date = when
    if changes.get("done") is not None:
        milestone.done = changes["done"]
    propagate(project.tasks, project.dependencies, work_calendar(ctx.tenant))  # recale la suite
    sync_project(project)
    follow_milestones(project)
    if changes.get("done") is True:
        log(ctx, project, "milestone", f"Jalon atteint : {milestone.name}")
    elif changes:
        log(ctx, project, "milestone", f"Jalon modifié : {milestone.name}")
    settle(ctx, project, ref_before, reason)
    ctx.session.flush()
    return milestone_out(milestone, project, ctx.today)


@router.delete("/milestones/{milestone_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_milestone(milestone_id: uuid.UUID, ctx: Ctx, body: ReasonIn | None = None):
    milestone, project, access = _milestone(ctx, milestone_id)
    if not access.can_edit:
        raise forbidden()
    ref_before = watch(project)
    log(ctx, project, "milestone", f"Jalon supprimé : {milestone.name}")
    out = Response(status_code=status.HTTP_204_NO_CONTENT)
    from app.projects.trash import put_in_trash

    put_in_trash(ctx, project.id, "task", [milestone.id], milestone.name, out)
    remove_task(project, milestone)
    ctx.session.flush()
    sync_project(project)
    settle(ctx, project, ref_before, body.reason if body else None)
    ctx.session.flush()
    return out


# Risques


@router.post(
    "/projects/{project_id}/risks", response_model=RiskOut, status_code=status.HTTP_201_CREATED
)
def add_risk(project_id: uuid.UUID, body: RiskIn, ctx: Ctx):
    session, tenant = ctx.session, ctx.tenant
    project, access = project_for(ctx, project_id, "edit")
    values = body.model_dump()
    if body.owner_id is not None:
        values["owner_id"] = risk_owner(ctx, project, body.owner_id)
    if body.task_id is not None:
        threatened(ctx, project, body.task_id)
    risk = Risk(tenant_id=tenant.id, project_id=project.id, **values)
    session.add(risk)
    session.flush()
    log(ctx, project, "risk", f"Risque {risk.code} ajouté : {body.label} ({place(risk)})")
    if risk.state == RiskState.occurred:
        open_problem(ctx, project, risk)
    session.flush()
    session.refresh(risk)
    return risk


def threatened(ctx: Context, project: Project, task_id: uuid.UUID) -> Task:
    """Le jalon ou la tâche menacé par un risque : du même projet, jamais une phase. Une tâche
    d'un autre projet (ou d'une autre organisation) est refusée sans être nommée."""
    task = ctx.session.get(Task, task_id)
    if (
        task is None
        or task.tenant_id != ctx.tenant.id
        or task.project_id != project.id
        or task.kind == TaskKind.phase
    ):
        raise invalid("Jalon ou tâche inconnu dans ce projet", field="task_id")
    return task


def open_problem(ctx: Context, project: Project, risk: Risk) -> Action | None:
    """Risque survenu (rc.10, lot R2) : le problème est suivi comme une action du projet, sans
    ressaisie. Une seule action ouverte par risque ; le porteur est celui du risque ; aucune
    échéance n'est inventée. Repasser le risque à un autre état ne supprime rien."""
    session = ctx.session
    existing = session.scalars(
        select(Action).where(Action.risk_id == risk.id, Action.done.is_(False))
    ).first()
    if existing is not None:
        return None
    owner = risk.owner
    action = Action(
        tenant_id=ctx.tenant.id,
        project_id=project.id,
        risk_id=risk.id,
        text=f"Problème : {risk.label}",
        owner_id=owner.id if owner else None,
        owner_name=owner.name if owner else None,
    )
    session.add(action)
    session.flush()
    log(ctx, project, "action", f"Problème suivi en action : {risk.label[:150]}")
    session.expire(risk, ["problems"])
    return action


def place(risk: Risk) -> str:
    """« P3 × I4 » : la case de la matrice, pour le journal."""
    return f"P{risk.probability} × I{risk.impact}"


def risk_owner(ctx: Context, project: Project, user_id: uuid.UUID) -> uuid.UUID:
    """Le porteur d'un risque est une personne qui voit les risques du projet (jamais un
    prestataire) : sinon on lui confierait ce qu'elle ne peut pas lire."""
    from app.collaboration.notify import access_of

    a = access_of(ctx, user_id, project.id)
    if a is None or not a.can_see_risks:
        raise invalid("Le porteur ne voit pas les risques du projet", field="owner_id")
    return user_id


def _risk(ctx: Context, risk_id: uuid.UUID) -> tuple[Risk, Project]:
    """Un risque modifiable : le responsable du projet et au-dessus."""
    risk = ctx.session.get(Risk, risk_id)
    if risk is None or risk.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Risque introuvable")
    access = ctx.access(risk.project_id)
    if not access.can_see_risks:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Risque introuvable")
    if not access.can_edit:
        raise forbidden()
    return risk, ctx.session.get(Project, risk.project_id)


#: Champs obligatoires : un `null` envoyé ne les efface pas
REQUIRED = ("label", "severity", "probability", "impact", "state", "closed")


@router.patch("/risks/{risk_id}", response_model=RiskOut)
def update_risk(risk_id: uuid.UUID, body: RiskPatch, ctx: Ctx):
    """Modifier un risque, dont le déplacer dans la matrice (probabilité, impact) ou le clore."""
    from app.risks.risk_matrix import legacy_place

    risk, project = _risk(ctx, risk_id)
    changes = body.model_dump(exclude_unset=True)
    before = place(risk)
    severity = changes.pop("severity", None)
    if severity is not None and "probability" not in changes and "impact" not in changes:
        # Ancienne saisie de la gravité : la case qui lui correspond
        changes["probability"], changes["impact"] = legacy_place(severity)
    # Un nouveau porteur doit voir les risques ; le porteur déjà en place reste tel quel
    if changes.get("owner_id") is not None and changes["owner_id"] != risk.owner_id:
        risk_owner(ctx, project, changes["owner_id"])
    if changes.get("task_id") is not None and changes["task_id"] != risk.task_id:
        threatened(ctx, project, changes["task_id"])
    was = risk.state
    for field, value in changes.items():
        if value is not None or field not in REQUIRED:
            setattr(risk, field, value)
    ctx.session.flush()
    if "owner_id" in changes:
        ctx.session.expire(risk, ["owner"])
    if "task_id" in changes:
        ctx.session.expire(risk, ["task"])
    after = place(risk)
    if changes.get("closed") is True:
        summary = f"Risque clos : {risk.label}"
    elif changes.get("closed") is False:
        summary = f"Risque rouvert : {risk.label}"
    elif before != after:
        summary = f"Risque déplacé : {risk.label} ({before} → {after})"
    elif risk.state == RiskState.occurred and was != RiskState.occurred:
        summary = f"Risque survenu : {risk.label}"
    else:
        summary = f"Risque modifié : {risk.label}"
    log(ctx, project, "risk", summary)
    if risk.state == RiskState.occurred and changes.get("state") == RiskState.occurred:
        open_problem(ctx, project, risk)
    ctx.session.flush()
    ctx.session.refresh(risk)
    return risk


@router.get("/projects/{project_id}/risk-owners", response_model=list[NamedRef])
def risk_owners(project_id: uuid.UUID, ctx: Ctx) -> list[NamedRef]:
    """Porteurs possibles d'un risque : les personnes actives qui voient les risques du projet.
    Pour qui peut modifier les risques (le responsable et au-dessus)."""
    from app.collaboration.notify import access_of
    from app.models import Membership, User

    project, access = project_for(ctx, project_id, "edit")
    if not access.can_see_risks:
        raise forbidden()
    people = ctx.session.execute(
        select(User.id, User.name)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.tenant_id == ctx.tenant.id, Membership.active.is_(True))
        .order_by(User.name)
    ).all()
    out = []
    for uid, name in people:
        a = access_of(ctx, uid, project.id)
        if a is not None and a.can_see_risks:
            out.append(NamedRef(id=uid, name=name))
    return out


@router.delete("/risks/{risk_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_risk(risk_id: uuid.UUID, ctx: Ctx):
    risk, project = _risk(ctx, risk_id)
    log(ctx, project, "risk", f"Risque {risk.code} supprimé : {risk.label}")
    out = Response(status_code=status.HTTP_204_NO_CONTENT)
    from app.projects.trash import put_in_trash

    put_in_trash(ctx, project.id, "risk", [risk.id], risk.label, out)
    ctx.session.delete(risk)
    ctx.session.flush()
    return out


# --- Clôture qui fige (CL, 0.1.20) ---


@router.post("/projects/{project_id}/reopen", response_model=ProjectDetail)
def reopen_project(project_id: uuid.UUID, body: ReasonIn, ctx: Ctx):
    """Rouvrir un projet terminé ou arrêté : le pilote de son portefeuille ou l'administration,
    avec un motif gardé au journal. Il redevient « en cours » et sort des archives."""
    project, a = project_for(ctx, project_id)
    if not a.closed:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce projet n'est pas clos")
    if not a.can_rank:
        raise forbidden("Seuls le pilote du portefeuille et l'administration rouvrent un projet")
    reason = (body.reason or "").strip()
    if not reason:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Indiquez le motif de la réouverture"
        )
    before = "terminé" if project.status == ProjectStatus.done else "arrêté"
    project.status = ProjectStatus.active
    project.archived_at = None
    log(ctx, project, "reopen", f"Projet rouvert (il était {before}) · motif : {reason}")
    ctx.session.flush()
    ctx.reset()
    return detail(ctx, project)


def _archivable(ctx: Context, project_id: uuid.UUID) -> Project:
    project, a = project_for(ctx, project_id, "closeout")
    if not a.closed:
        raise HTTPException(status.HTTP_409_CONFLICT, "Seul un projet terminé ou arrêté s'archive")
    return project


@router.post("/projects/{project_id}/archive", response_model=ProjectDetail)
def archive_project(project_id: uuid.UUID, ctx: Ctx):
    """Archiver un projet clos : il sort des listes, le filtre « Archivés » le retrouve."""
    project = _archivable(ctx, project_id)
    if project.archived_at is None:
        project.archived_at = now()
        log(ctx, project, "archive", "Projet archivé")
        ctx.session.flush()
    return detail(ctx, project)


@router.post("/projects/{project_id}/unarchive", response_model=ProjectDetail)
def unarchive_project(project_id: uuid.UUID, ctx: Ctx):
    project = _archivable(ctx, project_id)
    if project.archived_at is not None:
        project.archived_at = None
        log(ctx, project, "archive", "Projet désarchivé")
        ctx.session.flush()
    return detail(ctx, project)
