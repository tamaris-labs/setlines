"""Troisième démonstration : ETI fictive de services et d'ingénierie multi-sites (lot PC, rc.20).

Orvane Ingénierie : une direction générale, deux filiales (Orvane Industrie, Orvane Conseil &
Numérique), une business unit dans chacune. Des projets clients avec chiffre d'affaires et marge,
de la R&D, de la transformation interne ; des temps passés facturables valorisés au taux de
chaque équipe. Six profils : direction générale, PMO, directrice de BU, chef de projet,
consultante, client invité. Tous les noms sont inventés ; aucune entreprise réelle.
Les dates partent de la date du jour : le jeu reste vraisemblable à chaque remise à zéro.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AccountType,
    Company,
    CompanyKind,
    DailyRate,
    Dependency,
    Membership,
    Method,
    MilestoneKind,
    OrgUnit,
    Portfolio,
    Project,
    ProjectKind,
    ProjectType,
    Role,
    RoleAssignment,
    Scope,
    Task,
    TaskKind,
    Team,
    TeamMember,
    Tenant,
    TimeEntry,
    User,
    Weather,
)
from app.organisation.modules import PRESETS
from app.planning.schedule import sync_project

NAME = "Orvane Ingénierie (démonstration)"
DOMAIN = "entreprise.demo.setline.fr"
CLIENT_COMPANY = "Hydris Énergie"

# Entités : clé, nom, nature, parent
UNITS = [
    ("dg", "Direction générale", None, None),
    ("ind", "Orvane Industrie", "subsidiary", None),
    ("num", "Orvane Conseil & Numérique", "subsidiary", None),
    ("ene", "BU Énergie et procédés", "business_unit", "ind"),
    ("tra", "BU Transformation numérique", "business_unit", "num"),
]
OVERRUN_PROJECT = "Refonte du SI logistique"
# Équipes : nom, entité, taux journalier (€)
TEAMS = [
    ("Ingénierie procédés", "ene", 680),
    ("Bureau d'études", "ind", 590),
    ("Conseil numérique", "tra", 750),
    ("Développement", "num", 620),
]

# courriel, nom, fonction, type de compte, (portée, clé, rôle) ou None, équipe
PEOPLE = [
    (
        "nathalie.perrin",
        "Nathalie Perrin",
        "Directrice générale",
        AccountType.member,
        ("tenant", None, Role.admin),
        None,
    ),
    (
        "olivier.marchand",
        "Olivier Marchand",
        "Directeur du PMO",
        AccountType.member,
        ("tenant", None, Role.pilot),
        None,
    ),
    # Dirigeant lecteur de toute l'organisation (0.5.2, audit du 24/11, E2) : il lit tout,
    # montants compris, suit le comité au téléphone et demande un point, sans rien modifier
    (
        "bertrand.roche",
        "Bertrand Roche",
        "Directeur administratif et financier",
        AccountType.member,
        ("tenant", None, Role.reader),
        None,
    ),
    (
        "leila.mansouri",
        "Leïla Mansouri",
        "Directrice de la BU Énergie et procédés",
        AccountType.member,
        ("unit", "ene", Role.pilot),
        None,
    ),
    (
        "julien.faure",
        "Julien Faure",
        "Chef de projet",
        AccountType.member,
        None,
        "Ingénierie procédés",
    ),
    (
        "emma.girard",
        "Emma Girard",
        "Consultante",
        AccountType.member,
        None,
        "Conseil numérique",
    ),
    (
        "pierre.lemaire",
        "Pierre Lemaire",
        "Responsable des achats, Hydris Énergie",
        AccountType.guest,
        None,
        None,
    ),
]

# Retour sur investissement (rc.21.1) : projet, gain financier, par an (€), durée (ans),
# fonctionnement après le projet par an (€) : maintenance, licences
ROI_EXAMPLES = [
    (
        "Déploiement de l'ERP groupe",
        "Ancien ERP et ressaisies supprimés",
        180_000,
        6,
        35_000,
        55_000,
    ),
    (
        "Offre de maintenance prédictive",
        "Marge de l'offre de maintenance",
        90_000,
        5,
        30_000,
        10_000,
    ),
]

# Projet : nom, portefeuille, méthode, météo, budget (k€), début, fin (jours), chef de projet,
# client, (CA prévu, CA réalisé, marge prévue, marge réalisée) en k€, tâches, jalon
# Tâche : nom, équipe, début, fin, avancement ; jalon : nom, jour, contractuel
PROJECTS = [
    (
        "Unité de méthanisation",
        "clients-ind",
        Method.waterfall,
        Weather.swell,
        420,
        -120,
        150,
        "Julien Faure",
        CLIENT_COMPANY,
        (680, 310, 136, 42),
        [
            # Enchaînées fin-début (P2) : liens, chemin critique et écart à la référence montrés
            ("Avant-projet", "Ingénierie procédés", -120, -70, 100),
            ("Études d'exécution", "Bureau d'études", -68, -10, 90),
            ("Suivi de fabrication", "Ingénierie procédés", -8, 90, 35),
            ("Mise en service", "Ingénierie procédés", 95, 140, 0),
        ],
        ("Procès-verbal de recette", 150, True),
    ),
    (
        "Audit énergétique d'un site industriel",
        "clients-ind",
        Method.waterfall,
        Weather.calm,
        85,
        -40,
        40,
        "Julien Faure",
        "Laiterie des Combes",
        (120, 70, 30, 19),
        [
            ("Campagne de mesures", "Ingénierie procédés", -40, -10, 100),
            ("Analyse et scénarios", "Bureau d'études", -12, 25, 55),
            ("Restitution au client", "Ingénierie procédés", 28, 40, 0),
        ],
        ("Remise du rapport", 40, True),
    ),
    (
        "Refonte du SI logistique",
        "clients-num",
        Method.waterfall,
        Weather.rough,
        260,
        -90,
        120,
        "Julien Faure",
        "Transports Valmont",
        (
            390,
            160,
            78,
            14,
        ),  # marge en baisse (9 % contre 20 % prévu), pas négative (audit 0.1.18, P25)
        [
            ("Cadrage et ateliers", "Conseil numérique", -90, -55, 100),
            ("Développement", "Développement", -50, 60, 40),
            ("Recette client", "Conseil numérique", 65, 105, 0),
        ],
        ("Mise en production", 120, True),
    ),
    (
        "Portail client B2B",
        "clients-num",
        Method.scrum,
        Weather.calm,
        140,
        -60,
        90,
        "Julien Faure",
        "Groupe Céleste Distribution",
        (210, 95, 52, 27),
        [
            ("Parcours de commande", "Développement", -60, 10, 70),
            ("Espace documentaire", "Développement", 5, 60, 10),
            ("Accompagnement des utilisateurs", "Conseil numérique", 50, 90, 0),
        ],
        None,
    ),
    (
        "Jumeau numérique des procédés",
        "rd",
        Method.waterfall,
        Weather.swell,
        300,
        -150,
        210,
        "Leïla Mansouri",
        None,
        None,
        [
            ("État de l'art", "Ingénierie procédés", -150, -110, 100),
            ("Prototype", "Développement", -100, 40, 60),
            ("Essais sur site pilote", "Ingénierie procédés", 45, 160, 0),
        ],
        ("Décision : industrialiser", 170, False),
    ),
    (
        "Offre de maintenance prédictive",
        "rd",
        Method.waterfall,
        Weather.calm,
        120,
        15,
        200,
        "Olivier Marchand",
        None,
        None,
        [
            ("Étude de marché", "Conseil numérique", 15, 60, 0),
            ("Démonstrateur", "Développement", 60, 170, 0),
        ],
        ("Lancement commercial", 200, False),
    ),
    (
        "Déploiement de l'ERP groupe",
        "interne",
        Method.waterfall,
        Weather.swell,
        520,
        -200,
        180,
        "Olivier Marchand",
        None,
        None,
        [
            ("Choix de l'éditeur", "Conseil numérique", -200, -140, 100),
            ("Paramétrage finance et achats", "Développement", -130, 20, 75),
            ("Bascule des deux filiales", "Développement", 30, 150, 0),
            ("Formation des équipes", "Conseil numérique", 100, 180, 0),
        ],
        ("Bascule de l'ERP", 150, False),
    ),
    (
        "Certification ISO 9001 des filiales",
        "interne",
        Method.kanban,
        Weather.calm,
        60,
        -30,
        150,
        "Olivier Marchand",
        None,
        None,
        [
            ("Cartographie des processus", "Bureau d'études", -30, 30, 50),
            ("Audit à blanc", "Bureau d'études", 90, 120, 0),
        ],
        ("Audit de certification", 150, True),
    ),
]
# Commanditaires (0.1.2, #164) : la direction générale pour les projets internes, la directrice
# de la BU pour ses projets clients. Les autres n'en ont pas : leur pilote en répond.
SPONSORS = {
    "Déploiement de l'ERP groupe": "Nathalie Perrin",
    "Certification ISO 9001 des filiales": "Nathalie Perrin",
    "Offre de maintenance prédictive": "Nathalie Perrin",
    "Unité de méthanisation": "Leïla Mansouri",
    "Audit énergétique d'un site industriel": "Leïla Mansouri",
}
# Portefeuilles : clé, nom, entité
PORTFOLIOS = [
    ("clients-ind", "Projets clients — Énergie et procédés {year}", "ene"),
    ("clients-num", "Projets clients — Transformation numérique {year}", "tra"),
    ("rd", "R&D et innovation {year}", "dg"),
    ("interne", "Transformation interne {year}", "dg"),
]
TYPES = {"clients-ind": "Projet client", "clients-num": "Projet client", "rd": "R&D"}

PROJECT_ICONS = {
    "Unité de méthanisation": "recycle",
    "Audit énergétique d'un site industriel": "bolt",
    "Refonte du SI logistique": "truck",
    "Portail client B2B": "world",
    "Jumeau numérique des procédés": "microscope",
    "Offre de maintenance prédictive": "tool",
    "Déploiement de l'ERP groupe": "database",
    "Certification ISO 9001 des filiales": "certificate",
}
UNIT_ICONS = {
    "Direction générale": "building",
    "Orvane Industrie": "tool",
    "Orvane Conseil & Numérique": "device-desktop",
}


def emails() -> set[str]:
    """Adresses de la graine : seules proposées comme profils à la connexion."""
    from demo.seed_company_en import DOMAIN as EN_DOMAIN

    return {f"{p[0]}@{d}".lower() for p in PEOPLE for d in (DOMAIN, EN_DOMAIN)}


#: Projet de la démo qui montre liens, chemin critique et écart à la référence (audit 0.1.18, P2)
LINKED_PROJECT = "Unité de méthanisation"
#: Retard de la fabrication sur la référence posée au lancement, en jours
LINKED_SLIP = 10


def _linked_plan(session: Session, project: Project, today: date) -> None:
    """Tâches enchaînées fin-début jusqu'au procès-verbal, et référence posée au lancement : la
    fabrication a glissé de `LINKED_SLIP` jours, la mise en service et la recette avec elle. Le
    Gantt montre le chemin critique et la barre de référence ; la fiche, l'écart et son motif."""
    from datetime import UTC, datetime

    from app.projects.lifecycle import reference_of

    ordered = sorted(project.tasks, key=lambda x: x.sort_order or 0)
    for before, after in zip(ordered, ordered[1:], strict=False):
        session.add(
            Dependency(
                tenant_id=project.tenant_id,
                project_id=project.id,
                predecessor_id=before.id,
                successor_id=after.id,
            )
        )
    ref = reference_of(project)
    shift = timedelta(days=LINKED_SLIP)
    for task in ordered:
        entry = ref["tasks"].get(str(task.id))
        if entry and task.name != "Avant-projet" and task.name != "Études d'exécution":
            # La fin de la fabrication, et tout ce qui la suit, était prévue plus tôt
            if task.name == "Suivi de fabrication":
                entry["end"] = (task.end_date - shift).isoformat()
            else:
                entry["start"] = (task.start_date - shift).isoformat()
                entry["end"] = (task.end_date - shift).isoformat()
    for milestone in project.milestones:
        when = milestone.due_date or milestone.start_date
        ref["milestones"][str(milestone.id)]["date"] = (when - shift).isoformat()
    ref["end_date"] = (project.end_date - shift).isoformat()
    project.reference = ref
    project.launched_at = datetime.now(UTC) - timedelta(days=(today - project.start_date).days)
    session.flush()


def seed_company_demo(
    session: Session,
    today: date | None = None,
    domain: str = DOMAIN,
    tenant: Tenant | None = None,
    en: bool = False,
) -> Tenant | None:
    """Crée la démonstration de l'ETI si elle n'existe pas. Avec une organisation et un autre
    domaine, sert aussi de jeu d'exemple « entreprise » à l'essai d'un prospect
    (app/organisation/sample_data.py) : l'organisation passe alors au secteur privé."""
    today = today or date.today()
    name = NAME
    if en:
        # Jumeau anglais (lot PE, rc.20) : même graine, textes traduits à la fin
        from demo.seed_company_en import DOMAIN as EN_DOMAIN
        from demo.seed_company_en import NAME as EN_NAME

        name, domain = EN_NAME, EN_DOMAIN if domain == DOMAIN else domain
    if tenant is None:
        if session.scalar(select(Tenant).where(Tenant.name == name)) is not None:
            return None
        tenant = Tenant(name=name, is_demo=True, hidden_modules=sorted(PRESETS["portefeuille"]))
        session.add(tenant)
    tenant.sector, tenant.currency = "private", tenant.currency or "EUR"
    tenant.plan_name = tenant.plan_name or "Plan stratégique"
    tenant.plan_start = tenant.plan_start or date(today.year, 1, 1)
    tenant.plan_end = tenant.plan_end or date(today.year + 2, 12, 31)
    session.flush()
    t = tenant.id

    units: dict[str, OrgUnit] = {}
    for key, name, kind, parent in UNITS:
        unit = OrgUnit(tenant_id=t, name=name, kind=kind)
        unit.parent_id = units[parent].id if parent else None
        session.add(unit)
        session.flush()
        units[key] = unit
    portfolios = {}
    for key, name, unit in PORTFOLIOS:
        portfolios[key] = Portfolio(
            tenant_id=t,
            org_unit_id=units[unit].id,
            name=name.format(year=today.year),
            fiscal_year=today.year,
        )
    types = {name: ProjectType(tenant_id=t, name=name) for name in set(TYPES.values())}
    types["Transformation"] = ProjectType(tenant_id=t, name="Transformation")
    teams = {
        name: Team(tenant_id=t, org_unit_id=units[unit].id, name=name) for name, unit, _ in TEAMS
    }
    client = Company(tenant_id=t, kind=CompanyKind.partner, name=CLIENT_COMPANY)
    session.add_all([*portfolios.values(), *types.values(), *teams.values(), client])
    session.flush()
    for name, _, amount in TEAMS:
        session.add(
            DailyRate(
                tenant_id=t,
                team_id=teams[name].id,
                amount=amount,
                valid_from=date(today.year, 1, 1),
                updated_by="Olivier Marchand",
            )
        )

    users: dict[str, User] = {}
    for login, name, title, account, grant, team in PEOPLE:
        email = f"{login}@{domain}"
        user = session.scalar(select(User).where(User.email == email))
        if user is None:
            # Langue posée sur les comptes de la démonstration anglaise (P28, audit PMO A11)
            user = User(email=email, name=name, title=title, language="en" if en else None)
            session.add(user)
            session.flush()
        users[name] = user
        session.add(
            Membership(
                tenant_id=t,
                user_id=user.id,
                account_type=account,
                company_id=client.id if account == AccountType.guest else None,
                expires_on=today + timedelta(days=365) if account != AccountType.member else None,
            )
        )
        if grant:
            scope, key, role = grant
            session.add(
                RoleAssignment(
                    tenant_id=t,
                    user_id=user.id,
                    scope=Scope.tenant if scope == "tenant" else Scope.org_unit,
                    scope_id=None if scope == "tenant" else units[key].id,
                    role=role,
                )
            )
        if team:
            session.add(TeamMember(team_id=teams[team].id, user_id=user.id))
    # Retour du 12 novembre : aucune équipe à « 0 membre » chargée à 26 %. Sans nouveau profil
    # sur la page de connexion, le chef de projet et la consultante renforcent une seconde équipe.
    for name, team in (("Julien Faure", "Bureau d'études"), ("Emma Girard", "Développement")):
        session.add(TeamMember(team_id=teams[team].id, user_id=users[name].id))
    session.flush()

    d = lambda n: today + timedelta(days=n)  # noqa: E731
    running: list[tuple[Project, Task, str]] = []
    for rank, row in enumerate(PROJECTS, start=1):
        name, pf, method, weather, budget, start, end, manager, client_name, money, tasks, mil = row
        kind = types.get(TYPES.get(pf, "Transformation"), types["Transformation"])
        project = Project(
            tenant_id=t,
            portfolio_id=portfolios[pf].id,
            type_id=kind.id,
            kind=ProjectKind.project,
            method=method,
            rank=rank,
            name=name,
            manager=manager,
            weather=weather,
            progress=0,
            budget_planned=budget * 1000,
            budget_committed=round(budget * 1000 * 0.55, 2),
            start_date=d(start),
            end_date=d(end),
            client_name=client_name,
            contract_ref=f"CT-{today.year}-{rank:03d}" if client_name else None,
        )
        if money:
            rp, ra, mp, ma = money
            project.revenue_planned, project.revenue_actual = rp * 1000, ra * 1000
            project.margin_planned, project.margin_actual = mp * 1000, ma * 1000
        if name == OVERRUN_PROJECT:
            # Marge calculée (0.5.0, lot 6) : CA − achats − temps valorisés ; jours vendus
            project.margin_mode, project.sold_days = "computed", 120
        if SPONSORS.get(name) in users:
            project.sponsor_id = users[SPONSORS[name]].id
        session.add(project)
        session.flush()
        # Les équipes qui y travaillent y contribuent ; le chef de projet en est responsable
        for team_name in {task[1] for task in tasks}:
            session.add(
                RoleAssignment(
                    tenant_id=t,
                    team_id=teams[team_name].id,
                    scope=Scope.project,
                    scope_id=project.id,
                    role=Role.contributor,
                )
            )
        if manager == "Julien Faure":
            session.add(
                RoleAssignment(
                    tenant_id=t,
                    user_id=users[manager].id,
                    scope=Scope.project,
                    scope_id=project.id,
                    role=Role.manager,
                )
            )
        if client_name == CLIENT_COMPANY:
            session.add(
                RoleAssignment(
                    tenant_id=t,
                    user_id=users["Pierre Lemaire"].id,
                    scope=Scope.project,
                    scope_id=project.id,
                    role=Role.reader,
                )
            )
        for order, (task_name, team, s, e, progress) in enumerate(tasks):
            task = Task(
                tenant_id=t,
                project_id=project.id,
                kind=TaskKind.task,
                name=task_name,
                start_date=d(s),
                end_date=d(e),
                progress=progress,
                team_id=teams[team].id,
                sort_order=order,
            )
            session.add(task)
            session.flush()
            if 0 < progress < 100 and s < 0:
                running.append((project, task, team))
                # Le conseil épaule le développement du SI logistique : ses temps passés
                # dépassent l'estimé, le récit de la page Entreprises (audit privé, C28)
                if project.name == OVERRUN_PROJECT and team == "Développement":
                    running.append((project, task, "Conseil numérique"))
        if mil:
            m_name, m_day, contractual = mil
            session.add(
                Task(
                    tenant_id=t,
                    project_id=project.id,
                    kind=TaskKind.milestone,
                    name=m_name,
                    start_date=d(m_day),
                    end_date=d(m_day),
                    milestone_kind=MilestoneKind.contractual
                    if contractual
                    else MilestoneKind.internal,
                    due_date=d(m_day) if contractual else None,
                    sort_order=len(tasks),
                )
            )
        session.flush()
        session.refresh(project)
        sync_project(project)
        if name == LINKED_PROJECT:
            _linked_plan(session, project, today)

    # Trois semaines de temps : facturables sur les projets clients
    who = {"Ingénierie procédés": "Julien Faure", "Conseil numérique": "Emma Girard"}
    for back in range(1, 22):
        day = today - timedelta(days=back)
        if day.weekday() >= 5:
            continue
        for team_name, person in who.items():
            mine = [(p, task) for p, task, team in running if team == team_name]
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
                    billable=bool(project.client_name),
                )
            )
    session.flush()
    # Un estimé sur chaque tâche en cours : large d'ordinaire, dépassé sur le SI logistique
    spent: dict[uuid.UUID, float] = {}
    for entry in session.scalars(select(TimeEntry).where(TimeEntry.tenant_id == t)):
        spent[entry.task_id] = spent.get(entry.task_id, 0) + entry.half_days / 2
    for project, task, _team in running:
        days = spent.get(task.id, 0)
        task.effort = (
            round(days * 0.8, 1) if project.name == OVERRUN_PROJECT else max(5, days * 2.5)
        )
    session.flush()
    # Le Portail client B2B en Scrum : sprints, backlog, livraisons (0.1.3, #272)
    from demo.seed_company_agile import seed_portal_scrum

    seed_portal_scrum(session, t, today, users)
    # Retour sur investissement complet (rc.21.1, lot SH) : VAN et TRI activés pour l'entreprise,
    # un gain financier et un coût de fonctionnement sur deux projets internes
    from app.models import Benefit

    tenant.roi_npv = True
    by_name = {p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == t))}
    for name, label, annual, years, maintenance, licences in ROI_EXAMPLES:
        project = by_name.get(name)
        if project is None:
            continue
        project.running_maintenance, project.running_licences = maintenance, licences
        session.add(
            Benefit(
                tenant_id=t,
                project_id=project.id,
                label=label,
                nature="financial",
                unit="€/an",
                annual_value=annual,
                value_years=years,
            )
        )
    session.flush()
    # Risques, demandes, séances, budget et achats, météos récentes, plan (audit rc.24, B-05)
    from demo.seed_company_extra import enrich

    enrich(session, t, today, users)
    # Programme « Autonomie numérique » (#389) : après le plan de référence, avec son équipe
    from demo.seed_company_autonomy import seed_company_autonomy

    seed_company_autonomy(session, t, today, users)
    # Programme « Services en ligne » à l'échelle (0.6.6)
    from demo.seed_company_scale import seed_company_scale

    seed_company_scale(session, t, today, users)
    from demo.seed import fill_icons

    fill_icons(session, t, Project, PROJECT_ICONS)
    fill_icons(session, t, OrgUnit, UNIT_ICONS)
    # Comité, décision à rendre et retour sur investissement chiffré (0.2.1, D3)
    from demo.seed_company_showcase import seed_company_showcase

    seed_company_showcase(session, tenant, en=en)
    if en:
        from demo.seed_company_en import translate_tenant

        translate_tenant(session, tenant.id)
    return tenant


def load_dataset(session: Session, tenant: Tenant, domain: str) -> None:
    """Jeu d'exemple « Entreprise » d'un essai (app/organisation/sample_data.py)."""
    seed_company_demo(session, domain=domain, tenant=tenant)
