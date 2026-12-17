"""Agilité (lot L9, cahier des charges 8 quater) : backlog, sprints, Lull, rituels, métriques.

Un projet agile vit dans le même portefeuille que les projets en V : même fiche, même météo,
même budget ; son sprint en cours apparaît dans le planning.

Droits (ceux du projet) :
- lire : qui lit le projet, sauf les prestataires (comme les instances) ;
- organiser (backlog, sprints, définitions, ordre, révélation du poker) : le responsable ;
- faire avancer (statut des stories, critères cochés, votes, rétrospective) : contributeur et plus.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.agile.agile import (
    POKER_DECK,
    default_definitions,
    missing,
)
from app.collaboration.notify import access_of
from app.core.access import Access
from app.core.auth import Context, Ctx
from app.core.refusals import Refusal, conflict, invalid
from app.governance.instances import project_read
from app.models import (
    Epic,
    Method,
    Project,
    Sprint,
    SprintKind,
    SprintStatus,
    Story,
    StoryEvent,
    StoryKind,
    StoryStatus,
    Task,
    TaskKind,
    User,
    WorkItem,
)
from app.projects.projects import forbidden, log
from app.projects.trash import put_in_trash  # noqa: E402

router = APIRouter(prefix="/api", tags=["agilité"])


# --- Schémas ---


class AgileCriterion(BaseModel):
    id: str = Field(min_length=1, max_length=40, pattern=r"^[a-z0-9_-]+$")
    text: str = Field(min_length=2, max_length=200)


class DefinitionsIn(BaseModel):
    dor: list[AgileCriterion] = Field(max_length=15)
    dod: list[AgileCriterion] = Field(max_length=15)


class SprintIn(BaseModel):
    kind: SprintKind = SprintKind.sprint
    name: str | None = Field(default=None, max_length=120)
    goal: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=10_000)
    start_date: date
    end_date: date


class SprintPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    goal: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=10_000)
    start_date: date | None = None
    end_date: date | None = None
    status: SprintStatus | None = None
    #: P22 (0.1.20) : à la clôture, sprint qui reçoit les stories non finies ; vide : backlog
    carry_to: uuid.UUID | None = None
    #: 0.3.1 (E28) : conclusion de la rétrospective, enregistrée avec le sprint (y compris clos)
    retro_summary: str | None = Field(default=None, max_length=5000)


class StoryIn(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    description: str | None = Field(default=None, max_length=10_000)
    points: int | None = Field(default=None, ge=0, le=100)
    kind: StoryKind = StoryKind.story
    labels: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    due_date: date | None = None


class StoryPatch(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=300)
    description: str | None = Field(default=None, max_length=10_000)
    points: int | None = Field(default=None, ge=0, le=100)
    sprint_id: uuid.UUID | None = None
    status: StoryStatus | None = None
    dor_checked: list[str] | None = Field(default=None, max_length=20)
    dod_checked: list[str] | None = Field(default=None, max_length=20)
    owner_id: uuid.UUID | None = None
    #: Tâche du planning que la story fait avancer (lien déclaré, facultatif)
    task_id: uuid.UUID | None = None
    epic_id: uuid.UUID | None = None
    #: Feature du programme parent, Agile à l'échelle (0.6.7)
    feature_id: uuid.UUID | None = None
    labels: list[uuid.UUID] | None = Field(default=None, max_length=10)
    kind: StoryKind | None = None
    #: Signaler un blocage (E25) : la raison ; une chaîne vide le lève
    blocked_reason: str | None = Field(default=None, max_length=300)
    due_date: date | None = None


class OrderIn(BaseModel):
    ids: list[uuid.UUID] = Field(max_length=2000)


class StoryOut(BaseModel):
    id: uuid.UUID
    #: Code lisible (0.8.4, app/core/codes.py) : « P-12 », « T-4 »…
    code: str | None = None
    sprint_id: uuid.UUID | None
    title: str
    description: str | None
    points: int | None
    rank: int
    status: StoryStatus
    owner_id: uuid.UUID | None
    owner: str | None
    dor_checked: list[str]
    dod_checked: list[str]
    ready: bool
    created_at: datetime
    done_at: datetime | None
    task_id: uuid.UUID | None = None
    task: str | None = None
    epic_id: uuid.UUID | None = None
    feature_id: uuid.UUID | None = None
    labels: list[uuid.UUID] = []
    kind: StoryKind = StoryKind.story
    blocked_reason: str | None = None
    due_date: date | None = None


class SprintOut(BaseModel):
    id: uuid.UUID
    code: str | None = None
    kind: SprintKind
    name: str
    goal: str | None
    notes: str | None
    start_date: date
    end_date: date
    status: SprintStatus
    committed_points: int | None
    done_points: int | None
    points: int
    points_done: int
    #: 0.3.1 (E28) : product owner (hors capacité), reste reporté à la clôture, conclusion
    product_owner_id: uuid.UUID | None = None
    carried_count: int | None = None
    carried_to_id: uuid.UUID | None = None
    retro_summary: str | None = None


class FeatureRef(BaseModel):
    """Feature proposée dans la fiche d'une story (Agile à l'échelle, 0.6.7)."""

    id: uuid.UUID
    code: str | None = None
    name: str
    enabler: bool


class AgileOut(BaseModel):
    project_id: uuid.UUID
    project: str
    method: str
    definitions: dict
    sprints: list[SprintOut]
    stories: list[StoryOut]
    current_sprint_id: uuid.UUID | None
    can_edit: bool
    can_contribute: bool
    deck: list[int]
    #: Tâches du planning auxquelles une story peut être reliée
    tasks: list[dict] = []
    #: Features du programme parent (Agile à l'échelle, 0.6.7) ; vide : pas de champ « Feature »
    features: list[FeatureRef] = []


# --- Aides ---


def definitions(project: Project) -> dict:
    return project.agile or default_definitions()


def story_out(project: Project, s: Story) -> StoryOut:
    d = definitions(project)
    return StoryOut(
        id=s.id,
        code=s.code,
        sprint_id=s.sprint_id,
        title=s.title,
        description=s.description,
        points=s.points,
        rank=s.rank,
        status=s.status,
        owner_id=s.owner_id,
        owner=s.owner_name,
        dor_checked=s.dor_checked or [],
        dod_checked=s.dod_checked or [],
        ready=not missing(s.dor_checked, d["dor"]),
        created_at=s.created_at,
        done_at=s.done_at,
        task_id=s.task_id,
        epic_id=s.epic_id,
        feature_id=s.feature_id,
        labels=s.labels or [],
        kind=s.kind or StoryKind.story,
        blocked_reason=s.blocked_reason,
        due_date=s.due_date,
        task=next((t.name for t in project.tasks if t.id == s.task_id), None)
        if s.task_id
        else None,
    )


def sprint_out(sp: Sprint, stories: list[Story]) -> SprintOut:
    mine = [s for s in stories if s.sprint_id == sp.id]
    return SprintOut(
        id=sp.id,
        code=sp.code,
        kind=sp.kind,
        name=sp.name,
        goal=sp.goal,
        notes=sp.notes,
        start_date=sp.start_date,
        end_date=sp.end_date,
        status=sp.status,
        committed_points=sp.committed_points,
        done_points=sp.done_points,
        points=sum(s.points or 0 for s in mine),
        points_done=sum(s.points or 0 for s in mine if s.status == StoryStatus.done),
        product_owner_id=sp.product_owner_id,
        carried_count=sp.carried_count,
        carried_to_id=sp.carried_to_id,
        retro_summary=sp.retro_summary,
    )


def _rows(ctx: Context, project: Project):
    sprints = list(
        ctx.session.scalars(
            select(Sprint).where(Sprint.project_id == project.id).order_by(Sprint.start_date)
        )
    )
    stories = list(
        ctx.session.scalars(
            select(Story)
            .where(Story.project_id == project.id)
            .order_by(Story.rank, Story.created_at)
        )
    )
    return sprints, stories


def scrum_progress(ctx: Context, project: Project) -> None:
    """Un projet Scrum avance de ses points finis (lot CD), pas de tâches du planning."""
    if project.method != Method.scrum:
        return
    stories = ctx.session.scalars(select(Story).where(Story.project_id == project.id)).all()
    total = sum(s.points or 0 for s in stories)
    if total:
        done = sum(s.points or 0 for s in stories if s.status == StoryStatus.done)
        project.progress = round(100 * done / total)


def agile_out(ctx: Context, project: Project, access: Access) -> AgileOut:
    sprints, stories = _rows(ctx, project)
    current = next((s for s in sprints if s.status == SprintStatus.active), None)
    return AgileOut(
        project_id=project.id,
        project=project.name,
        method=project.method.value,
        definitions=definitions(project),
        sprints=[sprint_out(sp, stories) for sp in sprints],
        stories=[story_out(project, s) for s in stories],
        current_sprint_id=current.id if current else None,
        can_edit=access.can_edit,
        can_contribute=access.can_update_progress,
        deck=POKER_DECK,
        tasks=[
            {"id": str(t.id), "name": t.name}
            for t in sorted(project.tasks, key=lambda t: (t.start_date, t.sort_order))
            if t.kind == TaskKind.task
        ],
        features=_features_for(ctx, project),
    )


def _features_for(ctx: Context, project: Project) -> list[FeatureRef]:
    if project.parent_id is None:
        return []
    from app.agile.features import features_for_story

    return features_for_story(ctx, project)


def _project(ctx: Context, project_id: uuid.UUID, need: str = "read") -> tuple[Project, Access]:
    return project_read(ctx, project_id, need)


def _story(ctx: Context, story_id: uuid.UUID, need: str = "read") -> tuple[Story, Project, Access]:
    s = ctx.session.get(Story, story_id)
    if s is None or s.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Story introuvable")
    project, access = _project(ctx, s.project_id, need)
    return s, project, access


def _sprint(
    ctx: Context, sprint_id: uuid.UUID, need: str = "read"
) -> tuple[Sprint, Project, Access]:
    sp = ctx.session.get(Sprint, sprint_id)
    if sp is None or sp.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sprint introuvable")
    project, access = _project(ctx, sp.project_id, need)
    return sp, project, access


def _contribute(access: Access) -> None:
    if not access.can_update_progress:
        raise forbidden("Votre rôle sur ce projet permet de consulter, pas de faire avancer")


def _set_status(s: Story, new: StoryStatus) -> None:
    if s.status == new:
        return
    now = datetime.now(UTC)
    s.status = new
    if new == StoryStatus.doing and s.started_at is None:
        s.started_at = now
    s.done_at = now if new == StoryStatus.done else None
    s.events.append(StoryEvent(id=uuid.uuid4(), at=now, status=new))


def _check_dates(start: date, end: date) -> None:
    if end < start:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "La fin précède le début")


def _overlap(ctx: Context, project: Project, start: date, end: date, skip=None) -> None:
    for sp in ctx.session.scalars(select(Sprint).where(Sprint.project_id == project.id)):
        if sp.id != skip and sp.start_date <= end and start <= sp.end_date:
            raise Refusal(
                status.HTTP_409_CONFLICT,
                "sprint.dates_overlap",
                "Ces dates chevauchent « {name} »",
                {"name": sp.name},
            )


# --- Lecture et définitions ---


@router.get("/projects/{project_id}/agile", response_model=AgileOut)
def read_agile(project_id: uuid.UUID, ctx: Ctx) -> AgileOut:
    project, access = _project(ctx, project_id)
    return agile_out(ctx, project, access)


@router.put("/projects/{project_id}/agile/definitions", response_model=AgileOut)
def set_definitions(project_id: uuid.UUID, body: DefinitionsIn, ctx: Ctx) -> AgileOut:
    project, access = _project(ctx, project_id, "edit")
    for key in ("dor", "dod"):
        ids = [c.id for c in getattr(body, key)]
        if len(set(ids)) != len(ids):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Deux critères ont la même clé"
            )
    project.agile = body.model_dump()
    log(ctx, project, "agile", "Définitions du prêt et du fini modifiées")
    ctx.session.flush()
    return agile_out(ctx, project, access)


# --- Sprints et Lull ---


@router.post("/projects/{project_id}/sprints", response_model=AgileOut, status_code=201)
def add_sprint(project_id: uuid.UUID, body: SprintIn, ctx: Ctx) -> AgileOut:
    project, access = _project(ctx, project_id, "edit")
    _check_dates(body.start_date, body.end_date)
    _overlap(ctx, project, body.start_date, body.end_date)
    count = ctx.session.scalar(
        select(func.count())
        .select_from(Sprint)
        .where(Sprint.project_id == project.id, Sprint.kind == body.kind)
    )
    name = (body.name or "").strip() or (
        f"Sprint {count + 1}"
        if body.kind == SprintKind.sprint
        else "Amorçage"
        if body.kind == SprintKind.kickoff
        else "Inter-sprint"
    )
    # Le product owner du sprint précédent reste celui du suivant (E28), sans le deviner ailleurs
    previous_po = ctx.session.scalar(
        select(Sprint.product_owner_id)
        .where(Sprint.project_id == project.id, Sprint.kind == SprintKind.sprint)
        .order_by(Sprint.start_date.desc())
        .limit(1)
    )
    ctx.session.add(
        Sprint(
            id=uuid.uuid4(),
            tenant_id=ctx.tenant.id,
            project_id=project.id,
            kind=body.kind,
            product_owner_id=previous_po if body.kind == SprintKind.sprint else None,
            name=name,
            goal=body.goal,
            notes=body.notes,
            start_date=body.start_date,
            end_date=body.end_date,
        )
    )
    log(
        ctx,
        project,
        "sprint",
        f"{name} planifié du {body.start_date:%d/%m} au {body.end_date:%d/%m}",
    )
    ctx.session.flush()
    return agile_out(ctx, project, access)


def _carry_target(ctx: Context, project, sp: Sprint, carry_to: uuid.UUID | None) -> Sprint | None:
    """Sprint qui reçoit les stories non finies à la clôture (P22) : un sprint planifié du même
    projet ; sans choix, le backlog."""
    if carry_to is None:
        return None
    to = ctx.session.get(Sprint, carry_to)
    if (
        to is None
        or to.project_id != project.id
        or to.id == sp.id
        or to.kind != SprintKind.sprint
        or to.status != SprintStatus.planned
    ):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Les stories non finies vont à un sprint planifié de ce projet, ou au backlog",
        )
    return to


@router.patch("/sprints/{sprint_id}", response_model=AgileOut)
def update_sprint(sprint_id: uuid.UUID, body: SprintPatch, ctx: Ctx) -> AgileOut:
    sp, project, access = _sprint(ctx, sprint_id, "edit")
    changes = body.model_dump(exclude_unset=True)
    start = changes.get("start_date") or sp.start_date
    end = changes.get("end_date") or sp.end_date
    _check_dates(start, end)
    if "start_date" in changes or "end_date" in changes:
        _overlap(ctx, project, start, end, skip=sp.id)
    for key in ("name", "goal", "notes", "retro_summary"):
        if key in changes:
            setattr(sp, key, changes[key])
    sp.start_date, sp.end_date = start, end
    new = changes.get("status")
    if new and new != sp.status:
        _, stories = _rows(ctx, project)
        mine = [s for s in stories if s.sprint_id == sp.id]
        if new == SprintStatus.active:
            other = ctx.session.scalar(
                select(Sprint).where(
                    Sprint.project_id == project.id,
                    Sprint.status == SprintStatus.active,
                    Sprint.id != sp.id,
                )
            )
            if other is not None:
                raise Refusal(
                    status.HTTP_409_CONFLICT,
                    "sprint.other_in_progress",
                    "« {name} » est en cours : clôturez-le d'abord",
                    {"name": other.name},
                )
            # P22 (0.1.20) : les sprints démarrent dans l'ordre (le 4 ne part pas avant le 3)
            earlier = ctx.session.scalar(
                select(Sprint)
                .where(
                    Sprint.project_id == project.id,
                    Sprint.kind == SprintKind.sprint,
                    Sprint.status == SprintStatus.planned,
                    Sprint.start_date < sp.start_date,
                    Sprint.id != sp.id,
                )
                .order_by(Sprint.start_date)
                .limit(1)
            )
            if sp.kind == SprintKind.sprint and earlier is not None:
                raise Refusal(
                    status.HTTP_409_CONFLICT,
                    "sprint.earlier_first",
                    "« {name} » vient avant : démarrez-le d'abord, ou supprimez-le",
                    {"name": earlier.name},
                )
            # Démarré avant sa date prévue : il commence aujourd'hui, pour la même durée ; sinon
            # « jour 0 / 16 » et « 35 jours restants » (rejeu du 18/11). Gardé tel quel s'il
            # chevaucherait alors un autre sprint.
            if sp.start_date > ctx.today and "start_date" not in changes:
                length = sp.end_date - sp.start_date
                try:
                    _overlap(ctx, project, ctx.today, ctx.today + length, skip=sp.id)
                except HTTPException:
                    pass
                else:
                    sp.start_date, sp.end_date = ctx.today, ctx.today + length
            sp.committed_points = sum(s.points or 0 for s in mine)
            sp.committed_hours = sum(
                w.estimate_hours or 0
                for w in ctx.session.scalars(
                    select(WorkItem).where(WorkItem.story_id.in_([s.id for s in mine]))
                )
            )
            log(
                ctx,
                project,
                "sprint",
                f"{sp.name} démarré ({sp.committed_points} points, {sp.committed_hours:g} h)",
            )
        elif new == SprintStatus.closed:
            sp.done_points = sum(s.points or 0 for s in mine if s.status == StoryStatus.done)
            sp.closed_at = datetime.now(UTC)
            # Ce qui n'est pas fini retourne en tête du backlog, ou va au sprint choisi (P22)
            left = [s for s in mine if s.status != StoryStatus.done]
            to = _carry_target(ctx, project, sp, changes.get("carry_to"))
            for i, s in enumerate(left):
                s.sprint_id = to.id if to else None
                s.rank = -len(left) + i
            # Ce qui a été reporté, et vers où, reste lisible avec le sprint clos (E28)
            sp.carried_count = len(left)
            sp.carried_to_id = to.id if to else None
            where = f"reportée(s) à {to.name}" if to else "rendue(s) au backlog"
            log(
                ctx,
                project,
                "sprint",
                f"{sp.name} clos : {sp.done_points} points finis"
                + (f", {len(left)} story(s) {where}" if left else ""),
            )
        sp.status = new
    ctx.session.flush()
    return agile_out(ctx, project, access)


@router.delete("/sprints/{sprint_id}", response_model=AgileOut)
def delete_sprint(sprint_id: uuid.UUID, ctx: Ctx, response: Response) -> AgileOut:
    sp, project, access = _sprint(ctx, sprint_id, "edit")
    if sp.status != SprintStatus.planned:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Seul un sprint pas encore démarré se supprime"
        )
    put_in_trash(ctx, project.id, "sprint", [sp.id], sp.name, response)
    for s in ctx.session.scalars(select(Story).where(Story.sprint_id == sp.id)):
        s.sprint_id = None
    ctx.session.delete(sp)
    ctx.session.flush()
    return agile_out(ctx, project, access)


# --- Backlog et stories ---


@router.post("/projects/{project_id}/stories", response_model=AgileOut, status_code=201)
def add_story(project_id: uuid.UUID, body: StoryIn, ctx: Ctx) -> AgileOut:
    # Un membre de l'équipe déclare une story ou une anomalie (D1) ; elle prend la dernière
    # place du backlog, dont le responsable garde l'ordre.
    project, access = _project(ctx, project_id)
    if not access.can_edit:
        _contribute(access)
    labels = []
    if body.labels:
        from app.organisation.labels import valid_ids

        labels = valid_ids(ctx, body.labels)
    last = ctx.session.scalar(select(func.max(Story.rank)).where(Story.project_id == project.id))
    ctx.session.add(
        Story(
            id=uuid.uuid4(),
            tenant_id=ctx.tenant.id,
            project_id=project.id,
            title=body.title.strip(),
            description=body.description,
            points=body.points,
            kind=body.kind,
            rank=(last or 0) + 1,
            labels=labels,
            due_date=body.due_date,
        )
    )
    ctx.session.flush()
    scrum_progress(ctx, project)
    ctx.session.flush()
    return agile_out(ctx, project, access)


def _warn_blocked(ctx: Context, project: Project, s: Story, reason: str) -> None:
    """Blocage signalé (E25, D6) : le responsable du projet est prévenu, sans mention."""
    from app.collaboration.notify import notify
    from app.core.config import get_settings
    from app.models import Membership

    if not project.manager or project.manager == ctx.user.name:
        return
    manager = ctx.session.scalar(
        select(User.id)
        .join(Membership, Membership.user_id == User.id)
        .where(
            Membership.tenant_id == ctx.tenant.id,
            Membership.active.is_(True),
            User.name == project.manager,
        )
        .limit(1)
    )
    if manager is None:
        return
    notify(
        ctx.session,
        get_settings(),
        ctx.tenant.id,
        manager,
        key=f"story-blocked:{s.id}:{reason[:40]}",
        kind="story",
        title=f"Story bloquée : {s.title}",
        body=f"{ctx.user.name} : {reason}",
        link=f"#/projets/{project.id}/agile?story={s.id}",
        project_id=project.id,
        code=s.code,
    )


@router.patch("/stories/{story_id}", response_model=AgileOut)
def update_story(story_id: uuid.UUID, body: StoryPatch, ctx: Ctx) -> AgileOut:
    s, project, access = _story(ctx, story_id)
    changes = body.model_dump(exclude_unset=True)
    # Un membre de l'équipe signale aussi un blocage (E25)
    progress_only = {"status", "dor_checked", "dod_checked", "owner_id", "blocked_reason"}
    # Ce qu'il porte, il le décrit, l'étiquette et lui pose une échéance (D1)
    carried = {"title", "description", "labels", "due_date", "kind"}
    if not access.can_edit:
        _contribute(access)
        allowed = progress_only | (carried if s.owner_id == ctx.user.id else set())
        if set(changes) - allowed:
            if not set(changes) - progress_only - carried:
                raise forbidden("Prenez la story pour la décrire, l'étiqueter ou la dater")
            raise forbidden(
                "Seul le responsable organise le backlog ; vous faites avancer les stories"
            )
        if "owner_id" in changes and changes["owner_id"] not in (None, ctx.user.id):
            raise forbidden("Vous pouvez prendre une story pour vous, pas la confier")
    d = definitions(project)
    for key in ("dor_checked", "dod_checked"):
        if key in changes and changes[key] is not None:
            known = {c["id"] for c in d[key[:3]]}
            setattr(s, key, [c for c in dict.fromkeys(changes[key]) if c in known])
    for key in ("title", "description", "points"):
        if key in changes:
            setattr(s, key, changes[key])
    if changes.get("kind") is not None:
        s.kind = changes["kind"]
    if "due_date" in changes:
        s.due_date = changes["due_date"]
    if "blocked_reason" in changes:
        reason = (changes["blocked_reason"] or "").strip() or None
        if reason and reason != s.blocked_reason:
            _warn_blocked(ctx, project, s, reason)
        s.blocked_reason = reason
    if changes.get("labels") is not None:
        from app.organisation.labels import valid_ids

        s.labels = valid_ids(ctx, changes["labels"])
    if "sprint_id" in changes:
        target = changes["sprint_id"]
        if target is not None:
            sp = ctx.session.get(Sprint, target)
            if sp is None or sp.project_id != project.id or sp.kind != SprintKind.sprint:
                raise invalid("Sprint inconnu", field="sprint_id")
            if sp.status == SprintStatus.closed:
                raise conflict("Ce sprint est clos")
        s.sprint_id = target
    if "task_id" in changes:
        target = changes["task_id"]
        if target is not None:
            task = ctx.session.get(Task, target)
            if task is None or task.project_id != project.id or task.kind != TaskKind.task:
                raise invalid("Tâche inconnue dans ce projet", field="task_id")
        s.task_id = target
    if "epic_id" in changes:
        target = changes["epic_id"]
        if target is not None:
            epic = ctx.session.get(Epic, target)
            if epic is None or epic.project_id != project.id:
                raise invalid("Épic inconnu dans ce projet", field="epic_id")
        s.epic_id = target
    if "feature_id" in changes:
        target = changes["feature_id"]
        if target is not None and target != s.feature_id:
            from app.agile.features import check_story_feature

            check_story_feature(ctx, project, target)
        s.feature_id = target
    if "owner_id" in changes:
        owner = changes["owner_id"]
        if owner is None:
            s.owner_id, s.owner_name = None, None
        else:
            user = ctx.session.get(User, owner)
            a = access_of(ctx, owner, project.id) if user else None
            if user is None or a is None or not a.can_update_progress:
                raise invalid("Cette personne ne contribue pas au projet", field="owner_id")
            s.owner_id, s.owner_name = user.id, user.name
    if "status" in changes and changes["status"]:
        new = changes["status"]
        if new == StoryStatus.done:
            s.blocked_reason = None  # finie : plus rien ne la bloque
        if new == StoryStatus.done:
            from app.agile.sprint_planning import open_tasks

            n = open_tasks(ctx, s.id)
            if n:
                raise Refusal(
                    status.HTTP_409_CONFLICT,
                    "work_item.tasks_left",
                    "Pas encore finie : {n} tâche{plural} à terminer",
                    {"n": n, "plural": "s" if n > 1 else ""},
                )
            left = missing(s.dod_checked, d["dod"])
            if left:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    "Pas encore finie : " + " ; ".join(left),
                )
        _set_status(s, new)
    ctx.session.flush()
    scrum_progress(ctx, project)
    ctx.session.flush()
    return agile_out(ctx, project, access)


@router.delete("/stories/{story_id}", response_model=AgileOut)
def delete_story(story_id: uuid.UUID, ctx: Ctx, response: Response) -> AgileOut:
    s, project, access = _story(ctx, story_id, "edit")
    put_in_trash(ctx, project.id, "story", [s.id], s.title, response)
    ctx.session.delete(s)
    ctx.session.flush()
    scrum_progress(ctx, project)
    ctx.session.flush()
    return agile_out(ctx, project, access)


@router.put("/projects/{project_id}/backlog/order", response_model=AgileOut)
def order_backlog(project_id: uuid.UUID, body: OrderIn, ctx: Ctx) -> AgileOut:
    """Priorité du backlog : l'ordre donné, les stories absentes gardent leur place relative."""
    project, access = _project(ctx, project_id, "edit")
    _, stories = _rows(ctx, project)
    by_id = {s.id: s for s in stories}
    ordered = [by_id[i] for i in body.ids if i in by_id]
    rest = [s for s in stories if s.id not in set(body.ids)]
    for i, s in enumerate(ordered + rest):
        s.rank = i + 1
    ctx.session.flush()
    return agile_out(ctx, project, access)


def sprints_for_plan(session, project_id) -> list[dict]:
    """Sprints et Lull d'un projet, pour la bande du planning."""
    rows = session.scalars(
        select(Sprint).where(Sprint.project_id == project_id).order_by(Sprint.start_date)
    )
    return [
        {
            "id": sp.id,
            "kind": sp.kind.value,
            "code": sp.code,
            "name": sp.name,
            "start_date": sp.start_date,
            "end_date": sp.end_date,
            "status": sp.status.value,
        }
        for sp in rows
    ]
