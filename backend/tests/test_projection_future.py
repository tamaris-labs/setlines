"""Projection du portefeuille à une date future (rc.12, lot EJ) : module pur, sans base."""

from datetime import date, timedelta

from app.projects.projection import Work, delay_weather, outlook, worse

TODAY = date(2027, 3, 1)  # lundi
START, END = date(2027, 1, 4), date(2027, 6, 30)


def _late(progress: int = 10, **kw):
    # Deux mois écoulés sur six, 10 % fait : le rythme ne tiendra pas la fin prévue
    return outlook(
        [Work(START, END, progress)],
        TODAY,
        kw.pop("when", date(2027, 6, 30)),
        project_start=START,
        project_end=END,
        project_progress=progress,
        status=kw.pop("status", "active"),
        weather=kw.pop("weather", "calm"),
        **kw,
    )


def test_planned_and_projected_progress_at_a_future_date():
    o = _late()
    assert o.planned_pct == 100.0  # le planning prévoit la fin au 30 juin
    assert 10 < o.projected_pct < 40  # au rythme constaté, loin du compte
    assert o.basis == "pace" and o.phase == "running"
    assert o.forecast_end > END and o.slip_days > 28
    assert o.weather == "rough"  # plus de 4 semaines de retard projeté


def test_on_track_project_is_done_at_its_projected_end():
    on_track = _late(progress=35, when=date(2027, 12, 31))
    assert on_track.projected_pct == 100.0 and on_track.phase == "done"
    assert on_track.slip_days is not None and on_track.slip_days <= 7
    assert on_track.weather == "calm"


def test_projected_weather_is_never_better_than_today():
    assert _late(progress=35, weather="swell").weather == "swell"
    assert worse("rough", "calm") == "rough" and worse("calm", "swell") == "swell"
    assert delay_weather(None, False) == "calm"
    assert delay_weather(14, False) == "swell"
    assert delay_weather(35, False) == "rough"
    assert delay_weather(0, True) == "rough"


def test_protected_milestones_slip_with_the_end():
    # Jalon prévu le 1er juin, dû le 15 juin : un retard de plusieurs semaines le dépasse
    o = _late(protected=[(date(2027, 6, 1), date(2027, 6, 15))])
    assert o.protected_risk is True and o.weather == "rough"
    safe = _late(progress=35, protected=[(date(2027, 6, 1), date(2027, 6, 15))])
    assert safe.protected_risk is False


def test_not_started_and_too_early_follow_the_plan():
    later = date(2027, 9, 1)
    o = outlook(
        [Work(later, date(2027, 12, 31), 0)],
        TODAY,
        date(2027, 6, 30),
        project_start=later,
        project_end=date(2027, 12, 31),
        project_progress=0,
        status="active",
        weather="calm",
    )
    assert o.phase == "not_started" and o.projected_pct == 0 and o.basis == "plan"
    assert o.slip_days == 0 and o.weather == "calm"
    mid = outlook(
        [Work(later, date(2027, 12, 31), 0)],
        TODAY,
        date(2027, 11, 1),
        project_start=later,
        project_end=date(2027, 12, 31),
        project_progress=0,
        status="active",
        weather="calm",
    )
    assert mid.phase == "running" and mid.projected_pct == mid.planned_pct > 0


def test_stalled_project_has_no_projected_end():
    o = _late(progress=0)
    assert o.basis == "stalled" and o.forecast_end is None and o.slip_days is None
    assert o.projected_pct == 0 and o.weather == "swell"


def test_suspended_done_and_undated_projects_are_unchanged():
    frozen = _late(status="suspended", weather="swell")
    assert frozen.phase == "frozen" and frozen.projected_pct == 10 and frozen.weather == "swell"
    done = _late(progress=100, status="done")
    assert done.phase == "done" and done.forecast_end is None
    undated = outlook(
        [], TODAY, date(2027, 6, 30), project_start=None, project_end=None,
        project_progress=40, status="active", weather="calm",
    )  # fmt: skip
    assert undated.basis == "none" and undated.projected_pct == 40 and undated.phase == "running"


def test_map_at_a_future_date_projects_each_visible_project(as_user):
    """Route : un `at` futur projette chaque projet lisible, avec ses hypothèses."""
    sophie = as_user("Sophie Garnier")
    now = {p["id"]: p for p in sophie.get("/api/map").json()["projects"]}
    ahead = date.today() + timedelta(days=365)
    data = sophie.get("/api/map", params={"at": str(ahead)}).json()
    assert data["at"] == str(ahead) and data["projection"] is True
    assert any("rythme constaté" in h for h in data["hypotheses"])
    readable = [p for p in data["projects"] if not p["masked"]]
    assert readable and all(p["outlook"] is not None for p in readable)
    for p in readable:
        assert p["outlook"]["phase"] in {"not_started", "running", "done", "frozen"}
        if p["outlook"]["basis"] != "frozen":
            # L'avancement projeté ne recule jamais sous celui du jour
            assert p["progress"] >= (now[p["id"]]["progress"] or 0) - 1
    today = sophie.get("/api/map").json()
    assert today["projection"] is False and today["hypotheses"] == []
    assert all(p["outlook"] is None for p in today["projects"])
