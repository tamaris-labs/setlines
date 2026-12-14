"""Analyses Kanban et cycle en V (lot CG)."""

from test_rights import named

from app.agile.flow_metrics import forecast_weeks, planned_share


def test_forecast_is_probabilistic_and_bounded():
    assert forecast_weeks([0, 0], 5) == (None, None)
    assert forecast_weeks([3, 3, 3], 0) == (0, 0)
    p50, p85 = forecast_weeks([2, 3, 4, 1], 12)
    assert 2 <= p50 <= p85 <= 12


def test_forecast_states_its_basis_and_holds_back_on_thin_history():
    """Audit du 30 octobre, A11 : une date « 85 % de chances » tirée d'une seule carte finie."""
    from datetime import date

    from app.agile.flow_metrics import MIN_FINISHED, MIN_WEEKS, forecast_summary

    today = date(2026, 10, 30)
    # Zéro débit : pas de date
    none = forecast_summary([0, 0, 0, 0, 0, 0, 0, 0], 4, today)
    assert none["status"] == "no_throughput" and none["p85"] is None
    assert none["observed_weeks"] == 8 and none["finished"] == 0 and none["remaining"] == 4
    # Une seule carte finie : date suspendue, échantillon dit
    one = forecast_summary([0, 0, 0, 0, 0, 0, 0, 1], 2, today)
    assert one["status"] == "insufficient" and one["p50"] is None and one["p85"] is None
    assert one["finished"] == 1 and one["min_finished"] == MIN_FINISHED
    # Historique trop court, même avec du débit
    short = forecast_summary([3, 4], 6, today)
    assert short["status"] == "insufficient" and short["min_weeks"] == MIN_WEEKS
    # Reste nul : tout est fini, aujourd'hui
    done = forecast_summary([0, 1], 0, today)
    assert done["status"] == "done" and done["p85"] == today.isoformat()
    # Historique suffisant : date annoncée, avec sa base
    ok = forecast_summary([2, 1, 2, 1, 0, 2], 5, today)
    assert ok["status"] == "ok" and ok["finished"] == 8 and ok["observed_weeks"] == 6
    assert today.isoformat() < ok["p50"] <= ok["p85"]
    assert ok["runs"] == 2000


def test_moving_a_card_leaves_history_and_feeds_the_flow(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    flow = julie.get(f"/api/projects/{pid}/flow").json()
    assert flow["cumulative_flow"] and len(flow["throughput"]) == 8
    # Retour du 30 octobre : un âge n'est jamais négatif, même si la tâche commence plus tard
    assert all(a["days"] >= 0 for a in flow["aging"])
    task = next(
        t
        for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"]
        if t["kind"] == "task" and t["progress"] == 0
    )
    julie.post(f"/api/projects/{pid}/plan", json={"updates": [{"id": task["id"], "progress": 100}]})
    after = julie.get(f"/api/projects/{pid}/flow").json()
    assert after["throughput"][-1]["done"] >= 1
    # La carte finie compte dans l'échantillon de la prévision, et sa semaine est observée
    forecast = after["forecast"]
    assert forecast["finished"] >= 1 and forecast["observed_weeks"] >= 1
    assert forecast["status"] in {"insufficient", "ok"}


def test_v_metrics_curve_milestones_and_charge(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    v = julie.get(f"/api/projects/{pid}/v-metrics").json()
    assert v["s_curve"][0]["planned"] == 0 or v["s_curve"][0]["planned"] < 10
    assert v["s_curve"][-1]["planned"] == 100
    # Le réalisé n'existe que jusqu'à aujourd'hui
    assert all(p["actual"] is None or 0 <= p["actual"] <= 100 for p in v["s_curve"])
    assert v["milestones"] and all(m["points"] for m in v["milestones"])
    assert v["charge"]["planned_days"] > 0


def test_analysis_routes_by_profile(as_user):
    pid = named(as_user("Julie Bernard"), "Messagerie et agendas")["id"]
    expected = {"Thomas Roux": 200, "Nadia Haddad": 200, "Karim Benali": 403, "Paul Mercier": 404}
    for name, code in expected.items():
        person = as_user(name)
        assert person.get(f"/api/projects/{pid}/flow").status_code == code, name
        assert person.get(f"/api/projects/{pid}/v-metrics").status_code == code, name


def test_planned_share_is_duration_weighted():
    from datetime import date

    class T:
        def __init__(self, a, b):
            self.start_date, self.end_date = a, b

    tasks = [T(date(2026, 1, 1), date(2026, 1, 10)), T(date(2026, 1, 11), date(2026, 1, 20))]
    assert planned_share(tasks, date(2025, 12, 31)) == 0
    assert planned_share(tasks, date(2026, 1, 10)) == 50
    assert planned_share(tasks, date(2026, 1, 20)) == 100
