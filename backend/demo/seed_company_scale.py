"""Programme « Services en ligne » de la démonstration « entreprise » (0.6.6, Agile à l'échelle).

Un programme dont l'option Agile à l'échelle est active : trois équipes Scrum, une équipe Kanban
et un cycle en V hors cadence. Le premier incrément commence quelques semaines avant aujourd'hui
(deux itérations closes, une en cours, deux à venir, puis l'itération d'innovation et de
planification) ; le suivant est déjà daté. Les sprints épousent les itérations, sauf un sprint
prévu de « Équipe Portail » décalé de trois jours : il apparaît « non aligné ». Tout est relatif
à la date du jour ; l'anglais passe par la traduction commune (`seed_company_en`).
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agile import cadence
from app.agile.models import Feature, IncrementObjective, ProgramIncrement
from app.models import (
    Method,
    MilestoneKind,
    PlanTier,
    Portfolio,
    Project,
    ProjectKind,
    ProjectTheme,
    ProjectType,
    Role,
    RoleAssignment,
    Scope,
    Sprint,
    SprintKind,
    SprintStatus,
    Story,
    StoryStatus,
    Task,
    TaskEvent,
    TaskKind,
    Tenant,
    Theme,
    User,
    Weather,
    WeatherReport,
)

#: Anglais de chaque texte du programme, repris par `seed_company_en.EN`
EN: dict[str, str] = {}


def _(fr: str, en: str) -> str:
    EN[fr] = en
    return fr


PROGRAMME = _("Services en ligne", "Online services")
OBJECTIVE = _(
    "Faire évoluer les services en ligne d'Orvane sur une cadence commune : démarches, paiement, "
    "portail, support et câblage des sites.",
    "Evolve Orvane's online services on a common cadence: procedures, payment, portal, support "
    "and site cabling.",
)
DIRECTOR = "Olivier Marchand"
LEAD = "Julien Faure"
ITERATIONS, WEEKS = 5, 2

#: Équipes Scrum : (nom, objectif, personnes, stories des itérations 1 à 5 : (titre, points))
SCRUMS = [
    (
        _("Équipe Démarches", "Procedures team"),
        _("Dématérialiser les démarches des clients.", "Dematerialise customer procedures."),
        ("Julien Faure", "Emma Girard"),
        [
            [
                (_("Formulaire de demande de service", "Service request form"), 5),
                (_("Suivi d'une demande en ligne", "Track a request online"), 3),
                (_("Pièces justificatives à joindre", "Attach supporting documents"), 5),
            ],
            [
                (_("Signature électronique d'un contrat", "Electronic signature of a contract"), 8),
                (_("Courriel de confirmation", "Confirmation email"), 2),
                (_("Reprise d'une demande en brouillon", "Resume a draft request"), 3),
            ],
            [
                (_("Relances des pièces manquantes", "Reminders for missing documents"), 5),
                (_("Tableau de bord des demandes", "Request dashboard"), 5),
                (_("Export des demandes en CSV", "Export requests as CSV"), 3),
            ],
            [
                (_("Démarche de résiliation", "Termination procedure"), 5),
                (_("Historique des échanges", "Exchange history"), 3),
            ],
            [(_("Délégation à un collègue", "Delegate to a colleague"), 5)],
        ],
    ),
    (
        _("Équipe Paiement", "Payment team"),
        _("Faire payer en ligne en toute sécurité.", "Take payments online securely."),
        ("Emma Girard", "Leïla Mansouri"),
        [
            [
                (_("Paiement par carte d'une facture", "Pay an invoice by card"), 8),
                (_("Reçu de paiement en PDF", "Payment receipt as PDF"), 3),
            ],
            [
                (_("Prélèvement mensuel", "Monthly direct debit"), 8),
                (_("Gestion des paiements refusés", "Handle declined payments"), 5),
            ],
            [
                (_("Paiement en trois fois", "Pay in three instalments"), 8),
                (_("Rapprochement comptable", "Accounting reconciliation"), 5),
                (_("Avoir et remboursement", "Credit note and refund"), 3),
            ],
            [
                (_("Multi-devises", "Multi-currency"), 8),
                (_("Alertes de fraude", "Fraud alerts"), 5),
            ],
            [(_("Paiement sans contact en agence", "Contactless payment on site"), 5)],
        ],
    ),
    (
        _("Équipe Portail", "Portal team"),
        _("Un portail unique pour les clients.", "A single portal for customers."),
        ("Julien Faure", "Leïla Mansouri"),
        [
            [
                (_("Page d'accueil personnalisée", "Personalised home page"), 5),
                (_("Menu et navigation", "Menu and navigation"), 3),
                (_("Recherche dans le portail", "Portal search"), 5),
            ],
            [
                (_("Connexion unique", "Single sign-on"), 8),
                (_("Préférences de notification", "Notification preferences"), 3),
            ],
            [
                (_("Version mobile de l'accueil", "Mobile home page"), 5),
                (_("Accessibilité des formulaires", "Form accessibility"), 5),
                (_("Aide contextuelle", "Contextual help"), 3),
            ],
            [
                (_("Espace documentaire", "Document space"), 8),
                (_("Thème sombre", "Dark theme"), 3),
            ],
            [(_("Statistiques d'usage", "Usage statistics"), 5)],
        ],
    ),
]

#: Features du premier incrément (0.6.7) : (nom, bénéfice, catalyseur, motif, itération visée,
#: stories reliées par leur titre)
FEATURES = [
    (
        _("Demande de service en ligne", "Online service request"),
        _(
            "Une demande complète dès le premier envoi ; moins d'appels à l'accueil.",
            "A complete request from the first submission; fewer calls to the front desk.",
        ),
        False,
        None,
        3,
        (
            "Formulaire de demande de service",
            "Suivi d'une demande en ligne",
            "Pièces justificatives à joindre",
            "Relances des pièces manquantes",
            "Recherche dans le portail",
        ),
    ),
    (
        _("Paiement des factures en ligne", "Online invoice payment"),
        _(
            "Des factures réglées sans passer en agence.",
            "Invoices paid without coming to the office.",
        ),
        False,
        None,
        4,
        (
            "Paiement par carte d'une facture",
            "Reçu de paiement en PDF",
            "Prélèvement mensuel",
            "Paiement en trois fois",
            "Avoir et remboursement",
        ),
    ),
    (
        _("Compte client unique", "Single customer account"),
        _(
            "Un seul identifiant pour toutes les démarches.",
            "One sign-in for every procedure.",
        ),
        False,
        None,
        2,
        (
            "Connexion unique",
            "Préférences de notification",
            "Reprise d'une demande en brouillon",
            "Espace documentaire",
        ),
    ),
    (
        _("Sécurisation des paiements", "Payment security"),
        None,
        True,
        _("sécurité", "security"),
        4,
        ("Gestion des paiements refusés", "Alertes de fraude"),
    ),
    (
        _("Supervision des services en ligne", "Online services monitoring"),
        None,
        True,
        _("exploitation", "operations"),
        5,
        ("Tableau de bord des demandes", "Statistiques d'usage"),
    ),
]
#: Notes de priorité (0.6.8) par rang de feature : valeur, urgence, réduction du risque, taille.
#: La dernière reste sans note : la vue montre qu'elle n'est pas classée.
PRIORITY_NOTES = [(8, 7, 3, 5), (9, 8, 2, 8), (6, 4, 5, 3), (5, 6, 9, 4)]
#: Objectifs du premier incrément, par équipe : (texte, engagé, valeur prévue)
OBJECTIVES = {
    "Équipe Démarches": [
        (_("Demande de service ouverte aux clients", "Service request open to customers"), True, 8),
        (_("Relances automatiques des pièces", "Automatic document reminders"), True, 5),
        (_("Démarche de résiliation", "Termination procedure"), False, 3),
    ],
    "Équipe Paiement": [
        (_("Factures payables en ligne", "Invoices payable online"), True, 9),
        (_("Paiement en trois fois", "Pay in three instalments"), False, 4),
    ],
    "Équipe Portail": [
        (_("Connexion unique en service", "Single sign-on live"), True, 7),
        (_("Accueil adapté au téléphone", "Phone-friendly home page"), True, 6),
    ],
    "Équipe Support": [
        (_("Délai de réponse sous deux jours", "Response time under two days"), True, 6),
    ],
}
DEMO = _("Démonstration de l'incrément", "Increment demo")

KANBAN = _("Équipe Support", "Support team")
KANBAN_OBJECTIVE = _(
    "Traiter au fil de l'eau les demandes d'assistance.", "Handle support requests as they come."
)
KANBAN_PEOPLE = ("Emma Girard", "Julien Faure")
#: Cartes : (titre, jour de fin depuis aujourd'hui, avancement)
CARDS = [
    (_("Réinitialisation de compte bloquée", "Stuck account reset"), -22, 100),
    (_("Facture affichée en double", "Duplicate invoice display"), -17, 100),
    (_("Lenteur de la recherche", "Slow search"), -12, 100),
    (_("Courriels de confirmation en spam", "Confirmation emails in spam"), -6, 100),
    (_("Erreur à l'export des demandes", "Request export error"), -2, 100),
    (_("Mise à jour de la base de connaissances", "Knowledge base update"), 4, 60),
    (_("Écart de montant sur un prélèvement", "Direct debit amount gap"), 6, 30),
    (_("Question sur la délégation de droits", "Question on delegated rights"), 9, 0),
]

VCYCLE = _("Câblage des sites", "Site cabling")
VCYCLE_OBJECTIVE = _(
    "Câbler les sites clients pour les nouveaux services, en cycle en V.",
    "Cable customer sites for the new services, in V-cycle.",
)
VCYCLE_TASKS = [
    (_("Étude des sites", "Site survey"), -45, -25, 100),
    (_("Tirage des câbles", "Cable pulling"), -24, 20, 55),
    (_("Recette des liaisons", "Link acceptance"), 21, 40, 0),
]
VCYCLE_MILESTONE = (_("Mise en service des liaisons", "Links go live"), 45)


WEATHER_NOTE = _(
    "Cadence tenue, revue d'incrément prévue.", "Cadence on track, increment review planned."
)


def _at(day: date, hour: int = 9) -> datetime:
    return datetime.combine(day, datetime.min.time(), UTC) + timedelta(hours=hour)


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def seed_company_scale(session: Session, tenant_id, today: date, users: dict[str, User]) -> None:
    """Crée le programme et ses cinq équipes dans « Transformation interne », une fois."""
    from app.planning.schedule import sync_project

    t = tenant_id
    if session.scalar(select(Project).where(Project.tenant_id == t, Project.name == PROGRAMME)):
        return
    portfolio = session.scalar(
        select(Portfolio).where(
            Portfolio.tenant_id == t, Portfolio.name.like("Transformation interne%")
        )
    )
    if portfolio is None:
        return
    kind = session.scalar(
        select(ProjectType).where(ProjectType.tenant_id == t, ProjectType.name == "Transformation")
    )
    d = lambda n: today + timedelta(days=n)  # noqa: E731
    # Deux itérations closes, une en cours, deux à venir : le programme est à mi-parcours
    start = _monday(today) - timedelta(days=35)
    its = cadence.iterations(start, ITERATIONS, WEEKS, True)
    end = cadence.increment_end(start, ITERATIONS, WEEKS, True)
    ranks = select(Project.rank).where(Project.tenant_id == t, Project.rank.is_not(None))
    director = users.get(DIRECTOR)
    programme = Project(
        tenant_id=t,
        portfolio_id=portfolio.id,
        type_id=kind.id if kind else None,
        kind=ProjectKind.program,
        method=Method.waterfall,
        rank=max((r or 0 for r in session.scalars(ranks)), default=0) + 1,
        name=PROGRAMME,
        icon="globe",
        objective=OBJECTIVE,
        manager=DIRECTOR,
        weather=Weather.calm,
        progress=0,
        budget_planned=0,
        budget_committed=0,
        start_date=start,
        end_date=cadence.increment_end(cadence.next_start(end), ITERATIONS, WEEKS, True),
        plan_tier=PlanTier.structural,
        sponsor_id=director.id if director else None,
        agile_scale=True,
        cadence_start=start,
        iteration_count=ITERATIONS,
        iteration_weeks=WEEKS,
        ip_iteration=True,
    )
    theme = session.scalar(select(Theme).where(Theme.tenant_id == t, Theme.name == "Digital"))
    if theme:
        programme.themes = [ProjectTheme(theme_id=theme.id, is_primary=True)]
    session.add(programme)
    session.flush()
    nxt = cadence.next_start(end)
    for rank, (a, b) in enumerate(
        ((start, end), (nxt, cadence.increment_end(nxt, ITERATIONS, WEEKS, True)))
    ):
        session.add(
            ProgramIncrement(
                id=uuid.uuid4(),
                tenant_id=t,
                project_id=programme.id,
                name=f"{a.year}-{rank + 1}" if a.year == start.year else f"{a.year}-1",
                start_date=a,
                end_date=b,
                rank=rank,
            )
        )

    def child(name, objective, method, people, a, b):
        project = Project(
            tenant_id=t,
            portfolio_id=portfolio.id,
            parent_id=programme.id,
            type_id=programme.type_id,
            kind=ProjectKind.subproject,
            method=method,
            name=name,
            icon="layers",
            objective=objective,
            manager=LEAD,
            weather=Weather.calm,
            progress=0,
            budget_planned=0,
            budget_committed=0,
            start_date=a,
            end_date=b,
            sponsor_id=director.id if director else None,
        )
        if theme:
            project.themes = [ProjectTheme(theme_id=theme.id, is_primary=True)]
        session.add(project)
        session.flush()
        for person_name in people:
            person = users.get(person_name)
            if person is not None:
                session.add(
                    RoleAssignment(
                        tenant_id=t,
                        user_id=person.id,
                        scope=Scope.project,
                        scope_id=project.id,
                        role=Role.manager if person_name == LEAD else Role.contributor,
                    )
                )
        return project

    work = [i for i in its if not i.ip]
    for number, (name, objective, people, plan) in enumerate(SCRUMS):
        project = child(name, objective, Method.scrum, people, start, end)
        rank = 0
        for it, stories in zip(work, plan, strict=True):
            closed, active = it.end < today, it.start <= today <= it.end
            a, b = it.start, it.end
            # « Équipe Portail » : le sprint de l'itération 4 est décalé de trois jours
            if name == "Équipe Portail" and it.number == 4:
                a, b = a + timedelta(days=3), b + timedelta(days=3)
            sprint = Sprint(
                tenant_id=t,
                project_id=project.id,
                kind=SprintKind.sprint,
                name=f"Sprint {it.number}",
                goal=stories[0][0],
                start_date=a,
                end_date=b,
                status=SprintStatus.closed
                if closed
                else SprintStatus.active
                if active
                else SprintStatus.planned,
            )
            session.add(sprint)
            session.flush()
            made = []
            for k, (title, points) in enumerate(stories):
                rank += 1
                if closed:
                    # Une story reportée dans le dernier sprint clos de la deuxième équipe
                    late = number == 1 and it.number == 2 and k == len(stories) - 1
                    state = StoryStatus.todo if late else StoryStatus.done
                elif active:
                    state = (StoryStatus.done, StoryStatus.doing, StoryStatus.todo)[k % 3]
                else:
                    state = StoryStatus.todo
                story = Story(
                    tenant_id=t,
                    project_id=project.id,
                    sprint_id=sprint.id,
                    title=title,
                    points=points,
                    rank=rank,
                    status=state,
                    created_at=_at(a - timedelta(days=10)),
                )
                if state != StoryStatus.todo:
                    story.started_at = _at(a + timedelta(days=1))
                if state == StoryStatus.done:
                    day = min(b - timedelta(days=2 + k % 3), today - timedelta(days=1))
                    story.done_at = _at(max(day, a + timedelta(days=1)), 16)
                session.add(story)
                made.append(story)
            if closed or active:
                sprint.committed_points = sum(s.points or 0 for s in made)
            if closed:
                sprint.done_points = sum(
                    s.points or 0 for s in made if s.status == StoryStatus.done
                )
                sprint.closed_at = _at(b)
        session.flush()

    # Kanban : cartes terminées depuis le début de l'incrément, cartes en cours
    kanban = child(KANBAN, KANBAN_OBJECTIVE, Method.kanban, KANBAN_PEOPLE, start, end)
    for order, (title, off, progress) in enumerate(CARDS):
        card = Task(
            tenant_id=t,
            project_id=kanban.id,
            kind=TaskKind.task,
            name=title,
            start_date=d(min(off, 0) - 5),
            end_date=d(off),
            progress=progress,
            done=progress == 100,
            sort_order=order,
        )
        kanban.tasks.append(card)
        session.flush()
        stage = "done" if progress == 100 else "doing" if progress else "todo"
        session.add(
            TaskEvent(
                tenant_id=t,
                project_id=kanban.id,
                task_id=card.id,
                at=_at(d(min(off, 0))),
                stage=stage,
                progress=progress,
            )
        )

    # Cycle en V : hors cadence, avec un jalon à venir
    v = child(VCYCLE, VCYCLE_OBJECTIVE, Method.waterfall, (LEAD,), d(-45), d(60))
    for order, (title, a_off, b_off, progress) in enumerate(VCYCLE_TASKS):
        v.tasks.append(
            Task(
                tenant_id=t,
                project_id=v.id,
                kind=TaskKind.task,
                name=title,
                start_date=d(a_off),
                end_date=d(b_off),
                progress=progress,
                sort_order=order,
            )
        )
    name, ms_off = VCYCLE_MILESTONE
    v.tasks.append(
        Task(
            tenant_id=t,
            project_id=v.id,
            kind=TaskKind.milestone,
            name=name,
            start_date=d(ms_off),
            end_date=d(ms_off),
            milestone_kind=MilestoneKind.internal,
            sort_order=len(VCYCLE_TASKS),
        )
    )
    session.flush()
    sync_project(v)
    # Une météo récente par projet, comme le reste du jeu (aucun « pas de mise à jour »)
    team = session.scalars(select(Project).where(Project.parent_id == programme.id))
    for n, p in enumerate([programme, *team]):
        session.add(
            WeatherReport(
                tenant_id=t,
                project_id=p.id,
                weather=p.weather or Weather.calm,
                comment=WEATHER_NOTE,
                author=p.manager,
                created_at=_at(today - timedelta(days=1 + n % 4)),
            )
        )
    _content(session, programme, users, [i for i in its if not i.ip])
    # Le module est montré à cette organisation (coupé par défaut hors Portefeuille)
    tenant = session.get(Tenant, t)
    if tenant is not None:
        tenant.shown_modules = sorted({*(tenant.shown_modules or []), "agile_scale"})
    session.flush()


def _content(session: Session, programme: Project, users: dict[str, User], work) -> None:
    """Features, objectifs et démonstration du premier incrément (0.6.7)."""
    t = programme.tenant_id
    first = session.scalar(
        select(ProgramIncrement)
        .where(ProgramIncrement.project_id == programme.id)
        .order_by(ProgramIncrement.start_date)
    )
    if first is None:
        return
    teams = {
        p.name: p for p in session.scalars(select(Project).where(Project.parent_id == programme.id))
    }
    stories = {
        s.title: s
        for s in session.scalars(
            select(Story).where(Story.project_id.in_([p.id for p in teams.values()]))
        )
    }
    owner = users.get(LEAD)
    for rank, (name, benefit, enabler, reason, iteration, titles) in enumerate(FEATURES):
        feature = Feature(
            id=uuid.uuid4(),
            tenant_id=t,
            project_id=programme.id,
            increment_id=first.id,
            name=name,
            benefit=benefit,
            enabler=enabler,
            reason=reason,
            iteration=iteration,
            owner_id=owner.id if owner else None,
            owner_name=owner.name if owner else None,
            rank=rank,
        )
        if rank < len(PRIORITY_NOTES):
            feature.value, feature.urgency, feature.risk_reduction, feature.size = PRIORITY_NOTES[
                rank
            ]
        session.add(feature)
        session.flush()
        for title in titles:
            if title in stories:
                stories[title].feature_id = feature.id
    for team_name, rows in OBJECTIVES.items():
        team = teams.get(team_name)
        if team is None:
            continue
        for rank, (text, committed, planned) in enumerate(rows):
            session.add(
                IncrementObjective(
                    id=uuid.uuid4(),
                    tenant_id=t,
                    increment_id=first.id,
                    project_id=team.id,
                    text=text,
                    committed=committed,
                    planned_value=planned,
                    rank=rank,
                )
            )
    # La démonstration : un jalon du programme, le dernier jour ouvré avant la fin de la dernière
    # itération (jamais un samedi : vérification par profils de la 0.6.7)
    day = work[-1].end - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    demo = Task(
        id=uuid.uuid4(),
        tenant_id=t,
        project_id=programme.id,
        kind=TaskKind.milestone,
        name=DEMO,
        start_date=day,
        end_date=day,
        milestone_kind=MilestoneKind.internal,
    )
    session.add(demo)
    session.flush()
    first.demo_task_id = demo.id
