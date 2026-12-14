"""Gouvernance vraisemblable des jeux d'essai (0.3.4, `docs/etudes/mcp-usages.md` § 1).

Les jeux Métropole et Service numérique n'avaient ni séance, ni décision, ni action RIDA, et le
Service numérique aucun risque : un assistant branché par MCP n'avait rien à dire de « ma
journée », des comités ou des actions en retard. Pour les projets en cours les mieux classés :
un comité de pilotage tenu, son compte rendu, deux décisions et trois actions RIDA (dont une en
retard), le prochain comité de projet avec ses participants ; des risques avec leur porteur et
leur action de réduction là où le projet n'en a pas.

Appelé par les jeux d'essai (`load_dataset`) après leur chargement, jamais par la démonstration
publique (ses chiffres sont figés par les tests). Sans effet si le projet a déjà une séance.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.holidays import next_working_day
from app.governance.instances import support_full_raw
from app.models import (
    AccountType,
    Action,
    Decision,
    Meeting,
    MeetingKind,
    MeetingParticipant,
    MeetingStatus,
    Membership,
    Project,
    ProjectStatus,
    Risk,
    RiskCategory,
    RiskSeverity,
    RiskState,
    RiskStrategy,
    Role,
    RoleAssignment,
    Scope,
    Tenant,
    User,
    Visibility,
)
from app.risks.risk_matrix import severity_of

#: Projets en cours qui reçoivent une gouvernance (les mieux classés)
PROJECTS = 6

DECISIONS = (
    "Le comité valide le périmètre du lot 1 de {p} et le report du lot 2 au semestre suivant.",
    "Le comité retient le scénario de déploiement par vagues pour {p}.",
    "Le comité accepte le décalage de deux semaines de la recette de {p}, sans toucher au jalon "
    "de mise en service.",
    "Le comité demande un point budgétaire sur {p} avant tout nouvel engagement.",
)
ACTIONS = (
    ("Transmettre le planning recalé au comité", -5),
    ("Organiser l'atelier de recette avec les utilisateurs référents", 6),
    ("Chiffrer l'option de reprise des données historiques", 14),
    ("Relancer le titulaire du marché sur les livrables en attente", -2),
    ("Préparer la note de passage au comité de direction", 9),
    ("Mettre à jour le registre des risques avant le prochain comité", 4),
)
RISKS = (
    (
        "Disponibilité des utilisateurs référents pendant la recette",
        RiskCategory.organisation,
        3,
        3,
        "Bloquer les créneaux de recette dans les agendas dès maintenant",
    ),
    (
        "Retard de livraison du prestataire sur le lot principal",
        RiskCategory.vendor,
        2,
        4,
        "Point hebdomadaire avec le titulaire et pénalités rappelées",
    ),
    (
        "Reprise des données plus longue que prévu",
        RiskCategory.technical,
        3,
        2,
        "Faire un essai de reprise sur un échantillon représentatif",
    ),
)


def _people(session: Session, tenant: Tenant) -> list[User]:
    return list(
        session.scalars(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(
                Membership.tenant_id == tenant.id,
                Membership.account_type == AccountType.member,
                Membership.active.is_(True),
            )
            .order_by(User.name)
        )
    )


def _manager(session: Session, project: Project, people: list[User]) -> User | None:
    uid = session.scalar(
        select(RoleAssignment.user_id).where(
            RoleAssignment.tenant_id == project.tenant_id,
            RoleAssignment.scope == Scope.project,
            RoleAssignment.scope_id == project.id,
            RoleAssignment.role == Role.manager,
        )
    )
    by_id = {u.id: u for u in people}
    if uid in by_id:
        return by_id[uid]
    named = [u for u in people if u.name == (project.manager or "")]
    return named[0] if named else (people[0] if people else None)


def _at(day: date, hour: int) -> datetime:
    return datetime.combine(day, time(hour), tzinfo=UTC)


def add_governance(session: Session, tenant: Tenant, today: date | None = None) -> int:
    """Gouvernance des projets en cours les mieux classés ; renvoie le nombre de projets touchés."""
    today = today or date.today()
    people = _people(session, tenant)
    if not people:
        return 0
    projects = [
        p
        for p in session.scalars(
            select(Project)
            .where(Project.tenant_id == tenant.id, Project.status == ProjectStatus.active)
            .order_by(Project.rank.is_(None), Project.rank, Project.name)
        )
        if not p.children and p.visibility == Visibility.open
    ][:PROJECTS]
    done = 0
    for n, project in enumerate(projects):
        has_meeting = session.scalar(select(Meeting.id).where(Meeting.project_id == project.id))
        if has_meeting:
            continue
        manager = _manager(session, project, people)
        others = [u for u in people if manager is None or u.id != manager.id]
        crew = [u for u in [manager, *others[n % max(1, len(others)) :][:2]] if u is not None]
        held = today - timedelta(days=12 + 3 * n)
        copil = Meeting(
            tenant_id=tenant.id,
            project_id=project.id,
            kind=MeetingKind.copil,
            title=f"Copil · {project.name}"[:200],
            scheduled_at=_at(held, 14),
            location="Salle du conseil",
            status=MeetingStatus.closed,
            agenda=[
                {"title": "Météo et avancement", "kind": "point"},
                {"title": "Budget : prévu et engagé", "kind": "point"},
                {"title": "Risques principaux", "kind": "point"},
                {"title": "Arbitrages attendus", "kind": "decision"},
            ],
            summary=(
                f"Le comité fait le point sur {project.name} : avancement conforme au plan "
                "recalé, vigilance sur la recette et sur la disponibilité des référents. Deux "
                "décisions prises, trois actions confiées."
            ),
            closed_by=manager.name if manager else None,
            created_by=manager.name if manager else None,
        )
        copil.participants = [
            MeetingParticipant(user_id=u.id, name=u.name, present=True) for u in crew
        ]
        session.add(copil)
        session.flush()
        copil.snapshot = support_full_raw(session, project, copil, held)
        copil.frozen_at = copil.scheduled_at
        copil.closed_at = copil.scheduled_at + timedelta(days=1)
        for k in range(2):
            session.add(
                Decision(
                    tenant_id=tenant.id,
                    project_id=project.id,
                    meeting_id=copil.id,
                    text=DECISIONS[(n + k) % len(DECISIONS)].format(p=project.name),
                    decided_on=held,
                    author=manager.name if manager else None,
                )
            )
        for k in range(3):
            text, days = ACTIONS[(n + k) % len(ACTIONS)]
            owner = crew[k % len(crew)]
            session.add(
                Action(
                    tenant_id=tenant.id,
                    project_id=project.id,
                    meeting_id=copil.id,
                    text=text,
                    owner_id=owner.id,
                    owner_name=owner.name,
                    due_date=today + timedelta(days=days),
                )
            )
        coproj = Meeting(
            tenant_id=tenant.id,
            project_id=project.id,
            kind=MeetingKind.coproj,
            title=f"Coproj · {project.name}"[:200],
            scheduled_at=_at(next_working_day(today + timedelta(days=3 + n)), 10),
            location="Visio",
            agenda=[
                {"title": "Suivi des actions du Copil", "kind": "point"},
                {"title": "Planning des trois prochaines semaines", "kind": "point"},
            ],
            created_by=manager.name if manager else None,
        )
        coproj.participants = [
            MeetingParticipant(user_id=u.id, name=u.name, present=None) for u in crew
        ]
        session.add(coproj)
        has_risk = session.scalar(select(Risk.id).where(Risk.project_id == project.id))
        if not has_risk:
            for k, (label, category, p, impact, action) in enumerate(RISKS[: 2 + n % 2]):
                owner = crew[k % len(crew)]
                session.add(
                    Risk(
                        tenant_id=tenant.id,
                        project_id=project.id,
                        label=label,
                        probability=p,
                        impact=impact,
                        severity=RiskSeverity(severity_of(p * impact)),
                        category=category,
                        strategy=RiskStrategy.reduce,
                        state=RiskState.treating,
                        action=action,
                        owner_id=owner.id,
                        due_date=today + timedelta(days=10 + 14 * k),
                    )
                )
        done += 1
    session.flush()
    return done
