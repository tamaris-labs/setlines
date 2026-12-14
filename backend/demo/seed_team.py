"""Deuxième démonstration : un petit service numérique, en mode Équipe (lot W, 29 octobre).

Quatre personnes, six projets typiques d'une DSI, des tâches au planning et au Kanban, quelques
semaines de temps passés valorisés au taux de chaque équipe, deux demandes simples. Les dates
partent de la date du jour : le jeu reste vraisemblable à chaque remise à zéro.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AccountType,
    Company,
    CompanyKind,
    DailyRate,
    Membership,
    Method,
    MilestoneKind,
    OrgUnit,
    Portfolio,
    Project,
    ProjectKind,
    ProjectType,
    Request,
    RequestStatus,
    Role,
    RoleAssignment,
    Scope,
    Task,
    TaskKind,
    Team,
    TeamMember,
    Tenant,
    TimeEntry,
    Urgency,
    User,
    Weather,
)
from app.organisation.modules import PRESETS
from app.planning.schedule import sync_project

NAME = "Service numérique (démonstration)"
DOMAIN = "numerique.demo.setline.fr"
VENDOR = "Atlantic Infogérance"

# courriel, nom, fonction, type de compte, rôle sur l'organisation, équipe
PEOPLE = [
    (
        "claire.morel",
        "Claire Morel",
        "Cheffe du service numérique",
        AccountType.member,
        Role.admin,
        None,
    ),
    (
        "hugo.lambert",
        "Hugo Lambert",
        "Technicien systèmes et réseaux",
        AccountType.member,
        None,
        "Systèmes et réseaux",
    ),
    (
        "ines.roche",
        "Inès Roche",
        "Technicienne applications",
        AccountType.member,
        None,
        "Applications",
    ),
    (
        "sebastien.vidal",
        "Sébastien Vidal",
        "Technicien, Atlantic Infogérance",
        AccountType.vendor,
        None,
        None,
    ),
]
TEAMS = {"Systèmes et réseaux": 420, "Applications": 460}  # taux journaliers (€)

# Projet : méthode, météo, budget (k€), début (jours), fin (jours), tâches
# Tâche : nom, équipe, début, fin, avancement, prestataire ; jalon : nom, jour, protégé
PROJECTS = [
    (
        "Renouvellement du parc (80 postes)",
        Method.kanban,
        Weather.calm,
        96,
        -60,
        70,
        [
            ("Inventaire et choix des modèles", "Systèmes et réseaux", -60, -40, 100, False),
            ("Préparation des masters", "Systèmes et réseaux", -35, -5, 80, False),
            ("Déploiement par site", "Systèmes et réseaux", -10, 50, 25, False),
            ("Recyclage des anciens postes", "Systèmes et réseaux", 40, 70, 0, False),
        ],
        ("Fin du déploiement", 60, False),
    ),
    (
        "Migration de la messagerie",
        Method.waterfall,
        Weather.swell,
        38,
        -90,
        45,
        [
            ("Analyse de l'existant", "Applications", -90, -60, 100, False),
            ("Pilote avec le service RH", "Applications", -40, 5, 70, False),
            ("Bascule de tous les agents", "Applications", 10, 40, 0, False),
        ],
        ("Bascule de la messagerie", 40, True),
    ),
    (
        "Wi-Fi des sites",
        Method.waterfall,
        Weather.calm,
        54,
        -30,
        90,
        [
            ("Audit radio des sites", "Systèmes et réseaux", -30, -10, 100, False),
            ("Pose des bornes", None, -5, 60, 30, True),
            ("Recette et réglages", "Systèmes et réseaux", 60, 85, 0, False),
        ],
        ("Mise en service", 90, False),
    ),
    (
        "Sauvegardes externalisées",
        Method.waterfall,
        Weather.rough,
        22,
        -50,
        20,
        [
            ("Choix de l'offre", "Systèmes et réseaux", -50, -35, 100, False),
            ("Mise en place", "Systèmes et réseaux", -30, 10, 45, False),
            ("Test de restauration", "Systèmes et réseaux", 10, 20, 0, False),
        ],
        ("Plan de reprise validé", 20, True),
    ),
    (
        "Téléphonie IP",
        Method.waterfall,
        Weather.calm,
        60,
        10,
        150,
        [
            ("Cadrage du besoin", "Applications", -15, 20, 40, False),
            ("Consultation des opérateurs", "Applications", 25, 70, 0, False),
        ],
        None,
    ),
    (
        "Mise en conformité cybersécurité",
        Method.kanban,
        Weather.swell,
        30,
        -45,
        120,
        [
            ("Diagnostic", "Systèmes et réseaux", -45, -20, 100, False),
            ("Plan d'actions", "Applications", -15, 30, 40, False),
            ("Sensibilisation des agents", "Applications", 15, 100, 10, False),
        ],
        None,
    ),
]

# Icônes (lot DD) : noms Tabler de frontend/src/lib/icons.ts
PROJECT_ICONS = {
    "Renouvellement du parc (80 postes)": "device-desktop",
    "Migration de la messagerie": "mail",
    "Wi-Fi des sites": "wifi",
    "Sauvegardes externalisées": "cloud",
    "Téléphonie IP": "phone",
    "Mise en conformité cybersécurité": "shield-lock",
}
UNIT_ICONS = {"Service numérique": "device-desktop"}

REQUESTS = [
    (
        "Écran pour la salle du conseil",
        "Inès Roche",
        Urgency.normal,
        RequestStatus.review,
        "Projeter les présentations sans adaptateur ; l'actuel est en panne une séance sur deux.",
    ),
    (
        "Imprimante couleur au service RH",
        "Hugo Lambert",
        Urgency.low,
        RequestStatus.submitted,
        "Les affiches de recrutement partent aujourd'hui chez un imprimeur.",
    ),
]


def seed_team_demo(
    session: Session,
    today: date | None = None,
    name: str = NAME,
    domain: str = DOMAIN,
    is_demo: bool = True,
    tenant: Tenant | None = None,
) -> Tenant | None:
    """Crée la démonstration « Service numérique » si elle n'existe pas. Avec une organisation et
    un autre domaine, sert aussi de jeu d'exemple à l'essai d'un prospect
    (app/organisation/sample_data.py)."""
    today = today or date.today()
    if tenant is None:
        if session.scalar(select(Tenant).where(Tenant.name == name)) is not None:
            return None
        tenant = Tenant(name=name, is_demo=is_demo, hidden_modules=sorted(PRESETS["equipe"]))
        session.add(tenant)
        session.flush()
    t = tenant.id
    unit = OrgUnit(tenant_id=t, name="Service numérique")
    portfolio = Portfolio(
        tenant_id=t, org_unit_id=None, name=f"Numérique {today.year}", fiscal_year=today.year
    )
    kind = ProjectType(tenant_id=t, name="Infrastructure")
    session.add_all([unit, kind])
    session.flush()
    portfolio.org_unit_id = unit.id
    session.add(portfolio)
    teams = {name: Team(tenant_id=t, org_unit_id=unit.id, name=name) for name in TEAMS}
    session.add_all(teams.values())
    company = Company(tenant_id=t, kind=CompanyKind.supplier, name=VENDOR)
    session.add(company)
    session.flush()
    for name, amount in TEAMS.items():
        session.add(
            DailyRate(
                tenant_id=t,
                team_id=teams[name].id,
                amount=amount,
                valid_from=date(today.year, 1, 1),
                updated_by="Claire Morel",
            )
        )

    users = {}
    for login, name, title, account, role, team in PEOPLE:
        email = f"{login}@{domain}"
        user = session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, name=name, title=title)
            session.add(user)
            session.flush()
        users[name] = user
        session.add(
            Membership(
                tenant_id=t,
                user_id=user.id,
                account_type=account,
                company_id=company.id if account == AccountType.vendor else None,
                expires_on=today + timedelta(days=365) if account != AccountType.member else None,
            )
        )
        if role:
            session.add(RoleAssignment(tenant_id=t, user_id=user.id, scope=Scope.tenant, role=role))
        if team:
            session.add(TeamMember(team_id=teams[team].id, user_id=user.id))
    session.flush()

    d = lambda n: today + timedelta(days=n)  # noqa: E731
    entries = []
    for rank, (name, method, weather, budget, start, end, tasks, milestone) in enumerate(
        PROJECTS, start=1
    ):
        project = Project(
            tenant_id=t,
            portfolio_id=portfolio.id,
            type_id=kind.id,
            kind=ProjectKind.project,
            method=method,
            rank=rank,
            name=name,
            manager="Claire Morel",
            weather=weather,
            progress=0,
            budget_planned=budget * 1000,
            budget_committed=round(budget * 1000 * 0.6, 2),
            start_date=d(start),
            end_date=d(end),
        )
        session.add(project)
        session.flush()
        # Les équipes contribuent à tous les projets du service ; le prestataire à celui du Wi-Fi
        for team in teams.values():
            session.add(
                RoleAssignment(
                    tenant_id=t,
                    team_id=team.id,
                    scope=Scope.project,
                    scope_id=project.id,
                    role=Role.contributor,
                )
            )
        if any(vendor for *_, vendor in tasks):
            session.add(
                RoleAssignment(
                    tenant_id=t,
                    user_id=users["Sébastien Vidal"].id,
                    scope=Scope.project,
                    scope_id=project.id,
                    role=Role.contributor,
                )
            )
        for order, (task_name, team, s, e, progress, vendor) in enumerate(tasks):
            task = Task(
                tenant_id=t,
                project_id=project.id,
                kind=TaskKind.task,
                name=task_name,
                start_date=d(s),
                end_date=d(e),
                progress=progress,
                team_id=teams[team].id if team else None,
                company_id=company.id if vendor else None,
                vendor=vendor,
                sort_order=order,
            )
            session.add(task)
            session.flush()
            if 0 < progress < 100 and s < 0:
                entries.append((project, task, team))
        if milestone:
            m_name, m_day, protected = milestone
            session.add(
                Task(
                    tenant_id=t,
                    project_id=project.id,
                    kind=TaskKind.milestone,
                    name=m_name,
                    start_date=d(m_day),
                    end_date=d(m_day),
                    milestone_kind=MilestoneKind.contractual
                    if protected
                    else MilestoneKind.internal,
                    due_date=d(m_day) if protected else None,
                    sort_order=len(tasks),
                )
            )
        session.flush()
        session.refresh(project)
        sync_project(project)

    # Trois semaines de temps passés sur les tâches en cours, à la demi-journée
    who = {"Systèmes et réseaux": "Hugo Lambert", "Applications": "Inès Roche"}
    for back in range(1, 22):
        day = today - timedelta(days=back)
        if day.weekday() >= 5:
            continue
        for team_name, person in who.items():
            mine = [(p, task) for p, task, team in entries if team == team_name]
            if not mine:
                continue
            project, task = mine[back % len(mine)]
            session.add(
                TimeEntry(
                    tenant_id=t,
                    project_id=project.id,
                    task_id=task.id,
                    user_id=users[person].id,
                    person_name=person,
                    team_id=teams[team_name].id,
                    day=day,
                    half_days=2 if back % 3 else 1,
                )
            )
    for number, (title, who_name, urgency, state, need) in enumerate(REQUESTS, start=1):
        requester = users.get(who_name)
        session.add(
            Request(
                tenant_id=t,
                number=number,
                title=title,
                need=need,
                requester_id=requester.id if requester else None,
                requester_name=who_name,
                org_unit_id=unit.id,
                portfolio_id=portfolio.id,
                urgency=urgency,
                status=state,
            )
        )
    session.flush()
    _icons(session, tenant)
    _lead_tasks(session, tenant, today)
    _assignees(session, tenant)
    _devteam(session, tenant, domain, today)
    from demo.seed_gains import add_gains

    add_gains(session, tenant, today)
    return tenant


def _devteam(session: Session, tenant: Tenant, domain: str, today: date) -> None:
    """Lien avec le dépôt de code (0.3.1, N29) : un Gitea interne fictif relié à la migration de la
    messagerie, avec ce qu'une lecture y trouverait ; et, dans la démonstration seulement, une
    session de formation d'exemple. Aucun appel réseau."""
    from demo.seed_devteam import seed_code_link, seed_training

    seed_code_link(
        session,
        tenant,
        "Migration de la messagerie",
        kind="gitea",
        name="migration-messagerie",
        url="https://git.numerique.example/numerique/migration-messagerie",
        today=today,
        refs=[
            (
                "Pilote avec le service RH",
                "commit",
                "a41f09c7d2e8",
                "Script d'export des boîtes RH ({ref})",
                None,
                12,
            ),
            (
                "Pilote avec le service RH",
                "merge_request",
                "#14",
                "Correspondance des listes de diffusion ({ref})",
                "merged",
                9,
            ),
            (
                "Pilote avec le service RH",
                "issue",
                "#17",
                "Agendas partagés non migrés ({ref})",
                "open",
                4,
            ),
            (
                "Bascule de tous les agents",
                "issue",
                "#21",
                "Plan de bascule par vagues ({ref})",
                "open",
                2,
            ),
            (
                "Analyse de l'existant",
                "commit",
                "7be32d50c1a9",
                "Inventaire des boîtes et des alias ({ref})",
                None,
                60,
            ),
        ],
    )
    if tenant.is_demo:
        seed_training(
            session, tenant, domain, "Prise en main (exemple)", {"contributor": 2, "manager": 1}
        )


#: Tâches que la cheffe du service mène elle-même (1.1.1) : sans elles, son tableau de bord montrait
#: un pli « Ma semaine, temps passés » vide (retour du propriétaire, 13/12)
LEAD = "Claire Morel"
LEAD_TASKS = ("Cadrage du besoin", "Plan d'actions")


def _lead_tasks(session: Session, tenant: Tenant, today: date) -> int:
    """Confie à Claire Morel deux tâches en cours, avec deux semaines de temps passés, aujourd'hui
    compris (un lundi, la semaine en cours en a déjà). Une démonstration en place les reçoit au
    redémarrage, une seule fois : rien n'est fait si une tâche lui est déjà confiée."""
    t = tenant.id
    members = select(Membership.user_id).where(Membership.tenant_id == t)
    lead = session.scalar(select(User).where(User.id.in_(members), User.name == LEAD))
    if lead is None or session.scalar(
        select(Task.id).where(Task.tenant_id == t, Task.assignee_id == lead.id).limit(1)
    ):
        return 0
    tasks = session.scalars(
        select(Task).where(Task.tenant_id == t, Task.name.in_(LEAD_TASKS)).order_by(Task.name)
    ).all()
    for task in tasks:
        task.assignee_id, task.owner = lead.id, lead.name
    days = [d for d in (today - timedelta(days=n) for n in range(14)) if d.weekday() < 5]
    for rank, day in enumerate(days):
        if not tasks:
            break
        task = tasks[rank % len(tasks)]
        if session.scalar(
            select(TimeEntry.id).where(
                TimeEntry.task_id == task.id, TimeEntry.user_id == lead.id, TimeEntry.day == day
            )
        ):
            continue
        session.add(
            TimeEntry(
                tenant_id=t,
                project_id=task.project_id,
                task_id=task.id,
                user_id=lead.id,
                person_name=lead.name,
                team_id=task.team_id,
                day=day,
                half_days=1,
            )
        )
    session.flush()
    return len(tasks)


#: Qui tient les cartes de chaque équipe (0.2.1, D4) : « qui fait quoi » et « Mes cartes »
HOLDERS = {"Systèmes et réseaux": "Hugo Lambert", "Applications": "Inès Roche"}


def _assignees(session: Session, tenant: Tenant) -> int:
    """Chaque tâche d'une équipe est confiée à son technicien, l'équipe restant inscrite. Une
    tâche déjà confiée n'est pas touchée."""
    t = tenant.id
    teams = {
        team.id: team.name for team in session.scalars(select(Team).where(Team.tenant_id == t))
    }
    members = select(Membership.user_id).where(Membership.tenant_id == t)
    users = {u.name: u for u in session.scalars(select(User).where(User.id.in_(members)))}
    count = 0
    for task in session.scalars(
        select(Task).where(
            Task.tenant_id == t, Task.team_id.is_not(None), Task.assignee_id.is_(None)
        )
    ):
        user = users.get(HOLDERS.get(teams.get(task.team_id, ""), ""))
        if user is not None:
            task.assignee_id, task.owner = user.id, user.name
            count += 1
    session.flush()
    return count


def _icons(session: Session, tenant: Tenant) -> int:
    from demo.seed import fill_icons

    return fill_icons(session, tenant.id, Project, PROJECT_ICONS) + fill_icons(
        session, tenant.id, OrgUnit, UNIT_ICONS
    )


def seed_team_icons(session: Session, name: str = NAME) -> None:
    """Icônes de la démonstration « Service numérique » déjà en place (lot DD) : n'écrase
    jamais une icône déjà choisie."""
    tenant = session.scalar(select(Tenant).where(Tenant.name == name))
    # Une démonstration en place reçoit aussi les personnes des cartes (0.2.1, D4)
    # et, depuis la 1.1.1, les tâches et les temps de Claire Morel
    if tenant is not None and (
        _icons(session, tenant)
        + _lead_tasks(session, tenant, date.today())
        + _assignees(session, tenant)
    ):
        session.commit()


def load_dataset(session: Session, tenant: Tenant, domain: str) -> None:
    """Jeu d'exemple « Service numérique » d'un essai (app/organisation/sample_data.py)."""
    seed_team_demo(session, name=tenant.name, domain=domain, tenant=tenant)
    from demo.seed_governance import add_governance

    add_governance(session, tenant)  # séances, décisions, actions et risques (0.3.4)
    from demo.seed_planning import add_links_and_actuals

    add_links_and_actuals(session, tenant)  # liens DD et FF (0.4.0)
