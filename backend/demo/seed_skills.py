"""Démonstrations, 0.4.3 : un projet à temps validés, trois compétences, une absence importée.

Appelé par la démo Métropole (après la charge par personne, `seed_metropole._load`, avec ses deux
personnes) et, sur une démonstration en place, par `seed.seed_demo` pour Orvane (une tâche en
cours d'un projet où une équipe contribue, et deux de ses membres). Sans effet si l'organisation
a déjà des compétences.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import (
    Absence,
    Membership,
    PersonSkill,
    Project,
    Role,
    RoleAssignment,
    Skill,
    Task,
    TaskAssignment,
    TaskKind,
    TeamMember,
    Tenant,
    User,
)

SKILLS = [
    ("Réseaux et télécoms", "Informatique"),
    ("Marchés publics", "Achats"),
    ("Conduite du changement", "Organisation"),
]


def _current(tenant_id, today: date):
    return select(Task).where(
        Task.tenant_id == tenant_id,
        Task.kind == TaskKind.task,
        Task.start_date <= today,
        Task.end_date >= today,
    )


def _team_task(session: Session, tenant_id, today: date) -> tuple[Task, list[User]] | None:
    """Une tâche en cours d'un projet où une équipe contribue, et deux membres de l'équipe."""
    row = session.execute(
        _current(tenant_id, today)
        .add_columns(RoleAssignment.team_id)
        .join(RoleAssignment, RoleAssignment.scope_id == Task.project_id)
        .where(RoleAssignment.role == Role.contributor, RoleAssignment.team_id.is_not(None))
        .order_by(Task.end_date, Task.name)
    ).first()
    if row is None:
        return None
    members = session.scalars(
        select(User)
        .join(TeamMember, TeamMember.user_id == User.id)
        .where(TeamMember.team_id == row[1])
        .order_by(User.name)
        .limit(2)
    ).all()
    return (row[0], list(members)) if members else None


def seed_skills(
    session: Session,
    tenant: Tenant,
    today: date,
    people: list[User] | None = None,
    task: Task | None = None,
    absent: User | None = None,
) -> bool:
    """`people` : deux personnes et leurs compétences ; `task` : la tâche qui demande une
    compétence, dont le projet passe aux temps validés (sa personne responsable la reçoit si
    elle n'en a pas) ; `absent` : la personne de l'absence importée (la seconde, sinon)."""
    t = tenant.id
    if session.scalar(select(Skill.id).where(Skill.tenant_id == t).limit(1)) is not None:
        return False
    shared: Task | None = task
    if people is None:
        found = _team_task(session, t, today)
        if found is None:
            return False
        shared, people = found
        shared.assignee_id = people[-1].id
    first, second = people[0], people[-1]
    if task is not None and task.assignee_id is None:
        task.assignee_id = first.id
    if shared is None:
        # La tâche en cours de la seconde personne
        shared = session.scalars(
            select(Task)
            .outerjoin(TaskAssignment, TaskAssignment.task_id == Task.id)
            .where(Task.tenant_id == t, Task.end_date >= today)
            .where(or_(TaskAssignment.user_id == second.id, Task.assignee_id == second.id))
            .order_by(Task.end_date)
        ).first()
    # Les deux options de la 0.4.3 montrées dans ces démos
    tenant.shown_modules = sorted({*(tenant.shown_modules or []), "absence_import", "skills"})
    skills = [Skill(tenant_id=t, name=n, domain=d) for n, d in SKILLS]
    session.add_all(skills)
    session.flush()
    links = [(first, skills[0], 3), (first, skills[2], None), (second, skills[1], 2)]
    if second is not first:
        links.append((second, skills[0], 2))
    for who, skill, level in links:
        session.add(PersonSkill(tenant_id=t, user_id=who.id, skill_id=skill.id, level=level))
    # La tâche demande des réseaux ; son projet passe aux temps validés
    if shared is not None:
        shared.skill_id = skills[0].id
        project = session.get(Project, shared.project_id)
        if project is not None:
            project.time_required = True
            project.time_validation = True
    # Une absence reprise du SIRH : les dates seules, avec son identifiant externe
    start = today + timedelta(days=35)
    session.add(
        Absence(
            tenant_id=t,
            user_id=(absent or second).id,
            start_date=start,
            end_date=start + timedelta(days=4),
            source="sirh",
            external_id="sirh:CONGE-114",
        )
    )
    session.flush()
    return True


def seed_commune_skills(session: Session, tenant: Tenant | None, today: date) -> bool:
    """La Commune : la tâche en cours de « Connexion unique et annuaire », conduite par Aurélie
    Martin ; Camille Dubois a la seconde série de compétences et l'absence importée."""
    if tenant is None:
        return False
    names = {
        u.name: u
        for u in session.scalars(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.tenant_id == tenant.id)
        )
    }
    aurelie, camille = names.get("Aurélie Martin"), names.get("Camille Dubois")
    if aurelie is None or camille is None:
        return False
    task = session.scalars(
        _current(tenant.id, today)
        .join(Project, Project.id == Task.project_id)
        .where(Project.name == "Connexion unique et annuaire")
        .order_by(Task.end_date)
    ).first()
    return seed_skills(session, tenant, today, [aurelie, camille], task=task, absent=camille)
