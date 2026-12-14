"""Métriques agiles (module pur)."""

from datetime import date

from app.agile.agile import (
    Flow,
    Item,
    SprintFacts,
    burndown,
    burnup,
    cumulative_flow,
    default_definitions,
    flow_times,
    missing,
    velocity,
)

D = date(2027, 3, 1)


def d(n):
    return date(2027, 3, n)


def test_burndown_follows_done_points_until_today():
    items = [Item(5, d(2)), Item(3, d(4)), Item(8)]
    rows = burndown(items, d(1), d(5), d(3))
    assert [r["ideal"] for r in rows] == [16, 12, 8, 4, 0]
    assert [r["remaining"] for r in rows] == [16, 11, 11, None, None]


def test_burnup_shows_scope_changes():
    items = [Item(5, d(2)), Item(3, added_on=d(3))]
    rows = burnup(items, d(1), d(4), d(3))
    assert [(r["scope"], r["done"]) for r in rows] == [(5, 0), (5, 5), (8, 5), (None, None)]


def test_velocity_excludes_the_lull_and_open_sprints():
    sprints = [
        SprintFacts("S1", "sprint", "closed", 20, 18),
        SprintFacts("S2", "sprint", "closed", 22, 21),
        SprintFacts("Lull", "lull", "closed", None, None),
        SprintFacts("S3", "sprint", "closed", 20, 19),
        SprintFacts("S4", "sprint", "active", 21, 8),
    ]
    v = velocity(sprints)
    assert [r["name"] for r in v["sprints"]] == ["S1", "S2", "S3"]
    assert v["average"] == round((18 + 21 + 19) / 3, 1)
    assert v["excluded"] == ["Lull"]
    assert velocity([])["average"] is None


def test_cumulative_flow_and_flow_times():
    flows = [
        Flow(d(1), [(d(2), "doing"), (d(4), "done")]),
        Flow(d(2), [(d(3), "doing")]),
        Flow(d(5)),
    ]
    rows = cumulative_flow(flows, d(1), d(5))
    assert [(r["todo"], r["doing"], r["done"]) for r in rows] == [
        (1, 0, 0),
        (1, 1, 0),
        (0, 2, 0),
        (0, 1, 1),
        (1, 1, 1),
    ]
    times = flow_times([(d(1), d(2), d(4)), (d(1), d(3), d(9)), (d(2), None, None)])
    assert times["lead"] == {"count": 2, "average": 5.5, "p85": 8}
    assert times["cycle"]["average"] == 4.0


def test_definitions_and_missing_criteria():
    defs = default_definitions()
    assert len(defs["dor"]) == 4 and len(defs["dod"]) == 4
    assert missing(["code", "tests"], defs["dod"]) == [
        "Recette faite par le responsable du besoin",
        "Documentation et aide à jour",
    ]
