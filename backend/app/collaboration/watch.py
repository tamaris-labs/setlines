"""Veille quotidienne (lot L8) : alertes urgentes (dont les arbitrages qui tardent, lot ED),
purge des enregistrements, résumé par courriel.

À lancer chaque matin (cron, tâche planifiée du conteneur) :

    python -m app.collaboration.watch

L'administrateur peut aussi la déclencher depuis l'application (centre de notifications).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from app.collaboration.notify import notify, send_digests
from app.core import links
from app.core.auth import org_today
from app.core.config import Settings, get_settings
from app.models import (
    Action,
    Attachment,
    Meeting,
    MeetingStatus,
    Membership,
    Project,
    Recording,
    Role,
    RoleAssignment,
    Scope,
)
from app.planning.schedule import milestone_late


def _reads(session, directories: dict, tenant_id, user_id, project_id, today: date) -> bool:
    """La personne lit-elle encore le projet ? Mêmes règles que l'API (membre actif, droits).
    `directories` garde, pour la passe, l'annuaire de chaque organisation et l'acteur de chaque
    personne."""
    from app.core.access import access
    from app.core.auth import Directory, load_actor

    key = (tenant_id, user_id)
    if key not in directories:  # un acteur par personne et par organisation, pas par action
        membership = session.scalar(
            select(Membership).where(
                Membership.tenant_id == tenant_id,
                Membership.user_id == user_id,
                Membership.active.is_(True),
            )
        )
        directories[key] = load_actor(session, membership) if membership else None
    actor = directories[key]
    if actor is None:
        return False
    if tenant_id not in directories:
        directories[tenant_id] = Directory(session, tenant_id)
    directory = directories[tenant_id]
    if project_id not in directory.projects:
        return False
    return access(actor, directory.place(project_id), today).can_read


def _late_actions(session, settings: Settings, today: date) -> int:
    count = 0
    rows = session.scalars(
        select(Action).where(
            Action.done.is_(False), Action.due_date < today, Action.owner_id.is_not(None)
        )
    )
    directories: dict = {}
    for a in rows:
        project = session.get(Project, a.project_id)
        # Rien d'illisible dans une notification ni un courriel : la personne qui porte l'action
        # doit encore pouvoir lire le projet (test d'intrusion de la 0.8.1, M2)
        if not _reads(session, directories, a.tenant_id, a.owner_id, a.project_id, today):
            continue
        made = notify(
            session,
            settings,
            a.tenant_id,
            a.owner_id,
            key=f"action-late:{a.id}",
            kind="action-late",
            title=f"Action en retard : {a.text[:120]}",
            body=f"{project.name if project else ''} · échéance du {a.due_date:%d/%m/%Y}",
            link=links.action(a.project_id, a.id),
            urgent=True,
            project_id=a.project_id,
            thread=("meeting", a.meeting_id) if a.meeting_id else None,
            code=a.code,
        )
        count += made is not None
    return count


def _threatened_milestones(session, settings: Settings, today: date | None = None) -> int:
    """Date protégée menacée : le ou les responsables du projet sont prévenus, une fois par date."""
    count = 0
    today = today or org_today(settings)
    directories: dict = {}
    for project in session.scalars(select(Project)):
        late = [m for m in project.milestones if m.protected and milestone_late(m, project)]
        if not late:
            continue
        managers = session.scalars(
            select(RoleAssignment.user_id).where(
                RoleAssignment.scope == Scope.project,
                RoleAssignment.scope_id == project.id,
                RoleAssignment.role == Role.manager,
                RoleAssignment.user_id.is_not(None),
            )
        ).all()
        for m in late:
            fresh = False
            for user_id in managers:
                # Rôle resté sur un compte désactivé ou expiré : rien (relecture sécurité 0.8.1)
                if not _reads(session, directories, project.tenant_id, user_id, project.id, today):
                    continue
                made = notify(
                    session,
                    settings,
                    project.tenant_id,
                    user_id,
                    key=f"milestone-risk:{m.id}:{m.start_date}",
                    kind="milestone-risk",
                    title=f"Date protégée menacée : {m.name}",
                    body=f"{project.name} · prévue le {m.start_date:%d/%m/%Y}, due le "
                    f"{(m.due_date or m.start_date):%d/%m/%Y}",
                    link=f"#/projets/{project.id}",
                    urgent=True,
                    project_id=project.id,
                    code=m.code,
                )
                count += made is not None
                fresh = fresh or made is not None
            # Le commanditaire (élu, directeur) aussi, s'il peut lire le projet
            from app.core.auth import Directory
            from app.projects.sponsor import alert_sponsor

            directory = directories.setdefault(
                project.tenant_id, Directory(session, project.tenant_id)
            )
            sponsored = alert_sponsor(
                session,
                settings,
                project,
                directory.place(project.id),
                today,
                key=f"milestone-risk:{m.id}:{m.start_date}",
                title=f"Date protégée menacée : {m.name}",
                body=f"{project.name} · prévue le {m.start_date:%d/%m/%Y}, due le "
                f"{(m.due_date or m.start_date):%d/%m/%Y}",
                code=m.code,
            )
            count += sponsored
            if fresh:
                from app.collaboration.channels import dispatch, safely

                safely(
                    dispatch,
                    session,
                    settings,
                    project,
                    "milestone",
                    f"{project.name} · date protégée menacée",
                    f"« {m.name} » est prévu le {m.start_date:%d/%m/%Y}, après sa date due du "
                    f"{(m.due_date or m.start_date):%d/%m/%Y}.",
                )
    return count


def purge_recordings(session, settings: Settings, now: datetime | None = None) -> int:
    """Supprime l'audio dont la durée de conservation est passée (le fichier, pas la trace)."""
    now = now or datetime.now(UTC)
    count = 0
    rows = session.scalars(select(Recording).where(Recording.deleted_at.is_(None)))
    for r in rows:
        meeting = session.get(Meeting, r.meeting_id)
        if meeting is None:
            continue
        policy = meeting.audio_retention
        created = r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=UTC)
        expired = (
            (policy == "validation" and meeting.status == MeetingStatus.closed)
            or (policy == "30" and now - created > timedelta(days=30))
            or (policy == "90" and now - created > timedelta(days=90))
        )
        if expired:
            delete_audio(settings, r)
            r.deleted_at = now
            count += 1
    return count


def delete_audio(settings: Settings, r: Recording) -> None:
    path = Path(settings.storage_dir) / r.storage_key
    if path.exists():
        path.unlink()


def purge_expired(session, settings, now: datetime | None = None) -> int:
    """Veille quotidienne : efface du stockage les documents retirés depuis plus longtemps que
    la durée de conservation ; la trace (nom, auteur, dates) reste."""
    now = now or datetime.now(UTC)
    limit = now - timedelta(days=settings.attachment_retention_days)
    count = 0
    rows = session.scalars(
        select(Attachment).where(
            Attachment.deleted_at.is_not(None),
            Attachment.purged_at.is_(None),
            Attachment.deleted_at < limit,
        )
    )
    for a in rows:
        if a.storage_key:
            (Path(settings.storage_dir) / a.storage_key).unlink(missing_ok=True)
        a.purged_at = now
        count += 1
    return count


def daily(session, settings: Settings, today: date | None = None) -> dict:
    # Jour de l'organisation, pas celui du serveur en UTC : le résumé du lundi part le lundi de
    # Paris, même passé minuit à Paris et pas encore en UTC (1.1.1)
    today = today or org_today(settings)
    result = {
        "late_actions": _late_actions(session, settings, today),
        "threatened_milestones": _threatened_milestones(session, settings, today),
        "purged_recordings": purge_recordings(session, settings),
    }
    # Arbitrage qui tarde (lot ED) : décideur et demandeur, puis le niveau au-dessus
    from app.arbitrage.escalation import late_arbitrations

    result["arbitrations"] = late_arbitrations(session, settings, today)

    result["purged_attachments"] = purge_expired(session, settings)
    from app.identity.security import purge

    result["purged_security"] = purge(session)
    from app.identity.oauth import purge as purge_oauth

    result.update({f"purged_{k}": v for k, v in purge_oauth(session).items()})
    # Comptes externes inactifs (0.1.2) : seulement dans les organisations qui l'ont activé
    from app.core.privacy import purge_inactive_externals

    result["inactive_externals"] = purge_inactive_externals(session, settings, datetime.now(UTC))
    from app.portfolio.snapshots import take

    result["snapshots"] = take(session, today=today)
    # Rappel du lundi des feuilles de temps validées (0.4.3)
    from app.core.nightly import run as nightly

    result.update(nightly(session, settings, today))
    from app.collaboration.timesheet_reminders import monday_reminders

    result["timesheet_reminders"] = monday_reminders(session, settings, today)
    session.flush()
    result["digests"] = send_digests(session, settings)
    return result


if __name__ == "__main__":  # pragma: no cover
    from app.core.db import SessionLocal, system
    from app.core.extensions import load_pro

    load_pro()  # travaux de nuit de la Pro (flux des absences, webhooks) : hors de l'API aussi
    settings = get_settings()
    with system(SessionLocal()) as session:  # toutes les organisations (db.SYSTEM_USES)
        print(daily(session, settings))
        session.commit()
