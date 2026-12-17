"""Agenda (lot DL, rc.10) : vue dans l'application et abonnement iCal synchronisable.

Événements : jalons (dates protégées signalées), séances des instances, échéances des tâches et
des actions qui me sont confiées, débuts et fins des sprints, jalons du plan pluriannuel.

Droits, sans exception :
- tout est calculé à la lecture, avec les droits de la personne (aucun cache, aucune copie) ;
- un projet invisible n'apparaît pas ; un projet confidentiel masqué non plus (jamais nommé) ;
- un prestataire ne voit que ce qu'il voit déjà : les jalons des projets où il intervient et
  les tâches confiées à son entreprise ; ni séance, ni action, ni sprint ;
- ni montant, ni risque : l'agenda ne porte que des dates, des titres et des lieux.

Abonnement : un lien personnel secret (`/api/calendar/<jeton>.ics`), lu sans session par
Outlook, Google Agenda ou Apple Calendrier. Seule l'empreinte du jeton est gardée (`token_hash`) ;
le jeton est montré une seule fois, révocable et régénérable. Personne désactivée, jeton révoqué,
organisation suspendue ou abonnement coupé par l'organisation : 404, sans rien dire de plus.
"""

from __future__ import annotations

import re
import secrets
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import select

from app.core import links
from app.core.auth import (
    Context,
    Ctx,
    SettingsDep,
    SystemSession,
    aware,
    digest,
    load_actor,
    now,
    org_today,
)
from app.core.db import scope as restrict
from app.core.i18n import lang_of
from app.core.i18n import t as t_
from app.core.produit import PRODUIT
from app.governance.ical import Candidate, Event, calendar, pick
from app.models import (
    Absence,
    Action,
    CalendarFeed,
    Committee,
    Meeting,
    MeetingStatus,
    Membership,
    Project,
    ProjectStatus,
    Scope,
    Sprint,
    SprintKind,
    Task,
    TaskKind,
    TeamMember,
    Tenant,
    User,
)
from app.organisation.modules import hidden_of

router = APIRouter(prefix="/api", tags=["agenda"])
public = APIRouter(prefix="/api/calendar", tags=["agenda"])

FeedScope = Literal["mine", "projects"]
ViewScope = Literal["mine", "projects", "all"]
#: Fenêtre du flux d'abonnement : ce qui vient de passer et ce qui arrive
FEED_PAST_DAYS = 60
FEED_FUTURE_DAYS = 550
#: Fenêtre la plus large demandée par l'écran (un mois affiché déborde sur six semaines)
VIEW_MAX_DAYS = 62
MAX_EVENTS = 2000
UID_DOMAIN = "setlines"


# --- Collecte, avec les droits de la personne ---


def _uid(kind: str, ident) -> str:
    return f"{kind}-{ident}@{UID_DOMAIN}"


def _milestone_day(task: Task) -> date:
    return task.due_date if task.protected and task.due_date else task.start_date


def collect(ctx: Context, team_absences: bool = False) -> list[Candidate]:
    """Tous les événements que la personne peut lire, marqués « à moi » et « de mes projets ».

    `team_absences` : à l'écran seulement, les absences des équipes qu'elle dirige (E8) ; le flux
    d'abonnement, copié dans un agenda extérieur, ne porte que les siennes."""
    session, tenant = ctx.session, ctx.tenant
    me, name = ctx.user.id, ctx.user.name.strip().lower()
    # Titres dans la langue de la personne (0.2.1, L3 : « Jalon · » dans l'agenda anglais)
    lang = lang_of(ctx.user)
    hidden = hidden_of(tenant)
    company = ctx.actor.company_id if ctx.actor.account_type.value == "vendor" else None
    teams = set(session.scalars(select(TeamMember.team_id).where(TeamMember.user_id == me)))

    projects: dict[uuid.UUID, Project] = {}
    mine_projects: set[uuid.UUID] = set()
    for p in session.scalars(select(Project).where(Project.tenant_id == tenant.id)):
        a = ctx.access(p.id)
        if not a.can_read or p.status in (ProjectStatus.stopped, ProjectStatus.done):
            continue
        projects[p.id] = p
        crew = any(g.scope == Scope.project for g in a.sources)
        if crew or (p.manager or "").strip().lower() == name:
            mine_projects.add(p.id)
    out: list[Candidate] = _absences(ctx, team_absences)
    if not projects:
        return out
    ids = list(projects)

    def event(project: Project, **kw) -> Event:
        return Event(
            project_id=str(project.id), project=project.name, project_code=project.code, **kw
        )

    # 1. Jalons, et tâches qui me sont confiées
    for t in session.scalars(
        select(Task).where(
            Task.tenant_id == tenant.id,
            Task.project_id.in_(ids),
            Task.kind.in_([TaskKind.milestone, TaskKind.task]),
        )
    ):
        p = projects[t.project_id]
        a = ctx.access(p.id)
        assigned = t.assignee_id == me or (t.owner or "").strip().lower() == name
        view = "kanban" if p.method.value == "kanban" else "planning"
        link = f"#/projets/{p.id}/{view}?tache={t.id}"
        if (view == "planning" and "planning" in hidden) or (view == "kanban" and "work" in hidden):
            # Sans gestion de projets (lot EA) : le jalon s'ouvre sur la fiche, qui le porte
            link = f"#/projets/{p.id}"
        if t.kind == TaskKind.milestone:
            out.append(
                Candidate(
                    event(
                        p,
                        uid=_uid("milestone", t.id),
                        kind="milestone",
                        code=t.code,
                        title=t_(
                            lang,
                            "Jalon protégé · {name}" if t.protected else "Jalon · {name}",
                            name=t.name,
                        ),
                        start=_milestone_day(t),
                        link=link,
                        protected=t.protected,
                        mine=assigned,
                        done=t.done,
                    ),
                    in_my_projects=p.id in mine_projects,
                )
            )
            continue
        if (t.progress or 0) >= 100 or "work" in hidden:
            # Travail masqué (lot EA) : pas d'échéances de tâches, comme Mon travail
            continue
        own_company = company is not None and t.company_id == company
        if a.vendor_view and not own_company:
            continue
        if not (assigned or (t.team_id and t.team_id in teams) or own_company):
            continue
        out.append(
            Candidate(
                event(
                    p,
                    uid=_uid("task", t.id),
                    kind="task",
                    code=t.code,
                    title=t_(lang, "Échéance · {name}", name=t.name),
                    start=t.end_date,
                    link=link,
                    mine=True,
                ),
                in_my_projects=p.id in mine_projects,
            )
        )

    member_ids = [i for i in ids if not ctx.access(i).vendor_view]
    if not member_ids:
        return out

    # 2. Actions dont je suis porteur
    for act in session.scalars(
        select(Action).where(
            Action.tenant_id == tenant.id,
            Action.project_id.in_(member_ids),
            Action.owner_id == me,
            Action.done.is_(False),
            Action.due_date.is_not(None),
        )
    ):
        p = projects[act.project_id]
        out.append(
            Candidate(
                event(
                    p,
                    uid=_uid("action", act.id),
                    kind="action",
                    code=act.code,
                    title=t_(lang, "Action · {name}", name=act.text[:120]),
                    start=act.due_date,
                    link=links.action(p.id, act.id),
                    mine=True,
                ),
                in_my_projects=p.id in mine_projects,
            )
        )

    # 3. Séances des instances (heure et lieu) ; à moi si j'y suis convié
    if "instances" not in hidden:
        for m in session.scalars(
            select(Meeting).where(
                Meeting.tenant_id == tenant.id, Meeting.project_id.in_(member_ids)
            )
        ):
            p = projects[m.project_id]
            invited = any(x.user_id == me for x in m.participants)
            start = aware(m.scheduled_at)
            out.append(
                Candidate(
                    event(
                        p,
                        uid=_uid("meeting", m.id),
                        kind="meeting",
                        code=m.code,
                        title=m.title,
                        start=start,
                        end=start + timedelta(hours=1),
                        location=m.location,
                        link=f"#/seances/{m.id}",
                        mine=invited,
                        done=m.status == MeetingStatus.closed,
                    ),
                    in_my_projects=p.id in mine_projects or invited,
                )
            )

    # 4. Sprints : début et fin
    if "sprints" not in hidden:
        for s in session.scalars(
            select(Sprint).where(Sprint.tenant_id == tenant.id, Sprint.project_id.in_(member_ids))
        ):
            p = projects[s.project_id]
            label = t_(lang, "Inter-sprint") if s.kind == SprintKind.lull else s.name
            for kind, day, verb in (
                ("sprint_start", s.start_date, "Début · {name}"),
                ("sprint_end", s.end_date, "Fin · {name}"),
            ):
                out.append(
                    Candidate(
                        event(
                            p,
                            uid=_uid(kind, s.id),
                            kind=kind,
                            code=s.code,
                            title=t_(lang, verb, name=label),
                            start=day,
                            # rc.21.1 (SG) : « Ouvrir » mène au sprint lui-même
                            link=links.sprint(p.id, s.id),
                            done=s.status.value == "closed",
                        ),
                        in_my_projects=p.id in mine_projects,
                    )
                )

    # 5. Jalons du plan pluriannuel (membres de l'organisation)
    if ctx.actor.is_member and "plan" not in hidden:
        for i, item in enumerate(tenant.plan_milestones or []):
            try:
                day = date.fromisoformat(str(item.get("date")))
            except (TypeError, ValueError, AttributeError):
                continue
            label = str(item.get("label") or t_(lang, "Jalon du plan"))[:200]
            out.append(
                Candidate(
                    Event(
                        uid=_uid("plan", f"{tenant.id}-{i}-{day.isoformat()}"),
                        kind="plan",
                        title=t_(lang, "Plan · {name}", name=label),
                        start=day,
                        link="#/plan",
                    ),
                    in_my_projects=True,
                )
            )

    # 6. Comités de portefeuille (N32) : pour qui lit les comités et y lit un projet
    if ctx.actor.is_member:
        from app.governance.committee import can_read as reads_committees
        from app.governance.committee import visible_to

        if reads_committees(ctx):
            for c in session.scalars(select(Committee).where(Committee.tenant_id == tenant.id)):
                if not visible_to(ctx, c):
                    continue
                out.append(
                    Candidate(
                        Event(
                            uid=_uid("committee", c.id),
                            kind="committee",
                            code=c.code,
                            title=t_(lang, "Comité · {name}", name=c.title),
                            start=c.held_on,
                            location=c.location,
                            link=f"#/comites?comite={c.id}",
                            mine=c.user_id == me,
                            done=c.closed_at is not None,
                        ),
                        in_my_projects=True,
                    )
                )
    return out


def _absences(ctx: Context, team: bool) -> list[Candidate]:
    """Absences dans l'Agenda (E8) : les siennes, et celles des membres des équipes qu'elle
    dirige (le calendrier d'équipe du responsable). Un membre ne voit pas celles des autres,
    comme sur la fiche d'équipe ; une absence ne porte aucun motif."""
    if not ctx.actor.is_member:
        return []
    me = ctx.user.id
    people = {me}
    if team:
        led = select(TeamMember.team_id).where(TeamMember.user_id == me, TeamMember.lead.is_(True))
        people |= set(
            ctx.session.scalars(select(TeamMember.user_id).where(TeamMember.team_id.in_(led)))
        )
    rows = ctx.session.execute(
        select(Absence, User.name)
        .join(User, User.id == Absence.user_id)
        .where(Absence.tenant_id == ctx.tenant.id, Absence.user_id.in_(people))
    )
    out = []
    for a, name in rows:
        own = a.user_id == me
        title = "Mon absence" if own else f"Absence · {name}"
        if a.half_day:
            title += " (demi-journée)"
        out.append(
            Candidate(
                Event(
                    uid=_uid("absence", a.id),
                    kind="absence",
                    title=title,
                    start=a.start_date,
                    end=a.end_date if a.end_date != a.start_date else None,
                    link="#/equipes",
                    mine=own,
                ),
                in_my_projects=True,
            )
        )
    return out


def events_for(
    ctx: Context,
    scope: str,
    start: date | None = None,
    end: date | None = None,
    team_absences: bool = False,
) -> list[Event]:
    candidates = collect(ctx, team_absences)
    if scope == "all":
        candidates = [Candidate(c.event, in_my_projects=True) for c in candidates]
        scope = "projects"
    return pick(candidates, scope, start, end)[:MAX_EVENTS]


# --- Vue Agenda ---


class AgendaEvent(BaseModel):
    uid: str
    kind: str
    title: str
    #: Journée entière : AAAA-MM-JJ ; séance : date et heure (UTC)
    start: date | datetime
    end: date | datetime | None
    all_day: bool
    project_id: uuid.UUID | None
    project: str | None
    location: str | None
    link: str | None
    protected: bool
    mine: bool
    done: bool
    #: Codes lisibles de l'objet (T-4, SE-2, SP-3, CO-1…) et de son projet (1.2.1)
    code: str | None = None
    project_code: str | None = None
    #: Identifiant de l'élément (jalon, séance…), pour « Ajouter à mon agenda »
    item_id: str | None = None


def _item_id(uid: str) -> str | None:
    match = re.match(r"^(milestone|meeting|committee)-([0-9a-f-]{36})@", uid)
    return match.group(2) if match else None


def event_out(e: Event) -> AgendaEvent:
    return AgendaEvent(
        uid=e.uid,
        kind=e.kind,
        title=e.title,
        start=e.start,
        end=e.end,
        all_day=e.all_day,
        project_id=uuid.UUID(e.project_id) if e.project_id else None,
        project=e.project,
        location=e.location,
        link=e.link,
        protected=e.protected,
        mine=e.mine,
        done=e.done,
        item_id=_item_id(e.uid),
        code=e.code,
        project_code=e.project_code,
    )


@router.get("/me/agenda", response_model=list[AgendaEvent])
def my_agenda(ctx: Ctx, start: date, end: date, scope: ViewScope = "projects") -> list[AgendaEvent]:
    if end < start or (end - start).days > VIEW_MAX_DAYS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Période trop longue : deux mois au plus"
        )
    return [event_out(e) for e in events_for(ctx, scope, start, end, team_absences=True)]


# --- Un événement seul : « Ajouter à mon agenda » ---


def _ics_response(content: str, filename: str) -> Response:
    return Response(
        content,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _single(ctx: Context, uid: str, settings, filename: str) -> Response:
    found = next((c.event for c in collect(ctx) if c.event.uid == uid), None)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément introuvable")
    content = calendar([found], found.title, base_url=settings.public_url)
    return _ics_response(content, filename)


@router.get("/meetings/{meeting_id}/ics")
def meeting_ics(meeting_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> Response:
    """La séance seule, à ajouter à son agenda : mêmes droits que la séance."""
    return _single(ctx, _uid("meeting", meeting_id), settings, "seance.ics")


@router.get("/committees/{committee_id}/ics")
def committee_ics(committee_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> Response:
    """Convocation à un comité (N32), à ajouter à son agenda : pour qui le voit dans sa liste."""
    return _single(ctx, _uid("committee", committee_id), settings, "comite.ics")


@router.get("/milestones/{milestone_id}/ics")
def milestone_ics(milestone_id: uuid.UUID, ctx: Ctx, settings: SettingsDep) -> Response:
    """Le jalon seul, à ajouter à son agenda : mêmes droits que le planning."""
    return _single(ctx, _uid("milestone", milestone_id), settings, "jalon.ics")


# --- Abonnement personnel ---


class FeedOut(BaseModel):
    #: L'organisation permet l'abonnement
    allowed: bool
    active: bool
    scope: FeedScope | None = None
    created_at: datetime | None = None
    last_read_at: datetime | None = None
    #: Montré une seule fois, à la création ou à la régénération
    url: str | None = None


class FeedIn(BaseModel):
    scope: FeedScope = "mine"


def _feed(ctx: Context) -> CalendarFeed | None:
    return ctx.session.scalar(
        select(CalendarFeed).where(
            CalendarFeed.tenant_id == ctx.tenant.id, CalendarFeed.user_id == ctx.user.id
        )
    )


def _feed_out(ctx: Context, feed: CalendarFeed | None, url: str | None = None) -> FeedOut:
    return FeedOut(
        allowed=bool(ctx.tenant.calendar_feeds),
        active=feed is not None,
        scope=feed.scope if feed else None,
        created_at=feed.created_at if feed else None,
        last_read_at=feed.last_read_at if feed else None,
        url=url,
    )


@router.get("/me/calendar-feed", response_model=FeedOut)
def read_feed(ctx: Ctx) -> FeedOut:
    return _feed_out(ctx, _feed(ctx))


@router.post("/me/calendar-feed", response_model=FeedOut)
def create_feed(body: FeedIn, ctx: Ctx, settings: SettingsDep) -> FeedOut:
    """Crée le lien, ou le régénère : l'ancien cesse aussitôt de fonctionner."""
    if not ctx.tenant.calendar_feeds:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Votre organisation n'autorise pas l'abonnement aux agendas"
        )
    token = secrets.token_urlsafe(32)
    feed = _feed(ctx)
    if feed is None:
        feed = CalendarFeed(tenant_id=ctx.tenant.id, user_id=ctx.user.id)
        ctx.session.add(feed)
    feed.token_hash = digest(token)
    feed.scope = body.scope
    feed.created_at = now()
    feed.last_read_at = None
    ctx.log("calendar", "Lien d'abonnement à l'agenda créé")
    ctx.session.flush()
    url = f"{settings.public_url.rstrip('/')}/api/calendar/{token}.ics"
    return _feed_out(ctx, feed, url)


@router.patch("/me/calendar-feed", response_model=FeedOut)
def change_feed(body: FeedIn, ctx: Ctx) -> FeedOut:
    """Change le contenu sans changer le lien."""
    feed = _feed(ctx)
    if feed is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aucun abonnement")
    feed.scope = body.scope
    ctx.session.flush()
    return _feed_out(ctx, feed)


@router.delete("/me/calendar-feed", response_model=FeedOut)
def revoke_feed(ctx: Ctx) -> FeedOut:
    feed = _feed(ctx)
    if feed is not None:
        ctx.session.delete(feed)
        ctx.log("calendar", "Lien d'abonnement à l'agenda révoqué")
        ctx.session.flush()
    return _feed_out(ctx, None)


# --- Réglage de l'organisation ---


class FeedSetting(BaseModel):
    enabled: bool
    #: Liens actifs dans l'organisation (aucun n'est supprimé quand on coupe)
    feeds: int = 0


def _setting(ctx: Context) -> FeedSetting:
    count = len(
        list(
            ctx.session.scalars(
                select(CalendarFeed.id).where(CalendarFeed.tenant_id == ctx.tenant.id)
            )
        )
    )
    return FeedSetting(enabled=bool(ctx.tenant.calendar_feeds), feeds=count)


@router.get("/admin/calendar", response_model=FeedSetting)
def read_setting(ctx: Ctx) -> FeedSetting:
    ctx.require_admin()
    return _setting(ctx)


@router.put("/admin/calendar", response_model=FeedSetting)
def write_setting(body: FeedSetting, ctx: Ctx) -> FeedSetting:
    """Couper l'abonnement : tous les liens répondent « introuvable » ; les rétablir les rouvre."""
    ctx.require_admin()
    ctx.tenant.calendar_feeds = body.enabled
    ctx.log(
        "calendar",
        "Abonnement aux agendas " + ("permis" if body.enabled else "coupé par l'organisation"),
    )
    ctx.session.flush()
    return _setting(ctx)


# --- Flux public, lu par les agendas (sans session) ---


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Agenda introuvable")


TOKEN = re.compile(r"^[A-Za-z0-9_-]{20,100}$")


@public.get("/{token}.ics")
def feed_ics(
    token: str, request: Request, session: SystemSession, settings: SettingsDep
) -> Response:
    from app.identity.security import client_of, limiter

    # Un jeton inconnu est compté par adresse, un jeton connu par abonnement : un jeton tiré au
    # hasard ne crée plus une clé de plus à chaque essai (test d'intrusion 0.8.1, F5), et les
    # agendas en ligne, qui relisent de nombreux abonnements depuis peu d'adresses, ne se gênent pas
    ip = client_of(request)[0] or "?"
    if not TOKEN.match(token) or limiter.blocked(f"ics-miss:{ip}", 30, 3600):
        raise _not_found()
    feed = session.scalar(select(CalendarFeed).where(CalendarFeed.token_hash == digest(token)))
    if feed is None:
        limiter.allow(f"ics-miss:{ip}", 30, 3600)
        raise _not_found()
    if not limiter.allow(f"ics:{feed.id}", 120, 3600):
        raise _not_found()
    tenant = session.get(Tenant, feed.tenant_id)
    if (
        tenant is None
        or not tenant.calendar_feeds
        or tenant.suspended_at is not None
        or (tenant.expires_at is not None and aware(tenant.expires_at) < now())
    ):
        raise _not_found()
    membership = session.scalar(
        select(Membership).where(
            Membership.tenant_id == feed.tenant_id, Membership.user_id == feed.user_id
        )
    )
    user = session.get(User, feed.user_id)
    if membership is None or user is None:
        raise _not_found()
    actor = load_actor(session, membership)
    today = org_today(settings)
    if not actor.valid(today):
        raise _not_found()
    # Le jeton désigne une personne d'une organisation : la suite ne voit plus qu'elle (RLS)
    restrict(session, tenant.id)
    ctx = Context(
        session=session,
        tenant=tenant,
        user=user,
        membership=membership,
        actor=actor,
        today=today,
    )
    events = events_for(
        ctx,
        feed.scope,
        today - timedelta(days=FEED_PAST_DAYS),
        today + timedelta(days=FEED_FUTURE_DAYS),
    )
    stamp = now()
    if feed.last_read_at is None or aware(feed.last_read_at) < stamp - timedelta(hours=1):
        feed.last_read_at = stamp
        session.commit()
    label = "mes échéances" if feed.scope == "mine" else "mes projets"
    content = calendar(
        events, f"{PRODUIT} · {label}", stamp=datetime.now(UTC), base_url=settings.public_url
    )
    return Response(
        content,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'inline; filename="setlines.ics"'},
    )
