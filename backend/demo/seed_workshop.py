"""Quatrième démonstration : un artisan du bâtiment, secteur privé, taille Équipe (0.1.14).

Trois personnes, trois chantiers au planning et un Kanban des demandes des clients. C'est la
petite équipe du privé, qu'aucun jeu ne montrait : le « Service numérique » est du secteur
public, « Orvane » est en taille Portefeuille. Les dates partent de la date du jour.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AccountType,
    Dependency,
    Membership,
    Method,
    MilestoneKind,
    Portfolio,
    Project,
    ProjectKind,
    Role,
    RoleAssignment,
    Scope,
    Task,
    TaskKind,
    Tenant,
    User,
    Weather,
    WeatherReport,
)
from app.organisation.modules import PRESETS
from app.planning.schedule import sync_project

NAME = "Atelier Morel (démonstration)"
DOMAIN = "atelier.demo.setline.fr"

# courriel, nom, fonction, rôle sur l'organisation
PEOPLE = [
    ("camille.morel", "Camille Morel", "Gérante", Role.admin),
    ("lucas.perret", "Lucas Perret", "Chef de chantier", None),
    ("nadia.benali", "Nadia Benali", "Électricienne", None),
]
MANAGER = "Camille Morel"

# Projet : méthode, météo, budget (k€), tâches, jalon
# Tâche : nom, personne, début (jours), fin (jours), avancement ; jalon : nom, jour, protégé
PROJECTS = [
    (
        "Rénovation de la boutique Lemaire",
        Method.waterfall,
        Weather.calm,
        42,
        [
            ("Préparer : relevés, devis, commandes", "Camille Morel", -20, -6, 100),
            ("Réaliser : cloisons, électricité, sols", "Lucas Perret", -5, 30, 35),
            ("Clôturer : finitions et levée des réserves", "Lucas Perret", 31, 45, 0),
        ],
        ("Ouverture de la boutique", 50, True),
    ),
    (
        "Cuisine Durand",
        Method.waterfall,
        Weather.swell,
        18,
        [
            ("Relevé des cotes", "Lucas Perret", -25, -24, 100),
            ("Devis et commande", "Camille Morel", -23, -12, 100),
            ("Dépose de l'ancienne cuisine", "Lucas Perret", -8, -6, 100),
            ("Plomberie et électricité", "Nadia Benali", -5, 3, 60),
            ("Pose des meubles", "Lucas Perret", 4, 12, 0),
            ("Plan de travail", "Lucas Perret", 13, 15, 0),
            ("Finitions", "Nadia Benali", 16, 19, 0),
        ],
        ("Réception avec le client", 20, True),
    ),
    (
        "Salle de bains Leroux",
        Method.waterfall,
        Weather.rough,
        9,
        [
            ("Métré et devis", "Camille Morel", -30, -22, 100),
            ("Dépose et plomberie", "Nadia Benali", -15, -2, 70),
            ("Carrelage et faïence", "Lucas Perret", -1, 9, 0),
        ],
        ("Réception avec le client", 6, True),
    ),
    (
        "Interventions chez les clients",
        Method.kanban,
        Weather.calm,
        0,
        [
            ("Volets du cabinet Petit", "Lucas Perret", 2, 9, 0),
            ("Devis véranda Garnier", "Camille Morel", -3, 4, 40),
            ("Prise défectueuse, boulangerie Roux", "Nadia Benali", -6, -4, 100),
            ("Porte de garage Martin", "Lucas Perret", 5, 12, 0),
        ],
        None,
    ),
]

# Dernière météo déclarée (il y a n jours) : sans elle, la fiche montre la météo du projet et
# « Sans nouvelles, aucune météo déclarée » à la fois (retour du 15 novembre 2026)
NEWS = {
    "Rénovation de la boutique Lemaire": (3, "Cloisons montées, électricité en cours."),
    "Cuisine Durand": (2, "Meubles livrés avec une semaine de retard ; pose décalée."),
    "Salle de bains Leroux": (1, "Faïence en rupture chez le fournisseur : réception menacée."),
    "Interventions chez les clients": (4, "Quatre interventions en cours, rien en attente."),
}

#: Le Kanban des petites interventions, distinct de l'écran « Demandes » (0.2.1, E3)
KANBAN, OLD_KANBAN = "Interventions chez les clients", "Demandes des clients"

PROJECT_ICONS = {
    "Rénovation de la boutique Lemaire": "shopping-cart",
    "Cuisine Durand": "hammer",
    "Salle de bains Leroux": "droplet",
    "Interventions chez les clients": "message",
}


def emails() -> set[str]:
    """Adresses des profils proposés à la connexion."""
    return {f"{p[0]}@{DOMAIN}".lower() for p in PEOPLE}


def seed_workshop_demo(session: Session, today: date | None = None) -> Tenant | None:
    """Crée la démonstration « Atelier Morel » si elle n'existe pas."""
    today = today or date.today()
    if session.scalar(select(Tenant).where(Tenant.name == NAME)) is not None:
        return None
    tenant = Tenant(
        name=NAME, is_demo=True, sector="private", hidden_modules=sorted(PRESETS["equipe"])
    )
    session.add(tenant)
    session.flush()
    _fill(session, tenant, DOMAIN, today)
    return tenant


def load_dataset(session: Session, tenant: Tenant, domain: str) -> None:
    """Jeu d'exemple « Artisan » d'un essai (app/organisation/sample_data.py) : l'organisation
    passe au privé."""
    tenant.sector = "private"
    _fill(session, tenant, domain, date.today())


def _fill(session: Session, tenant: Tenant, domain: str, today: date) -> None:
    t = tenant.id
    portfolio = Portfolio(tenant_id=t, name="Projets de l'atelier", fiscal_year=today.year)
    session.add(portfolio)

    users = {}
    for login, name, title, role in PEOPLE:
        email = f"{login}@{domain}"
        user = session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, name=name, title=title)
            session.add(user)
            session.flush()
        users[name] = user
        session.add(Membership(tenant_id=t, user_id=user.id, account_type=AccountType.member))
        if role:
            session.add(RoleAssignment(tenant_id=t, user_id=user.id, scope=Scope.tenant, role=role))
    session.flush()

    d = lambda n: today + timedelta(days=n)  # noqa: E731
    for rank, (name, method, weather, budget, tasks, milestone) in enumerate(PROJECTS, start=1):
        project = Project(
            tenant_id=t,
            portfolio_id=portfolio.id,
            kind=ProjectKind.project,
            method=method,
            rank=rank,
            name=name,
            manager=MANAGER,
            weather=weather,
            progress=0,
            budget_planned=budget * 1000,
            budget_committed=round(budget * 1000 * 0.5, 2),
            start_date=d(min(s for _, _, s, _, _ in tasks)),
            end_date=d(max([e for _, _, _, e, _ in tasks] + ([milestone[1]] if milestone else []))),
        )
        session.add(project)
        session.flush()
        ago, comment = NEWS[name]
        project.launched_at = datetime.now(UTC) - timedelta(days=30)
        session.add(
            WeatherReport(
                tenant_id=t,
                project_id=project.id,
                weather=weather,
                comment=comment,
                author=MANAGER,
                created_at=datetime.now(UTC) - timedelta(days=ago),
            )
        )
        # Chacun contribue à tous les chantiers de l'atelier
        for person in users.values():
            if person.name != MANAGER:
                session.add(
                    RoleAssignment(
                        tenant_id=t,
                        user_id=person.id,
                        scope=Scope.project,
                        scope_id=project.id,
                        role=Role.contributor,
                    )
                )
        for order, (task_name, who, s, e, progress) in enumerate(tasks):
            session.add(
                Task(
                    tenant_id=t,
                    project_id=project.id,
                    kind=TaskKind.task,
                    name=task_name,
                    start_date=d(s),
                    end_date=d(e),
                    progress=progress,
                    done=progress == 100,
                    owner=who,
                    assignee_id=users[who].id,
                    sort_order=order,
                )
            )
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
    session.flush()
    seed_workshop_icons(session, tenant)
    seed_workshop_links(session, tenant)


def seed_workshop_links(session: Session, tenant: Tenant | None = None) -> int:
    """Les étapes d'un chantier se suivent (0.2.1, D2) : chaque tâche attend la précédente, et
    le jalon la dernière quand elle finit avant lui (la salle de bains garde sa réception
    menacée). Une démonstration en place les reçoit au redémarrage ; un chantier qui a déjà des
    liens n'est pas touché."""
    tenant = tenant or session.scalar(select(Tenant).where(Tenant.name == NAME))
    if tenant is None:
        return 0
    # Le Kanban portait le nom de l'écran « Demandes » (0.2.1, E3) : une démo en place le renomme
    old = session.scalar(
        select(Project).where(Project.tenant_id == tenant.id, Project.name == OLD_KANBAN)
    )
    if old is not None:
        old.name = KANBAN
    count = 0
    for name, method, *_ in PROJECTS:
        if method != Method.waterfall:
            continue
        project = session.scalar(
            select(Project).where(Project.tenant_id == tenant.id, Project.name == name)
        )
        if (
            project is None
            or session.scalars(
                select(Dependency).where(Dependency.project_id == project.id)
            ).first()
        ):
            continue
        steps = session.scalars(
            select(Task).where(Task.project_id == project.id).order_by(Task.sort_order)
        ).all()
        for before, after in zip(steps, steps[1:], strict=False):
            if after.kind == TaskKind.milestone and before.end_date > after.start_date:
                continue
            session.add(
                Dependency(
                    tenant_id=tenant.id,
                    project_id=project.id,
                    predecessor_id=before.id,
                    successor_id=after.id,
                )
            )
            count += 1
    session.flush()
    return count


def seed_workshop_icons(session: Session, tenant: Tenant | None = None) -> None:
    """Icônes des chantiers : n'écrase jamais une icône déjà choisie."""
    from demo.seed import fill_icons

    tenant = tenant or session.scalar(select(Tenant).where(Tenant.name == NAME))
    if tenant is not None:
        fill_icons(session, tenant.id, Project, PROJECT_ICONS)
