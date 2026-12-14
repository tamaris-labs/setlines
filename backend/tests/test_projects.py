"""Fiche projet en écriture (lot L2)."""

import uuid

import pytest


@pytest.fixture()
def projects(client):
    return {p["name"]: p for p in flatten(client.get("/api/projects").json())}


def flatten(items):
    for p in items:
        yield p
        yield from flatten(p["children"])


def test_list_exposes_portfolio_and_direction(projects):
    m365 = projects["Messagerie et agendas"]
    assert m365["portfolio"]["name"] == "Numérique 2027"
    assert m365["portfolio"]["org_unit"]["name"] == "Systèmes d'information"
    assert m365["manager"] == "Julie Bernard"
    assert m365["objective"].startswith("Remplacer la messagerie")


def test_meta_lists_referentials(client):
    meta = client.get("/api/meta").json()
    assert meta["tenant"] == "Commune de démonstration"
    assert len(meta["org_units"]) == 3
    assert {t["name"] for t in meta["themes"]} >= {"Bâtiments", "Éducation", "Sécurité"}
    assert len(meta["types"]) == 4


def test_detail_has_breadcrumb_milestones_risks_history(client, projects):
    renovation = projects["Rénovation énergétique des écoles"]
    sud = next(c for c in renovation["children"] if c["name"] == "Groupe scolaire Sud")
    detail = client.get(f"/api/projects/{sud['id']}").json()
    assert [b["name"] for b in detail["breadcrumb"]] == ["Rénovation énergétique des écoles"]
    assert [m["name"] for m in detail["milestones"]][-1] == "Réception des travaux"
    assert detail["milestones"][-1]["protected"] is True
    assert detail["protected_milestone_at_risk"] is True
    assert len(detail["risks"]) == 2  # grosse mer : deux risques
    assert detail["weather_history"][0]["weather"] == "rough"


def test_patch_updates_and_logs(client, projects):
    # Projet suivi en global : avancement et dates se saisissent à la main
    pid = projects["Plan mercredi"]["id"]
    detail = client.patch(
        f"/api/projects/{pid}", json={"progress": 61, "manager": "A. Dupont"}
    ).json()
    assert detail["progress"] == 61
    assert detail["manager"] == "A. Dupont"
    activity = client.get(f"/api/projects/{pid}/activity").json()
    assert activity[0]["summary"] == "Modification : chef de projet, avancement"
    # renvoyer la même valeur ne crée pas d'entrée
    client.patch(f"/api/projects/{pid}", json={"progress": 61})
    assert len(client.get(f"/api/projects/{pid}/activity").json()) == len(activity)


def test_patch_validates(client, projects):
    pid = projects["Plan mercredi"]["id"]
    assert client.patch(f"/api/projects/{pid}", json={"progress": 140}).status_code == 422
    assert client.patch(f"/api/projects/{pid}", json={"budget_planned": -5}).status_code == 422
    bad_dates = client.patch(f"/api/projects/{pid}", json={"end_date": "2026-01-01"})
    assert bad_dates.status_code == 422
    assert "précéder" in bad_dates.json()["detail"]
    unknown_type = client.patch(f"/api/projects/{pid}", json={"type_id": str(uuid.uuid4())})
    assert unknown_type.status_code == 422


def test_planned_project_refuses_manual_dates(client, projects):
    pid = projects["Réservation des repas en ligne"]["id"]
    assert projects["Réservation des repas en ligne"]["has_plan"] is True
    refused = client.patch(f"/api/projects/{pid}", json={"end_date": "2027-12-31"})
    assert refused.status_code == 409
    assert "planning" in refused.json()["detail"]
    # le reste de la fiche reste modifiable
    assert client.patch(f"/api/projects/{pid}", json={"manager": "B. Martin"}).status_code == 200


def test_renegotiating_due_date_clears_risk(client, projects):
    gym = projects["Toiture du gymnase"]
    assert gym["protected_milestone_at_risk"] is True
    final = client.get(f"/api/projects/{gym['id']}").json()["milestones"][-1]
    assert final["late"] is True and final["planned_date"] > final["due_date"]
    fixed = client.patch(f"/api/milestones/{final['id']}", json={"due_date": final["planned_date"]})
    assert fixed.json()["late"] is False
    detail = client.get(f"/api/projects/{gym['id']}").json()
    assert detail["protected_milestone_at_risk"] is False
    assert client.get("/api/portfolio/summary").json()["protected_milestones_at_risk"] == 3


def test_global_project_risk_uses_project_end(client, projects):
    pid = projects["Plan mercredi"]["id"]
    m = client.post(
        f"/api/projects/{pid}/milestones",
        json={"name": "Déclaration CAF", "due_date": "2027-06-30", "kind": "regulatory"},
    ).json()
    assert m["late"] is True  # le projet finit le 28/09, après la date due
    client.patch(f"/api/projects/{pid}", json={"end_date": "2027-06-20"})
    assert client.get(f"/api/projects/{pid}").json()["protected_milestone_at_risk"] is False


def test_weather_change_records_history(client, projects):
    pid = projects["Cuisine centrale"]["id"]
    detail = client.post(
        f"/api/projects/{pid}/weather", json={"weather": "calm", "comment": "Fournisseur trouvé"}
    ).json()
    assert detail["weather"] == "calm"
    assert detail["weather_history"][0]["comment"] == "Fournisseur trouvé"
    activity = client.get(f"/api/projects/{pid}/activity").json()
    assert activity[0]["summary"] == "Météo : houle → calme (Fournisseur trouvé)"
    again = {"weather": "calm", "comment": "Livraison confirmée"}
    client.post(f"/api/projects/{pid}/weather", json=again)
    activity = client.get(f"/api/projects/{pid}/activity").json()
    assert activity[0]["summary"] == "Météo confirmée : calme (Livraison confirmée)"


def test_weather_trend_against_previous_report(client, projects):
    """Flèche de tendance de la liste (#311) : la dernière déclaration contre la précédente."""
    pid = projects["Cuisine centrale"]["id"]

    def trend():
        rows = {p["id"]: p for p in flatten(client.get("/api/projects").json())}
        return rows[pid]["weather_trend"]

    client.post(f"/api/projects/{pid}/weather", json={"weather": "rough"})
    client.post(f"/api/projects/{pid}/weather", json={"weather": "calm"})
    assert trend() == "better"
    client.post(f"/api/projects/{pid}/weather", json={"weather": "swell"})
    assert trend() == "worse"
    client.post(f"/api/projects/{pid}/weather", json={"weather": "swell"})
    assert trend() is None


def test_rank_reorders_portfolio(client, projects):
    pid = projects["Portail citoyen"]["id"]  # rang 4
    assert client.post(f"/api/projects/{pid}/rank", json={"rank": 2}).json()["rank"] == 2
    names = [p["name"] for p in client.get("/api/projects").json()]
    assert names[:4] == [
        "Autonomie numérique",
        "Portail citoyen",
        "Renouvellement des postes",
        "Wi-Fi des bâtiments communaux",
    ]
    ranks = [p["rank"] for p in client.get("/api/projects").json()]
    assert ranks == list(range(1, 23))  # 22 projets, dont l'intranet et 4 en préparation (E36)
    # au-delà du dernier rang : placé en dernier
    assert client.post(f"/api/projects/{pid}/rank", json={"rank": 99}).json()["rank"] == 22


def test_rank_refused_for_subproject(client, projects):
    sub = projects["Vidéoprotection, phase 2"]["children"][0]
    assert client.post(f"/api/projects/{sub['id']}/rank", json={"rank": 1}).status_code == 422


def test_milestone_lifecycle(client, projects):
    pid = projects["Plan mercredi"]["id"]
    created = client.post(
        f"/api/projects/{pid}/milestones",
        json={"name": "Comité de pilotage", "due_date": "2027-05-12", "kind": "regulatory"},
    ).json()
    assert created["protected"] is True
    done = client.patch(f"/api/milestones/{created['id']}", json={"done": True}).json()
    assert done["done"] is True
    assert client.delete(f"/api/milestones/{created['id']}").status_code == 204
    names = [m["name"] for m in client.get(f"/api/projects/{pid}").json()["milestones"]]
    assert "Comité de pilotage" not in names
    summaries = [a["summary"] for a in client.get(f"/api/projects/{pid}/activity").json()]
    assert summaries[:3] == [
        "Jalon supprimé : Comité de pilotage",
        "Jalon atteint : Comité de pilotage",
        "Jalon ajouté : Comité de pilotage (12/05/2027)",
    ]


def test_risk_lifecycle(client, projects):
    pid = projects["Plan mercredi"]["id"]
    risk = client.post(
        f"/api/projects/{pid}/risks",
        json={"label": "Recrutement des animateurs", "severity": "high"},
    ).json()
    closed = client.patch(f"/api/risks/{risk['id']}", json={"closed": True}).json()
    assert closed["closed"] is True and closed["severity"] == "high"
    assert client.delete(f"/api/risks/{risk['id']}").status_code == 204
    assert client.delete(f"/api/risks/{risk['id']}").status_code == 404


def test_unknown_project_is_404(client):
    assert client.get(f"/api/projects/{uuid.uuid4()}").status_code == 404
    assert client.patch(f"/api/projects/{uuid.uuid4()}", json={"progress": 1}).status_code == 404
