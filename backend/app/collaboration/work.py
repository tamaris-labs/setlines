"""Mon travail : ce qui m'est confié, tous projets confondus (audit du 28 octobre, UX-002).

Quatre sortes d'éléments, jamais confondues :
- tâche du planning : confiée à moi par mon nom, ou à une de mes équipes ; elle fait
  l'avancement et la charge du projet ;
- story d'un sprint : que j'ai prise ;
- action d'instance (RIDA) : dont je suis porteur ;
- action de réduction d'un risque (0.3.4) : dont je suis porteur, si je vois les risques.

Mêmes droits que les écrans : un projet invisible n'apparaît pas, un projet confidentiel masqué
non plus ; un prestataire ne voit que les tâches confiées à son entreprise. Tout ce qui n'est
pas fini, trié : en retard, puis par échéance ; l'écran regroupe (cette semaine, ensuite…).
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import lazyload

from app.core import links
from app.core.auth import Ctx
from app.models import (
    AccountType,
    Action,
    Project,
    ProjectStatus,
    Risk,
    Role,
    Scope,
    Sprint,
    SprintStatus,
    Story,
    StoryStatus,
    Task,
    TaskKind,
    Team,
    TeamMember,
    User,
)
from app.models import WorkItem as WorkItemRow

router = APIRouter(prefix="/api", tags=["travail"])

#: Projet lu pour son nom seulement : relations lues à la demande, jamais d'avance
LIGHT = [
    lazyload(Project.tasks),
    lazyload(Project.dependencies),
    lazyload(Project.risks),
    lazyload(Project.children),
    lazyload(Project.themes),
]

LIMIT = 80


class WorkItem(BaseModel):
    kind: Literal["task", "story", "action", "subtask", "risk"]
    id: uuid.UUID
    #: Code lisible de l'objet (T-12, S-4, A-7, R-3) ; aucun pour une sous-tâche (1.2.1)
    code: str | None = None
    title: str
    project_id: uuid.UUID
    project: str
    project_code: str | None = None
    #: Échéance : fin de la tâche, fin du sprint de la story, échéance de l'action
    due: date | None
    start: date | None = None
    #: Tâche : pourcentage ; story : statut
    progress: int | None = None
    status: str | None = None
    late: bool
    #: Pourquoi c'est à moi : « vous », ou le nom de l'équipe
    via: str
    can_update: bool
    #: Tâche : décaler ses dates (actions groupées, 1.0.0) ; avancer ne suffit pas pour décaler
    can_plan: bool = False
    link: str
    #: Étiquettes (tâches et stories, lot CR) ; filtre de Mon travail
    labels: list[uuid.UUID] = []
    #: Tâche en retard d'un projet dont je suis responsable (E31) : à qui elle est confiée
    owner: str | None = None


def _owner_of(ctx, task: Task) -> str | None:
    """À qui relancer (N16) : la personne affectée, à défaut le nom saisi, puis l'équipe."""
    if task.assignee_id:
        user = ctx.session.get(User, task.assignee_id)
        if user is not None:
            return user.name
    if task.owner:
        return task.owner
    if task.team_id:
        team = ctx.session.get(Team, task.team_id)
        if team is not None:
            return team.name
    return None


def _late_in_my_projects(ctx, readable, out: list[WorkItem]) -> None:
    """Responsable d'un projet : ses tâches en retard, confiées à d'autres, s'ajoutent (E31), et
    ses actions en retard (0.6.1, étude personnes défaillantes § 5 A)."""
    # Ses rôles de responsable en propre, déjà lus avec les droits de la requête (1.1.1)
    managed = [
        g.scope_id
        for g in ctx.actor.grants
        if g.scope == Scope.project and g.role == Role.manager and g.via_team is None
    ]
    if not managed:
        return
    seen = {w.id for w in out}
    rows = ctx.session.scalars(
        select(Task).where(
            Task.tenant_id == ctx.tenant.id,
            Task.project_id.in_(managed),
            Task.kind == TaskKind.task,
            Task.progress < 100,
            Task.end_date < ctx.today,
        )
    )
    for t in rows:
        if t.id in seen:
            continue
        project, access = readable(t.project_id)
        if project is None or not access.can_edit:
            continue
        out.append(
            WorkItem(
                kind="task",
                id=t.id,
                code=t.code,
                title=t.name,
                project_id=project.id,
                project=project.name,
                project_code=project.code,
                due=t.end_date,
                start=t.start_date,
                progress=t.progress or 0,
                late=True,
                via="votre projet",
                owner=_owner_of(ctx, t),
                can_update=access.can_update_progress,
                can_plan=access.can_edit,
                link=f"#/projets/{project.id}/planning?tache={t.id}",
                labels=t.labels or [],
            )
        )
    actions = ctx.session.scalars(
        select(Action).where(
            Action.tenant_id == ctx.tenant.id,
            Action.project_id.in_(managed),
            Action.done.is_(False),
            Action.due_date < ctx.today,
        )
    )
    for a in actions:
        # Ses propres actions viennent plus bas, « vous » (étape 3) : la responsable qui porte une
        # action de son projet la voyait deux fois (revue des parcours 0.9.2)
        if a.id in seen or (a.owner_id == ctx.user.id and ctx.actor.is_member):
            continue
        project, access = readable(a.project_id)
        if project is None or not access.can_edit:
            continue
        out.append(
            WorkItem(
                kind="action",
                id=a.id,
                code=a.code,
                title=a.text,
                project_id=project.id,
                project=project.name,
                project_code=project.code,
                due=a.due_date,
                late=True,
                via="action de votre projet",
                owner=a.owner_name,
                can_update=False,
                link=links.action(project.id, a.id),
            )
        )


@router.get("/me/work", response_model=list[WorkItem])
def my_work(ctx: Ctx) -> list[WorkItem]:
    session, today = ctx.session, ctx.today
    name = ctx.user.name.strip().lower()
    vendor_company = ctx.actor.company_id if ctx.actor.account_type.value == "vendor" else None
    teams = {
        t.id: t.name
        for t in session.scalars(
            select(Team)
            .join(TeamMember, TeamMember.team_id == Team.id)
            .where(Team.tenant_id == ctx.tenant.id, TeamMember.user_id == ctx.user.id)
        )
    }
    projects: dict[uuid.UUID, Project | None] = {}
    loaded = []

    def readable(project_id: uuid.UUID):
        if not loaded:
            # Tous les projets de l'organisation en une requête, colonnes seules : les lectures
            # suivantes se servent en mémoire au lieu d'une requête par projet (0.2.2)
            loaded.extend(
                session.scalars(
                    select(Project).where(Project.tenant_id == ctx.tenant.id).options(*LIGHT)
                )
            )
        if project_id not in projects:
            a = ctx.access(project_id)
            # Le nom, le statut et la méthode suffisent : ni tâches, ni liens, ni risques
            # (un gros planning coûtait à lui seul la moitié de l'écran, 0.1.16)
            project = session.get(Project, project_id, options=LIGHT) if a.can_read else None
            if project is not None and project.status != ProjectStatus.active:
                project = None
            projects[project_id] = project
        return projects[project_id], ctx.access(project_id)

    out: list[WorkItem] = []

    # 1. Tâches du planning
    conditions = [Task.owner.is_not(None), Task.assignee_id == ctx.user.id]
    if teams:
        conditions.append(Task.team_id.in_(teams))
    if vendor_company:
        conditions.append(Task.company_id == vendor_company)
    rows = session.scalars(
        select(Task).where(
            Task.tenant_id == ctx.tenant.id,
            Task.kind == TaskKind.task,
            Task.progress < 100,
            or_(*conditions),
        )
    )
    for t in rows:
        mine = t.assignee_id == ctx.user.id or (t.owner or "").strip().lower() == name
        team = teams.get(t.team_id) if t.team_id else None
        company = vendor_company is not None and t.company_id == vendor_company
        if not (mine or team or company):
            continue
        project, access = readable(t.project_id)
        if project is None:
            continue
        if access.vendor_view and t.company_id != ctx.actor.company_id:
            continue
        out.append(
            WorkItem(
                kind="task",
                id=t.id,
                code=t.code,
                title=t.name,
                project_id=project.id,
                project=project.name,
                project_code=project.code,
                due=t.end_date,
                start=t.start_date,
                progress=t.progress or 0,
                late=t.end_date < today,
                via="vous" if mine else (team or "votre entreprise"),
                can_update=access.can_update_progress,
                can_plan=access.can_edit,
                link=f"#/projets/{project.id}/planning?tache={t.id}",
                labels=t.labels or [],
            )
        )

    # Responsable d'un projet, membre ou invité : ses tâches en retard (V3, N27)
    if ctx.actor.account_type != AccountType.vendor:
        _late_in_my_projects(ctx, readable, out)
    if ctx.actor.is_member:
        # 2. Stories que j'ai prises, hors sprints clos
        stories = session.scalars(
            select(Story).where(
                Story.tenant_id == ctx.tenant.id,
                Story.owner_id == ctx.user.id,
                Story.status != StoryStatus.done,
            )
        )
        for s in stories:
            project, access = readable(s.project_id)
            if project is None or access.vendor_view:
                continue
            sprint = session.get(Sprint, s.sprint_id) if s.sprint_id else None
            if sprint is not None and sprint.status == SprintStatus.closed:
                sprint = None
            due = s.due_date or (sprint.end_date if sprint else None)
            out.append(
                WorkItem(
                    kind="story",
                    id=s.id,
                    code=s.code,
                    title=s.title,
                    project_id=project.id,
                    project=project.name,
                    project_code=project.code,
                    due=due,
                    status=s.status.value,
                    late=bool(due and due < today),
                    via=sprint.name if sprint else "backlog",
                    can_update=access.can_update_progress,
                    link=f"#/projets/{project.id}/agile?story={s.id}",
                    labels=s.labels or [],
                )
            )

        # 3. Actions dont je suis porteur
        actions = session.scalars(
            select(Action).where(
                Action.tenant_id == ctx.tenant.id,
                Action.owner_id == ctx.user.id,
                Action.done.is_(False),
            )
        )
        for a in actions:
            project, access = readable(a.project_id)
            if project is None or access.vendor_view:
                continue
            out.append(
                WorkItem(
                    kind="action",
                    id=a.id,
                    code=a.code,
                    title=a.text,
                    project_id=project.id,
                    project=project.name,
                    project_code=project.code,
                    due=a.due_date,
                    late=bool(a.due_date and a.due_date < today),
                    via="vous",
                    can_update=True,
                    link=links.action(project.id, a.id),
                )
            )

        # 3 bis. Actions de réduction des risques dont je suis porteur (0.3.4) : une action
        # comme une autre pour qui la porte, si le projet lui montre ses risques
        risks = session.scalars(
            select(Risk).where(
                Risk.tenant_id == ctx.tenant.id,
                Risk.owner_id == ctx.user.id,
                Risk.closed.is_(False),
                Risk.action.is_not(None),
            )
        )
        for r in risks:
            project, access = readable(r.project_id)
            if project is None or access.vendor_view or not access.can_see_risks:
                continue
            action = (r.action or "").strip()
            if not action:
                continue
            out.append(
                WorkItem(
                    kind="risk",
                    id=r.id,
                    code=r.code,
                    title=action,
                    project_id=project.id,
                    project=project.name,
                    project_code=project.code,
                    due=r.due_date,
                    late=bool(r.due_date and r.due_date < today),
                    via=r.label,
                    can_update=access.can_edit,
                    link=links.risk(project.id, r.id),
                )
            )

        # 4. Tâches de story et sous-tâches qui me sont affectées (lot BC), et celles des stories
        # que je porte sans que personne les ait prises (D15)
        carried = select(Story.id).where(
            Story.tenant_id == ctx.tenant.id, Story.owner_id == ctx.user.id
        )
        pieces = session.scalars(
            select(WorkItemRow).where(
                WorkItemRow.tenant_id == ctx.tenant.id,
                or_(
                    WorkItemRow.assignee_id == ctx.user.id,
                    WorkItemRow.assignee_id.is_(None) & WorkItemRow.story_id.in_(carried),
                ),
                WorkItemRow.status != StoryStatus.done,
            )
        )
        for w in pieces:
            project, access = readable(w.project_id)
            if project is None or access.vendor_view:
                continue
            due, via, link = None, "", f"#/projets/{project.id}"
            if w.story_id:
                story = session.get(Story, w.story_id)
                sprint = session.get(Sprint, story.sprint_id) if story and story.sprint_id else None
                # L'échéance de la story, sinon la fin de son sprint, comme la story elle-même
                # (D15, rejeu du 18/11 : tâche sans échéance quand la story n'est pas planifiée)
                in_sprint = (
                    sprint.end_date if sprint and sprint.status != SprintStatus.closed else None
                )
                due = (story.due_date if story else None) or in_sprint
                via = story.title if story else ""
                link = f"#/projets/{project.id}/agile?story={w.story_id}"
            elif w.task_id:
                task = session.get(Task, w.task_id)
                due = task.end_date if task else None
                via = task.name if task else ""
                view = "kanban" if project.method.value == "kanban" else "planning"
                link = f"#/projets/{project.id}/{view}?tache={w.task_id}"
            out.append(
                WorkItem(
                    kind="subtask",
                    id=w.id,
                    code=w.code,
                    title=w.title,
                    project_id=project.id,
                    project=project.name,
                    project_code=project.code,
                    due=due,
                    status=w.status.value,
                    late=bool(due and due < today),
                    via=via,
                    can_update=access.can_update_progress,
                    link=link,
                )
            )

    order = {"task": 0, "story": 1, "subtask": 2, "action": 3, "risk": 4}
    out.sort(key=lambda w: (not w.late, w.due or date.max, order[w.kind], w.title))
    return out[:LIMIT]
