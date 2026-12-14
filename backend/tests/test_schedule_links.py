"""Quatre types de liens (0.4.0) : cas jumeaux de `frontend/src/gantt/schedule.links.test.ts`.

Mêmes cas des deux côtés, en jours depuis le lundi 4 janvier 2027 : A occupe les jours 0 à 4
(lundi à vendredi), B commence le jour 1 et dure trois jours. Le serveur fait foi, l'écran ne doit
pas faire sauter la barre au retour de l'enregistrement.
"""

import uuid
from datetime import date, timedelta

import pytest

from app.core.holidays import WorkCalendar
from app.models import Dependency, Task, TaskKind
from app.planning.schedule import CycleError, propagate, shift_working

ORIGIN = date(2027, 1, 4)  # lundi, aucun jour férié dans les deux semaines suivantes
CAL = WorkCalendar()

# (type, décalage, calendrier ouvré, premier jour de B attendu, dernier jour de B attendu)
CASES = [
    ("FS", 0, False, 5, 7),
    ("FS", 2, False, 7, 9),
    ("FS", -2, False, 3, 5),
    ("SS", 0, False, 1, 3),
    ("SS", 2, False, 2, 4),
    ("FF", 0, False, 2, 4),
    ("FF", 3, False, 5, 7),
    ("SF", 0, False, 1, 3),
    ("SF", 6, False, 3, 5),
    ("FS", 0, True, 7, 9),
    ("FS", 2, True, 9, 11),
    ("FS", -1, True, 4, 8),
    ("SS", 2, True, 2, 4),
    ("FF", 0, True, 2, 4),
    ("FF", 1, True, 3, 7),
    ("SF", 5, True, 2, 4),
]


def day(n: int) -> date:
    return ORIGIN + timedelta(days=n)


def item(name, first, last, kind=TaskKind.task):
    return Task(
        id=uuid.uuid4(), name=name, kind=kind, start_date=day(first), end_date=day(last), progress=0
    )


def link(a, b, kind="FS", lag=0):
    return Dependency(
        id=uuid.uuid4(), predecessor_id=a.id, successor_id=b.id, lag_days=lag, link_type=kind
    )


@pytest.mark.parametrize("kind,lag,worked,first,last", CASES)
def test_four_link_types(kind, lag, worked, first, last):
    a, b = item("A", 0, 4), item("B", 1, 3)
    propagate([a, b], [link(a, b, kind, lag)], CAL if worked else None)
    assert (b.start_date, b.end_date) == (day(first), day(last))
    assert (a.start_date, a.end_date) == (day(0), day(4))  # le prédécesseur ne bouge pas


def test_a_milestone_finishes_with_its_predecessor():
    a, m = item("A", 0, 4), item("Recette", 0, 0, TaskKind.milestone)
    propagate([a, m], [link(a, m, "FF")], CAL)
    assert m.start_date == m.end_date == day(5)


def test_a_link_never_pulls_back():
    a, b = item("A", 0, 4), item("B", 10, 12)
    propagate([a, b], [link(a, b, "SS", -5)], CAL)
    assert b.start_date == day(10)


def test_loops_are_refused_whatever_the_types():
    a, b = item("A", 0, 4), item("B", 1, 3)
    with pytest.raises(CycleError):
        propagate([a, b], [link(a, b, "SS"), link(b, a, "FF")])


def test_shift_working_crosses_the_weekend_both_ways():
    saturday = day(5)
    assert shift_working(CAL, saturday, 0) == saturday
    assert shift_working(CAL, saturday, 1) == day(8)  # lundi franchi : mardi
    assert shift_working(CAL, saturday, -1) == day(4)  # début du vendredi


def test_existing_links_without_type_stay_finish_to_start():
    a, b = item("A", 0, 4), item("B", 1, 3)
    plain = Dependency(id=uuid.uuid4(), predecessor_id=a.id, successor_id=b.id, lag_days=0)
    propagate([a, b], [plain], CAL)
    assert b.start_date == day(7)


def _update(task, **fields):
    from app.planning.schemas import TaskUpdate

    return TaskUpdate(id=task.id, **fields)


def test_actual_dates_are_proposed_by_progress_with_a_reference():
    """0.4.0 : quitter 0 % propose le début réel, atteindre 100 % la fin réelle ; jamais sans
    référence figée, jamais par-dessus une date saisie (jumeau de `withProgress`)."""
    from app.planning.actual import apply_actual

    today = day(9)
    t = item("T", 0, 4)
    t.progress = 30
    apply_actual(t, _update(t, progress=30), 0, today, referenced=True)
    assert (t.actual_start, t.actual_end) == (today, None)
    t.progress = 100
    apply_actual(t, _update(t, progress=100), 30, today, referenced=True)
    assert (t.actual_start, t.actual_end) == (today, today)
    # D'un coup à 100 % : le début réel est le plus tôt du début prévu et du jour
    u = item("U", 0, 4)
    u.progress = 100
    apply_actual(u, _update(u, progress=100), 0, today, referenced=True)
    assert (u.actual_start, u.actual_end) == (day(0), today)
    # Sans référence : rien n'est proposé ; une date envoyée l'emporte, `null` la retire
    v = item("V", 0, 4)
    v.progress = 50
    apply_actual(v, _update(v, progress=50), 0, today, referenced=False)
    assert v.actual_start is None
    apply_actual(v, _update(v, actual_start=day(2)), 50, today, referenced=True)
    assert v.actual_start == day(2)
    apply_actual(v, _update(v, actual_start=None), 50, today, referenced=True)
    assert v.actual_start is None


def test_actual_end_before_actual_start_is_refused():
    from fastapi import HTTPException

    from app.planning.actual import apply_actual

    t = item("T", 0, 4)
    t.progress = 0
    with pytest.raises(HTTPException):
        apply_actual(t, _update(t, actual_start=day(3), actual_end=day(1)), 0, day(5), True)
