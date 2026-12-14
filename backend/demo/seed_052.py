"""Démonstration de la 0.5.2 (comités et décision) : à part, pour qu'une démonstration en place
les reçoive. À la Commune, un comité ouvert ce jour avec une décision saisie en séance et des
projets en cours notés (l'un deux fois, pour lire l'évolution) ; en entreprise, un scénario
d'arbitrage qui remplace un projet par une demande. Chaque ajout ne se fait qu'une fois."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    Committee,
    Decision,
    Project,
    ProjectKind,
    RequestCriterion,
    Task,
    Tenant,
    User,
)
from app.requests.models import ProjectScore

COMMITTEE = "Revue des projets du numérique"
COMMITTEE_PROJECTS = ["Messagerie et agendas", "Portail citoyen", "Renouvellement des postes"]
DECIDED = (
    "Portail citoyen",
    "Ouverture du paiement en ligne avancée au 1er mars ; le prestataire confirme le lot 2 "
    "sous quinze jours.",
)
# Notes par critère, dans l'ordre des critères : (projet, [(il y a n jours, notes)]). Un
# programme ne se note pas (il se lit par ses projets) : c'est un de ses projets qui l'est (0.5.3)
SCORES = [
    ("Messagerie et agendas", [(62, [4, 4, 3, 4, 2]), (6, [4, 3, 3, 3, 2])]),
    ("Portail citoyen", [(20, [5, 3, 4, 3, 3])]),
    ("Renouvellement des postes", [(15, [3, 4, 3, 4, 4])]),
    ("Sauvegardes et plan de reprise", [(30, [3, 5, 4, 5, 2])]),
]


def seed_commune_052(session: Session, tenant: Tenant, author: User | None) -> None:
    t = tenant.id
    projects = {p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == t))}
    name = author.name if author else "Sophie Garnier"
    titles = set(session.scalars(select(Committee.title).where(Committee.tenant_id == t)))
    ids = [projects[n].id for n in COMMITTEE_PROJECTS if n in projects]
    if COMMITTEE not in titles and ids:
        committee = Committee(
            tenant_id=t,
            title=COMMITTEE,
            held_on=date.today(),
            location="Hôtel de ville, salle du conseil",
            project_ids=[str(i) for i in ids],
            author=name,
            user_id=author.id if author else None,
        )
        session.add(committee)
        session.flush()
        project = projects.get(DECIDED[0])
        if project is not None:
            # Saisie en séance : au registre aussitôt, datée du jour de la saisie
            session.add(
                Decision(
                    tenant_id=t,
                    project_id=project.id,
                    committee_id=committee.id,
                    text=DECIDED[1],
                    decided_on=date.today(),
                    author=name,
                )
            )
    # Démo en place (0.5.3) : la note posée par erreur sur un programme lui est retirée, et son
    # projet reçoit la sienne ci-dessous
    programmes = [p.id for p in projects.values() if p.kind == ProjectKind.program]
    session.execute(
        delete(ProjectScore).where(
            ProjectScore.tenant_id == t, ProjectScore.project_id.in_(programmes)
        )
    )
    scored = set(
        session.scalars(select(ProjectScore.project_id).where(ProjectScore.tenant_id == t))
    )
    criteria = list(
        session.scalars(
            select(RequestCriterion)
            .where(RequestCriterion.tenant_id == t, RequestCriterion.active.is_(True))
            .order_by(RequestCriterion.sort_order, RequestCriterion.name)
        )
    )
    if not criteria:
        return
    for project_name, notations in SCORES:
        project = projects.get(project_name)
        if project is None or project.id in scored or project.kind == ProjectKind.program:
            continue
        for ago, values in notations:
            moment = datetime.now(UTC) - timedelta(days=ago)
            for c, value in zip(criteria, values, strict=False):
                session.add(
                    ProjectScore(
                        tenant_id=t,
                        project_id=project.id,
                        criterion_id=c.id,
                        criterion_name=c.name,
                        weight=c.weight,
                        value=value,
                        scored_on=moment.date(),
                        user_id=author.id if author else None,
                        author=name,
                        created_at=moment,
                    )
                )
    session.flush()


# Entreprise : le projet remplacé, la demande qui prend sa place (français, anglais)
REPLACED = "Jumeau numérique des procédés"
REPLACING = ("Gestion des contrats de maintenance", "Maintenance contract management")
SCENARIO = ("Remplacer le jumeau numérique", "Replace the digital twin")
NOTE = (
    "Le jumeau numérique est arrêté dans ce scénario ; la gestion des contrats de maintenance "
    "prend sa place, à son rang, sur la capacité libérée.",
    "The digital twin is stopped in this scenario; maintenance contract management takes its "
    "place, at its rank, on the capacity freed.",
)


def seed_company_052(session: Session, tenant: Tenant, en: bool, author: User | None) -> None:
    from app.models import SavedScenario
    from app.schemas import PeakExtra, PeakScenario
    from demo.seed_company_en import EN

    i = 1 if en else 0
    t = tenant.id
    if session.scalar(
        select(SavedScenario).where(SavedScenario.tenant_id == t, SavedScenario.name == SCENARIO[i])
    ):
        return
    project = session.scalar(
        select(Project).where(
            Project.tenant_id == t, Project.name.in_([REPLACED, EN.get(REPLACED, REPLACED)])
        )
    )
    if project is None:
        return
    team_id = session.scalar(
        select(Task.team_id).where(Task.project_id == project.id, Task.team_id.is_not(None))
    )
    if team_id is None:
        return
    extra = PeakExtra(
        key="remplacer-1",
        name=REPLACING[i],
        team_id=team_id,
        days_per_month=15,
        months=6,
        rank=project.rank or 1,
        budget=120_000,
        replaces=project.id,
    )
    session.add(
        SavedScenario(
            tenant_id=t,
            name=SCENARIO[i],
            note=NOTE[i],
            content=PeakScenario(extras=[extra]).model_dump(mode="json"),
            author=author.name if author else None,
            user_id=author.id if author else None,
        )
    )
    session.flush()
