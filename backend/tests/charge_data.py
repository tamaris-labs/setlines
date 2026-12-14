"""Jeu de charge : des projets fictifs ajoutés à l'organisation de démonstration.

Déterministe (graine fixe) : les tests de performance de la rc.18 et le script
`scripts/mesure_charge.py` en partent. Variété voulue : programmes et sous-projets, plannings
détaillés ou charge globale, jalons protégés, risques, visibilités ouvertes, restreintes et
confidentielles, journal et météo datés, rôles projet par projet.
"""

from __future__ import annotations

import random
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AccountType,
    ActivityLog,
    Dependency,
    LoadProfile,
    Membership,
    Method,
    MilestoneKind,
    Portfolio,
    Project,
    ProjectDependency,
    ProjectKind,
    ProjectStatus,
    ProjectTheme,
    ProjectType,
    Risk,
    Role,
    RoleAssignment,
    Scope,
    Task,
    TaskKind,
    Team,
    TeamMember,
    Tenant,
    Theme,
    User,
    Visibility,
    Weather,
    WeatherReport,
)

#: Personnes de la démonstration qui reçoivent des rôles sur les projets ajoutés
MANAGERS = ("Julie Bernard", "Antoine Pagès")
CONTRIBUTORS = ("Thomas Roux", "Léa Fabre")


def add_projects(session: Session, tenant: Tenant, count: int, seed: int = 18) -> int:
    """Ajoute `count` projets de premier niveau (dont des programmes à sous-projets)."""
    rnd = random.Random(seed)
    t = tenant.id
    today = date.today()
    portfolios = list(
        session.scalars(select(Portfolio).where(Portfolio.tenant_id == t).order_by(Portfolio.name))
    )
    types = list(
        session.scalars(select(ProjectType).where(ProjectType.tenant_id == t).order_by("name"))
    )
    themes = list(session.scalars(select(Theme).where(Theme.tenant_id == t).order_by(Theme.name)))
    teams = list(session.scalars(select(Team).where(Team.tenant_id == t).order_by(Team.name)))
    users = {u.name: u for u in session.scalars(select(User))}
    rank0 = 1000
    created = 0

    def project(name: str, parent: Project | None, rank: int | None) -> Project:
        start = today + timedelta(days=rnd.randint(-300, 120))
        end = start + timedelta(days=rnd.randint(60, 600))
        budget = rnd.randint(10, 900) * 1000
        progress = rnd.randint(0, 100)
        visibility = rnd.choices(
            [Visibility.open, Visibility.restricted, Visibility.confidential], [6, 3, 1]
        )[0]
        p = Project(
            tenant_id=t,
            portfolio_id=None if parent else rnd.choice(portfolios).id,
            parent_id=parent.id if parent else None,
            type_id=rnd.choice(types).id if types else None,
            kind=ProjectKind.subproject if parent else ProjectKind.project,
            method=rnd.choice([Method.waterfall, Method.kanban, Method.waterfall]),
            status=rnd.choices(
                [ProjectStatus.active, ProjectStatus.suspended, ProjectStatus.done], [8, 1, 1]
            )[0],
            rank=rank,
            name=name,
            objective=f"Objectif de {name}",
            manager=rnd.choice(MANAGERS),
            weather=rnd.choice(list(Weather)),
            progress=progress,
            budget_planned=budget,
            budget_committed=round(budget * progress / 100, 2),
            budget_spent=round(budget * progress / 200, 2),
            start_date=start,
            end_date=end,
            visibility=visibility,
        )
        session.add(p)
        session.flush()
        for i, theme in enumerate(rnd.sample(themes, k=min(len(themes), rnd.randint(0, 2)))):
            session.add(ProjectTheme(project_id=p.id, theme_id=theme.id, is_primary=i == 0))
        if rnd.random() < 0.6:  # planning détaillé
            for i in range(rnd.randint(4, 12)):
                s = start + timedelta(days=rnd.randint(0, 200))
                session.add(
                    Task(
                        tenant_id=t,
                        project_id=p.id,
                        kind=TaskKind.task,
                        name=f"Tâche {i}",
                        start_date=s,
                        end_date=s + timedelta(days=rnd.randint(1, 40)),
                        progress=rnd.choice([0, 20, 50, 100]),
                        effort=rnd.choice([None, 3.0, 8.5]),
                        team_id=rnd.choice(teams).id if teams and rnd.random() < 0.7 else None,
                        sort_order=i,
                    )
                )
        elif teams:  # charge globale par équipe et par mois
            team = rnd.choice(teams)
            for m in range(rnd.randint(2, 6)):
                month = date(today.year, today.month, 1)
                year, mon = divmod(month.month - 1 + m - 2, 12)
                session.add(
                    LoadProfile(
                        tenant_id=t,
                        project_id=p.id,
                        team_id=team.id,
                        month=date(month.year + year, mon + 1, 1),
                        days=float(rnd.randint(2, 20)),
                    )
                )
        for i in range(rnd.randint(0, 3)):  # jalons, protégés ou non
            due = today + timedelta(days=rnd.randint(-30, 200))
            session.add(
                Task(
                    tenant_id=t,
                    project_id=p.id,
                    kind=TaskKind.milestone,
                    name=f"Jalon {i}",
                    start_date=due + timedelta(days=rnd.randint(-20, 20)),
                    end_date=due,
                    done=rnd.random() < 0.2,
                    milestone_kind=rnd.choice(list(MilestoneKind)),
                    due_date=due,
                    sort_order=100 + i,
                )
            )
        for i in range(rnd.randint(0, 4)):
            session.add(
                Risk(
                    tenant_id=t,
                    project_id=p.id,
                    label=f"Risque {i} de {name}",
                    probability=rnd.randint(1, 4),
                    impact=rnd.randint(1, 4),
                    closed=rnd.random() < 0.2,
                    due_date=today + timedelta(days=rnd.randint(-10, 90)),
                )
            )
        moment = datetime.now(UTC) - timedelta(days=rnd.randint(0, 90))
        if rnd.random() < 0.7:
            session.add(
                ActivityLog(
                    tenant_id=t,
                    project_id=p.id,
                    action="update",
                    summary="Mise à jour",
                    before={},
                    after={},
                    author="Charge",
                    created_at=moment,
                )
            )
        if rnd.random() < 0.5:
            session.add(
                WeatherReport(
                    tenant_id=t,
                    project_id=p.id,
                    weather=p.weather,
                    author="Charge",
                    created_at=moment - timedelta(days=rnd.randint(0, 30)),
                )
            )
        # Rôles projet par projet : responsables et contributeurs de la démonstration
        if rnd.random() < 0.3:
            who = users.get(rnd.choice(MANAGERS + CONTRIBUTORS))
            if who is not None:
                role = Role.manager if who.name in MANAGERS else Role.contributor
                session.add(
                    RoleAssignment(
                        tenant_id=t, user_id=who.id, scope=Scope.project, scope_id=p.id, role=role
                    )
                )
        return p

    for i in range(count):
        if rnd.random() < 0.15:  # programme et ses sous-projets
            top = project(f"Programme de charge {i:03d}", None, rank0 + i)
            top.kind = ProjectKind.program
            for j in range(rnd.randint(2, 4)):
                project(f"Sous-projet {i:03d}.{j}", top, None)
        else:
            project(f"Projet de charge {i:03d}", None, rank0 + i if rnd.random() < 0.8 else None)
        created += 1
    session.flush()
    return created


#: Jeu à grande échelle de la 0.4.1 (Gantt à grande échelle, plan § 4, lot 1)
SCALE_PROJECTS = 50
SCALE_TASKS = 5000
SCALE_PEOPLE = 300
#: Le gros Gantt du jeu : 1 000 tâches liées en 20 chaînes (mesure de la saisie, #383)
BIG_PLAN = "Gantt de charge 1000"


def add_people(session: Session, tenant: Tenant, count: int, seed: int = 41) -> list[User]:
    """`count` personnes de l'organisation, membres d'équipes existantes."""
    rnd = random.Random(seed)
    teams = list(
        session.scalars(select(Team).where(Team.tenant_id == tenant.id).order_by(Team.name))
    )
    people = []
    for i in range(count):
        user = User(email=f"charge{i:03d}@charge.invalid", name=f"Personne de charge {i:03d}")
        session.add(user)
        session.flush()
        session.add(
            Membership(tenant_id=tenant.id, user_id=user.id, account_type=AccountType.member)
        )
        if teams:
            session.add(TeamMember(team_id=rnd.choice(teams).id, user_id=user.id))
        people.append(user)
    session.flush()
    return people


def add_linked_plan(
    session: Session,
    tenant: Tenant,
    project: Project,
    tasks: int,
    chains: int,
    rnd: random.Random,
    people: list[User] | None = None,
) -> list[Task]:
    """Un planning de `tasks` tâches en `chains` chaînes fin-début, une phase par chaîne, quelques
    jalons en fin de chaîne. Renvoie les tâches dans l'ordre de création."""
    t = tenant.id
    made: list[Task] = []
    per = max(1, tasks // chains)
    order = 0
    for c in range(chains):
        day = project.start_date + timedelta(days=rnd.randint(0, 20))
        phase = Task(
            tenant_id=t,
            project_id=project.id,
            kind=TaskKind.phase,
            name=f"Phase {c + 1}",
            start_date=day,
            end_date=day,
            sort_order=order,
        )
        session.add(phase)
        session.flush()
        order += 1
        previous = None
        count = per if c < chains - 1 else tasks - per * (chains - 1)
        for k in range(count):
            length = rnd.randint(1, 8)
            last = k == count - 1 and rnd.random() < 0.5
            task = Task(
                tenant_id=t,
                project_id=project.id,
                parent_id=phase.id,
                kind=TaskKind.milestone if last else TaskKind.task,
                name=f"Jalon {c + 1}" if last else f"Tâche {c + 1}.{k + 1}",
                start_date=day,
                end_date=day if last else day + timedelta(days=length - 1),
                progress=rnd.choice([0, 0, 20, 50, 100]),
                team_id=None,
                assignee_id=rnd.choice(people).id if people and rnd.random() < 0.4 else None,
                sort_order=order,
            )
            order += 1
            session.add(task)
            session.flush()
            if previous is not None:
                session.add(
                    Dependency(
                        tenant_id=t,
                        project_id=project.id,
                        predecessor_id=previous.id,
                        successor_id=task.id,
                        lag_days=0,
                        link_type="FS",
                    )
                )
            previous = task
            made.append(task)
            day = day + timedelta(days=length + rnd.randint(0, 2))
    session.flush()
    return made


def add_scale(session: Session, tenant: Tenant, seed: int = 41) -> Project:
    """Jeu de la 0.4.1 : 300 personnes, 50 projets, 5 000 tâches liées, dont un Gantt de 1 000
    tâches ; quelques dépendances entre projets. Renvoie le gros Gantt. Idempotent : ne refait
    rien si le gros Gantt existe déjà."""
    from app.core.holidays import work_calendar
    from app.planning.schedule import propagate, sync_project

    existing = session.scalar(
        select(Project).where(Project.tenant_id == tenant.id, Project.name == BIG_PLAN)
    )
    if existing is not None:
        return existing
    rnd = random.Random(seed)
    people = add_people(session, tenant, SCALE_PEOPLE, seed)
    portfolios = list(
        session.scalars(
            select(Portfolio).where(Portfolio.tenant_id == tenant.id).order_by(Portfolio.name)
        )
    )
    today = date.today()
    users = {u.name: u for u in session.scalars(select(User))}
    projects: list[Project] = []
    remaining = SCALE_TASKS - 1000
    for i in range(SCALE_PROJECTS):
        big = i == 0
        start = today + timedelta(days=rnd.randint(-200, 60))
        p = Project(
            tenant_id=tenant.id,
            portfolio_id=rnd.choice(portfolios).id if portfolios else None,
            kind=ProjectKind.project,
            method=Method.waterfall,
            status=ProjectStatus.active,
            name=BIG_PLAN if big else f"Projet d'échelle {i:02d}",
            objective="Mesure de charge",
            manager=rnd.choice(MANAGERS),
            weather=rnd.choice(list(Weather)),
            progress=0,
            budget_planned=rnd.randint(50, 900) * 1000,
            start_date=start,
            end_date=start + timedelta(days=300),
            visibility=rnd.choices(
                [Visibility.open, Visibility.restricted, Visibility.confidential], [7, 2, 1]
            )[0]
            if not big
            else Visibility.open,
        )
        session.add(p)
        session.flush()
        if big:
            count, chains = 1000, 20
        else:
            left = SCALE_PROJECTS - i
            count = remaining // left
            chains = rnd.randint(3, 8)
        remaining -= 0 if big else count
        tasks = add_linked_plan(session, tenant, p, count, chains, rnd, people)
        deps = session.scalars(select(Dependency).where(Dependency.project_id == p.id)).all()
        session.refresh(p)
        propagate(list(p.tasks), deps, work_calendar(tenant))
        sync_project(p)
        for name in MANAGERS[:1] + CONTRIBUTORS[:1]:
            who = users.get(name)
            if who is not None and rnd.random() < 0.5:
                role = Role.manager if name in MANAGERS else Role.contributor
                session.add(
                    RoleAssignment(
                        tenant_id=tenant.id,
                        user_id=who.id,
                        scope=Scope.project,
                        scope_id=p.id,
                        role=role,
                    )
                )
        del tasks
        projects.append(p)
    # Dépendances entre projets, fin → début : une dizaine de paires
    for k in range(1, 11):
        a, b = projects[k], projects[k + 10]
        session.add(
            ProjectDependency(
                tenant_id=tenant.id, predecessor_id=a.id, successor_id=b.id, created_by="Charge"
            )
        )
    session.flush()
    return projects[0]
