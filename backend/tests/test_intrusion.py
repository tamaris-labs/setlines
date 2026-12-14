"""Test d'intrusion par agents de la 0.8.1 (Solidité serveur, lot 4b) : chaque constat corrigé,
reproduit ici avant sa correction. Le correctif de la connexion unique (C1) a ses tests à part."""

import uuid
from datetime import date, timedelta

from sqlalchemy import select

from app.collaboration.watch import _late_actions
from app.core.config import get_settings
from app.models import Action, Notification, Project, User


def test_late_action_alert_needs_read_access(as_user, db):
    """M2 : l'alerte de nuit « Action en retard » (cloche et courriel urgent, avec le nom du
    projet) ne part pas vers une personne qui ne lit pas, ou plus, le projet."""
    julie = as_user("Julie Bernard")
    projects = {p["name"]: p["id"] for p in julie.get("/api/projects").json()}
    # Une personne de l'organisation qui ne lit pas un projet de Julie
    for name in ("Karim Benali", "Nadia Haddad", "Thomas Roux", "Léa Fabre"):
        visible = {p["id"] for p in as_user(name).get("/api/projects").json()}
        hidden = [pid for pid in projects.values() if pid not in visible]
        if hidden:
            break
    assert hidden, "aucune personne sans accès à un projet dans la démonstration"
    pid, reader_name = uuid.UUID(hidden[0]), "Julie Bernard"
    with db() as s:
        project = s.get(Project, pid)
        stranger = s.scalar(select(User).where(User.name == name))
        julie_id = s.scalar(select(User.id).where(User.name == reader_name))
        for owner in (stranger, s.get(User, julie_id)):
            s.add(
                Action(
                    tenant_id=project.tenant_id,
                    project_id=project.id,
                    text=f"Action confidentielle de {owner.name}",
                    owner_id=owner.id,
                    owner_name=owner.name,
                    due_date=date.today() - timedelta(days=2),
                )
            )
        s.commit()
        _late_actions(s, get_settings(), date.today())
        s.commit()
        titles = {
            (n.user_id, n.title)
            for n in s.scalars(select(Notification).where(Notification.kind == "action-late"))
        }
    assert (julie_id, f"Action en retard : Action confidentielle de {reader_name}") in titles
    assert not any(uid == stranger.id and "confidentielle" in t for uid, t in titles), name


def test_threatened_milestone_alert_skips_inactive_manager(as_user, db, monkeypatch):
    """Relecture sécurité de la 0.8.1 (suite de M2) : l'alerte « Date protégée menacée » (cloche
    et courriel urgent) ne part pas vers un responsable dont le compte est désactivé, même si son
    rôle sur le projet est resté (désactivation par l'import en masse)."""
    from app.collaboration import watch
    from app.models import Membership, MilestoneKind, Role, RoleAssignment, Scope, Task, TaskKind

    monkeypatch.setattr(watch, "milestone_late", lambda m, p: True)
    pid = uuid.UUID(as_user("Julie Bernard").get("/api/projects").json()[0]["id"])
    with db() as s:
        project = s.get(Project, pid)
        julie = s.scalar(select(User).where(User.name == "Julie Bernard"))
        gone = s.scalar(select(User).where(User.name == "Karim Benali"))
        s.add(
            Task(
                tenant_id=project.tenant_id,
                project_id=project.id,
                kind=TaskKind.milestone,
                milestone_kind=MilestoneKind.contractual,
                name="Recette contractuelle",
                start_date=date(2026, 6, 1),
                end_date=date(2026, 6, 1),
            )
        )
        for user in (julie, gone):
            s.add(
                RoleAssignment(
                    tenant_id=project.tenant_id,
                    user_id=user.id,
                    scope=Scope.project,
                    scope_id=project.id,
                    role=Role.manager,
                )
            )
        membership = s.scalar(
            select(Membership).where(
                Membership.tenant_id == project.tenant_id, Membership.user_id == gone.id
            )
        )
        membership.active = False
        s.commit()
        s.expire_all()
        watch._threatened_milestones(s, get_settings(), date(2026, 6, 15))
        s.commit()
        told = {
            n.user_id
            for n in s.scalars(
                select(Notification).where(
                    Notification.kind == "milestone-risk",
                    Notification.title == "Date protégée menacée : Recette contractuelle",
                )
            )
        }
        julie_id, gone_id = julie.id, gone.id
    assert julie_id in told
    assert gone_id not in told
