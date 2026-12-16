"""1.1.7 : moteur d'arbitrage, revue externe B du 15/12 (B01, B03).

B01 : un projet non démarré attend la fin de ceux dont il dépend, quel que soit son chemin
(ralenti, sans charge, suspendu avec reprise). B03 : un projet protégé ou commencé dont le
prédécesseur n'a pas de fin connue garde ses dates, avec une alerte.
"""

import pytest

from app.arbitrage.peak import Item, run

CAP = {"infra": [10.0] * 12}


def item(id, start, months, *, started=False, **kw):
    anchor = 0 if started else start
    return Item(
        id=id,
        anchor=anchor,
        start=start,
        end=start + len(months) - 1,
        profile={"infra": list(months)} if months else {},
        started=started,
        **kw,
    )


def _a():
    """A : 2 j/h par mois, de M1 à M3."""
    return item("a", 1, [2, 2, 2])


def test_standard_successor_waits():
    """Témoin : le chemin ordinaire attendait déjà."""
    b = item("b", 1, [2, 2], after=["a"])
    r = run([b, _a()], CAP, horizon=12)
    assert r.placements["b"].start == 4


def test_slowed_successor_waits_for_its_predecessor():
    b = item("b", 1, [2, 2], after=["a"], slow=0.5)
    r = run([b, _a()], CAP, horizon=12)
    assert r.placements["b"].state == "planned"
    assert r.placements["b"].start == 4
    assert min(r.placements["b"].consumed["infra"]) >= 4


def test_successor_without_load_is_shifted_after_its_predecessor():
    b = item("b", 1, [], after=["a"])
    b.end = 2  # deux mois, sans charge déclarée
    r = run([b, _a()], CAP, horizon=12)
    assert (r.placements["b"].start, r.placements["b"].end) == (4, 5)


def test_successor_without_load_and_blocked_predecessor_is_reported():
    a = item("a", 1, [2], status="suspended")
    b = item("b", 1, [], after=["a"])
    r = run([b, a], CAP, horizon=12)
    assert r.placements["b"].state == "unplannable"
    assert ("b", "a", "blocked") in r.broken


def test_resume_before_the_end_of_the_predecessor_waits():
    """La dépendance l'emporte sur la reprise d'un projet non démarré."""
    b = item("b", 1, [2, 2], after=["a"], status="suspended", resume=2)
    r = run([b, _a()], CAP, horizon=12)
    assert r.placements["b"].start == 4


def test_resume_without_capacity_stays_unplannable():
    full = {"infra": [10.0, 10.0, 10.0] + [0.0] * 9}
    b = item("b", 1, [2, 2], after=["a"], status="suspended", resume=2)
    r = run([b, _a()], full, horizon=12)
    assert r.placements["b"].state == "unplannable"


def test_started_slowed_successor_keeps_its_course_with_an_alert():
    """Déjà engagé : il ne bouge pas, la dépendance non tenue est signalée."""
    b = item("b", -1, [2, 2], started=True, after=["a"], slow=0.5)
    r = run([b, _a()], CAP, horizon=12)
    assert r.placements["b"].start == -1
    assert ("b", "a", "overlap") in r.broken


@pytest.mark.parametrize(
    "pred",
    [
        item("a", 1, [2], status="suspended"),  # suspendu sans reprise
        item("a", 1, [10] * 20),  # au-delà de l'horizon : non planifiable
    ],
)
def test_protected_successor_of_an_endless_predecessor_is_reported(pred):
    b = item("b", 2, [1, 1], after=["a"], protected=True)
    r = run([pred, b], CAP, horizon=12)
    assert r.placements["b"].state == "protected"
    assert (r.placements["b"].start, r.placements["b"].end) == (2, 3)
    assert ("b", "a", "undetermined") in r.broken


def test_started_successor_of_an_endless_predecessor_is_reported():
    a = item("a", 1, [2], status="suspended")
    b = item("b", 0, [1, 1], started=True, after=["a"])
    r = run([a, b], CAP, horizon=12)
    assert ("b", "a", "undetermined") in r.broken


def test_stopped_predecessor_raises_no_alert():
    """Témoin : un prédécesseur arrêté fait tomber la dépendance."""
    a = item("a", 1, [2], status="stopped")
    b = item("b", 2, [1, 1], after=["a"], protected=True)
    r = run([a, b], CAP, horizon=12)
    assert r.broken == []
