"""API du planning (lot L3) : le Gantt lit et modifie les phases, tâches, jalons et liens.

Le client envoie un lot de changements ; le serveur les applique, recale les successeurs,
recalcule phases, dates et avancement du projet, journalise, puis renvoie le planning complet.
"""

import uuid

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import undefer

from app.agile.board import DEFAULT_COLUMNS, check_columns, column_of, columns_of, progress_for
from app.agile.sprints import sprints_for_plan
from app.core.access import Access
from app.core.auth import Context, Ctx
from app.core.concurrency import Seen, expect, expect_all
from app.core.holidays import work_calendar
from app.core.refusals import Refusal, invalid
from app.models import (
    Company,
    Dependency,
    Membership,
    Method,
    MilestoneKind,
    Project,
    Task,
    TaskKind,
    Team,
    TeamMember,
    User,
)
from app.planning.actual import apply_actual, skill_of
from app.planning.assignments import apply_assignments, assignments_of, people_of
from app.planning.multi import router as multi_router
from app.planning.org_templates import router as org_templates_router
from app.planning.people import assignable, colleagues, led_teams
from app.planning.schedule import (
    CycleError,
    follow_milestones,
    propagate,
    remove_task,
    sync_project,
)
from app.planning.window import LIGHT_OPTIONS, open_window, settle_window
from app.planning.work_calendar import router as work_calendar_router
from app.portfolio.api import access_out
from app.projects.lifecycle import reference_dates, settle, watch
from app.projects.projects import forbidden, log, project_for
from app.projects.trash import put_in_trash
from app.schemas import (
    BoardIn,
    DependencyOut,
    NamedRef,
    PlanChanges,
    PlanOut,
    ReasonIn,
    TaskIn,
    TaskOut,
)

router = APIRouter(prefix="/api", tags=["planning"])
# Calendrier ouvré (P15) et modèles de l'organisation (A3) : sous le même préfixe, sans autre
# branchement dans main.py
router.include_router(work_calendar_router)
router.include_router(org_templates_router)
# Gantt multi-projets (0.4.1), en lecture
router.include_router(multi_router)


def shared_with(ctx: Context, project: Project, access: Access) -> set[uuid.UUID] | None:
    """Ce qu'un prestataire voit du planning : les tâches confiées à son entreprise, leurs
    phases et les jalons. Pour les autres : tout (None)."""
    if not access.vendor_view:
        return None
    company = ctx.actor.company_id
    own = {t.id for t in project.tasks if company and t.company_id == company}
    phases = {t.parent_id for t in project.tasks if t.id in own and t.parent_id}
    milestones = {t.id for t in project.tasks if t.kind == TaskKind.milestone}
    return own | phases | milestones


def plan_out(ctx: Context, project: Project, only: set[uuid.UUID] | None = None) -> PlanOut:
    """Le planning tel que la personne le voit. `only` : réponse partielle d'un enregistrement,
    les seuls éléments changés (0.1.16) ; 1 000 tâches renvoyées pour une saisie coûtaient
    autant que la saisie elle-même."""
    access = ctx.access(project.id)
    shown = shared_with(ctx, project, access)
    tasks = sorted(project.tasks, key=lambda t: (t.sort_order, t.start_date))
    if only is not None:
        tasks = [t for t in tasks if t.id in only]
        deps = []
        # Étiquettes des seuls éléments renvoyés, en une requête (laissées de côté au chargement)
        if tasks:
            ctx.session.execute(
                select(Task).where(Task.id.in_([t.id for t in tasks])).options(undefer(Task.labels))
            ).all()
    else:
        deps = project.dependencies
    if shown is not None:
        tasks = [t for t in tasks if t.id in shown]
        deps = [d for d in deps if d.predecessor_id in shown and d.successor_id in shown]

    from app.projects.projects import open_threats

    # Risques qui menacent chaque élément : jamais pour un prestataire (`can_see_risks`)
    threats = open_threats(project) if access.can_see_risks else None

    def names(model, ids):
        # Une requête par sorte (0.4.1) : 1 000 tâches confiées à 240 personnes en faisaient 240
        if not ids:
            return []
        found = dict(
            ctx.session.execute(select(model.id, model.name).where(model.id.in_(ids))).all()
        )
        return [NamedRef(id=i, name=found[i]) for i in sorted(ids, key=str) if i in found]

    # Écart à la référence (N17) : dates figées au lancement, sous chaque barre du Gantt
    refs = reference_dates(project)
    shared = assignments_of(ctx.session, [t.id for t in tasks])

    def out(t: Task) -> TaskOut:
        extra: dict[str, object] = {"assignments": shared[t.id]} if t.id in shared else {}
        extra |= {"open_risks": threats.get(t.id, 0)} if threats is not None else {}
        if str(t.id) in refs:
            extra["ref_start"], extra["ref_end"] = refs[str(t.id)]
        return TaskOut.model_validate(t).model_copy(update=extra)

    return PlanOut(
        project_id=project.id,
        project_name=project.name,
        has_plan=project.has_plan,
        start_date=project.start_date,
        end_date=project.end_date,
        progress=project.progress,
        tasks=[out(t) for t in tasks],
        dependencies=[DependencyOut.model_validate(d) for d in deps],
        access=access_out(access),
        board_columns=columns_of(project.board_columns),
        sprints=sprints_for_plan(ctx.session, project.id)
        if not access.vendor_view and only is None
        else [],
        teams=names(Team, {t.team_id for t in tasks if t.team_id}),
        companies=names(Company, {t.company_id for t in tasks if t.company_id}),
        # Personnes affectées aux tâches montrées : le Kanban affiche qui porte chaque carte
        people=names(User, people_of(tasks, shared)),
        assignable=assignable(
            ctx, {t.team_id for t in tasks if t.team_id}, project if access.can_edit else None
        )
        if only is None
        else {},
        colleagues=colleagues(ctx, project)
        if only is None and access.can_update_progress and not access.vendor_view
        else [],
        partial=only is not None,
    )


def recompute(project: Project, links=None, calendar=None) -> None:
    """`links` : liens lus sans objets (enregistrement partiel), sinon ceux du projet."""
    # `propagate` refuse un cycle avant de rien déplacer : un seul tri des liens (0.1.16)
    try:
        propagate(project.tasks, project.dependencies if links is None else links, calendar)
    except CycleError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    sync_project(project)
    follow_milestones(project)


@router.get("/projects/{project_id}/plan", response_model=PlanOut)
def read_plan(project_id: uuid.UUID, ctx: Ctx):
    project, _ = project_for(ctx, project_id, "read")
    return plan_out(ctx, project)


# La version accompagne chaque modification depuis #247 : elle ne change rien au planning
# Dates réelles (0.4.0) : proposées avec l'avancement, elles suivent la même règle
PROGRESS_ONLY = {"id", "version", "progress", "board_column", "actual_start", "actual_end"}
# Ce que le responsable d'une équipe change sur les tâches confiées à son équipe (D3) :
# l'affectation seule ; l'avancement reste à qui fait la tâche
LEAD_FIELDS = {"id", "version", "assignee_id", "unassign"}


def _fields(update) -> set[str]:
    """Champs que la modification change ; une date réelle remise à vide (`null`) en est un."""
    return set(update.model_dump(exclude_unset=True, exclude_none=True)) | (
        {"actual_start", "actual_end"} & update.model_fields_set
    )


def check_changes(ctx: Context, project: Project, access: Access, body: PlanChanges) -> None:
    """Le responsable modifie tout ; un contributeur ne change que l'avancement des tâches,
    et un prestataire seulement celui des tâches confiées à son entreprise."""
    if access.can_edit:
        return
    by_id = {t.id: t for t in project.tasks}
    led = led_teams(ctx) if ctx.actor.is_member else set()

    def by_lead(update) -> bool:
        task = by_id.get(update.id)
        fields = _fields(update)
        return bool(task and task.team_id in led and fields <= LEAD_FIELDS)

    me = ctx.user.id

    def by_holder(update) -> bool:
        """Un contributeur prend une tâche libre, ou confie la sienne (0.2.1, F2)."""
        task = by_id.get(update.id)
        fields = _fields(update)
        if not task or access.vendor_view or not fields & {"assignee_id", "unassign"}:
            return False
        if fields - PROGRESS_ONLY - LEAD_FIELDS or not access.can_update_progress:
            return False
        if task.assignee_id == me:
            return True
        return task.assignee_id is None and update.assignee_id == me and not update.unassign

    # Le responsable d'équipe affecte les tâches de son équipe, même simple lecteur du projet
    lead_only = bool(body.updates) and all(by_lead(u) for u in body.updates)
    if not access.can_update_progress and not lead_only:
        raise forbidden()
    if body.add_dependencies or body.remove_dependencies:
        raise forbidden("Seul le responsable du projet modifie les liens")
    shown = shared_with(ctx, project, access)
    for update in body.updates:
        fields = _fields(update)
        holder = by_holder(update)
        if fields - PROGRESS_ONLY and not by_lead(update) and not holder:
            if fields & {"assignee_id", "unassign"} and access.can_update_progress:
                # La règle d'affectation du contributeur, dite (contre-vérification 0.2.1)
                raise forbidden(
                    "Prenez une tâche libre ou confiez la vôtre ; le reste de l'affectation "
                    "revient au responsable du projet"
                )
            raise forbidden("Votre rôle permet de mettre à jour l'avancement, pas le planning")
        task = by_id.get(update.id)
        if task is None or (shown is not None and task.id not in shown):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément du planning introuvable")
        if holder:
            if update.assignee_id and update.assignee_id != me:
                # Confiée à quelqu'un qui pourra la faire avancer, pas à un simple lecteur
                from app.collaboration.notify import access_of

                other = access_of(ctx, update.assignee_id, project.id)
                if other is None or not other.can_update_progress:
                    raise forbidden("Confiez la tâche à une personne qui a un rôle sur le projet")
        elif update.assignee_id and not access.can_edit:
            # Le responsable d'équipe répartit entre les membres de son équipe, pas au-delà
            member = ctx.session.scalar(
                select(TeamMember).where(
                    TeamMember.team_id == task.team_id, TeamMember.user_id == update.assignee_id
                )
            )
            if member is None:
                raise forbidden("Affectez la tâche à un membre de l'équipe")
        if access.vendor_view and task.company_id != ctx.actor.company_id:
            raise forbidden("Cet élément n'est pas confié à votre entreprise")


@router.post("/projects/{project_id}/plan", response_model=PlanOut)
def apply_changes(project_id: uuid.UUID, body: PlanChanges, ctx: Ctx, partial: bool = False):
    """Enregistre un lot du planning. `?partial=true` (Gantt, 0.1.16) : la réponse ne porte que
    les éléments changés, sauf si le lot touche aux liens (planning entier)."""
    session, tenant = ctx.session, ctx.tenant
    # Saisie du Gantt (0.1.16) : sans les étiquettes de chaque tâche, ni les liens en objets, lus
    # ensuite en simples lignes pour le recalcul ; un lot qui touche aux liens les charge tous
    light = partial and not (body.add_dependencies or body.remove_dependencies)
    options = LIGHT_OPTIONS if light else ()
    project, access = project_for(ctx, project_id, "read", options)
    links = rows = None
    if light:
        links, rows = open_window(session, project, access, body)
    check_changes(ctx, project, access, body)
    by_id = {t.id: t for t in project.tasks}
    versions = {t.id: t.version for t in project.tasks}
    ref_before = watch(project)
    # Concurrence (B-17) : chaque tâche modifiée doit être celle que l'écran a vue
    expect_all(
        session,
        [(by_id[u.id], u.version) for u in body.updates if u.version and u.id in by_id],
    )

    handed: list[Task] = []
    refs = reference_dates(project) if body.updates else {}
    for update in body.updates:
        task = by_id.get(update.id)
        if task is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément du planning introuvable")
        before = task.progress or 0
        if task.kind == TaskKind.phase and (update.start_date or update.end_date):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Une phase couvre ses tâches : déplacez ses tâches",
            )
        if update.name:
            task.name = update.name
        if update.description is not None:
            task.description = update.description.strip() or None
        if update.start_date is not None:
            # Une tâche à échéance seule déplacée (glisser, décalage groupé, assistant) reçoit un
            # début égal à sa fin : elle reste à échéance seule ; un vrai début la remet à deux
            # dates (relecture de la 1.2.0)
            end = update.end_date or task.end_date
            moved_alone = not task.has_start and update.start_date == end
            task.start_date = update.start_date
            task.has_start = task.has_start or not moved_alone
            if task.kind == TaskKind.milestone:
                task.end_date = update.start_date
        if update.end_date is not None and task.kind == TaskKind.task:
            task.end_date = update.end_date
        if update.has_start is not None and task.kind == TaskKind.task:
            task.has_start = update.has_start or update.start_date is not None
        if task.kind == TaskKind.task and not task.has_start:
            # Échéance seule (1.2.0) : le début suit la fin
            task.start_date = task.end_date
        if task.end_date < task.start_date:
            raise Refusal(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "task.end_before_start",
                "« {name} » : la fin ne peut pas précéder le début",
                {"name": task.name},
            )
        if update.progress is not None and task.kind == TaskKind.task:
            task.progress = update.progress
        if update.effort is not None and task.kind == TaskKind.task:
            task.effort = update.effort or None
        held = task.assignee_id
        if update.unassign:
            task.assignee_id = None
        elif update.assignee_id is not None:
            member = session.scalar(
                select(Membership).where(
                    Membership.tenant_id == tenant.id, Membership.user_id == update.assignee_id
                )
            )
            if member is None:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Personne inconnue")
            if task.assignee_id != update.assignee_id:
                handed.append(task)
            task.assignee_id = update.assignee_id
        apply_assignments(session, task, update.assignments, held)
        if update.labels is not None:
            from app.organisation.labels import valid_ids

            task.labels = valid_ids(_LabelCtx(session, tenant), update.labels)
        if update.board_column is not None and task.kind == TaskKind.task:
            columns = columns_of(project.board_columns)
            column = next((c for c in columns if c["key"] == update.board_column), None)
            if column is None:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Colonne inconnue")
            _check_limit(project, task, column, columns)
            task.board_column = column["key"]
            if update.progress is None:
                task.progress = progress_for(column["stage"], task.progress)
        elif update.progress is not None and task.board_column:
            # Avancement changé dans le Gantt : la colonne suit si l'étape n'est plus la même
            task.board_column = column_of(
                task.board_column, task.progress, columns_of(project.board_columns)
            )
        if update.done is not None and task.kind == TaskKind.milestone:
            task.done = update.done
        if update.vendor is not None:
            task.vendor = update.vendor
        if update.exceptional is not None and task.kind != TaskKind.phase:
            task.exceptional = update.exceptional
        if "skill_id" in update.model_fields_set and task.kind == TaskKind.task:
            task.skill_id = skill_of(session, tenant, update.skill_id)
        # Dates réelles (0.4.0) : saisies, ou proposées par l'avancement (référence figée)
        apply_actual(task, update, before, ctx.today, str(task.id) in refs)

    for dep_id in body.remove_dependencies:
        dep = next((d for d in project.dependencies if d.id == dep_id), None)
        if dep is not None:
            project.dependencies.remove(dep)

    for new in body.add_dependencies:
        pred, succ = by_id.get(new.predecessor_id), by_id.get(new.successor_id)
        if pred is None or succ is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément du lien introuvable")
        if TaskKind.phase in (pred.kind, succ.kind) or pred.id == succ.id:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Un lien relie deux tâches ou jalons"
            )
        existing = next(
            (
                d
                for d in project.dependencies
                if d.predecessor_id == pred.id and d.successor_id == succ.id
            ),
            None,
        )
        if existing is not None:
            # Lien déjà là (0.4.0) : son type et son décalage changent sur place
            # seulement ce qui est envoyé : un « lier » sans type (assistant) ne le remet pas à FD
            if "link_type" in new.model_fields_set:
                existing.link_type = new.link_type
            if "lag_days" in new.model_fields_set:
                existing.lag_days = new.lag_days
        else:
            project.dependencies.append(
                Dependency(
                    tenant_id=tenant.id,
                    predecessor_id=pred.id,
                    successor_id=succ.id,
                    lag_days=new.lag_days,
                    link_type=new.link_type,
                )
            )

    if rows is not None:
        settle_window(project, links, rows, work_calendar(ctx.tenant))  # saisie par fenêtre
    else:
        recompute(project, links, work_calendar(ctx.tenant))
    # Écart à la référence (rc.27) : le planning recalcule début, fin et jalons ; un projet lancé
    # en dit le motif, une fois pour tout l'enregistrement (422 sinon, rien n'est écrit)
    settle(ctx, project, ref_before, body.reason)
    log(ctx, project, "plan", body.label or "Planning modifié")
    tell_assignees(ctx, project, handed)
    session.flush()
    if light:
        # Une modification réelle augmente la version (B-17) : elle dit ce qui a changé
        changed = {t.id for t in project.tasks if t.version != versions.get(t.id)}
        return plan_out(ctx, project, only=changed)
    return plan_out(ctx, project)


def tell_assignees(ctx: Context, project: Project, tasks: list[Task]) -> None:
    """Une tâche confiée à quelqu'un d'autre le prévient (N16) : une fois par tâche et par
    personne, pas l'auteur, et seulement s'il peut lire le projet."""
    from app.arbitrage.escalation import can_receive
    from app.collaboration.notify import notify
    from app.core.config import get_settings
    from app.core.links import task as task_link

    for task in tasks:
        uid = task.assignee_id
        if uid is None or uid == ctx.user.id or not can_receive(ctx, uid, project.id):
            continue
        notify(
            ctx.session,
            get_settings(),
            ctx.tenant.id,
            uid,
            key=f"task-assigned:{task.id}:{uid}",
            kind="task",
            title=f"Tâche confiée : {task.name}",
            body=f"{project.name} · par {ctx.user.name}, du {task.start_date:%d/%m/%Y} "
            f"au {task.end_date:%d/%m/%Y}",
            link=task_link(project.id, task.id),
            project_id=project.id,
            thread=("task", task.id),
            code=task.code,
        )


@router.post("/projects/{project_id}/tasks", response_model=PlanOut, status_code=201)
def create_task(project_id: uuid.UUID, body: TaskIn, ctx: Ctx):
    session, tenant = ctx.session, ctx.tenant
    project, _ = project_for(ctx, project_id, "edit")
    ref_before = watch(project)
    if body.parent_id is not None:
        parent = next((t for t in project.tasks if t.id == body.parent_id), None)
        if parent is None or parent.kind != TaskKind.phase:
            raise invalid("Le parent doit être une phase du projet", field="parent_id")
    if body.kind == TaskKind.phase and project.method == Method.scrum:
        # Décision du 30 octobre : un projet Scrum se découpe en sprints et livraisons
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Un projet Scrum n'a pas de phases : posez des jalons de livraison entre les sprints",
        )
    if body.kind == TaskKind.phase and body.parent_id is not None:
        raise invalid("Une phase n'a pas de parent", field="parent_id")
    # Échéance seule (1.2.0) : le début suit la fin, la tâche tient sur son échéance
    has_start = body.start_date is not None
    start = body.start_date if body.start_date is not None else body.end_date
    assert start is not None  # garanti par TaskIn
    end = body.end_date or start
    if body.kind == TaskKind.task and body.end_date is None:
        end = work_calendar(tenant).last_day(start, 5)
    if body.kind == TaskKind.milestone:
        end = start
    kind = body.milestone_kind if body.kind == TaskKind.milestone else None
    if body.kind == TaskKind.milestone and kind is None:
        kind = MilestoneKind.internal
    task = Task(
        tenant_id=tenant.id,
        project_id=project.id,
        parent_id=body.parent_id,
        kind=body.kind,
        name=body.name,
        start_date=start,
        end_date=end,
        has_start=has_start,
        milestone_kind=kind,
        due_date=start if kind and kind != MilestoneKind.internal else None,
        vendor=body.vendor,
        exceptional=body.exceptional and body.kind != TaskKind.phase,
        progress=0,
        done=False,
        sort_order=_next_order(project, body.parent_id),
    )
    if body.board_column and body.kind == TaskKind.task:
        column = next(
            (c for c in columns_of(project.board_columns) if c["key"] == body.board_column), None
        )
        if column is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Colonne inconnue")
        _check_limit(project, task, column, columns_of(project.board_columns))
        task.board_column = column["key"]
        task.progress = progress_for(column["stage"], 0)
        task.done = task.progress >= 100
    project.tasks.append(task)
    recompute(project, calendar=work_calendar(ctx.tenant))
    settle(ctx, project, ref_before, body.reason)
    # Accordé : « Jalon ajouté » (audit PMO 0.1.18, A6)
    labels = {
        TaskKind.phase: "Phase ajoutée",
        TaskKind.task: "Tâche ajoutée",
        TaskKind.milestone: "Jalon ajouté",
    }
    log(ctx, project, "plan", f"{labels[body.kind]} : {body.name}")
    session.flush()
    return plan_out(ctx, project)


def _check_limit(project: Project, task: Task, column: dict, columns: list[dict]) -> None:
    """Kanban : une colonne pleine (limite d'en-cours) n'accepte plus de carte."""
    limit = column.get("limit")
    if not limit:
        return
    here = [
        t
        for t in project.tasks
        if t.kind == TaskKind.task
        and t.id != task.id
        and column_of(t.board_column, t.progress, columns) == column["key"]
    ]
    if len(here) >= limit:
        raise Refusal(
            status.HTTP_409_CONFLICT,
            "board.column_limit",
            "« {label} » est à sa limite ({limit}) : terminez une carte avant d'en tirer une autre",
            {"label": column["label"], "limit": limit},
        )


def _next_order(project: Project, parent_id: uuid.UUID | None) -> int:
    """Place le nouvel élément à la fin de sa phase (ou à la fin du planning)."""
    if parent_id is None:
        return max((t.sort_order for t in project.tasks), default=0) + 10
    siblings = [t for t in project.tasks if t.parent_id == parent_id or t.id == parent_id]
    after = max(t.sort_order for t in siblings) + 1
    for t in project.tasks:
        if t.sort_order >= after:
            t.sort_order += 10
    return after


@router.delete("/tasks/{task_id}", response_model=PlanOut)
def delete_task(task_id: uuid.UUID, ctx: Ctx, response: Response, body: ReasonIn | None = None):
    session = ctx.session
    task = session.get(Task, task_id)
    if task is None or task.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément du planning introuvable")
    project, _ = project_for(ctx, task.project_id, "edit")
    name = task.name
    ref_before = watch(project)
    put_in_trash(ctx, project.id, "task", [task.id], name, response)
    remove_task(project, task)
    session.flush()
    recompute(project, calendar=work_calendar(ctx.tenant))
    settle(ctx, project, ref_before, body.reason if body else None)
    log(ctx, project, "plan", f"Supprimé du planning : {name}")
    session.flush()
    return plan_out(ctx, project)


@router.put("/projects/{project_id}/board", response_model=PlanOut)
def set_board(project_id: uuid.UUID, body: BoardIn, ctx: Ctx) -> PlanOut:
    """Colonnes du Kanban d'un projet : réservé à qui modifie le planning."""
    project, _ = project_for(ctx, project_id, "edit")
    columns = [c.model_dump(exclude_none=True) for c in body.columns]
    error = check_columns(columns)
    if error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, error)
    project.board_columns = None if columns == DEFAULT_COLUMNS else columns
    for task in project.tasks:
        if task.board_column:
            task.board_column = column_of(task.board_column, task.progress, columns)
    log(ctx, project, "board", "Colonnes du Kanban modifiées")
    ctx.session.flush()
    return plan_out(ctx, project)


# --- Lots (lot CE) : déplacer une tâche, en faire une sous-tâche ---


class MoveIn(BaseModel):
    #: Lot (phase) d'arrivée ; vide : hors lot
    parent_id: uuid.UUID | None = None
    #: Placer avant cet élément du même lot ; vide : en fin de lot
    before_id: uuid.UUID | None = None
    reason: str | None = Field(default=None, max_length=300)


@router.post("/tasks/{task_id}/move", response_model=PlanOut)
def move_task(task_id: uuid.UUID, body: MoveIn, ctx: Ctx, seen: Seen = None):
    """Réordonner une tâche ou un jalon, ou le changer de lot (glisser-déposer des lots)."""
    task = ctx.session.get(Task, task_id)
    if task is None or task.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément du planning introuvable")
    project, _ = project_for(ctx, task.project_id, "edit")
    expect(ctx.session, task, seen)
    ref_before = watch(project)
    if task.kind == TaskKind.phase:
        raise invalid("Un lot ne se range pas dans un lot")
    by_id = {t.id: t for t in project.tasks}
    if body.parent_id is not None and (
        body.parent_id not in by_id or by_id[body.parent_id].kind != TaskKind.phase
    ):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Lot inconnu dans ce projet")
    task.parent_id = body.parent_id
    # Renumérotation : chaque lot suivi de ses éléments, puis le hors-lot
    ordered = sorted(project.tasks, key=lambda t: t.sort_order)
    tops = [t for t in ordered if t.parent_id is None and t.id != task.id]
    if body.parent_id is None:
        tops = _insert(tops, task, body.before_id)
    n = 0
    for top in tops:
        n += 10
        top.sort_order = n
        if top.kind == TaskKind.phase:
            kids = [t for t in ordered if t.parent_id == top.id and t.id != task.id]
            if top.id == body.parent_id:
                kids = _insert(kids, task, body.before_id)
            for kid in kids:
                n += 1
                kid.sort_order = n
    recompute(project, calendar=work_calendar(ctx.tenant))
    settle(ctx, project, ref_before, body.reason)
    where = by_id[body.parent_id].name if body.parent_id else "hors lot"
    log(ctx, project, "plan", f"Déplacé : {task.name} ({where})")
    ctx.session.flush()
    return plan_out(ctx, project)


def _insert(items: list[Task], task: Task, before_id: uuid.UUID | None) -> list[Task]:
    i = next((k for k, t in enumerate(items) if t.id == before_id), len(items))
    return [*items[:i], task, *items[i:]]


class ToSubtaskIn(BaseModel):
    target_id: uuid.UUID
    reason: str | None = Field(default=None, max_length=300)


@router.post("/tasks/{task_id}/to-subtask", response_model=PlanOut)
def to_subtask(task_id: uuid.UUID, body: ToSubtaskIn, ctx: Ctx):
    """Faire d'une tâche du planning une sous-tâche d'une autre : elle perd ses dates et ses
    dépendances, garde son titre, sa personne et son état ; ses propres sous-tâches suivent."""
    from app.models import StoryStatus, User, WorkItem

    task = ctx.session.get(Task, task_id)
    if task is None or task.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément du planning introuvable")
    project, _ = project_for(ctx, task.project_id, "edit")
    ref_before = watch(project)
    target = next((t for t in project.tasks if t.id == body.target_id), None)
    if task.kind != TaskKind.task or target is None or target.kind != TaskKind.task:
        raise invalid("Seule une tâche devient sous-tâche d'une tâche")
    if target.id == task.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Une tâche ne se contient pas")
    rank = max(
        (
            w.rank
            for w in ctx.session.scalars(select(WorkItem).where(WorkItem.task_id == target.id))
        ),
        default=0,
    )
    state = (
        StoryStatus.done
        if task.progress >= 100
        else StoryStatus.doing
        if task.progress > 0
        else StoryStatus.todo
    )
    assignee = ctx.session.get(User, task.assignee_id) if task.assignee_id else None
    ctx.session.add(
        WorkItem(
            tenant_id=ctx.tenant.id,
            project_id=project.id,
            task_id=target.id,
            title=task.name,
            status=state,
            assignee_id=assignee.id if assignee else None,
            assignee_name=assignee.name if assignee else task.owner,
            rank=rank + 10,
        )
    )
    # Les sous-tâches de la tâche convertie passent sous la cible
    for w in ctx.session.scalars(select(WorkItem).where(WorkItem.task_id == task.id)):
        w.task_id, w.parent_id = target.id, None
    ctx.session.flush()
    remove_task(project, task)
    ctx.session.flush()
    recompute(project, calendar=work_calendar(ctx.tenant))
    settle(ctx, project, ref_before, body.reason)
    log(ctx, project, "plan", f"« {task.name} » devient une sous-tâche de « {target.name} »")
    ctx.session.flush()
    return plan_out(ctx, project)


class _LabelCtx:
    """Le contrôle des étiquettes n'a besoin que de la session et de l'organisation."""

    def __init__(self, session, tenant):
        self.session, self.tenant = session, tenant
