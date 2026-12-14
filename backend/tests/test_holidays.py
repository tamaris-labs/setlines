"""Jours fériés (E7) : retirés des jours ouvrés de la capacité et de la charge."""

from datetime import date, datetime, timedelta

from app.arbitrage.arbitrage import business_days
from app.core.holidays import easter, french_holidays, is_working_day, next_working_day


def test_easter_and_the_movable_holidays():
    assert easter(2026) == date(2026, 4, 5)
    assert easter(2027) == date(2027, 3, 28)
    days = french_holidays(2027)
    assert len(days) == 11
    assert date(2027, 3, 29) in days  # lundi de Pâques
    assert date(2027, 5, 6) in days  # Ascension
    assert date(2027, 5, 17) in days  # lundi de Pentecôte


def test_holidays_leave_the_working_days():
    assert not is_working_day(date(2026, 11, 11))  # Armistice, un mercredi
    assert is_working_day(date(2026, 11, 12))
    # Novembre 2026 : 21 jours de semaine, moins le 11
    assert len(business_days(date(2026, 11, 1), date(2026, 11, 30))) == 20
    # Mai 2027 : 1er et 8 un samedi, Ascension et Pentecôte en semaine
    assert len(business_days(date(2027, 5, 1), date(2027, 5, 31))) == 19


def test_count_working_days_matches_day_by_day():
    """Le comptage arithmétique (0.1.16) donne exactement le décompte jour par jour."""
    import random

    from app.core.holidays import count_working_days

    rng = random.Random(16)
    base = date(2024, 12, 20)
    for _ in range(3000):
        start = base + timedelta(days=rng.randrange(0, 900))
        end = start + timedelta(days=rng.randrange(-3, 500))
        assert count_working_days(start, end) == len(business_days(start, end)), (start, end)
    # Bornes : un jour férié en semaine, un week-end seul, fin avant début
    assert count_working_days(date(2026, 11, 11), date(2026, 11, 11)) == 0
    assert count_working_days(date(2026, 11, 14), date(2026, 11, 15)) == 0
    assert count_working_days(date(2026, 11, 20), date(2026, 11, 19)) == 0


def test_business_days_shared_value_is_immutable():
    """La liste mise en cache est un tuple : un appelant ne peut pas la modifier pour les autres."""
    days = business_days(date(2026, 11, 2), date(2026, 11, 6))
    assert isinstance(days, tuple) and len(days) == 5
    assert business_days(date(2026, 11, 2), date(2026, 11, 6)) is days


def test_next_working_day_skips_sundays_and_christmas():
    # Rendez-vous de la démo (1.0.6, constat 0.9.3) : ni un dimanche, ni à Noël
    assert next_working_day(date(2026, 12, 13)) == date(2026, 12, 14)  # dimanche
    assert next_working_day(date(2026, 12, 25)) == date(2026, 12, 28)  # Noël, un vendredi
    assert next_working_day(date(2026, 12, 15)) == date(2026, 12, 15)
    moved = next_working_day(datetime(2026, 12, 13, 10, 0))
    assert moved == datetime(2026, 12, 14, 10, 0)
