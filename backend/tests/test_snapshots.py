"""Photos du portefeuille et curseur temporel de Spot (lot CM)."""

from datetime import date, timedelta

from app.portfolio.snapshots import monday


def test_map_at_a_past_date(as_user):
    julie = as_user("Sophie Garnier")
    dates = julie.get("/api/map/dates").json()
    assert len(dates) >= 10
    assert all(date.fromisoformat(d).weekday() == 0 for d in dates)
    now = julie.get("/api/map").json()
    past = julie.get("/api/map", params={"at": dates[0]}).json()
    assert past["at"] == dates[0] and now["at"] is None
    by_id = {p["id"]: p for p in now["projects"]}
    moved = [
        p
        for p in past["projects"]
        if not p["masked"] and p["progress"] < (by_id[p["id"]]["progress"] or 0)
    ]
    assert moved, "l'avancement d'il y a seize semaines est plus faible"
    # Avant toute photo : aucun projet
    early = julie.get(
        "/api/map", params={"at": str(date.fromisoformat(dates[0]) - timedelta(days=1))}
    ).json()
    assert early["projects"] == []


def test_past_map_keeps_todays_rights(as_user):
    """Un contributeur ne voit ni plus de projets ni de montants dans le passé."""
    sophie = as_user("Sophie Garnier")
    first = sophie.get("/api/map/dates").json()[0]
    thomas = as_user("Thomas Roux")
    now = {p["id"] for p in thomas.get("/api/map").json()["projects"]}
    past = thomas.get("/api/map", params={"at": first}).json()["projects"]
    assert {p["id"] for p in past} <= now
    karim = as_user("Karim Benali")
    assert karim.get("/api/map/dates").status_code == 403


def test_weekly_snapshot_is_idempotent(db):
    from app.portfolio.snapshots import take

    with db() as session:
        assert take(session, today=date.today()) == 0
        week = monday(date.today()) + timedelta(weeks=1)
        n = take(session, today=week)
        assert n > 0 and take(session, today=week) == 0
