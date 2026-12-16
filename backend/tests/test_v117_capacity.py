"""1.1.7 : capacité et charge (revue externe B du 15/12, B07 et B08 option A).

B07 : une personne ne perd pas plus d'un jour par jour, quelles que soient ses absences (même
règle que `core.availability.person_days`). B08 : le calendrier de l'organisation (fermetures,
fériés de sa région) compte dans la capacité, la charge et l'arbitrage, comme au planning.
"""

from datetime import date

from app.arbitrage.arbitrage import business_days
from app.core.availability import person_days
from app.core.holidays import ALSACE_MOSELLE, WorkCalendar
from app.resources.weekly import capacity_weeks
from app.resources.workload import Away, Work, capacity_months, daily

MONDAY = date(2026, 12, 7)
FRIDAY = date(2026, 12, 11)
CLOSED_MONDAY = WorkCalendar(days_off=frozenset({MONDAY}))


def away(start, end=None, half=False, person="p"):
    return Away(start=start, end=end or start, half_day=half)


def week(aways, calendar=None):
    kw = {"calendar": calendar} if calendar else {}
    return capacity_weeks(aways, MONDAY, MONDAY, 1, 100, 0, **kw)[0]


# --- B07 : plafond par personne et par jour ---


def test_two_full_absences_on_the_same_day_take_one_day():
    assert week([away(MONDAY), away(MONDAY)]) == 4.0


def test_overlapping_periods_take_each_day_once():
    assert week([away(MONDAY, date(2026, 12, 9)), away(date(2026, 12, 8), FRIDAY)]) == 0.0


def test_half_and_full_day_take_one_day():
    assert week([away(MONDAY, half=True), away(MONDAY)]) == 4.0


def test_two_half_days_take_half_a_day_like_person_days():
    """Deux demi-journées sans plage connue : on ne retient que la plus forte (person_days)."""
    assert week([away(MONDAY, half=True), away(MONDAY, half=True)]) == 4.5


def test_same_result_as_person_days():
    from app.core.availability import Away as Off

    cases = [
        [away(MONDAY)],
        [away(MONDAY), away(MONDAY)],
        [away(MONDAY, date(2026, 12, 9)), away(date(2026, 12, 8), FRIDAY, half=True)],
    ]
    days = business_days(MONDAY, FRIDAY)
    for case in cases:
        offs = [Off("p", a.start, a.end, a.half_day) for a in case]
        assert week(case) == person_days("p", offs, days)


def test_monthly_capacity_has_the_same_ceiling():
    december = capacity_months([away(MONDAY), away(MONDAY)], date(2026, 12, 1), MONDAY, 1, 100, 0)
    single = capacity_months([away(MONDAY)], date(2026, 12, 1), MONDAY, 1, 100, 0)
    assert december == single


def test_absence_on_a_non_worked_friday_takes_nothing():
    """Vendredi non travaillé (temps partiel) : l'absence ce jour-là ne retire rien."""
    worked = capacity_weeks([away(FRIDAY)], MONDAY, MONDAY, 1, 100, 0, "1234")[0]
    assert worked == 4.0


# --- B08 : calendrier de l'organisation ---


def test_a_closed_monday_is_not_capacity():
    assert week([], CLOSED_MONDAY) == 4.0


def test_an_absence_on_a_closed_day_takes_nothing_more():
    assert week([away(MONDAY)], CLOSED_MONDAY) == 4.0


def test_monthly_capacity_follows_the_calendar():
    plain = capacity_months([], date(2026, 12, 1), date(2026, 12, 1), 1, 100, 0)[0]
    closed = capacity_months(
        [], date(2026, 12, 1), date(2026, 12, 1), 1, 100, 0, calendar=CLOSED_MONDAY
    )[0]
    assert closed == plain - 1


def test_alsace_moselle_has_the_26th_of_december():
    """26 décembre 2025, un vendredi : férié en Alsace-Moselle seulement."""
    plain = business_days(date(2025, 12, 22), date(2025, 12, 26))
    alsace = business_days(date(2025, 12, 22), date(2025, 12, 26), WorkCalendar(ALSACE_MOSELLE))
    assert len(plain) == 4 and len(alsace) == 3  # 25 décembre férié partout


def test_the_cache_keeps_each_calendar_apart():
    assert len(business_days(MONDAY, FRIDAY)) == 5
    assert len(business_days(MONDAY, FRIDAY, CLOSED_MONDAY)) == 4
    assert len(business_days(MONDAY, FRIDAY)) == 5


def test_load_is_spread_over_open_days_only():
    work = Work(
        label="t",
        project_id=None,
        start=MONDAY,
        end=FRIDAY,
        effort=4.0,
        share=1.0,
        rate=1.0,
        progress=0,
    )
    spent = dict(daily(work, MONDAY, CLOSED_MONDAY))
    assert MONDAY not in spent and sum(spent.values()) == 4.0
