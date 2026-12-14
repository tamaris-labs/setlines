"""Pilotage du programme (0.6.8) : fonctions pures, par table de cas."""

import pytest

from app.agile import program_figures as pf


@pytest.mark.parametrize(
    ("state", "strategy", "owner", "expected"),
    [
        # 1. maîtrisé l'emporte sur tout
        ("controlled", "accept", True, pf.RESOLVED),
        ("controlled", None, False, pf.RESOLVED),
        # 2. accepter
        ("identified", "accept", False, pf.ACCEPTED),
        ("treating", "accept", True, pf.ACCEPTED),
        ("occurred", "accept", False, pf.ACCEPTED),
        # 3. réduire, éviter, transférer
        ("identified", "reduce", False, pf.MITIGATED),
        ("treating", "avoid", True, pf.MITIGATED),
        ("occurred", "transfer", False, pf.MITIGATED),
        # 4. porteur ou en traitement
        ("identified", None, True, pf.OWNED),
        ("treating", None, False, pf.OWNED),
        ("occurred", None, True, pf.OWNED),
        # 5. le reste
        ("identified", None, False, pf.OPEN),
        ("occurred", None, False, pf.OPEN),
        (None, None, False, pf.OPEN),
    ],
)
def test_risk_class(state, strategy, owner, expected):
    assert pf.risk_class(state, strategy, owner) == expected


def test_classes_are_labelled_in_display_order():
    assert [pf.CLASS_LABEL[c] for c in pf.CLASSES] == [
        "À traiter",
        "Résolus",
        "Pris en charge",
        "Acceptés",
        "Atténués",
    ]


@pytest.mark.parametrize(
    ("notes", "expected"),
    [
        ((9, 8, 5, 5), 4.4),
        ((7, 4, 2, 3), 4.3),
        ((6, 3, 1, 5), 2.0),
        ((1, 1, 1, 10), 0.3),
        ((None, 8, 5, 5), None),
        ((9, None, 5, 5), None),
        ((9, 8, None, 5), None),
        ((9, 8, 5, None), None),
        ((9, 8, 5, 0), None),
    ],
)
def test_priority(notes, expected):
    assert pf.priority(*notes) == expected


@pytest.mark.parametrize(
    ("done", "iteration", "needed", "expected"),
    [
        (False, 5, 4, pf.CONFLICT),
        (False, 4, 4, pf.ON_TIME),
        (False, 2, 4, pf.ON_TIME),
        (False, 3, None, pf.ON_TIME),
        (False, None, 4, pf.UNPLANNED),
        (False, None, None, pf.UNPLANNED),
        (True, 2, 2, pf.DELIVERED),
        (True, None, 2, pf.DELIVERED),
        (True, 5, 4, pf.DELIVERED_LATE),
    ],
)
def test_dependency_state(done, iteration, needed, expected):
    assert pf.dependency_state(pf.Provider(done, iteration), needed) == expected
    assert pf.DEPENDENCY_LABEL[expected]


def test_side_label_hides_invisible_teams():
    teams = [("a", "Équipe Portail"), ("s", "Équipe Secrète")]
    assert pf.side_label("Compte unique", teams, {"a"}) == "Compte unique · Équipe Portail"
    assert pf.side_label("Compte unique", teams, {"a", "s"}) == (
        "Compte unique · Équipe Portail, Équipe Secrète"
    )
    # Toutes invisibles : rien ne sort, l'appelant écrit « Une autre équipe »
    assert pf.side_label("Projet caché", [("s", "Équipe Secrète")], {"a"}) is None
    # Sans story : le nom de la feature seul
    assert pf.side_label("À venir", [], {"a"}) == "À venir"
