"""Temps qui coûtent (0.5.0, lot 1) : sur un projet à temps validés, seules les semaines validées.

Un projet sans validation des temps (`Project.time_validation` coupé) : tous ses temps coûtent,
comme avant. Avec la validation : un temps ne coûte que si la semaine de la personne sur ce
projet (projet, personne, lundi) est validée (`TimesheetWeek.status == "approved"`) ; sinon il
compte en jours « à valider ». Les temps d'une personne effacée (plus de `user_id`) restent
valorisés comme avant, anonymes (décision 3 de la 0.4.3).

Les trois lecteurs du coût des temps passent par ici : synthèse des temps du projet
(`timesheet.project_time`), charge et coût réalisé (`demand`), retour sur investissement
(`portfolio/benefits`). Aucun coût par personne n'en sort.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import date, timedelta

from sqlalchemy import select

from app.projects.models import Project
from app.resources.models import TimeEntry, TimesheetWeek

Week = tuple[uuid.UUID, uuid.UUID, date]


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def split_validated(
    entries: Iterable[TimeEntry], validating: set[uuid.UUID], approved: set[Week]
) -> tuple[list[TimeEntry], float]:
    """Temps qui coûtent, et jours « à valider » (hors prestataires, qui ne coûtent pas ici)."""
    counted: list[TimeEntry] = []
    pending = 0.0
    for e in entries:
        if (
            e.project_id not in validating
            or e.user_id is None
            or (e.project_id, e.user_id, _monday(e.day)) in approved
        ):
            counted.append(e)
        elif not e.vendor:
            pending += e.half_days / 2
    return counted, pending


def validation_state(session, project_ids: Iterable[uuid.UUID]) -> tuple[set[uuid.UUID], set[Week]]:
    """Projets à temps validés parmi `project_ids`, et leurs semaines validées."""
    ids = list(set(project_ids))
    if not ids:
        return set(), set()
    validating = set(
        session.scalars(
            select(Project.id).where(Project.id.in_(ids), Project.time_validation.is_(True))
        )
    )
    if not validating:
        return validating, set()
    approved = {
        (w.project_id, w.user_id, w.week)
        for w in session.scalars(
            select(TimesheetWeek).where(
                TimesheetWeek.project_id.in_(validating),
                TimesheetWeek.status == "approved",
                TimesheetWeek.user_id.is_not(None),
            )
        )
    }
    return validating, approved


def costing_entries(session, entries: list[TimeEntry]) -> tuple[list[TimeEntry], float]:
    """`split_validated` sur des temps lus en base : ce qui coûte, et les jours à valider."""
    validating, approved = validation_state(session, {e.project_id for e in entries})
    return split_validated(entries, validating, approved)


def time_costs(session, tenant_id: uuid.UUID, project_ids: list[uuid.UUID]) -> dict:
    """Coût des temps qui coûtent, par projet (coût, jours sans taux), en quatre requêtes au plus
    (tout le portefeuille, retour sur investissement)."""
    from app.resources.models import DailyRate
    from app.resources.timesheet import cost_of

    read = session.scalars(select(TimeEntry).where(TimeEntry.project_id.in_(project_ids)))
    entries: dict[uuid.UUID, list] = {}
    for e in costing_entries(session, list(read))[0]:
        entries.setdefault(e.project_id, []).append(e)
    rates = list(session.scalars(select(DailyRate).where(DailyRate.tenant_id == tenant_id)))
    return {pid: cost_of(rows, rates) for pid, rows in entries.items()}


def pending_days(session, project_ids: list[uuid.UUID]) -> dict[uuid.UUID, float]:
    """Jours « à valider » par projet (0.5.0) : saisis, pas encore validés, donc pas comptés dans
    le coût ni la marge. Par projet seulement, jamais par personne."""
    validating, approved = validation_state(session, project_ids)
    if not validating:
        return {}
    out: dict[uuid.UUID, float] = {}
    for e in session.scalars(select(TimeEntry).where(TimeEntry.project_id.in_(validating))):
        _, days = split_validated([e], validating, approved)
        if days:
            out[e.project_id] = out.get(e.project_id, 0.0) + days
    return out
