"""Charge et jalons protégés de toute l'organisation, calculés dans la base (0.3.1, #383).

Les vues du portefeuille (carte, comité, tableau de bord en PDF) lisaient chaque tâche de chaque
projet pour en sommer la charge : sur un gros portefeuille, des dizaines de milliers d'objets par
écran. Ici, la base fait les sommes : une requête groupée pour les tâches dont la charge est saisie,
une pour celles qui comptent un jour-homme par jour ouvré (groupées par dates, le décompte des jours
ouvrés se fait une fois par groupe), une pour les jalons protégés. Aucun objet `Task` n'est
construit. Les droits restent ceux de l'appelant : seuls les projets qu'il a déjà décidé de montrer
reçoivent une valeur (`project_rows` filtre avant d'utiliser ces chiffres).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func, select

from app.core.holidays import count_working_days
from app.models import LoadProfile, MilestoneKind, Task, TaskKind


@dataclass
class LoadFacts:
    #: Projets suivis en détail : au moins une tâche (les jalons seuls ne font pas un planning)
    has_plan: set[uuid.UUID] = field(default_factory=set)
    #: Charge totale et reste à faire (j/h) par projet, tâches internes seulement
    total: dict[uuid.UUID, float] = field(default_factory=dict)
    left: dict[uuid.UUID, float] = field(default_factory=dict)
    #: Charge par projet puis par équipe, prestataires compris
    teams: dict[uuid.UUID, dict[uuid.UUID, float]] = field(default_factory=dict)
    #: Jalons protégés non atteints d'un projet : (date prévue, date due)
    due: dict[uuid.UUID, list[tuple[date, date]]] = field(default_factory=dict)

    def milestone_at_risk(self, project_id: uuid.UUID, project_end: date | None) -> bool:
        """Même règle que `milestone_late` : date prévue du planning, ou fin du projet, au-delà
        de la date due."""
        for planned, due in self.due.get(project_id, ()):
            if project_id in self.has_plan:
                if planned > due:
                    return True
            elif project_end is not None and project_end > due:
                return True
        return False


def load_facts(session, tenant_id: uuid.UUID) -> LoadFacts:
    facts = LoadFacts()
    base = (Task.tenant_id == tenant_id, Task.kind == TaskKind.task)
    progress = func.coalesce(Task.progress, 0)

    def add(pid, team, vendor, total, left):
        facts.has_plan.add(pid)
        if not vendor:
            facts.total[pid] = facts.total.get(pid, 0.0) + total
            facts.left[pid] = facts.left.get(pid, 0.0) + left
        if team is not None:
            by_team = facts.teams.setdefault(pid, {})
            by_team[team] = by_team.get(team, 0.0) + total

    # Charge saisie : sommée dans la base
    for pid, team, vendor, total, left in session.execute(
        select(
            Task.project_id,
            Task.team_id,
            Task.vendor,
            func.sum(Task.effort),
            func.sum(Task.effort * (100 - progress) / 100.0),
        )
        .where(*base, Task.effort.is_not(None))
        .group_by(Task.project_id, Task.team_id, Task.vendor)
    ):
        add(pid, team, vendor, float(total or 0), float(left or 0))
    # Charge par défaut : un jour-homme par jour ouvré, d'après les dates (un décompte par groupe)
    for pid, team, vendor, start, end, done, n in session.execute(
        select(
            Task.project_id,
            Task.team_id,
            Task.vendor,
            Task.start_date,
            Task.end_date,
            progress,
            func.count(Task.id),
        )
        .where(*base, Task.effort.is_(None))
        .group_by(
            Task.project_id, Task.team_id, Task.vendor, Task.start_date, Task.end_date, progress
        )
    ):
        days = count_working_days(start, end) * n
        add(pid, team, vendor, days, days * (1 - (done or 0) / 100))
    # Jalons protégés non atteints, avec une date due
    for pid, planned, due in session.execute(
        select(Task.project_id, Task.start_date, Task.due_date).where(
            Task.tenant_id == tenant_id,
            Task.kind == TaskKind.milestone,
            Task.milestone_kind.is_not(None),
            Task.milestone_kind != MilestoneKind.internal,
            Task.done.is_(False),
            Task.due_date.is_not(None),
        )
    ):
        facts.due.setdefault(pid, []).append((planned, due))
    return facts


#: Charge de l'organisation déjà lue dans cette requête (1.2.0, profilage) : la liste des projets
#: et le cumul des programmes la lisaient chacun. Propre à la session de la requête, oubliée à
#: toute écriture, validation ou annulation, comme l'arbre (`api._forget_tree`)
LOAD = "setline.load"


def request_load(session, tenant_id) -> tuple[dict, LoadFacts]:
    """Profils de charge et charge des tâches, lus une fois par requête."""
    cached = session.info.get(LOAD)
    if cached and cached[0] == tenant_id:
        return cached[1], cached[2]
    profiles = _profiles(session, tenant_id) or {}
    facts = load_facts(session, tenant_id)
    session.info[LOAD] = (tenant_id, profiles, facts)
    return profiles, facts


def _profiles(session, tenant_id) -> dict | None:
    """Profils de charge de toute l'organisation en une requête (B-24, rc.26) : par projet,
    (mois, jours, équipe)."""
    out: dict = {}
    for pid, month, days, team in session.execute(
        select(LoadProfile.project_id, LoadProfile.month, LoadProfile.days, LoadProfile.team_id)
        .where(LoadProfile.tenant_id == tenant_id)
        .order_by(LoadProfile.project_id, LoadProfile.month)
    ):
        out.setdefault(pid, []).append((month, days, team))
    return out
