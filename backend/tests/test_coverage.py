"""Sur quoi reposent les chiffres de l'atelier (0.5.2, lot 2) : module pur, puis l'API."""

from app.arbitrage.coverage import PARTIAL_BELOW, Facts, coverage, with_extras


def test_coverage_counts_load_budget_and_dates():
    projects = [Facts(True, True, True)] * 14 + [Facts(True, False, True)] * 2
    projects += [Facts(False, False, True)] * 2
    c = coverage(projects, hidden=2)
    assert (c["projects"], c["with_load"], c["with_budget"], c["with_dates"]) == (18, 16, 14, 18)
    assert (c["share"], c["budget_share"], c["dates_share"]) == (89, 78, 100)
    assert c["hidden"] == 2 and c["threshold"] == PARTIAL_BELOW == 80
    # 78 % des projets ont un budget : sous le seuil, les chiffres sont partiels
    assert c["partial"]


def test_coverage_at_the_threshold_is_complete():
    projects = [Facts(True, True, True)] * 8 + [Facts(True, False, True)] * 2
    assert coverage(projects)["budget_share"] == 80
    assert not coverage(projects)["partial"]
    # Aucun projet : rien de partiel
    assert not coverage([])["partial"] and coverage([])["share"] == 100


def test_simulated_requests_say_whether_they_carry_a_budget():
    class Extra:
        def __init__(self, name, budget):
            self.name, self.budget = name, budget

    out = with_extras(coverage([]), [Extra("Portail famille", 120_000), Extra("GED", None)], True)
    assert out["extras"] == [
        {"name": "Portail famille", "budgeted": True, "budget": 120_000},
        {"name": "GED", "budgeted": False, "budget": None},
    ]
    hidden = with_extras(coverage([]), [Extra("Portail famille", 120_000)], False)
    assert hidden["extras"] == [{"name": "Portail famille", "budgeted": True, "budget": None}]


def test_the_peak_view_gives_the_end_to_end_coverage(as_user):
    c = as_user("Sophie Garnier").get("/api/peak").json()["coverage"]
    for key in ("with_budget", "budget_share", "with_dates", "hidden", "threshold", "partial"):
        assert key in c, key
    assert c["threshold"] == 80


def test_replace_stops_the_project_and_places_the_request(as_user):
    """« Remplacer par… » : le projet est arrêté dans le scénario, la demande placée à son rang ;
    un scénario sans `replaces` se relit comme avant."""
    sophie = as_user("Sophie Garnier")
    peak = sophie.get("/api/peak").json()
    target = next(p for p in peak["projects"] if not p["masked"] and p["state"] == "planned")
    rank = peak["projects"].index(target) + 1
    extra = {
        "key": "r1",
        "name": "Portail famille",
        "team_id": peak["teams"][0]["id"],
        "days_per_month": 5,
        "months": 3,
        "rank": rank,
        "replaces": target["id"],
    }
    out = sophie.post("/api/peak/simulate", json={"extras": [extra]}).json()
    assert next(p for p in out["projects"] if p["id"] == target["id"])["state"] == "stopped"
    assert any(e["key"] == "r1" for e in out["extras"])
    del extra["replaces"]
    plain = sophie.post("/api/peak/simulate", json={"extras": [extra]}).json()
    assert next(p for p in plain["projects"] if p["id"] == target["id"])["state"] != "stopped"
