"""Calculs purs d'un incrément à l'échelle (0.6.7, § 12.38) : prévisibilité, état d'une feature,
répartition réalisée d'une équipe. Tables de cas."""

from datetime import date

import pytest

from app.agile import increment_figures as fig

Obj = fig.Objective


@pytest.mark.parametrize(
    ("objectives", "closed", "expected"),
    [
        # Avant la clôture : non calculée
        ([Obj(True, 8, 8)], False, None),
        # Sans objectif engagé : non calculée
        ([Obj(False, 3, 3)], True, None),
        ([], True, None),
        # Engagé sans valeur prévue : non calculée
        ([Obj(True, None, 5)], True, None),
        # Obtenu ÷ prévu des engagés
        ([Obj(True, 8, 6), Obj(True, 5, 5)], True, 11 / 13),
        # Le non engagé compte seulement au numérateur
        ([Obj(True, 8, 8), Obj(False, 3, 3)], True, 11 / 8),
        # Valeur obtenue manquante : zéro
        ([Obj(True, 10, None)], True, 0.0),
    ],
)
def test_predictability(objectives, closed, expected):
    got = fig.predictability(objectives, closed)
    assert got == pytest.approx(expected) if expected is not None else got is None


END = date(2027, 3, 12)


@pytest.mark.parametrize(
    ("done", "total", "started", "end", "today", "state"),
    [
        (0, 0, 0, END, date(2027, 2, 1), fig.UPCOMING),
        (0, 3, 0, END, date(2027, 2, 1), fig.UPCOMING),
        (0, 3, 1, END, date(2027, 2, 1), fig.ONGOING),
        (1, 3, 1, END, date(2027, 2, 1), fig.ONGOING),
        (3, 3, 3, END, date(2027, 4, 1), fig.DONE),
        (2, 3, 3, END, date(2027, 3, 13), fig.LATE),
        (0, 0, 0, END, date(2027, 3, 13), fig.LATE),
        (0, 2, 0, None, date(2030, 1, 1), fig.UPCOMING),
    ],
)
def test_feature_state(done, total, started, end, today, state):
    assert fig.feature_state(done, total, started, end, today) == state


def test_split_of_one_team():
    D = fig.Done
    assert fig.split([]) is None
    assert fig.split([D(0, "feature")]) is None
    out = fig.split([D(6, "feature"), D(2, "enabler"), D(2, "maintenance")])
    assert out == {"feature": 60.0, "enabler": 20.0, "maintenance": 20.0}
