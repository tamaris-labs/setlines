"""Instances de projet (lot L8, cahier des charges 8 ter) : Copil, Coproj, points d'équipe.

Une séance se prépare (support en direct), se tient (support figé, RIDA saisi en séance), puis
son compte rendu est validé et diffusé : rien ne change plus. Chaque décision entre au registre
du projet ; chaque action a un porteur et une échéance, et se suit d'une séance à l'autre.

Droits (mêmes règles que le projet) :
- voir les séances, le registre et les actions : qui lit le projet, sauf les prestataires ;
- préparer, tenir, valider une séance, décider, confier une action : le responsable du projet ;
- cocher une action comme faite : son porteur, ou le responsable ;
- le support figé est enregistré complet et filtré à la lecture : montants et risques n'y
  apparaissent que pour qui peut les voir, un sous-projet invisible n'y figure pas.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import lazyload

from app.collaboration.notify import access_of, notify
from app.core import links
from app.core.access import VENDOR_REFUSAL, Access
from app.core.auth import Context, Ctx, SettingsDep
from app.core.codes import with_code
from app.core.described import one_of
from app.core.i18n import day_text, lang_of
from app.core.i18n import t as t_
from app.core.refusals import invalid
from app.governance.schemas import ActionOut, DecisionOut
from app.models import (
    Action,
    Decision,
    Meeting,
    MeetingKind,
    MeetingNote,
    MeetingParticipant,
    MeetingPersonalNote,
    MeetingStatus,
    Project,
    ProjectStatus,
    Recording,
    Risk,
    User,
    Visibility,
    Weather,
    WeatherReport,
)
from app.projects.projects import forbidden, log, milestone_out, project_for

router = APIRouter(prefix="/api", tags=["instances"])

KIND_LABEL = {
    MeetingKind.copil: "Copil",
    MeetingKind.coproj: "Coproj",
    MeetingKind.team: "Point d'équipe",
}
RETENTION = {"validation", "30", "90", "keep"}


# --- Schémas ---


class AgendaItem(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    kind: Annotated[str, one_of("point", "decision")] = Field(
        default="point", pattern="^(point|decision)$"
    )


class MeetingIn(BaseModel):
    kind: MeetingKind
    title: str | None = Field(default=None, max_length=200)
    scheduled_at: datetime
    location: str | None = Field(default=None, max_length=200)
    participant_ids: list[uuid.UUID] = Field(default_factory=list, max_length=60)
    guests: list[str] = Field(default_factory=list, max_length=30)


class MeetingPatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    scheduled_at: datetime | None = None
    location: str | None = Field(default=None, max_length=200)
    agenda: list[AgendaItem] | None = Field(default=None, max_length=40)
    summary: str | None = Field(default=None, max_length=50_000)
    audio_retention: str | None = None


class ParticipantPatch(BaseModel):
    present: bool | None = None
    consent: bool | None = None


class ParticipantsIn(BaseModel):
    participant_ids: list[uuid.UUID] = Field(default_factory=list, max_length=60)
    guests: list[str] = Field(default_factory=list, max_length=30)


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class DecisionIn(BaseModel):
    text: str = Field(min_length=3, max_length=5000)
    replaces_id: uuid.UUID | None = None


class ActionIn(BaseModel):
    text: str = Field(min_length=3, max_length=2000)
    owner_id: uuid.UUID | None = None
    owner_name: str | None = Field(default=None, max_length=120)
    due_date: date | None = None


class ActionPatch(BaseModel):
    text: str | None = Field(default=None, min_length=3, max_length=2000)
    owner_id: uuid.UUID | None = None
    owner_name: str | None = Field(default=None, max_length=120)
    due_date: date | None = None
    done: bool | None = None


class CloseIn(BaseModel):
    summary: str = Field(min_length=3, max_length=50_000)


class ParticipantOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID | None
    name: str
    present: bool | None
    consent_at: datetime | None


class NoteOut(BaseModel):
    id: uuid.UUID
    text: str


class RecordingOut(BaseModel):
    id: uuid.UUID
    filename: str
    mime: str
    size: int
    consents: list[str]
    created_by: str | None
    created_at: datetime
    deleted: bool


class MeetingRow(BaseModel):
    id: uuid.UUID
    code: str | None = None
    project_id: uuid.UUID
    project: str
    project_code: str | None = None
    kind: MeetingKind
    kind_label: str
    title: str
    scheduled_at: datetime
    status: MeetingStatus
    decisions: int
    actions: int


class MeetingOut(MeetingRow):
    location: str | None
    agenda: list[AgendaItem]
    participants: list[ParticipantOut]
    notes: list[NoteOut]
    decisions_list: list[DecisionOut]
    actions_list: list[ActionOut]
    support: dict
    frozen_at: datetime | None
    summary: str | None
    closed_at: datetime | None
    closed_by: str | None
    audio_retention: str
    recordings: list[RecordingOut]
    can_edit: bool
    can_record: bool


# --- Aides ---


def _vendor_guard(access: Access) -> None:
    if access.vendor_view:
        raise HTTPException(status.HTTP_403_FORBIDDEN, VENDOR_REFUSAL)


def project_read(ctx: Context, project_id: uuid.UUID, need: str = "read") -> tuple[Project, Access]:
    project, access = project_for(ctx, project_id, need)
    _vendor_guard(access)
    return project, access


def meeting_for(
    ctx: Context, meeting_id: uuid.UUID, need: str = "read"
) -> tuple[Meeting, Project, Access]:
    meeting = ctx.session.get(Meeting, meeting_id)
    if meeting is None or meeting.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Séance introuvable")
    a = ctx.access(meeting.project_id)
    if not a.can_read or a.vendor_view:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Séance introuvable")
    if need == "edit" and not a.can_edit:
        raise forbidden("Seul le responsable du projet prépare et tient ses instances")
    return meeting, ctx.session.get(Project, meeting.project_id), a


def _open(meeting: Meeting) -> None:
    if meeting.status == MeetingStatus.closed:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Le compte rendu est validé : la séance ne change plus"
        )


def default_agenda(ctx: Context, project: Project, kind: MeetingKind) -> list[dict]:
    """Ordre du jour pré-rempli depuis le projet."""
    today = ctx.today
    upcoming = [m for m in project.milestones if not m.done and m.start_date >= today][:3]
    risks = [r for r in project.risks if not r.closed]
    actions = ctx.session.scalars(
        select(Action).where(Action.project_id == project.id, Action.done.is_(False))
    ).all()
    items = [{"title": "Météo et avancement", "kind": "point"}]
    if project.children:
        items.append(
            {"title": f"Point sur les {len(project.children)} sous-projets", "kind": "point"}
        )
    if upcoming:
        # Code devant le nom (1.2.0) : « Jalons à venir : T-45 Recette, T-52 Mise en service »
        named = ", ".join(with_code(m.code, m.name) for m in upcoming)
        items.append({"title": f"Jalons à venir : {named}", "kind": "point"})
    if risks:
        items.append({"title": f"Risques ouverts ({len(risks)})", "kind": "point"})
    if kind == MeetingKind.copil:
        items.append({"title": "Budget : prévu et engagé", "kind": "point"})
    if actions:
        items.append({"title": f"Suivi des actions ({len(actions)} ouvertes)", "kind": "point"})
    items.append({"title": "Décisions attendues", "kind": "decision"})
    return items


#: Météo d'un programme : part du budget en difficulté au-delà de laquelle il change d'état
#: (mêmes seuils que l'écran, lib/weather.ts)
SWELL_SHARE, ROUGH_SHARE = 0.10, 0.25


def _leaves(project: Project) -> list[Project]:
    """Sous-projets sans enfants, hors préparation et hors confidentiels : ce que consolide la
    fiche d'un programme."""
    if not project.children:
        return [project] * project.is_leaf  # un programme vide n'a pas de feuille (0.8.2)
    out = []
    for child in project.children:
        out += [
            p
            for p in _leaves(child)
            if p.status != ProjectStatus.draft and p.visibility != Visibility.confidential
        ]
    return out


def _program(project: Project) -> dict:
    """Météo, avancement et budget consolidés d'un programme, comme sur sa fiche (audit 0.1.9 :
    le support d'un Copil de programme disait « Calme · 0 % » pour une grosse mer à 32 %)."""
    items = _leaves(project) if project.children else [project]
    if not project.children or not items:
        return {
            "weather": project.weather.value,
            "progress": project.progress,
            "planned": float(project.budget_planned or 0),
            "committed": float(project.budget_committed or 0),
        }
    planned = sum(float(p.budget_planned or 0) for p in items)

    def weight(p: Project) -> float:
        return float(p.budget_planned or 0) if planned else 1.0

    total = sum(weight(p) for p in items) or 1.0
    rough = sum(weight(p) for p in items if p.weather == Weather.rough) / total
    weather = "rough" if rough > ROUGH_SHARE else "swell" if rough > SWELL_SHARE else "calm"
    progress = round(sum(weight(p) * (p.progress or 0) for p in items) / total)
    return {
        "weather": weather,
        "progress": progress,
        "planned": planned,
        "committed": sum(float(p.budget_committed or 0) for p in items),
    }


def support_full(ctx: Context, project: Project, meeting: Meeting | None) -> dict:
    """Support de séance, complet : on le filtre à la lecture selon les droits du lecteur."""
    return support_full_raw(ctx.session, project, meeting, ctx.today)


def support_full_raw(session, project: Project, meeting: Meeting | None, today: date) -> dict:
    last = session.scalars(
        select(WeatherReport)
        .where(WeatherReport.project_id == project.id)
        .order_by(WeatherReport.created_at.desc())
        .limit(1)
    ).first()
    actions = session.scalars(
        select(Action)
        .where(Action.project_id == project.id, Action.done.is_(False))
        .order_by(Action.due_date)
    ).all()
    decisions = session.scalars(
        select(Decision)
        .where(Decision.project_id == project.id, Decision.replaced.is_(False))
        .order_by(Decision.decided_on.desc(), Decision.created_at.desc())
        .limit(6)
    ).all()
    # Un programme parle pour ses sous-projets : leurs jalons et leurs risques, comme sa fiche
    program = _program(project)
    tracked = [(project, "")] + [
        (p, p.name) for p in (_leaves(project) if project.children else []) if p is not project
    ]
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "project": {
            "id": str(project.id),
            "name": project.name,
            "manager": project.manager,
            "status": project.status.value,
            "objective": project.objective,
            "weather": program["weather"],
            "weather_comment": last.comment if last else None,
            "weather_at": last.created_at.date().isoformat() if last else None,
            "progress": program["progress"],
            "start_date": project.start_date.isoformat() if project.start_date else None,
            "end_date": project.end_date.isoformat() if project.end_date else None,
        },
        "budget": {"planned": program["planned"], "committed": program["committed"]},
        "milestones": [
            {
                "code": m.code,
                "name": f"{prefix} · {m.name}" if prefix else m.name,
                "planned": m.planned_date.isoformat(),
                "due": m.due_date.isoformat(),
                "protected": m.protected,
                "late": m.late,
                "overdue": m.overdue,
                "done": m.done,
            }
            for owner, prefix in tracked
            for m in (milestone_out(t, owner, today) for t in owner.milestones)
        ],
        "risks": [
            {
                "label": r.label,
                "severity": r.severity.value,
                "action": r.action,
                "due_date": r.due_date.isoformat() if r.due_date else None,
                # Support enrichi (rc.10, lot R4) : la criticité, pour la liste des critiques
                "criticality": r.criticality,
                "zone": r.zone,
                "state": r.state.value,
            }
            for r in sorted(
                (r for owner, _ in tracked for r in owner.risks), key=lambda r: -r.criticality
            )
            if not r.closed
        ],
        "children": [
            {
                "id": str(c.id),
                "name": c.name,
                "weather": c.weather.value,
                "progress": c.progress,
                "budget_planned": float(c.budget_planned or 0),
            }
            for c in project.children
        ],
        "decisions_expected": [
            a["title"] for a in (meeting.agenda if meeting else []) if a.get("kind") == "decision"
        ],
        "actions": [
            {
                "text": a.text,
                "owner": a.owner_name,
                "due_date": a.due_date.isoformat() if a.due_date else None,
                "late": bool(a.due_date and a.due_date < today),
            }
            for a in actions
        ],
        "decisions": [{"text": d.text, "decided_on": d.decided_on.isoformat()} for d in decisions],
    }


def filter_support(
    ctx: Context, support: dict, access: Access, project: Project | None = None
) -> dict:
    """Ce que ce lecteur peut voir du support : mêmes règles que la fiche projet."""
    from app.governance.programme import reads_whole

    out = dict(support)
    # Commentaire de météo d'un programme : texte libre qui peut nommer un sous-projet que ce
    # lecteur ne lit pas (décision « A » du 09/12, 1.0.0)
    if project is not None and not reads_whole(ctx, project):
        out["weather_comment"] = None
    out["budget"] = support.get("budget") if access.can_see_amounts else None
    out["risks"] = support.get("risks", []) if access.can_see_risks else None
    children = []
    for c in support.get("children", []):
        a = ctx.access(uuid.UUID(c["id"]))
        if a.can_read:
            row = dict(c)
            if not a.can_see_amounts:
                row["budget_planned"] = None
            children.append(row)
        elif a.masked:
            children.append(
                {
                    "id": c["id"],
                    "name": "Projet confidentiel",
                    "weather": None,
                    "progress": None,
                    "budget_planned": None,
                    "masked": True,
                }
            )
    out["children"] = children
    return out


def local_time(value: datetime, settings=None) -> datetime:
    """Une heure enregistrée (UTC) dite dans le fuseau de l'organisation."""
    from app.core.config import get_settings

    zone = ZoneInfo((settings or get_settings()).timezone)
    return (value if value.tzinfo else value.replace(tzinfo=UTC)).astimezone(zone)


def stored_time(value: datetime, settings=None) -> datetime:
    """Une heure saisie sans fuseau est une heure locale (14:00 à Paris), pas une heure UTC."""
    from app.core.config import get_settings

    if value.tzinfo:
        return value.astimezone(UTC)
    zone = ZoneInfo((settings or get_settings()).timezone)
    return value.replace(tzinfo=zone).astimezone(UTC)


def _meeting_label(meeting: Meeting | None) -> str | None:
    if meeting is None:
        return None
    lang = lang_of()
    day = local_time(meeting.scheduled_at)
    return t_(
        lang, "{kind} du {day}", kind=t_(lang, KIND_LABEL[meeting.kind]), day=day_text(day, lang)
    )


def decision_out(ctx: Context, d: Decision) -> DecisionOut:
    meeting = ctx.session.get(Meeting, d.meeting_id) if d.meeting_id else None
    label = _meeting_label(meeting)
    if label is None and d.committee_id:
        from app.models import Committee

        # Décision prise en comité de portefeuille (N5) : le comité pour origine
        c = ctx.session.get(Committee, d.committee_id)
        label = f"{c.title} du {c.held_on:%d/%m/%Y}" if c else None
    return DecisionOut(
        id=d.id,
        code=d.code,
        project_id=d.project_id,
        meeting_id=d.meeting_id,
        meeting=label,
        text=d.text,
        decided_on=d.decided_on,
        replaces_id=d.replaces_id,
        replaced=d.replaced,
        author=d.author,
        locked=meeting is None or meeting.status == MeetingStatus.closed,
    )


def action_out(ctx: Context, a: Action) -> ActionOut:
    meeting = ctx.session.get(Meeting, a.meeting_id) if a.meeting_id else None
    project = ctx.session.get(Project, a.project_id)
    access = ctx.access(a.project_id)
    # Risque traité : cité par son code, seulement pour qui voit les risques du projet
    risk = ctx.session.get(Risk, a.risk_id) if a.risk_id and access.can_see_risks else None
    return ActionOut(
        id=a.id,
        code=a.code,
        project_id=a.project_id,
        project=project.name if project else "",
        meeting_id=a.meeting_id,
        meeting=_meeting_label(meeting),
        text=a.text,
        owner_id=a.owner_id,
        owner=a.owner_name,
        due_date=a.due_date,
        done=a.done,
        late=bool(not a.done and a.due_date and a.due_date < ctx.today),
        can_check=access.can_edit or (a.owner_id is not None and a.owner_id == ctx.user.id),
        task_id=a.task_id,
        risk_id=a.risk_id,
        risk_code=risk.code if risk else None,
        risk_label=risk.label if risk else None,
    )


def meeting_row(ctx: Context, m: Meeting, project: Project) -> MeetingRow:
    d = ctx.session.scalars(select(Decision.id).where(Decision.meeting_id == m.id)).all()
    a = ctx.session.scalars(select(Action.id).where(Action.meeting_id == m.id)).all()
    return MeetingRow(
        id=m.id,
        code=m.code,
        project_id=m.project_id,
        project=project.name,
        project_code=project.code,
        kind=m.kind,
        kind_label=t_(lang_of(), KIND_LABEL[m.kind]),
        title=m.title,
        scheduled_at=m.scheduled_at,
        status=m.status,
        decisions=len(d),
        actions=len(a),
    )


def meeting_out(ctx: Context, m: Meeting, project: Project, access: Access) -> MeetingOut:
    decisions = ctx.session.scalars(
        select(Decision).where(Decision.meeting_id == m.id).order_by(Decision.created_at)
    ).all()
    actions = ctx.session.scalars(
        select(Action).where(Action.meeting_id == m.id).order_by(Action.created_at)
    ).all()
    recordings = ctx.session.scalars(
        select(Recording).where(Recording.meeting_id == m.id).order_by(Recording.created_at)
    ).all()
    full = m.snapshot if m.snapshot is not None else support_full(ctx, project, m)
    participant = any(p.user_id == ctx.user.id for p in m.participants)
    return MeetingOut(
        **meeting_row(ctx, m, project).model_dump(),
        location=m.location,
        agenda=[AgendaItem(**a) for a in m.agenda or []],
        participants=[
            ParticipantOut(
                id=p.id, user_id=p.user_id, name=p.name, present=p.present, consent_at=p.consent_at
            )
            for p in m.participants
        ],
        notes=[NoteOut(id=n.id, text=n.text) for n in m.notes],
        decisions_list=[decision_out(ctx, d) for d in decisions],
        actions_list=[action_out(ctx, a) for a in actions],
        support=filter_support(ctx, full, access, project),
        frozen_at=m.frozen_at,
        summary=m.summary,
        closed_at=m.closed_at,
        closed_by=m.closed_by,
        audio_retention=m.audio_retention,
        recordings=[
            RecordingOut(
                id=r.id,
                filename=r.filename,
                mime=r.mime,
                size=r.size,
                consents=r.consents or [],
                created_by=r.created_by,
                created_at=r.created_at,
                deleted=r.deleted_at is not None,
            )
            for r in recordings
        ]
        if access.can_edit or participant
        else [],
        can_edit=access.can_edit and m.status != MeetingStatus.closed,
        can_record=access.can_edit and m.status != MeetingStatus.closed,
    )


def _set_participants(
    ctx: Context, settings, meeting: Meeting, project: Project, user_ids, guests
) -> list[uuid.UUID]:
    """Remplace les participants ; renvoie les personnes nouvellement invitées."""
    before = {p.user_id for p in meeting.participants if p.user_id}
    kept = []
    for uid in dict.fromkeys(user_ids):
        user = ctx.session.get(User, uid)
        a = access_of(ctx, uid, project.id) if user else None
        if user is None or a is None or not a.can_read or a.vendor_view:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Un participant n'a pas accès aux instances du projet : donnez-lui d'abord un "
                "rôle, ou ajoutez-le comme invité extérieur (nom seul)",
            )
        existing = next((p for p in meeting.participants if p.user_id == uid), None)
        kept.append(existing or MeetingParticipant(id=uuid.uuid4(), user_id=uid, name=user.name))
    for name in dict.fromkeys(g.strip() for g in guests if g.strip()):
        existing = next(
            (p for p in meeting.participants if p.user_id is None and p.name == name), None
        )
        kept.append(existing or MeetingParticipant(id=uuid.uuid4(), name=name[:120]))
    meeting.participants = kept
    return [p.user_id for p in kept if p.user_id and p.user_id not in before]


def _invite(ctx: Context, settings, meeting: Meeting, project: Project, user_ids) -> None:
    for uid in user_ids:
        if uid == ctx.user.id:
            continue
        notify(
            ctx.session,
            settings,
            ctx.tenant.id,
            uid,
            key=f"invite:{meeting.id}",
            kind="invitation",
            title=f"Invitation : {meeting.title}",
            body=f"{project.name} · {local_time(meeting.scheduled_at, settings):%d/%m/%Y à %H:%M}"
            + (f" · {meeting.location}" if meeting.location else ""),
            link=f"#/seances/{meeting.id}",
            urgent=True,
            project_id=project.id,
            thread=("meeting", meeting.id),
        )


def _assign(ctx: Context, settings, action: Action, project: Project) -> None:
    if action.owner_id and action.owner_id != ctx.user.id:
        notify(
            ctx.session,
            settings,
            ctx.tenant.id,
            action.owner_id,
            key=f"action:{action.id}:{action.owner_id}",
            kind="action",
            title=f"Action confiée : {action.text[:150]}",
            body=project.name
            + (f" · échéance le {action.due_date:%d/%m/%Y}" if action.due_date else ""),
            link=links.action(project.id, action.id),
            project_id=project.id,
            # Une action née en séance se discute dans le fil de la séance
            thread=("meeting", action.meeting_id) if action.meeting_id else None,
            code=action.code,
        )


def _owner(ctx: Context, project: Project, owner_id, owner_name) -> tuple:
    if owner_id is None:
        return None, (owner_name or "").strip() or None
    user = ctx.session.get(User, owner_id)
    a = access_of(ctx, owner_id, project.id) if user else None
    if user is None or a is None or not a.can_read:
        raise invalid("Le porteur n'a pas accès au projet", field="owner_id")
    return user.id, user.name


# --- Séances ---


@router.get("/projects/{project_id}/meetings", response_model=list[MeetingRow])
def list_meetings(project_id: uuid.UUID, ctx: Ctx) -> list[MeetingRow]:
    project, _ = project_read(ctx, project_id)
    rows = ctx.session.scalars(
        select(Meeting)
        .where(Meeting.project_id == project.id)
        .order_by(Meeting.scheduled_at.desc())
    )
    return [meeting_row(ctx, m, project) for m in rows]


@router.post("/projects/{project_id}/meetings", response_model=MeetingOut, status_code=201)
def create_meeting(
    project_id: uuid.UUID, body: MeetingIn, ctx: Ctx, settings: SettingsDep
) -> MeetingOut:
    project, access = project_read(ctx, project_id, "edit")
    when = stored_time(body.scheduled_at, settings)
    meeting = Meeting(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        project_id=project.id,
        kind=body.kind,
        title=(body.title or "").strip() or f"{KIND_LABEL[body.kind]} · {project.name}",
        scheduled_at=when,
        location=(body.location or "").strip() or None,
        agenda=default_agenda(ctx, project, body.kind),
        created_by=ctx.user.name,
    )
    ctx.session.add(meeting)
    invited = _set_participants(ctx, settings, meeting, project, body.participant_ids, body.guests)
    at = local_time(when, settings)
    log(ctx, project, "meeting", f"{meeting.title} prévu le {at:%d/%m/%Y à %H:%M}")
    ctx.session.flush()
    from app.arbitrage.escalation import attach_deferred

    attach_deferred(ctx, meeting)
    _invite(ctx, settings, meeting, project, invited)
    ctx.session.commit()
    return meeting_out(ctx, meeting, project, access)


@router.get("/meetings/{meeting_id}", response_model=MeetingOut)
def read_meeting(meeting_id: uuid.UUID, ctx: Ctx) -> MeetingOut:
    meeting, project, access = meeting_for(ctx, meeting_id)
    return meeting_out(ctx, meeting, project, access)


@router.patch("/meetings/{meeting_id}", response_model=MeetingOut)
def update_meeting(meeting_id: uuid.UUID, body: MeetingPatch, ctx: Ctx) -> MeetingOut:
    meeting, project, access = meeting_for(ctx, meeting_id, "edit")
    _open(meeting)
    changes = body.model_dump(exclude_unset=True)
    if "audio_retention" in changes and changes["audio_retention"] not in RETENTION:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Durée de conservation inconnue")
    if "scheduled_at" in changes and changes["scheduled_at"]:
        changes["scheduled_at"] = stored_time(changes["scheduled_at"])
    if "agenda" in changes and changes["agenda"] is not None:
        changes["agenda"] = [AgendaItem(**a).model_dump() for a in changes["agenda"]]
    for key, value in changes.items():
        if value is not None or key in ("location", "summary"):
            setattr(meeting, key, value)
    ctx.session.commit()
    return meeting_out(ctx, meeting, project, access)


@router.put("/meetings/{meeting_id}/participants", response_model=MeetingOut)
def set_participants(
    meeting_id: uuid.UUID, body: ParticipantsIn, ctx: Ctx, settings: SettingsDep
) -> MeetingOut:
    meeting, project, access = meeting_for(ctx, meeting_id, "edit")
    _open(meeting)
    invited = _set_participants(ctx, settings, meeting, project, body.participant_ids, body.guests)
    ctx.session.flush()
    _invite(ctx, settings, meeting, project, invited)
    ctx.session.commit()
    return meeting_out(ctx, meeting, project, access)


@router.patch("/meetings/{meeting_id}/participants/{participant_id}", response_model=MeetingOut)
def mark_participant(
    meeting_id: uuid.UUID, participant_id: uuid.UUID, body: ParticipantPatch, ctx: Ctx
) -> MeetingOut:
    """Présence et accord pour l'enregistrement, saisis par l'animateur en séance."""
    meeting, project, access = meeting_for(ctx, meeting_id, "edit")
    _open(meeting)
    p = next((x for x in meeting.participants if x.id == participant_id), None)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Participant introuvable")
    if body.present is not None:
        p.present = body.present
    if body.consent is not None:
        p.consent_at = datetime.now(UTC) if body.consent else None
        log(
            ctx,
            project,
            "consent",
            f"Enregistrement de « {meeting.title} » : {p.name} "
            + ("donne son accord" if body.consent else "retire son accord"),
        )
    ctx.session.commit()
    return meeting_out(ctx, meeting, project, access)


@router.post("/meetings/{meeting_id}/freeze", response_model=MeetingOut)
def freeze(meeting_id: uuid.UUID, ctx: Ctx) -> MeetingOut:
    """Séance tenue : le support est figé à cet instant, le RIDA se saisit dessus."""
    meeting, project, access = meeting_for(ctx, meeting_id, "edit")
    if meeting.status != MeetingStatus.planned:
        raise HTTPException(status.HTTP_409_CONFLICT, "Le support est déjà figé")
    meeting.snapshot = support_full(ctx, project, meeting)
    meeting.frozen_at = datetime.now(UTC)
    meeting.status = MeetingStatus.held
    log(ctx, project, "meeting", f"{meeting.title} : support figé")
    ctx.session.commit()
    return meeting_out(ctx, meeting, project, access)


@router.post("/meetings/{meeting_id}/close", response_model=MeetingOut)
def close(meeting_id: uuid.UUID, body: CloseIn, ctx: Ctx, settings: SettingsDep) -> MeetingOut:
    """Compte rendu validé et diffusé : décisions définitives, participants prévenus."""
    meeting, project, access = meeting_for(ctx, meeting_id, "edit")
    _open(meeting)
    if meeting.status == MeetingStatus.planned:
        meeting.snapshot = support_full(ctx, project, meeting)
        meeting.frozen_at = datetime.now(UTC)
    meeting.summary = body.summary.strip()
    meeting.status = MeetingStatus.closed
    meeting.closed_at = datetime.now(UTC)
    meeting.closed_by = ctx.user.name
    log(ctx, project, "meeting", f"{meeting.title} : compte rendu validé et diffusé")
    for p in meeting.participants:
        if p.user_id and p.user_id != ctx.user.id:
            notify(
                ctx.session,
                settings,
                ctx.tenant.id,
                p.user_id,
                key=f"report:{meeting.id}",
                kind="report",
                title=f"Compte rendu : {meeting.title}",
                body=f"{project.name} · séance du {local_time(meeting.scheduled_at):%d/%m/%Y}",
                link=f"#/seances/{meeting.id}",
                project_id=project.id,
                thread=("meeting", meeting.id),
            )
    from app.collaboration.watch import purge_recordings

    ctx.session.flush()
    purge_recordings(ctx.session, settings)
    ctx.session.commit()
    from app.collaboration.channels import dispatch, safely

    decided = ctx.session.scalars(
        select(Decision).where(Decision.meeting_id == meeting.id, Decision.replaced.is_(False))
    ).all()
    title = f"{with_code(project.code, project.name)} · compte rendu validé"
    text = f"{meeting.title}, séance du {local_time(meeting.scheduled_at):%d/%m/%Y}."
    if decided:
        text += f" {len(decided)} décision(s)."
    lines = "\n".join(f"• {with_code(d.code, d.text[:200])}" for d in decided[:10])
    safely(
        dispatch,
        ctx.session,
        settings,
        project,
        "report",
        title,
        text,
        detail_for_project_channel=f"{text}\n{lines}" if lines else text,
    )
    return meeting_out(ctx, meeting, project, access)


# --- RIDA : informations, décisions, actions ---


@router.post("/meetings/{meeting_id}/notes", response_model=MeetingOut)
def add_note(meeting_id: uuid.UUID, body: TextIn, ctx: Ctx) -> MeetingOut:
    meeting, project, access = meeting_for(ctx, meeting_id, "edit")
    _open(meeting)
    meeting.notes.append(
        MeetingNote(
            id=uuid.uuid4(),
            text=body.text.strip(),
            sort_order=max((n.sort_order for n in meeting.notes), default=0) + 10,
        )
    )
    ctx.session.commit()
    return meeting_out(ctx, meeting, project, access)


@router.delete("/meetings/{meeting_id}/notes/{note_id}", response_model=MeetingOut)
def delete_note(meeting_id: uuid.UUID, note_id: uuid.UUID, ctx: Ctx) -> MeetingOut:
    meeting, project, access = meeting_for(ctx, meeting_id, "edit")
    _open(meeting)
    meeting.notes = [n for n in meeting.notes if n.id != note_id]
    ctx.session.commit()
    return meeting_out(ctx, meeting, project, access)


def _decide(ctx: Context, project: Project, meeting: Meeting | None, body: DecisionIn) -> Decision:
    replaced = None
    if body.replaces_id:
        replaced = ctx.session.get(Decision, body.replaces_id)
        if replaced is None or replaced.project_id != project.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Décision à remplacer introuvable")
        if replaced.replaced:
            raise HTTPException(status.HTTP_409_CONFLICT, "Cette décision est déjà remplacée")
    d = Decision(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        project_id=project.id,
        meeting_id=meeting.id if meeting else None,
        text=body.text.strip(),
        decided_on=local_time(meeting.scheduled_at).date() if meeting else ctx.today,
        replaces_id=replaced.id if replaced else None,
        author=ctx.user.name,
    )
    if replaced:
        replaced.replaced = True
    ctx.session.add(d)
    ctx.session.flush()  # numéro du code lisible, cité au journal (0.8.4)
    log(ctx, project, "decision", f"Décision {d.code} : {d.text[:200]}")
    return d


# --- Mes notes (rc.12, lot EG) : visibles de leur seul auteur ---


class PersonalNoteIn(BaseModel):
    text: str = Field(max_length=20000)


class PersonalNoteOut(BaseModel):
    text: str
    updated_at: datetime | None


def _personal_note(ctx: Context, meeting: Meeting) -> MeetingPersonalNote | None:
    return ctx.session.scalar(
        select(MeetingPersonalNote).where(
            MeetingPersonalNote.meeting_id == meeting.id,
            MeetingPersonalNote.user_id == ctx.user.id,
        )
    )


@router.get("/meetings/{meeting_id}/my-notes", response_model=PersonalNoteOut)
def read_personal_note(meeting_id: uuid.UUID, ctx: Ctx) -> PersonalNoteOut:
    """Mes notes : celles de la personne connectée, jamais celles d'une autre."""
    meeting, _, _ = meeting_for(ctx, meeting_id)
    note = _personal_note(ctx, meeting)
    return PersonalNoteOut(
        text=note.text if note else "", updated_at=note.updated_at if note else None
    )


@router.put("/meetings/{meeting_id}/my-notes", response_model=PersonalNoteOut)
def write_personal_note(meeting_id: uuid.UUID, body: PersonalNoteIn, ctx: Ctx) -> PersonalNoteOut:
    """Préparer ou compléter ses notes, avant, pendant ou après la séance, même validée :
    elles n'entrent pas dans le compte rendu. Qui lit la séance peut tenir les siennes."""
    meeting, _, _ = meeting_for(ctx, meeting_id)
    note = _personal_note(ctx, meeting)
    text = body.text.rstrip()
    if note is None:
        note = MeetingPersonalNote(
            id=uuid.uuid4(), tenant_id=ctx.tenant.id, meeting_id=meeting.id, user_id=ctx.user.id
        )
        ctx.session.add(note)
    note.text = text
    note.updated_at = datetime.now(UTC)
    ctx.session.commit()
    return PersonalNoteOut(text=note.text, updated_at=note.updated_at)


@router.post("/meetings/{meeting_id}/decisions", response_model=MeetingOut)
def add_decision(meeting_id: uuid.UUID, body: DecisionIn, ctx: Ctx) -> MeetingOut:
    meeting, project, access = meeting_for(ctx, meeting_id, "edit")
    _open(meeting)
    _decide(ctx, project, meeting, body)
    ctx.session.commit()
    return meeting_out(ctx, meeting, project, access)


@router.delete("/decisions/{decision_id}", status_code=204)
def delete_decision(decision_id: uuid.UUID, ctx: Ctx) -> None:
    """Une décision ne se retire que pendant sa séance ; ensuite, elle se remplace."""
    d = ctx.session.get(Decision, decision_id)
    if d is None or d.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Décision introuvable")
    project, _ = project_read(ctx, d.project_id, "edit")
    meeting = ctx.session.get(Meeting, d.meeting_id) if d.meeting_id else None
    if meeting is None or meeting.status == MeetingStatus.closed:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Une décision validée ne se modifie pas : prenez une décision qui la remplace",
        )
    if d.replaces_id:
        old = ctx.session.get(Decision, d.replaces_id)
        if old:
            old.replaced = False
    ctx.session.delete(d)
    ctx.session.commit()


@router.post("/meetings/{meeting_id}/actions", response_model=MeetingOut)
def add_meeting_action(
    meeting_id: uuid.UUID, body: ActionIn, ctx: Ctx, settings: SettingsDep
) -> MeetingOut:
    meeting, project, access = meeting_for(ctx, meeting_id, "edit")
    _open(meeting)
    _new_action(ctx, settings, project, meeting, body)
    ctx.session.commit()
    return meeting_out(ctx, meeting, project, access)


def _new_action(ctx: Context, settings, project: Project, meeting, body: ActionIn) -> Action:
    owner_id, owner_name = _owner(ctx, project, body.owner_id, body.owner_name)
    a = Action(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant.id,
        project_id=project.id,
        meeting_id=meeting.id if meeting else None,
        text=body.text.strip(),
        owner_id=owner_id,
        owner_name=owner_name,
        due_date=body.due_date,
    )
    ctx.session.add(a)
    log(
        ctx,
        project,
        "action",
        f"Action : {a.text[:150]}" + (f" ({owner_name})" if owner_name else ""),
    )
    ctx.session.flush()
    _assign(ctx, settings, a, project)
    return a


# --- Registre et actions du projet ---


@router.get("/projects/{project_id}/decisions", response_model=list[DecisionOut])
def register(project_id: uuid.UUID, ctx: Ctx) -> list[DecisionOut]:
    project, _ = project_read(ctx, project_id)
    rows = ctx.session.scalars(
        select(Decision)
        .where(Decision.project_id == project.id)
        .order_by(Decision.decided_on.desc(), Decision.created_at.desc())
    )
    return [decision_out(ctx, d) for d in rows]


@router.post("/projects/{project_id}/decisions", response_model=DecisionOut, status_code=201)
def decide_outside_meeting(
    project_id: uuid.UUID, body: DecisionIn, ctx: Ctx, settings: SettingsDep
) -> DecisionOut:
    """Décision prise hors instance (arbitrage, courrier) : entre au registre, verrouillée."""
    project, _ = project_read(ctx, project_id, "edit")
    d = _decide(ctx, project, None, body)
    ctx.session.commit()
    from app.collaboration.channels import dispatch, safely

    safely(
        dispatch,
        ctx.session,
        settings,
        project,
        "decision",
        f"{project.name} · nouvelle décision",
        f"Une décision a été enregistrée au registre par {ctx.user.name}.",
        detail_for_project_channel=d.text[:500],
    )
    return decision_out(ctx, d)


@router.get("/projects/{project_id}/actions", response_model=list[ActionOut])
def project_actions(project_id: uuid.UUID, ctx: Ctx) -> list[ActionOut]:
    project, _ = project_read(ctx, project_id)
    rows = ctx.session.scalars(
        select(Action)
        .where(Action.project_id == project.id)
        .order_by(Action.done, Action.due_date, Action.created_at)
    ).all()
    # Réunions d'origine lues en une fois, sans participants ni notes (0.2.2) : avant, trois
    # requêtes par action ; `action_out` les retrouve ensuite en mémoire
    meetings = list(
        ctx.session.scalars(
            select(Meeting)
            .where(Meeting.id.in_({a.meeting_id for a in rows if a.meeting_id}))
            .options(lazyload(Meeting.participants), lazyload(Meeting.notes))
        )
    )
    out = [action_out(ctx, a) for a in rows]
    del meetings
    return out


@router.post("/projects/{project_id}/actions", response_model=ActionOut, status_code=201)
def add_project_action(
    project_id: uuid.UUID, body: ActionIn, ctx: Ctx, settings: SettingsDep
) -> ActionOut:
    project, _ = project_read(ctx, project_id, "edit")
    a = _new_action(ctx, settings, project, None, body)
    ctx.session.commit()
    return action_out(ctx, a)


@router.patch("/actions/{action_id}", response_model=ActionOut)
def update_action(
    action_id: uuid.UUID, body: ActionPatch, ctx: Ctx, settings: SettingsDep
) -> ActionOut:
    a = ctx.session.get(Action, action_id)
    if a is None or a.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Action introuvable")
    project, access = project_read(ctx, a.project_id)
    changes = body.model_dump(exclude_unset=True)
    mine = a.owner_id is not None and a.owner_id == ctx.user.id
    if not access.can_edit and (set(changes) - {"done"} or not mine):
        raise forbidden("Le porteur coche son action ; le responsable du projet la modifie")
    if "done" in changes and changes["done"] is not None:
        a.done = changes["done"]
        a.done_at = datetime.now(UTC) if a.done else None
        log(ctx, project, "action", f"Action {'faite' if a.done else 'rouverte'} : {a.text[:150]}")
    if "text" in changes and changes["text"]:
        a.text = changes["text"].strip()
    if "due_date" in changes:
        a.due_date = changes["due_date"]
    if "owner_id" in changes or "owner_name" in changes:
        a.owner_id, a.owner_name = _owner(
            ctx, project, changes.get("owner_id"), changes.get("owner_name")
        )
        ctx.session.flush()
        _assign(ctx, settings, a, project)
    ctx.session.commit()
    return action_out(ctx, a)


@router.get("/me/actions", response_model=list[ActionOut])
def my_actions(ctx: Ctx) -> list[ActionOut]:
    """Mes actions ouvertes, tous projets confondus (ceux que je peux encore lire)."""
    rows = ctx.session.scalars(
        select(Action)
        .where(
            Action.tenant_id == ctx.tenant.id,
            Action.owner_id == ctx.user.id,
            Action.done.is_(False),
        )
        .order_by(Action.due_date)
    )
    return [action_out(ctx, a) for a in rows if ctx.access(a.project_id).can_read]


@router.get("/me/meetings", response_model=list[MeetingRow])
def my_meetings(ctx: Ctx) -> list[MeetingRow]:
    """Mes prochaines séances : celles où je suis invité, sur des projets que je peux lire."""
    rows = ctx.session.scalars(
        select(Meeting)
        .join(MeetingParticipant, MeetingParticipant.meeting_id == Meeting.id)
        .where(
            Meeting.tenant_id == ctx.tenant.id,
            MeetingParticipant.user_id == ctx.user.id,
            Meeting.status != MeetingStatus.closed,
        )
        .order_by(Meeting.scheduled_at)
    )
    out = []
    for m in rows:
        a = ctx.access(m.project_id)
        if a.can_read and not a.vendor_view:
            out.append(meeting_row(ctx, m, ctx.session.get(Project, m.project_id)))
    return out
