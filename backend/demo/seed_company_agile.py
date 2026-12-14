"""Projet Scrum de la démonstration « entreprise » (0.1.3, #272) : le Portail client B2B.

Un projet client mené en Scrum, à côté des projets en cycle en V et en Kanban : amorçage, trois
sprints clos (leur vélocité), un sprint en cours, un sprint à venir ; un backlog en épics avec ses
livraisons au planning, des tâches sur la story en cours et une rétrospective. Comme pour le
Portail citoyen de la commune (`seed.seed_agile`), un projet Scrum n'a pas de phases : la charge
de ses tâches devient un profil mensuel par équipe, puis les tâches laissent place aux jalons.
Tout est relatif à la date du jour ; le jeu anglais passe par la traduction commune.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Epic,
    LoadProfile,
    MilestoneKind,
    Project,
    RetroItem,
    Sprint,
    SprintKind,
    SprintStatus,
    Story,
    StoryEvent,
    StoryStatus,
    Task,
    TaskKind,
    User,
    WorkItem,
)

PROJECT = "Portail client B2B"

# (nom, début, fin en jours depuis aujourd'hui, objectif)
SPRINTS = [
    ("Sprint 1", -46, -33, "Catalogue et première commande"),
    ("Sprint 2", -32, -19, "Commande récurrente et validation par l'acheteur"),
    ("Sprint 3", -18, -5, "Suivi des livraisons"),
    ("Sprint 4", -4, 9, "Espace documentaire et ouverture aux premiers clients"),
    ("Sprint 5", 10, 23, "Comptes et droits des clients"),
]
KICKOFF = (
    "Amorçage",
    -60,
    -47,
    "Ateliers avec les acheteurs de Céleste Distribution, maquettes du parcours de commande, "
    "socle technique et intégration à l'ERP du client.",
)

# Épic → (mots qui y rattachent une story, livraison visée)
EPICS = {
    "Commande en ligne": (("catalogue", "article", "commande", "panier"), "ouverture"),
    "Suivi des livraisons": (("livraison", "expédition", "transporteur"), "ouverture"),
    "Espace documentaire": (("facture", "fiches techniques", "certificats"), "ouverture"),
    "Comptes et droits": (("acheteurs", "connexion", "plafond"), "service"),
}
# (titre, points, sprint 1 à 5 (0 = backlog), statut)
BACKLOG = [
    ("Consulter le catalogue avec les prix du contrat", 5, 1, "done"),
    ("Rechercher un article par référence", 3, 1, "done"),
    ("Passer une première commande depuis le panier", 8, 1, "done"),
    ("Recevoir la confirmation de commande par courriel", 2, 1, "done"),
    ("Enregistrer une commande récurrente", 5, 2, "done"),
    ("Valider une commande au-delà du plafond de l'acheteur", 8, 2, "done"),
    ("Importer une commande depuis un fichier", 5, 2, "done"),
    ("Suivre l'état de ma livraison", 5, 3, "done"),
    ("Être prévenu d'un retard d'expédition", 3, 3, "done"),
    ("Lien de suivi du transporteur", 3, 3, "done"),
    ("Signaler un écart à la livraison", 5, 3, "done"),
    ("Télécharger mes factures", 5, 4, "done"),
    ("Consulter les fiches techniques des produits", 3, 4, "doing"),
    ("Retrouver les certificats de conformité d'un lot", 5, 4, "doing"),
    ("Recommander depuis une commande passée", 3, 4, "todo"),
    ("Gérer les acheteurs de mon entreprise", 8, 5, "todo"),
    ("Fixer un plafond de commande par acheteur", 5, 5, "todo"),
    ("Connexion unique avec l'annuaire du client", 8, 0, "todo"),
    ("Exporter mes achats de l'année", 3, 0, "todo"),
    ("Version mobile du suivi des livraisons", None, 0, "todo"),
]
# Tâches de la story en cours : (titre, sous-tâche de la précédente, statut)
WORK_ITEMS = {
    "Retrouver les certificats de conformité d'un lot": [
        ("Lire les certificats dans la GED du client", 0, "done"),
        ("Rattacher chaque certificat à son numéro de lot", 0, "doing"),
        ("Cas d'un lot sans certificat", 1, "todo"),
        ("Recette avec un acheteur de Céleste Distribution", 0, "todo"),
    ],
}
RETRO = [
    ("keep", "La démonstration au client en fin de sprint", "Julien Faure", 2),
    ("keep", "Les acheteurs présents à l'affinage du backlog", "Emma Girard", 1),
    ("stop", "Les demandes du client ajoutées en cours de sprint", "Julien Faure", 2),
    ("start", "Tester l'intégration à l'ERP du client à chaque story", "Emma Girard", 1),
    ("action", "Ajouter le contrôle de l’ERP à la définition du fini", "Julien Faure", 2),
    (
        "action",
        "Réserver une demi-journée d’affinage avec les acheteurs avant chaque sprint",
        "Emma Girard",
        1,
    ),
]


def _at(day: date, hour: int = 0) -> datetime:
    return datetime.combine(day, datetime.min.time(), UTC) + timedelta(hours=hour)


def seed_portal_scrum(session: Session, t: uuid.UUID, today: date, users: dict[str, User]) -> None:
    """Passe le Portail client B2B en Scrum : sprints, backlog, livraisons, rétrospective."""
    from app.agile.agile import default_definitions
    from app.arbitrage.arbitrage import add_months, month_start, task_profile
    from app.planning.schedule import remove_task

    project = session.scalar(select(Project).where(Project.tenant_id == t, Project.name == PROJECT))
    if project is None:
        return
    d = lambda n: today + timedelta(days=n)  # noqa: E731
    defs = default_definitions()
    project.agile = defs
    dor = [c["id"] for c in defs["dor"]]
    dod = [c["id"] for c in defs["dod"]]

    # La charge prévue des tâches devient le profil mensuel des équipes (vue Arbitrage)
    base = month_start(today)
    for team_id, months in task_profile(project, base, today, 0).items():
        for k, days_ in enumerate(months):
            if days_:
                session.add(
                    LoadProfile(
                        tenant_id=t,
                        project_id=project.id,
                        team_id=uuid.UUID(team_id),
                        month=add_months(base, k),
                        days=round(days_, 1),
                    )
                )
    for item in sorted(project.tasks, key=lambda x: x.parent_id is None):
        if item in project.tasks:
            remove_task(project, item)
    session.flush()

    name, a, b, notes = KICKOFF
    session.add(
        Sprint(
            tenant_id=t,
            project_id=project.id,
            kind=SprintKind.kickoff,
            name=name,
            notes=notes,
            start_date=d(a),
            end_date=d(b),
            status=SprintStatus.closed,
        )
    )
    sprints = []
    for name, a, b, goal in SPRINTS:
        status = (
            SprintStatus.closed
            if b < 0
            else SprintStatus.active
            if a <= 0
            else SprintStatus.planned
        )
        sprints.append(
            Sprint(
                tenant_id=t,
                project_id=project.id,
                kind=SprintKind.sprint,
                name=name,
                goal=goal,
                start_date=d(a),
                end_date=d(b),
                status=status,
            )
        )
    session.add_all(sprints)
    session.flush()

    releases = {}
    for i, (key, label, day, kind) in enumerate(
        (
            ("demo", "Démonstration au client", sprints[1].end_date, MilestoneKind.internal),
            (
                "ouverture",
                "Ouverture aux premiers clients",
                sprints[3].end_date,
                MilestoneKind.internal,
            ),
            (
                "service",
                "Mise en service du portail",
                project.end_date or d(90),
                MilestoneKind.contractual,
            ),
        )
    ):
        releases[key] = Task(
            tenant_id=t,
            project_id=project.id,
            kind=TaskKind.milestone,
            name=label,
            start_date=day,
            end_date=day,
            milestone_kind=kind,
            due_date=day if kind == MilestoneKind.contractual else None,
            done=day < today,
            progress=100 if day < today else 0,
            sort_order=i * 10,
        )
        project.tasks.append(releases[key])
    session.flush()

    epics = {}
    for i, (name, (_, release)) in enumerate(EPICS.items()):
        epics[name] = Epic(
            tenant_id=t,
            project_id=project.id,
            name=name,
            rank=(i + 1) * 10,
            release_id=releases[release].id,
        )
    session.add_all(epics.values())
    session.flush()

    emma = users.get("Emma Girard")
    for rank, (title, points, number, state) in enumerate(BACKLOG, start=1):
        sprint = sprints[number - 1] if number else None
        epic = next((n for n, (keys, _) in EPICS.items() if any(k in title for k in keys)), None)
        story = Story(
            tenant_id=t,
            project_id=project.id,
            sprint_id=sprint.id if sprint else None,
            epic_id=epics[epic].id if epic else None,
            title=title,
            points=points,
            rank=rank,
            status=StoryStatus(state),
            owner_id=emma.id if state == "doing" and emma else None,
            owner_name="Emma Girard" if state == "doing" else None,
            dor_checked=dor if points else dor[:2],
            dod_checked=dod if state == "done" else dod[:2] if state == "doing" else [],
            created_at=_at((sprint.start_date if sprint else today) - timedelta(days=10)),
        )
        events = []
        if sprint and state in ("doing", "done"):
            story.started_at = _at(sprint.start_date + timedelta(days=(rank * 2) % 4))
            events.append(StoryEvent(at=story.started_at, status=StoryStatus.doing))
        if sprint and state == "done":
            span = (min(sprint.end_date, today) - sprint.start_date).days
            done_day = sprint.start_date + timedelta(days=min(span, 3 + (rank * 3) % max(span, 1)))
            story.done_at = _at(done_day, 16)
            events.append(StoryEvent(at=story.done_at, status=StoryStatus.done))
        story.events = events
        session.add(story)
        session.flush()
        last = None
        for i, (text, depth, status) in enumerate(WORK_ITEMS.get(title, [])):
            item = WorkItem(
                tenant_id=t,
                project_id=project.id,
                story_id=story.id,
                parent_id=last.id if depth and last else None,
                title=text,
                status=StoryStatus(status),
                rank=(i + 1) * 10,
                estimate_hours=(4, 6, 3, 8)[i % 4],
                assignee_id=emma.id if status == "doing" and emma else None,
                assignee_name="Emma Girard" if status == "doing" and emma else None,
            )
            session.add(item)
            session.flush()
            if not depth:
                last = item

    # Engagement, vélocité, avancement en points
    stories = session.scalars(select(Story).where(Story.project_id == project.id)).all()
    for sp in sprints:
        mine = [x for x in stories if x.sprint_id == sp.id]
        if sp.status == SprintStatus.planned:
            continue
        sp.committed_points = sum(x.points or 0 for x in mine) + (3 if sp.name == "Sprint 2" else 0)
        if sp.status == SprintStatus.closed:
            sp.done_points = sum(x.points or 0 for x in mine if x.status == StoryStatus.done)
            sp.closed_at = _at(sp.end_date)
    total = sum(x.points or 0 for x in stories)
    done = sum(x.points or 0 for x in stories if x.status == StoryStatus.done)
    project.progress = round(100 * done / total) if total else 0

    for column, text, author, votes in RETRO:
        who = users.get(author)
        voters = [users[n] for n in ("Julien Faure", "Emma Girard")[:votes] if n in users]
        session.add(
            RetroItem(
                sprint_id=sprints[2].id,
                column=column,
                text=text,
                author_id=who.id if who else None,
                author=author,
                voters=[str(v.id) for v in voters],
            )
        )
    # 0.3.1 (E28, N29) : product owner hors capacité, reste reporté (les 3 points engagés en plus au
    # Sprint 2 sont passés au Sprint 3) et conclusion de la rétrospective du Sprint 3
    owner = users.get("Julien Faure")
    for sp in sprints:
        if sp.status != SprintStatus.planned:
            sp.product_owner_id = owner.id if owner else None
    for sp in sprints[:3]:
        sp.carried_count = 1 if sp.name == "Sprint 2" else 0
    sprints[1].carried_to_id = sprints[2].id
    sprints[2].retro_summary = (
        "Sprint utile : la démonstration au client en fin de sprint reste notre meilleur ancrage. "
        "À corriger : les demandes ajoutées en cours de sprint, et l'intégration à l'ERP à tester "
        "à chaque story. Deux actions décidées, reprises au prochain affinage."
    )
    session.flush()
    _code_link(session, t, today, project, releases)


def _code_link(
    session: Session, t: uuid.UUID, today: date, project: Project, releases: dict
) -> None:
    """Dépôt de code du portail (0.3.1, N29) : un GitLab fictif, relié au projet, avec ce qu'une
    lecture y trouverait sur les livraisons. Aucun appel réseau, aucun jeton."""
    from app.agile.task_refs import task_ref
    from app.models import CodeLink, CodeRef, CodeRepo, Tenant

    tenant = session.get(Tenant, t)
    if tenant is None:
        return
    tenant.code_link_enabled = True
    repo = CodeRepo(
        id=uuid.uuid4(),
        tenant_id=t,
        kind="gitlab",
        name="portail-b2b",
        url="https://gitlab.orvane.example/plateforme/portail-b2b",
        last_sync_at=_at(today, 8),
    )
    session.add(repo)
    session.flush()
    session.add(CodeLink(id=uuid.uuid4(), tenant_id=t, project_id=project.id, repo_id=repo.id))
    web = repo.url
    for key, kind, ident, title, state, ago in (
        ("demo", "merge_request", "#31", "Parcours de commande récurrente ({ref})", "merged", 38),
        ("demo", "issue", "#28", "Plafond d'achat affiché en TTC ({ref})", "closed", 40),
        ("ouverture", "commit", "c8d1f4e9a2b7", "Téléchargement des factures PDF ({ref})", None, 6),
        (
            "ouverture",
            "merge_request",
            "#44",
            "Fiches techniques : lecture dans la GED ({ref})",
            "open",
            3,
        ),
        (
            "ouverture",
            "issue",
            "#47",
            "Certificat introuvable pour un lot ancien ({ref})",
            "open",
            2,
        ),
    ):
        task = releases.get(key)
        if task is None:
            continue
        path = {"commit": "-/commit", "merge_request": "-/merge_requests", "issue": "-/issues"}[
            kind
        ]
        session.add(
            CodeRef(
                id=uuid.uuid4(),
                tenant_id=t,
                repo_id=repo.id,
                task_id=task.id,
                kind=kind,
                external_id=ident,
                title=title.replace("{ref}", task_ref(task.id)),
                url=f"{web}/{path}/{ident.lstrip('#')}",
                state=state,
                occurred_at=_at(today - timedelta(days=ago), 15),
            )
        )
    session.flush()
