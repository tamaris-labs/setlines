"""Écriture d'un planning au format XML de MS Project (MSPDI), symétrique de `msproject.py` (0.4.0).

Module pur, sans base de données : il reçoit le planning tel que la personne le lit (`PlanOut`,
déjà filtré par les droits) et le calendrier ouvré de l'organisation. Le fichier s'ouvre dans
MS Project par « Fichier › Ouvrir » (type XML), et se réimporte dans Setlines sans écart.

Écrit : phases (tâches récapitulatives), tâches, jalons, liens typés avec décalage, durées en jours
ouvrés, calendrier de l'organisation (jours fériés et non travaillés), avancement, dates réelles,
responsable (en ressource). Jamais de montant ni de coût, ni rien que le planning lu ne montre.
"""

from __future__ import annotations

import unicodedata
from datetime import date
from xml.etree import ElementTree

from app.core.holidays import WorkCalendar, holidays_of
from app.planning.assignments import parse_owner
from app.planning.schemas import PlanOut, TaskOut

NS = "http://schemas.microsoft.com/project"
MINUTES_PER_DAY = 480
#: Type de lien Setlines → code MS Project (inverse de `msproject.LINK_TYPES`)
LINK_CODES = {"FF": "0", "FS": "1", "SF": "2", "SS": "3"}
MEDIA_TYPE = "application/xml"


def _add(parent: ElementTree.Element, tag: str, text: object | None = None) -> ElementTree.Element:
    node = ElementTree.SubElement(parent, tag)
    if text is not None:
        node.text = str(text)
    return node


def _start(day: date) -> str:
    return f"{day.isoformat()}T08:00:00"


def _finish(day: date) -> str:
    return f"{day.isoformat()}T17:00:00"


def _ordered(plan: PlanOut) -> list[tuple[TaskOut, int]]:
    """Éléments dans l'ordre de l'écran, chacun avec son niveau : une phase suivie des siens."""
    items = sorted(plan.tasks, key=lambda t: (t.sort_order, t.start_date))
    shown = {t.id for t in items}
    children: dict = {}
    for t in items:
        if t.parent_id in shown:
            children.setdefault(t.parent_id, []).append(t)
    out: list[tuple[TaskOut, int]] = []
    for t in items:
        if t.parent_id in shown:
            continue
        out.append((t, 1))
        out.extend((c, 2) for c in children.get(t.id, []))
    return out


def _calendar(root: ElementTree.Element, calendar: WorkCalendar, first: date, last: date) -> None:
    """Calendrier « Standard » : lundi à vendredi, 8 h - 12 h et 13 h - 17 h, hors fériés de la
    région et jours non travaillés de l'organisation sur la durée du planning."""
    calendars = _add(root, "Calendars")
    cal = _add(calendars, "Calendar")
    _add(cal, "UID", 1)
    _add(cal, "Name", "Standard")
    _add(cal, "IsBaseCalendar", 1)
    days = _add(cal, "WeekDays")
    for day_type in range(1, 8):  # 1 : dimanche … 7 : samedi
        week_day = _add(days, "WeekDay")
        _add(week_day, "DayType", day_type)
        working = day_type not in (1, 7)
        _add(week_day, "DayWorking", int(working))
        if working:
            times = _add(week_day, "WorkingTimes")
            for start, end in (("08:00:00", "12:00:00"), ("13:00:00", "17:00:00")):
                slot = _add(times, "WorkingTime")
                _add(slot, "FromTime", start)
                _add(slot, "ToTime", end)
    closed = {d for d in calendar.days_off if first <= d <= last}
    for year in range(first.year, last.year + 1):
        closed |= {d for d in holidays_of(year, calendar.region) if first <= d <= last}
    exceptions = _add(cal, "Exceptions")
    for day in sorted(d for d in closed if d.weekday() < 5):
        exc = _add(exceptions, "Exception")
        _add(exc, "EnteredByOccurrences", 0)
        period = _add(exc, "TimePeriod")
        _add(period, "FromDate", f"{day.isoformat()}T00:00:00")
        _add(period, "ToDate", f"{day.isoformat()}T23:59:00")
        _add(exc, "Occurrences", 1)
        _add(exc, "Name", "Jour non travaillé")
        _add(exc, "Type", 1)
        _add(exc, "DayWorking", 0)


def write_msproject(plan: PlanOut, calendar: WorkCalendar) -> bytes:
    """Le planning lu, en XML de MS Project."""
    ElementTree.register_namespace("", NS)
    root = ElementTree.Element(f"{{{NS}}}Project")

    def add(parent, tag, text=None):
        return _add(parent, f"{{{NS}}}{tag}", text)

    ordered = _ordered(plan)
    first = min((t.start_date for t, _ in ordered), default=plan.start_date or date.today())
    last = max((t.end_date for t, _ in ordered), default=plan.end_date or first)
    add(root, "Name", f"{plan.project_name}.xml")
    add(root, "Title", plan.project_name)
    add(root, "ScheduleFromStart", 1)
    add(root, "StartDate", _start(first))
    add(root, "FinishDate", _finish(last))
    add(root, "CalendarUID", 1)
    add(root, "MinutesPerDay", MINUTES_PER_DAY)
    add(root, "MinutesPerWeek", MINUTES_PER_DAY * 5)
    add(root, "DaysPerMonth", 20)
    # Les éléments de `_add` sont créés sans espace de noms : on les y range après coup
    holder = ElementTree.Element("holder")
    _calendar(holder, calendar, first, last)
    root.append(_qualified(holder[0]))

    uid = {t.id: n for n, (t, _) in enumerate(ordered, start=1)}
    preds: dict = {}
    for d in plan.dependencies:
        if d.predecessor_id in uid and d.successor_id in uid:
            preds.setdefault(d.successor_id, []).append(d)

    tasks = add(root, "Tasks")
    summary = add(tasks, "Task")
    for tag, text in (
        ("UID", 0),
        ("ID", 0),
        ("Name", plan.project_name),
        ("OutlineLevel", 0),
        ("Summary", 1),
        ("Start", _start(first)),
        ("Finish", _finish(last)),
    ):
        add(summary, tag, text)
    # Ressources (0.4.2) : les personnes affectées et leur part, sinon le responsable importé
    who = {p.id: p.name for p in plan.people}
    owners: dict[str, list[tuple[int, int]]] = {}
    for t, level in ordered:
        n = uid[t.id]
        node = add(tasks, "Task")
        add(node, "UID", n)
        add(node, "ID", n)
        add(node, "Name", t.name)
        add(node, "OutlineLevel", level)
        phase, milestone = t.kind == "phase", t.kind == "milestone"
        add(node, "Summary", int(phase))
        add(node, "Milestone", int(milestone))
        add(node, "Start", _start(t.start_date))
        add(node, "Finish", _finish(t.end_date))
        days = 0 if milestone else calendar.working_length(t.start_date, t.end_date)
        add(node, "Duration", f"PT{days * MINUTES_PER_DAY // 60}H0M0S")
        add(node, "DurationFormat", 7)  # jours
        add(node, "PercentComplete", 100 if milestone and t.done else t.progress)
        if t.actual_start:
            add(node, "ActualStart", _start(t.actual_start))
        if t.actual_end:
            add(node, "ActualFinish", _finish(t.actual_end))
        for d in preds.get(t.id, []):
            lag = d.lag_days
            # Un jalon posé le jour où finit son prédécesseur s'écrit sans décalage dans
            # MS Project ; l'import le replace au même jour (décalage -1 de Setlines)
            if milestone and d.link_type == "FS" and lag == -1:
                lag = 0
            link = add(node, "PredecessorLink")
            add(link, "PredecessorUID", uid[d.predecessor_id])
            add(link, "Type", LINK_CODES.get(d.link_type, "1"))
            add(link, "CrossProject", 0)
            add(link, "LinkLag", lag * MINUTES_PER_DAY * 10)  # dixièmes de minute
            add(link, "LagFormat", 7)
        if not phase:
            for name, pct in _resources(t, who):
                owners.setdefault(name, []).append((n, pct))

    resources = add(root, "Resources")
    blank = add(resources, "Resource")
    add(blank, "UID", 0)
    add(blank, "ID", 0)
    assignments = add(root, "Assignments")
    count = 0
    for r, (name, items) in enumerate(sorted(owners.items()), start=1):
        res = add(resources, "Resource")
        add(res, "UID", r)
        add(res, "ID", r)
        add(res, "Name", name)
        for task_uid, pct in items:
            count += 1
            a = add(assignments, "Assignment")
            add(a, "UID", count)
            add(a, "TaskUID", task_uid)
            add(a, "ResourceUID", r)
            add(a, "Units", f"{pct / 100:g}")
    body = ElementTree.tostring(root, encoding="unicode")
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + body).encode()


def _resources(t: TaskOut, who: dict) -> list[tuple[str, int]]:
    """Personnes d'une tâche et leur part : ses affectations, sa personne, ou le responsable
    venu d'un import (« Alice (50 %), Bob »)."""
    if t.assignments:
        return [(who[a.user_id], a.allocation_pct) for a in t.assignments if a.user_id in who]
    if t.assignee_id and t.assignee_id in who:
        return [(who[t.assignee_id], 100)]
    return parse_owner(t.owner)


def _qualified(node: ElementTree.Element) -> ElementTree.Element:
    """Range un élément et ses descendants dans l'espace de noms de MS Project."""
    for el in node.iter():
        if not el.tag.startswith("{"):
            el.tag = f"{{{NS}}}{el.tag}"
    return node


def file_name(plan: PlanOut, today: date) -> str:
    ascii_name = unicodedata.normalize("NFKD", plan.project_name).encode("ascii", "ignore").decode()
    stem = "-".join("".join(c if c.isalnum() else " " for c in ascii_name.lower()).split())
    return f"planning-{stem or 'projet'}-{today.isoformat()}.xml"
