"""Interventions exceptionnelles un jour non travaillé (1.1.8, option B de
docs/etudes/interventions-exceptionnelles.md) : modules purs, sans base."""

import uuid
from datetime import date

import pytest
from fastapi import HTTPException

from app.core.holidays import WorkCalendar
from app.models import Dependency, Task, TaskKind
from app.planning.schedule import propagate
from app.resources import weekly
from app.resources.time_kinds import kind_for
from app.resources.workload import Work, load_months

CAL = WorkCalendar()
FRIDAY, SATURDAY, MONDAY = date(2027, 1, 8), date(2027, 1, 9), date(2027, 1, 11)
HOLIDAY = date(2027, 5, 6)  # Ascension, un jeudi


def task(name, start, end, **extra):
    return Task(
        id=uuid.uuid4(),
        name=name,
        kind=TaskKind.task,
        start_date=start,
        end_date=end,
        progress=0,
        **extra,
    )


def link(a, b):
    return Dependency(id=uuid.uuid4(), predecessor_id=a.id, successor_id=b.id, lag_days=0)


def test_an_exceptional_task_keeps_its_weekend_date():
    """Une intervention liée à une tâche finie le vendredi démarre le samedi ; une tâche
    ordinaire, le lundi."""
    a = task("Préparation", date(2027, 1, 4), FRIDAY)
    switch = task("Bascule", date(2027, 1, 5), date(2027, 1, 5), exceptional=True)
    usual = task("Recette", date(2027, 1, 5), date(2027, 1, 5))
    propagate([a, switch, usual], [link(a, switch), link(a, usual)], CAL)
    assert (switch.start_date, switch.end_date) == (SATURDAY, SATURDAY)
    assert usual.start_date == MONDAY


def test_a_non_working_day_needs_a_kind():
    for day in (SATURDAY, HOLIDAY, date(2027, 1, 7)):
        closed = WorkCalendar(days_off=frozenset({date(2027, 1, 7)}))
        with pytest.raises(HTTPException) as refused:
            kind_for(closed, day, None, None, False)
        assert refused.value.status_code == 422
        assert kind_for(closed, day, "on_call", None, False) == "on_call"
    # Explicitement « normal » un jour non travaillé : refusé
    with pytest.raises(HTTPException):
        kind_for(CAL, SATURDAY, "normal", None, False)
    # Un temps d'avant la 1.1.8 se corrige sans type et reste « normal »
    assert kind_for(CAL, SATURDAY, None, "normal", False) == "normal"
    # Un temps typé garde son type
    assert kind_for(CAL, SATURDAY, None, "overtime", False) == "overtime"


def test_a_working_day_stays_normal_and_a_vendor_has_one_kind():
    assert kind_for(CAL, FRIDAY, None, None, False) == "normal"
    with pytest.raises(HTTPException) as refused:
        kind_for(CAL, FRIDAY, "overtime", None, False)
    assert refused.value.status_code == 422
    with pytest.raises(HTTPException) as refused:
        kind_for(CAL, SATURDAY, "on_call", None, True)
    assert refused.value.status_code == 403
    assert kind_for(CAL, SATURDAY, "intervention", None, True) == "intervention"
    # « normal » demandé par un prestataire : le type manque, pas un type interdit
    with pytest.raises(HTTPException) as refused:
        kind_for(CAL, SATURDAY, "normal", None, True)
    assert refused.value.status_code == 422


def test_exceptional_load_is_outside_capacity():
    """Hors capacité : ni dans la charge ni dans la surcharge, sur sa ligne à part, étalée sur
    ses jours calendaires, week-end compris."""
    today = date(2027, 1, 4)
    base = weekly.monday(today)
    rare = Work(SATURDAY, date(2027, 1, 10), 0, 2.0, exceptional=True)
    usual = Work(today, FRIDAY, 0, 5.0)
    assert weekly.load_weeks([rare, usual], base, today, 2) == [5.0, 0.0]
    assert weekly.exceptional_weeks([rare, usual], base, today, 2) == [2.0, 0.0]
    assert load_months([rare], base, today, 1) == [0.0]
    by_project = weekly.by_project([rare], base, today, 2)
    assert by_project == {}
    caps = weekly.capacity_weeks([], base, today, 2, 100, 0)
    assert weekly.verdict(weekly.load_weeks([rare], base, today, 2), caps, 100).over_weeks == 0


def test_an_unknown_kind_is_refused():
    from pydantic import ValidationError

    from app.resources.timesheet import TimeIn

    with pytest.raises(ValidationError):
        TimeIn(task_id=uuid.uuid4(), day=SATURDAY, half_days=1, kind="paie")
