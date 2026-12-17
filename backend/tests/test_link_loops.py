"""Boucles par un programme (1.2.0, option C) : logique pure du graphe des feuilles."""

from app.portfolio.link_loops import leaf_graph, loops, new_loop

# P programme (A, B) ; X et Y projets de premier niveau
PARENT = {"P": None, "A": "P", "B": "P", "X": None, "Y": None}
PROG = {"P"}


def test_programme_dependency_reaches_every_leaf():
    g = leaf_graph(PARENT, PROG, [("X", "P")])
    assert g["X"] == {"A", "B"} and g["A"] == set() and "P" not in g


def test_loop_through_programme_is_new():
    before = leaf_graph(PARENT, PROG, [("X", "P")])
    after = leaf_graph(PARENT, PROG, [("X", "P"), ("A", "X")])
    assert loops(after) == [{"A", "X"}]
    assert new_loop(before, after)


def test_existing_loop_does_not_block_other_edits():
    deps = [("X", "P"), ("A", "X")]  # boucle déjà saisie
    before = leaf_graph(PARENT, PROG, deps)
    after = leaf_graph(PARENT, PROG, [*deps, ("Y", "B")])
    assert not new_loop(before, after)


def test_attach_creates_loop():
    deps = [("X", "P"), ("Y", "X")]
    before = leaf_graph(PARENT, PROG, deps)
    after = leaf_graph({**PARENT, "Y": "P"}, PROG, deps)
    assert new_loop(before, after)
