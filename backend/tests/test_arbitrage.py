"""Arbitrage par l'API (lot L5) : lecture, simulation, validation, droits."""

import pytest


def peak(client):
    response = client.get("/api/peak")
    assert response.status_code == 200, response.text
    return response.json()


def ids(view):
    return {p["name"]: p["id"] for p in view["projects"]}


def test_reading_the_current_plan(client):
    view = peak(client)
    # 17 projets du jeu initial, l'intranet (lot DD) et un projet en préparation
    assert len(view["projects"]) == 22 and len(view["months"]) == 36
    assert {t["name"] for t in view["teams"]} == {
        "Infrastructure",
        "Applications",
        "Bâtiments",
        "Vie scolaire",
    }
    infra = next(t for t in view["teams"] if t["name"] == "Infrastructure")
    assert infra["capacity"] == 42  # 60 j/h moins 30 % de réserve
    assert view["baseline"]["reason"] == "Plan de référence initial"
    # Le plan courant est la référence : aucun écart
    assert view["summary"]["shifted"] == 0
    assert view["conflicts"]  # chantiers à dates contractuelles qui se chevauchent
    assert view["can_validate"] and view["budget"]


def test_moving_a_project_up_shifts_the_others(client):
    view = peak(client)
    names = ids(view)
    # Retardé faute de capacité ; le monter en tête lui fait gagner des semaines
    late = "Programme NIS2"
    assert (
        next(p for p in view["projects"] if p["name"] == late)["start"]
        > next(p for p in view["projects"] if p["name"] == late)["planned_start"]
    )
    order = [names[late]] + [p["id"] for p in view["projects"] if p["name"] != late]
    sim = client.post("/api/peak/simulate", json={"order": order}).json()
    moved = next(p for p in sim["projects"] if p["name"] == late)
    # Il démarre plus tôt. Sa fin ne se compare pas : jours fériés retirés (E7), la démo
    # sature et un projet infaisable garde une fin de débordement, pas une fin planifiée
    before = next(p for p in view["projects"] if p["name"] == late)
    assert moved["rank"] == 1 and moved["start"] < before["start"]
    assert sim["summary"]["gain_weeks"] > 0


def test_suspend_stop_and_insert(client):
    names = ids(peak(client))
    m365 = names["Wi-Fi des bâtiments communaux"]  # un projet de premier niveau
    sim = client.post(
        "/api/peak/simulate",
        json={"actions": {m365: {"action": "suspend", "until": "2027-09-01"}}},
    ).json()
    row = next(p for p in sim["projects"] if p["id"] == m365)
    assert row["state"] == "planned" and row["start"] >= "2027-09-01"
    stop = client.post("/api/peak/simulate", json={"actions": {m365: {"action": "stop"}}}).json()
    assert next(p for p in stop["projects"] if p["id"] == m365)["state"] == "stopped"

    infra = next(t["id"] for t in peak(client)["teams"] if t["name"] == "Infrastructure")
    extra = {
        "key": "x1",
        "name": "Nouveau datacenter",
        "team_id": infra,
        "days_per_month": 40,
        "months": 6,
        "start": "2027-01-01",
        "rank": 1,
    }
    sim = client.post("/api/peak/simulate", json={"extras": [extra]}).json()
    assert sim["extras"][0]["state"] == "planned"
    assert sim["summary"]["shifted"] > 0 and sim["summary"]["delay_weeks"] > 0

    # Une demande trop lourde pour l'horizon est comptée dans « Non planifiables » (FUN-005)
    huge = {**extra, "key": "x2", "days_per_month": 100, "months": 36, "start": "2026-11-01"}
    sim = client.post("/api/peak/simulate", json={"extras": [huge]}).json()
    assert sim["extras"][0]["state"] == "unplannable"
    assert sim["summary"]["unplannable_extras"] == 1
    assert sim["summary"]["unplannable"] >= 1


def test_rights(as_user):
    nadia = as_user("Nadia Haddad")
    assert nadia.get("/api/peak").status_code == 403
    marc = as_user("Marc Lefèvre")  # pilote d'une direction : simule, ne valide pas
    view = marc.get("/api/peak").json()
    assert view["can_simulate"] and not view["can_validate"]
    hidden = [p for p in view["projects"] if p["masked"]]
    assert hidden and all(
        p["name"] in ("Projet non visible", "Projet confidentiel") for p in hidden
    )
    assert marc.post("/api/peak/validate", json={"reason": "essai"}).status_code == 403


def test_validation_applies_and_freezes_a_new_baseline(client):
    view = peak(client)
    names = ids(view)
    late = names["Réservation des repas en ligne"]
    plan = names["Plan mercredi"]
    order = [late] + [p["id"] for p in view["projects"] if p["id"] != late]
    done = client.post(
        "/api/peak/validate",
        json={
            "order": order,
            "actions": {plan: {"action": "suspend", "until": "2027-06-01"}},
            "reason": "Priorité au service aux familles",
        },
    )
    assert done.status_code == 200, done.text
    after = done.json()
    assert after["baseline"]["reason"] == "Priorité au service aux familles"
    assert after["summary"]["shifted"] == 0  # le nouveau plan est la nouvelle référence
    assert next(p for p in after["projects"] if p["id"] == late)["rank"] == 1
    projects = {p["name"]: p for p in client.get("/api/projects").json()}
    assert projects["Réservation des repas en ligne"]["rank"] == 1
    assert projects["Plan mercredi"]["status"] == "suspended"
    journal = client.get("/api/admin/activity").json()
    assert journal[0]["summary"].startswith("Arbitrage validé")


def test_a_slowdown_is_simulated_never_validated(client):
    """Arbitrage A1 : rien sur le projet ne porterait le rythme ; la validation est refusée."""
    view = peak(client)
    plan = ids(view)["Plan mercredi"]
    scenario = {"order": [], "actions": {plan: {"action": "slow"}}}
    simulated = client.post("/api/peak/simulate", json=scenario)
    assert simulated.status_code == 200, simulated.text
    refused = client.post("/api/peak/validate", json={**scenario, "reason": "Lisser"})
    assert refused.status_code == 422
    assert "simulation" in refused.json()["detail"]
    assert peak(client)["baseline"]["reason"] == "Plan de référence initial"


def test_month_capacity_changes_the_plan(client):
    """Congés ou renfort sur un mois : la capacité de ce mois seul change, puis revient."""
    from datetime import date

    view = peak(client)
    infra = next(t for t in view["teams"] if t["name"] == "Infrastructure")
    month = view["months"][2]
    body = {"team_id": infra["id"], "month": month, "days": 20, "note": "Congés d'été"}
    assert client.put("/api/peak/capacity", json=body).status_code == 204
    after = next(t for t in peak(client)["teams"] if t["name"] == "Infrastructure")
    assert after["months_gross"][2] == 20 and after["months_gross"][1] == 60
    assert after["months_capacity"][2] == 14  # 20 j moins 30 % de réserve
    assert after["months_capacity"][1] == 42
    assert after["adjusted"][month]["note"] == "Congés d'été"
    # Un mois passé ne se réajuste pas ; vide : retour à la valeur habituelle
    past = {**body, "month": date(2020, 1, 1).isoformat()}
    assert client.put("/api/peak/capacity", json=past).status_code == 422
    assert client.put("/api/peak/capacity", json={**body, "days": None}).status_code == 204
    back = next(t for t in peak(client)["teams"] if t["name"] == "Infrastructure")
    assert back["months_gross"][2] == 60 and back["adjusted"] == {}


def test_saved_scenarios_are_kept_reopened_and_deleted(client):
    view = peak(client)
    names = ids(view)
    target = names["Réservation des repas en ligne"]
    scenario = {"order": [], "actions": {target: {"action": "stop"}}, "extras": []}
    sent = client.post(
        "/api/peak/scenarios",
        json={"name": "Sans les repas en ligne", "note": "Hypothèse", "scenario": scenario},
    )
    assert sent.status_code == 201, sent.text
    saved = sent.json()
    assert saved["can_delete"] and saved["author"] == "Sophie Garnier"
    listed = client.get("/api/peak/scenarios").json()
    # Le plus récent d'abord, devant les deux scénarios préparés par la graine (audit A07)
    assert [s["name"] for s in listed][0] == "Sans les repas en ligne" and len(listed) == 3
    # Rouvert, il se simule à l'identique ; rien n'a changé dans les projets
    again = client.post("/api/peak/simulate", json=listed[0]["scenario"]).json()
    assert next(p for p in again["projects"] if p["id"] == target)["state"] == "stopped"
    assert next(p for p in peak(client)["projects"] if p["id"] == target)["state"] != "stopped"
    assert client.delete(f"/api/peak/scenarios/{saved['id']}").status_code == 204
    left = [s["name"] for s in client.get("/api/peak/scenarios").json()]
    assert "Sans les repas en ligne" not in left and len(left) == 2


def test_peak_states_its_hypotheses_and_coverage(client):
    """Chaque calcul vient avec ses hypothèses, dites en clair, et sa couverture."""
    view = peak(client)
    keys = {h["key"]: h for h in view["hypotheses"]}
    assert keys["capacity"]["warn"] and "aucun congé" in keys["capacity"]["text"]
    assert "30 %" in keys["reserve"]["text"]
    cov = view["coverage"]
    assert 0 < cov["with_load"] <= cov["projects"] and 0 < cov["share"] <= 100
    # Un mois ajusté change l'hypothèse de capacité
    infra = next(t for t in view["teams"] if t["name"] == "Infrastructure")
    client.put(
        "/api/peak/capacity",
        json={"team_id": infra["id"], "month": view["months"][1], "days": 30, "note": "Congés"},
    )
    capacity = next(h for h in peak(client)["hypotheses"] if h["key"] == "capacity")
    assert "Infrastructure" in capacity["text"] and not capacity.get("warn")


def test_a_scenario_can_carry_its_own_reinforcement(client):
    """Renfort propre à une option : plus de capacité pour l'équipe, chiffré, inscrit à la
    validation."""
    view = peak(client)
    bat = next(t for t in view["teams"] if t["name"] == "Bâtiments")
    month = view["months"][6]
    boost = {"key": "r1", "team_id": bat["id"], "start": month, "months": 2,
             "days_per_month": 20, "daily_rate": 600, "label": "Renfort BTP Littoral"}  # fmt: skip
    sim = client.post("/api/peak/simulate", json={"order": [], "actions": {}, "boosts": [boost]})
    assert sim.status_code == 200, sim.text
    out = sim.json()
    assert out["summary"]["boost_days"] == 40 and out["summary"]["boost_cost"] == 24_000
    team = next(t for t in out["teams"] if t["id"] == bat["id"])
    assert team["months_capacity"][6] == bat["months_capacity"][6] + 20
    assert out["summary"]["conflicts"] <= view["summary"]["conflicts"]
    # Validé, le renfort s'inscrit dans la capacité des deux mois
    done = client.post(
        "/api/peak/validate",
        json={"order": [], "actions": {}, "boosts": [boost], "reason": "Renfort"},
    )
    assert done.status_code == 200, done.text
    after = next(t for t in done.json()["teams"] if t["id"] == bat["id"])
    assert after["adjusted"][month]["note"] == "Renfort BTP Littoral"
    assert abs(after["months_capacity"][6] - team["months_capacity"][6]) <= 1


def test_recurring_activity_is_named_apart_from_the_reserve(client):
    """E11 : maintenance et demandes récurrentes déclarées en jours par mois, déduites de la
    capacité après la réserve, et dites dans les hypothèses."""
    infra = next(t for t in peak(client)["teams"] if t["name"] == "Infrastructure")
    assert infra["recurring_days"] == 0 and infra["capacity"] == 42
    body = {"recurring_days": 6}
    assert client.patch(f"/api/admin/setup/teams/{infra['id']}", json=body).status_code == 200
    view = peak(client)
    infra = next(t for t in view["teams"] if t["name"] == "Infrastructure")
    assert infra["recurring_days"] == 6 and infra["capacity"] == 36
    assert any(
        h["key"] == "recurring" and "Infrastructure 6 jours" in h["text"]
        for h in view["hypotheses"]
    )


def test_capacity_computed_from_the_people(client):
    """N1 : une équipe réglée « calculée depuis les personnes » prend les jours ouvrés de chaque
    mois, hors fériés, à la quotité de ses membres, absences déduites ; le forfait reste par
    défaut, et y revenir rend les chiffres d'avant."""
    from datetime import date, timedelta

    from app.arbitrage.arbitrage import add_months, business_days

    before = next(t for t in peak(client)["teams"] if t["name"] == "Infrastructure")
    assert before["gross"] == 60 and before["capacity"] == 42
    setup = client.get("/api/admin/setup").json()["teams"]
    assert next(t for t in setup if t["id"] == before["id"])["capacity_source"] == "flat"

    body = {"capacity_source": "people"}
    assert client.patch(f"/api/admin/setup/teams/{before['id']}", json=body).status_code == 200
    view = peak(client)
    team = next(t for t in view["teams"] if t["name"] == "Infrastructure")
    opened = []
    for m in view["months"][:12]:
        first = date.fromisoformat(m)
        opened.append(len(business_days(first, add_months(first, 1) - timedelta(days=1))))
    shares = [g / d for g, d in zip(team["months_gross"][:12], opened, strict=True)]
    full = max(shares)  # somme des quotités : un mois sans absence
    assert 0 < full < 60 / 15
    assert sum(abs(s - full) < 0.01 for s in shares) >= 6  # la plupart des mois, sans absence
    assert all(s <= full + 0.01 for s in shares)  # une absence ne fait que retirer
    assert team["gross"] == team["months_gross"][0]
    # réserve de 30 % ; la valeur rendue n'est pas arrondie (selon les jours ouvrés du mois)
    assert team["capacity"] == pytest.approx(team["gross"] * 0.7, abs=0.05)

    body = {"capacity_source": "flat"}
    assert client.patch(f"/api/admin/setup/teams/{before['id']}", json=body).status_code == 200
    again = next(t for t in peak(client)["teams"] if t["name"] == "Infrastructure")
    assert again["months_gross"] == before["months_gross"]
