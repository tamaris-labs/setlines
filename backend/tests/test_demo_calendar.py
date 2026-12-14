"""Jeu de démonstration glissant (arbitrage A7, audit QUAL-001) : un exercice toujours en cours."""

from datetime import date

import pytest

from demo import seed


@pytest.fixture
def at():
    """Place le calendrier de la démonstration à une date du jour donnée."""

    def place(today: date) -> None:
        seed._offset = seed.demo_offset(today)

    yield place
    seed._offset = 0


def test_the_demo_follows_today(at):
    at(date(2026, 10, 29))
    assert seed.demo_offset(date(2026, 10, 29)) == -7
    assert seed._months((1, 6)) == (date(2026, 6, 1), date(2026, 11, 28))
    assert seed.demo_year() == 2026
    assert seed.french_day(seed.shifted(date(2027, 3, 13))) == "13 août 2026"


@pytest.mark.parametrize("month", range(1, 13))
def test_advanced_projects_have_started_whatever_the_month(at, month):
    """Un projet déjà bien avancé a commencé : c'était le défaut constaté en octobre 2026."""
    today = date(2026, month, 15)
    at(today)
    for row in seed.PROJECTS:
        name, progress, span = row[1], row[7], row[8]
        start, end = seed._months(span)
        if progress >= 40:
            assert start <= today, (name, start)
        if progress < 100:
            assert end >= today.replace(day=1), (name, end)
