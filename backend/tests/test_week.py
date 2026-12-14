"""« Depuis la semaine dernière » (passe de design 0.3.0, § 4) : calcul pur et route.

Droits par profil : `tests/test_rights.py::test_portfolio_week_by_profile`.
"""

from datetime import UTC, date, datetime, timedelta

from app.core.auth import org_today
from app.models import Weather
from app.portfolio.week import change_of, cutoff_of, rough_since, weather_before, week_start

PARIS = "Europe/Paris"


def at(day: int, hour: int = 12) -> datetime:
    return datetime(2026, 11, day, hour, tzinfo=UTC)


def test_week_starts_on_monday():
    assert week_start(date(2026, 11, 23)) == date(2026, 11, 23)  # lundi
    assert week_start(date(2026, 11, 29)) == date(2026, 11, 23)  # dimanche
    assert week_start(date(2026, 12, 1)) == date(2026, 11, 30)


def test_cutoff_is_monday_midnight_in_the_organisation_zone():
    cutoff = cutoff_of(date(2026, 11, 23), PARIS)
    # Dimanche 23 h 30 UTC : déjà lundi 0 h 30 à Paris, donc après la coupure
    assert datetime(2026, 11, 22, 23, 30, tzinfo=UTC) >= cutoff
    assert datetime(2026, 11, 22, 22, 59, tzinfo=UTC) < cutoff


def test_last_weather_declared_before_monday():
    cutoff = cutoff_of(date(2026, 11, 23), PARIS)
    reports = [
        (Weather.rough, at(24)),  # cette semaine : ignorée
        (Weather.calm, at(10)),
        (Weather.swell, at(20)),  # la dernière avant lundi
    ]
    assert weather_before(reports, cutoff) == Weather.swell
    assert weather_before([(Weather.rough, at(24))], cutoff) is None
    assert weather_before([], cutoff) is None
    # SQLite rend des dates sans fuseau : lues en UTC
    assert weather_before([(Weather.calm, datetime(2026, 11, 20))], cutoff) == Weather.calm


def test_change_since_last_week():
    assert change_of(Weather.rough, Weather.calm) == "worse"
    assert change_of(Weather.swell, Weather.calm) == "worse"
    assert change_of(Weather.calm, Weather.rough) == "better"
    assert change_of(Weather.swell, Weather.swell) == "same"
    # Sans déclaration avant lundi : « inchangé »
    assert change_of(Weather.rough, None) == "same"


def test_rough_since_the_start_of_the_current_run():
    reports = [
        (Weather.rough, at(20)),
        (Weather.calm, at(2)),
        (Weather.rough, at(10)),
        (Weather.rough, at(24)),
    ]
    assert rough_since(Weather.rough, reports) == at(10)
    assert rough_since(Weather.swell, reports) is None
    # Dernière déclaration autre que « grosse mer » : on ne sait pas depuis quand
    assert rough_since(Weather.rough, [(Weather.calm, at(20))]) is None
    assert rough_since(Weather.rough, []) is None


def test_a_project_that_worsened_this_week(client, db):
    """Messagerie et agendas (direction des SI, que Sophie Garnier pilote) : calme avant lundi,
    en grosse mer depuis cette semaine."""
    from app.models import Project, WeatherReport

    monday = cutoff_of(week_start(org_today()), PARIS)
    with db() as s:
        project = s.query(Project).filter(Project.name == "Messagerie et agendas").one()
        pid = str(project.id)
        s.add(
            WeatherReport(
                tenant_id=project.tenant_id,
                project_id=project.id,
                weather=Weather.calm,
                # En UTC, comme l'application les écrit (SQLite garde l heure sans fuseau)
                created_at=(monday - timedelta(minutes=1)).astimezone(UTC),
            )
        )
        s.commit()
    assert client.post(f"/api/projects/{pid}/weather", json={"weather": "rough"}).status_code == 200

    for scope in ("mine", "all"):
        week = client.get("/api/portfolio/week", params={"scope": scope})
        assert week.status_code == 200, week.text
        data = week.json()
        row = next(p for p in data["projects"] if p["id"] == pid)
        assert row["before"] == "calm" and row["change"] == "worse", row
        assert row["rough_since"] == org_today().isoformat()
        assert data["worse"] >= 1
        assert data["since"] == week_start(org_today()).isoformat()
    mine = client.get("/api/portfolio/week").json()
    assert mine["kind"] == "perimeter" and "Systèmes d'information" in mine["names"]
    assert sum(r["count"] for r in mine["reasons"]) == len(mine["projects"]) == mine["perimeter"]


def test_scope_must_be_mine_or_all(client):
    assert client.get("/api/portfolio/week", params={"scope": "everyone"}).status_code == 422
