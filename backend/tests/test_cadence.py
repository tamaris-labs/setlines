"""Cadence d'un programme à l'échelle et disponibilité d'une équipe (0.6.6) : calculs purs."""

from datetime import date

from app.agile import cadence
from app.agile.cadence import SprintSpan
from app.core.availability import Away, person_days, team_capacity

START = date(2027, 1, 4)  # un lundi


def test_an_increment_splits_into_iterations_then_innovation():
    its = cadence.iterations(START, 5, 2, True)
    assert [i.number for i in its] == [1, 2, 3, 4, 5, 6]
    assert its[0].start == START and its[0].end == date(2027, 1, 17)
    assert its[1].start == date(2027, 1, 18)
    assert its[-1].ip and not any(i.ip for i in its[:-1])
    assert cadence.increment_end(START, 5, 2, True) == its[-1].end
    assert cadence.next_start(its[-1].end) == date(2027, 3, 29)
    assert len(cadence.iterations(START, 4, 3, False)) == 4


def test_alignment_is_read_with_a_weekend_of_slack():
    its = cadence.iterations(START, 5, 2, True)
    # Lundi au vendredi de la deuxième semaine : aligné (fin dimanche, deux jours d'écart)
    assert cadence.aligned(date(2027, 1, 4), date(2027, 1, 15), its)
    assert not cadence.aligned(date(2027, 1, 6), date(2027, 1, 20), its)
    # L'itération « innovation et planification » n'aligne aucun sprint
    ip = its[-1]
    assert not cadence.aligned(ip.start, ip.end, its)
    assert cadence.placed(date(2027, 1, 6), date(2027, 1, 20), its).number == 1


def test_realignment_only_offers_planned_sprints_not_started():
    its = cadence.iterations(START, 5, 2, True)
    today = date(2027, 1, 20)
    sprints = [
        SprintSpan("clos", "sprint", "closed", date(2027, 1, 4), date(2027, 1, 15)),
        SprintSpan("actif", "sprint", "active", date(2027, 1, 18), date(2027, 1, 29)),
        SprintSpan("prevu", "sprint", "planned", date(2027, 2, 4), date(2027, 2, 17)),
        SprintSpan("inter", "lull", "planned", date(2027, 2, 18), date(2027, 2, 19)),
        SprintSpan("aligne", "sprint", "planned", date(2027, 3, 1), date(2027, 3, 12)),
    ]
    offered = cadence.proposals(sprints, its, today)
    assert [sid for sid, _ in offered] == ["prevu"]
    # Itération 3 (1er au 14 février) : là où il passe le plus de jours
    assert offered[0][1].number == 3
    # Un sprint commencé n'est jamais proposé, même prévu
    late = [SprintSpan("x", "sprint", "planned", date(2027, 1, 19), date(2027, 2, 1))]
    assert cadence.proposals(late, its, today) == []


def test_capacity_takes_absences_and_half_days_off():
    days = [date(2027, 1, 4), date(2027, 1, 5), date(2027, 1, 6)]
    away = [
        Away("a", date(2027, 1, 5), date(2027, 1, 5), half_day=True),
        Away("b", date(2027, 1, 1), date(2027, 1, 4)),
        Away("b", date(2027, 1, 4), date(2027, 1, 4), half_day=True),  # chevauche : un seul jour
    ]
    assert team_capacity(["a", "b", "c"], away, days) == {"a": 2.5, "b": 2.0, "c": 3.0}
    assert person_days("c", [], []) == 0


def test_realignment_never_lands_on_a_sprint_that_stays():
    """Une itération que touche un sprint qui ne bouge pas (actif décalé, temps calme) n'est pas
    proposée : le recalage ne ferait que chevaucher, ce que les sprints refusent."""
    its = cadence.iterations(START, 5, 2, True)
    today = date(2027, 1, 20)
    sprints = [
        SprintSpan("actif", "sprint", "active", date(2027, 1, 20), date(2027, 2, 2)),
        SprintSpan("prevu", "sprint", "planned", date(2027, 2, 4), date(2027, 2, 17)),
        SprintSpan("inter", "lull", "planned", date(2027, 2, 18), date(2027, 2, 19)),
    ]
    # L'itération 3 touche l'actif, la 4 le temps calme : la 5 est la seule libre
    assert [it.number for _, it in cadence.proposals(sprints, its, today)] == [5]
