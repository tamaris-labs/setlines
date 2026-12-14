"""La veille quotidienne prend le jour de Paris, pas celui du serveur (1.1.1) : le service `watch`
tourne en UTC, et un passage le dimanche à 23 h 30 UTC est déjà lundi 0 h 30 à Paris ; le résumé
du lundi et les relances doivent le voir."""

from datetime import UTC, date, datetime

import app.collaboration.timesheet_reminders as reminders
import app.collaboration.watch as watch
import app.core.auth as auth


class _ServerSunday(date):
    """Horloge du serveur en UTC : encore dimanche."""

    @classmethod
    def today(cls):
        return date(2026, 12, 13)


def test_daily_sees_the_paris_monday(db, settings, monkeypatch):
    monkeypatch.setattr(watch, "date", _ServerSunday)
    monkeypatch.setattr(auth, "now", lambda: datetime(2026, 12, 13, 23, 30, tzinfo=UTC))
    seen: list[date] = []
    monkeypatch.setattr(
        reminders, "monday_reminders", lambda _s, _settings, today: seen.append(today) or 0
    )
    with db() as s:
        watch.daily(s, settings)
        s.rollback()
    assert seen == [date(2026, 12, 14)]
