"""Résumé du lundi (0.4.3, refondu en 0.6.1 : personnes défaillantes, étude § 5 A et B).

Chaque lundi, par la veille quotidienne, **un seul message par personne**, tous circuits
confondus (jamais une notification par circuit) :
- ce que la personne a à faire : semaines de temps à envoyer (projets à temps validés, temps saisi
  non envoyé, semaine renvoyée, ou affectée sans rien saisir) et actions en retard dont elle est
  porteuse ;
- pour un responsable de projet : les semaines envoyées à valider, puis la remontée (comptes
  seulement, jamais un nom) de ce qui reste en suspens depuis plus de 7 jours ;
- pour un pilote du niveau au-dessus : les semaines envoyées restées à valider depuis plus de
  14 jours.

Relancer puis remonter : la personne est prévenue le premier lundi (« sans envoi d'ici lundi
prochain, votre responsable en sera informé ») ; si rien n'a changé 7 jours plus tard, le
responsable du projet est prévenu. Rien ne part chez une personne absente, et le décompte reprend
à son retour : la remontée exige que la personne ait pu être relancée le lundi d'avant.

Couper son rappel (`Membership.notify_timesheet`) coupe ce qui s'adresse à soi (à envoyer, actions
en retard, à valider), jamais la remontée au responsable. Le message ne nomme que des projets que
la personne lit (mêmes droits que l'API) et ne donne aucun temps.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select

from app.arbitrage.escalation import upper_pilots
from app.collaboration.notify import notify
from app.core.access import access
from app.core.auth import Directory, load_actor
from app.core.config import Settings
from app.core.extensions import hook
from app.models import (
    Absence,
    Action,
    Membership,
    Project,
    ProjectStatus,
    Role,
    RoleAssignment,
    Scope,
    Task,
    TaskAssignment,
    TimeEntry,
    TimesheetWeek,
)

#: Semaine envoyée ou validée : plus rien à envoyer (même règle que `resources/approvals.LOCKED`)
SENT = ("submitted", "approved")
#: Écran du message, du plus pressant au moins pressant
LINKS = ("#/temps/valider", "#/travail", "#/")

Person = tuple[uuid.UUID, uuid.UUID]  # (organisation, personne)


def _membership(session, tenant_id: uuid.UUID, user_id: uuid.UUID) -> Membership | None:
    return session.scalar(
        select(Membership).where(
            Membership.tenant_id == tenant_id,
            Membership.user_id == user_id,
            Membership.active.is_(True),
        )
    )


def _reads(
    session, directories: dict, membership: Membership, project_id, today, edit: bool = False
) -> bool:
    """La personne lit (ou modifie, `edit`) ce projet ? Mêmes droits que l'API."""
    directory = directories.setdefault(
        membership.tenant_id, Directory(session, membership.tenant_id)
    )
    if project_id not in directory.projects:
        return False
    got = access(load_actor(session, membership), directory.place(project_id), today)
    return got.can_edit if edit else got.can_read


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'s' if n > 1 else ''}"


# --- Ce qui manque (la requête de chaque circuit) ---


def due_people(session, project_ids: list[uuid.UUID], week: date) -> dict[Person, set[uuid.UUID]]:
    """Qui a du temps à envoyer pour cette semaine, par projet : temps saisi, ou affectation sur
    une tâche de la semaine."""
    end = week + timedelta(days=4)
    due: dict[Person, set[uuid.UUID]] = {}
    if not project_ids:
        return due
    for e in session.scalars(
        select(TimeEntry).where(
            TimeEntry.project_id.in_(project_ids),
            TimeEntry.day >= week,
            TimeEntry.day <= end,
            TimeEntry.user_id.is_not(None),
        )
    ):
        due.setdefault((e.tenant_id, e.user_id), set()).add(e.project_id)
    for a, task in session.execute(
        select(TaskAssignment, Task)
        .join(Task, Task.id == TaskAssignment.task_id)
        .where(
            Task.project_id.in_(project_ids),
            Task.start_date <= end,
            Task.end_date >= week,
        )
    ):
        due.setdefault((a.tenant_id, a.user_id), set()).add(task.project_id)
    return due


def unsent_weeks(session, project_ids: list[uuid.UUID], week: date) -> dict[Person, set[uuid.UUID]]:
    """Semaines non envoyées (jamais envoyées, ou renvoyées), par personne et par projet."""
    if not project_ids:
        return {}
    sent = {
        (s.project_id, s.user_id)
        for s in session.scalars(
            select(TimesheetWeek).where(
                TimesheetWeek.project_id.in_(project_ids),
                TimesheetWeek.week == week,
                TimesheetWeek.status.in_(SENT),
            )
        )
    }
    out: dict[Person, set[uuid.UUID]] = {}
    for person, ids in due_people(session, project_ids, week).items():
        left = {p for p in ids if (p, person[1]) not in sent}
        if left:
            out[person] = left
    return out


def late_actions(session, today: date) -> dict[Person, list[Action]]:
    """Actions en retard, par porteur : non faites, échéance passée, projet en cours."""
    out: dict[Person, list[Action]] = {}
    for a in session.scalars(
        select(Action)
        .join(Project, Project.id == Action.project_id)
        .where(
            Action.owner_id.is_not(None),
            Action.done.is_(False),
            Action.due_date < today,
            Project.status == ProjectStatus.active,
        )
    ):
        out.setdefault((a.tenant_id, a.owner_id), []).append(a)
    return out


def absent_users(session, day: date) -> set[tuple[uuid.UUID, uuid.UUID]]:
    """Personnes absentes toute la journée, par (organisation, personne) : une absence posée dans
    une organisation ne vaut pas dans une autre ; une demi-journée ne coupe rien."""
    return set(
        session.execute(
            select(Absence.tenant_id, Absence.user_id).where(
                Absence.start_date <= day,
                Absence.end_date >= day,
                Absence.half_day.is_(False),
            )
        ).tuples()
    )


def managers_of(session, project_id: uuid.UUID) -> list[uuid.UUID]:
    """Responsables du projet (rôle « responsable » sur le projet)."""
    return sorted(
        set(
            session.scalars(
                select(RoleAssignment.user_id).where(
                    RoleAssignment.scope == Scope.project,
                    RoleAssignment.scope_id == project_id,
                    RoleAssignment.role == Role.manager,
                    RoleAssignment.user_id.is_not(None),
                )
            )
        ),
        key=str,
    )


# --- Le message d'une personne ---


@dataclass
class Summary:
    """Ce que dit le résumé d'une personne ; une seule notification à la fin."""

    #: Ce qui s'adresse à la personne : coupé par sa préférence
    own: list[str] = field(default_factory=list)
    #: Remontées reçues en tant que responsable ou pilote : jamais coupées
    always: list[str] = field(default_factory=list)
    #: Phrase de prévenance, dite une fois quel que soit le nombre de circuits
    warn: bool = False
    links: set[str] = field(default_factory=set)

    def link(self) -> str:
        return next(link for link in LINKS if link in self.links or link == LINKS[-1])


@dataclass
class Chase:
    """Ce qui remonte pour un projet : des comptes, jamais un nom."""

    weeks: int = 0
    actions: int = 0
    people: set[uuid.UUID] = field(default_factory=set)


def monday_reminders(session, settings: Settings, today: date) -> int:
    """Résumés du lundi ; ne fait rien les autres jours. Renvoie les messages créés."""
    if today.weekday() != 0:
        return 0
    last, before = today - timedelta(days=7), today - timedelta(days=14)
    projects = {p.id: p for p in session.scalars(select(Project).where(Project.time_validation))}
    ids = list(projects)
    absent_now, absent_last = absent_users(session, today), absent_users(session, last)
    directories: dict = {}
    summaries: dict[Person, Summary] = defaultdict(Summary)
    members: dict[Person, Membership | None] = {}
    chased: dict[uuid.UUID, Chase] = defaultdict(Chase)

    def member(person: Person) -> Membership | None:
        if person not in members:
            members[person] = _membership(session, *person)
        return members[person]

    def known(person: Person) -> Membership:
        """Membre déjà vérifié par `reachable`."""
        found = member(person)
        assert found is not None
        return found

    def reachable(person: Person) -> bool:
        """Personne à prévenir : membre actif, pas absente aujourd'hui."""
        return member(person) is not None and tuple(person) not in absent_now

    def manager_target(person: Person, project_id: uuid.UUID) -> Person | None:
        """Le responsable absent est remplacé par son suppléant déclaré (Pro), à condition que
        celui-ci modifie le projet : la suppléance ne donne aucun droit de plus (0.6.1, lot 2)."""
        if reachable(person):
            return person
        named = hook("deputy_of")
        if named is None or member(person) is None:
            return None
        deputy = named(session, person[0], person[1], today)
        other = (person[0], deputy) if deputy else None
        if other is not None and reachable(other):
            if _reads(session, directories, known(other), project_id, today, edit=True):
                return other
        return None

    # 1. Temps non envoyés : la semaine passée est relancée ; celle d'avant remonte si la
    # personne a pu être relancée le lundi précédent, sinon elle est relancée maintenant
    for week, second in ((last, False), (before, True)):
        for person, left in unsent_weeks(session, ids, week).items():
            if not reachable(person):
                continue
            readable = sorted(
                p for p in left if _reads(session, directories, known(person), p, today)
            )
            if not readable:
                continue
            summary = summaries[person]
            if second and tuple(person) not in absent_last:
                for p in readable:
                    chased[p].weeks += 1
                    chased[p].people.add(person[1])
                summary.own.append(
                    f"Semaine du {week:%d/%m/%Y} toujours non envoyée : votre responsable en "
                    "est informé"
                )
            else:
                names = sorted(projects[p].name for p in readable)
                summary.own.append(
                    f"Semaine du {week:%d/%m/%Y} à envoyer : {_plural(len(names), 'projet')} à "
                    f"temps validés ({', '.join(names)})"
                )
                summary.warn = True
            summary.links.add("#/")
    # 2. Actions en retard : relancées ; en retard depuis le lundi précédent, remontées
    for person, actions in late_actions(session, today).items():
        if not reachable(person):
            continue
        open_ = [
            a for a in actions if _reads(session, directories, known(person), a.project_id, today)
        ]
        old = [
            a
            for a in open_
            if a.due_date and a.due_date < last and tuple(person) not in absent_last
        ]
        for a in old:
            chased[a.project_id].actions += 1
            chased[a.project_id].people.add(person[1])
        summary = summaries[person]
        if len(open_) > len(old):
            summary.own.append(
                f"{_plural(len(open_) - len(old), 'action')} en retard : à terminer ou à "
                "replanifier"
            )
            summary.warn = True
        if old:
            summary.own.append(
                f"{_plural(len(old), 'action')} en retard depuis plus de 7 jours : votre "
                "responsable en est informé"
            )
        if open_:
            summary.links.add("#/travail")
    # 3. Responsables : semaines envoyées à valider ; semaines restées à valider depuis 14 jours
    waiting: dict[uuid.UUID, int] = defaultdict(int)
    stale: dict[uuid.UUID, int] = defaultdict(int)
    if ids:
        for s in session.scalars(
            select(TimesheetWeek).where(
                TimesheetWeek.project_id.in_(ids), TimesheetWeek.status == "submitted"
            )
        ):
            waiting[s.project_id] += 1
            stale[s.project_id] += s.week <= before
    for project_id, n in sorted(waiting.items(), key=lambda kv: str(kv[0])):
        for user_id in managers_of(session, project_id):
            target = manager_target((projects[project_id].tenant_id, user_id), project_id)
            if target is not None:
                summaries[target].own.append(
                    f"Semaines de temps à valider : {projects[project_id].name} ({n})"
                )
                summaries[target].links.add("#/temps/valider")
    # 4. Ce qui remonte au responsable (à défaut, au niveau au-dessus), puis les semaines restées
    # à valider au niveau au-dessus du responsable
    for project_id in sorted(set(chased) | {p for p, n in stale.items() if n}, key=str):
        project = session.get(Project, project_id)
        directory = directories.setdefault(project.tenant_id, Directory(session, project.tenant_id))
        place = directory.place(project_id) if project_id in directory.projects else None
        managers = managers_of(session, project_id)
        chase = chased.get(project_id)
        if chase is not None:
            who = [u for u in managers if u not in chase.people]
            if not who and place is not None:
                who = upper_pilots(session, project.tenant_id, place, today, exclude=chase.people)
            text = []
            if chase.weeks:
                text.append(
                    f"{_plural(chase.weeks, 'semaine')} de temps non envoyée"
                    f"{'s' if chase.weeks > 1 else ''}"
                )
            if chase.actions:
                text.append(f"{_plural(chase.actions, 'action')} en retard")
            for user_id in who:
                target = manager_target((project.tenant_id, user_id), project_id)
                if target is not None:
                    summaries[target].always.append(
                        f"{project.name} : {' et '.join(text)} depuis plus de 7 jours"
                    )
                    summaries[target].links.add("#/temps/valider" if chase.weeks else "#/travail")
        if stale.get(project_id) and place is not None:
            below = managers[0] if managers else None
            for user_id in upper_pilots(session, project.tenant_id, place, today, below=below):
                person = (project.tenant_id, user_id)
                if reachable(person):
                    n = stale[project_id]
                    summaries[person].always.append(
                        f"{project.name} : {_plural(n, 'semaine')} de temps envoyée"
                        f"{'s' if n > 1 else ''}, à valider depuis plus de 14 jours"
                    )
                    summaries[person].links.add("#/temps/valider")
    # Un seul message par personne et par semaine
    count = 0
    for person, summary in summaries.items():
        lines = list(summary.always)
        if known(person).notify_timesheet:
            lines = summary.own + lines
            if summary.warn:
                lines.append(
                    "Sans envoi ni suite d'ici lundi prochain, votre responsable en sera informé."
                )
        if not lines:
            continue
        made = notify(
            session,
            settings,
            person[0],
            person[1],
            key=f"monday-summary:{today}",
            kind="monday-summary",
            title="Résumé du lundi : ce qui vous attend",
            body="\n".join(lines),
            link=summary.link(),
        )
        count += made is not None
    return count
