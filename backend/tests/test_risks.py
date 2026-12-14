"""Risques (rc.7, lots R1 et R3) : échelle 4 × 4, gravité calculée, matrice du projet
et du portefeuille, porteur, données personnelles. Les droits par profil sont dans
`test_rights.py`."""

import io
import json
import zipfile

import pytest
from sqlalchemy import select

from app.risks.risk_matrix import LEGACY, Placed, cells, criticality, severity_of, worst, zone_of


def flat(projects):
    out = []
    for p in projects:
        out += [p, *flat(p["children"])]
    return out


def named(client, name):
    return next(p for p in flat(client.get("/api/projects").json()) if p["name"] == name)


# --- Module pur ---


@pytest.mark.parametrize(
    ("p", "i", "zone", "severity"),
    [
        (1, 1, "low", "low"),
        (1, 3, "low", "low"),
        (2, 2, "moderate", "medium"),
        (2, 4, "moderate", "medium"),
        (3, 3, "high", "high"),
        (3, 4, "critical", "high"),
        (4, 4, "critical", "high"),
    ],
)
def test_zones_and_computed_severity(p, i, zone, severity):
    value = criticality(p, i)
    assert zone_of(value) == zone
    assert severity_of(value) == severity


def test_legacy_mapping_keeps_every_severity():
    """Reprise : aucune gravité existante ne change en passant à probabilité × impact."""
    for severity, (p, i) in LEGACY.items():
        assert severity_of(criticality(p, i)) == severity
    assert LEGACY["medium"] == (3, 2) and LEGACY["high"] == (3, 4)


def test_cells_count_everything_and_list_only_what_is_readable():
    grid = cells([Placed(3, 4, True), Placed(3, 4, False), Placed(1, 1, True), Placed(9, 0, True)])
    assert len(grid) == 16
    assert grid[0]["probability"] == 4 and grid[0]["impact"] == 1  # en haut à gauche
    by = {(c["probability"], c["impact"]): c for c in grid}
    assert by[(3, 4)]["count"] == 2 and by[(3, 4)]["hidden"] == 1
    assert by[(3, 4)]["zone"] == "critical"
    assert by[(4, 1)]["count"] == 1  # hors échelle : ramené dans la grille
    assert worst([]) == 0 and worst([4, 12, 6]) == 12


# --- Projet ---


def test_risk_with_probability_impact_and_computed_severity(client):
    pid = named(client, "Plan mercredi")["id"]
    made = client.post(
        f"/api/projects/{pid}/risks",
        json={
            "label": "Recrutement des animateurs",
            "probability": 4,
            "impact": 3,
            "category": "organisation",
            "strategy": "reduce",
            "action": "Ouvrir le recrutement dès janvier",
        },
    )
    assert made.status_code == 201, made.text
    risk = made.json()
    assert risk["criticality"] == 12 and risk["zone"] == "critical"
    assert risk["severity"] == "high" and risk["state"] == "identified"
    # Déplacer dans la matrice : la gravité suit, le journal garde la trace
    moved = client.patch(f"/api/risks/{risk['id']}", json={"probability": 2, "impact": 2}).json()
    assert moved["criticality"] == 4 and moved["severity"] == "medium"
    summaries = [a["summary"] for a in client.get(f"/api/projects/{pid}/activity").json()]
    assert summaries[0] == "Risque déplacé : Recrutement des animateurs (P4 × I3 → P2 × I2)"
    # Résiduel : les deux ensemble, ou rien
    assert client.patch(f"/api/risks/{risk['id']}", json={"residual_impact": 1}).status_code == 422
    res = client.patch(
        f"/api/risks/{risk['id']}", json={"residual_probability": 1, "residual_impact": 2}
    ).json()
    assert res["residual_criticality"] == 2 and res["residual_zone"] == "low"
    cleared = client.patch(
        f"/api/risks/{risk['id']}", json={"residual_probability": None, "residual_impact": None}
    ).json()
    assert cleared["residual_criticality"] is None
    # Hors échelle : refusé
    assert client.patch(f"/api/risks/{risk['id']}", json={"impact": 5}).status_code == 422
    # Clôture et réouverture
    closed = client.patch(f"/api/risks/{risk['id']}", json={"closed": True}).json()
    assert closed["closed"] is True
    summaries = [a["summary"] for a in client.get(f"/api/projects/{pid}/activity").json()]
    assert summaries[0] == "Risque clos : Recrutement des animateurs"


def test_old_clients_sending_only_the_severity(client):
    """Modèles de projet et assistant de création n'envoient que la gravité : elle place le
    risque (faible 1 × 2, moyenne 3 × 2, élevée 3 × 4) et reste la même."""
    pid = named(client, "Plan mercredi")["id"]
    for severity, place in LEGACY.items():
        risk = client.post(
            f"/api/projects/{pid}/risks", json={"label": f"Ancien {severity}", "severity": severity}
        ).json()
        assert (risk["probability"], risk["impact"]) == place
        assert risk["severity"] == severity
    low = client.post(f"/api/projects/{pid}/risks", json={"label": "Autre"}).json()
    high = client.patch(f"/api/risks/{low['id']}", json={"severity": "high"}).json()
    assert (high["probability"], high["impact"]) == (3, 4) and high["severity"] == "high"


def test_owner_is_a_person_who_sees_the_risks(as_user, client):
    pid = named(client, "Messagerie et agendas")["id"]
    owners = {o["name"]: o["id"] for o in client.get(f"/api/projects/{pid}/risk-owners").json()}
    assert "Julie Bernard" in owners and "Thomas Roux" in owners
    assert "Karim Benali" not in owners  # prestataire : ne voit pas les risques
    risk = client.post(
        f"/api/projects/{pid}/risks",
        json={"label": "Bascule des boîtes", "owner_id": owners["Julie Bernard"]},
    ).json()
    assert risk["owner"]["name"] == "Julie Bernard"
    changed = client.patch(f"/api/risks/{risk['id']}", json={"owner_id": owners["Thomas Roux"]})
    assert changed.json()["owner"]["name"] == "Thomas Roux"
    assert client.patch(f"/api/risks/{risk['id']}", json={"owner_id": None}).json()["owner"] is None
    karim = next(
        p["user"]["id"]
        for p in client.get("/api/auth/personas").json()
        if p["user"]["name"] == "Karim Benali"
    )
    refused = client.patch(f"/api/risks/{risk['id']}", json={"owner_id": karim})
    assert refused.status_code == 422
    refused = client.post(f"/api/projects/{pid}/risks", json={"label": "X Y", "owner_id": karim})
    assert refused.status_code == 422


def test_demo_risks_have_places_categories_and_owners(client):
    sud = client.get(f"/api/projects/{named(client, 'Groupe scolaire Sud')['id']}").json()
    risks = sud["risks"]
    assert risks and all(r["category"] and r["owner"] for r in risks)
    high = [r for r in risks if r["severity"] == "high"]
    assert high and high[0]["zone"] == "critical" and high[0]["residual_criticality"] < 12
    assert all(r["severity"] == "medium" for r in risks if r not in high)


def test_seed_details_leave_moved_risks_alone(db):
    from app.models import Risk, Tenant
    from demo.seed import seed_risk_details

    with db() as s:
        risk = s.scalars(select(Risk).where(Risk.category.is_not(None))).first()
        risk.probability, risk.impact = 1, 1
        s.commit()
        seed_risk_details(s, s.scalars(select(Tenant)).first())
        s.refresh(risk)
        assert (risk.probability, risk.impact) == (1, 1) and risk.severity.value == "low"


def test_sessions_supports_keep_the_severity(client):
    """Le support de séance, figé, lit la gravité : elle est toujours là (calculée)."""
    pid = named(client, "Groupe scolaire Sud")["id"]
    from app.models import RiskSeverity

    detail = client.get(f"/api/projects/{pid}").json()
    assert {r["severity"] for r in detail["risks"]} <= {s.value for s in RiskSeverity}


# --- Portefeuille ---


def test_portfolio_matrix_counts_and_lists(client):
    out = client.get("/api/risks/matrix").json()
    assert out["scale"] == 4 and len(out["cells"]) == 16
    assert out["total"] == sum(c["count"] for c in out["cells"]) == len(out["risks"])
    first = out["risks"][0]
    assert first["zone"] == "critical" and first["project"] and "owner" in first
    crits = [r["criticality"] for r in out["risks"]]
    assert crits == sorted(crits, reverse=True)


def test_map_colours_by_worst_open_risk(client, as_user):
    rows = {p["name"]: p for p in client.get("/api/map").json()["projects"]}
    assert rows["Groupe scolaire Sud"]["risk_max"] == 12
    # Projet du fil rouge : deux risques modérés de démonstration (rc.8), le pire à 3 × 2
    assert rows["Messagerie et agendas"]["risk_max"] == 6
    assert rows["Portail citoyen"]["risk_max"] == 0  # projet calme : aucun risque ouvert
    marc = {p["name"]: p for p in as_user("Marc Lefèvre").get("/api/map").json()["projects"]}
    masked = marc["Projet confidentiel"]
    assert masked["masked"] and masked["risk_max"] is None


def test_showcase_project_has_risks_to_show(client, db):
    """Le projet du scénario (étape « Julie · Gouvernance ») a une matrice non vide (issue #100),
    sans action échue qui changerait sa synthèse ; la garde ne rajoute rien au second passage."""
    from app.models import Tenant
    from demo.seed import seed_showcase_risks

    pid = named(client, "Messagerie et agendas")["id"]
    risks = [r for r in client.get(f"/api/projects/{pid}").json()["risks"] if not r["closed"]]
    assert len(risks) == 2
    assert all(r["probability"] and r["impact"] and r["owner"] for r in risks)
    with db() as session:
        seed_showcase_risks(session, session.scalars(select(Tenant)).first())
        session.commit()
    assert len(client.get(f"/api/projects/{pid}").json()["risks"]) == 2


def test_direction_dashboard_lists_the_most_critical(client, as_user):
    board = client.get("/api/dashboard").json()
    assert board["profile"] == "direction"
    top = board["top_risks"]
    assert 0 < len(top) <= 10
    assert top[0]["criticality"] >= top[-1]["criticality"]
    assert as_user("Julie Bernard").get("/api/dashboard").json()["top_risks"] is None


# --- Données personnelles ---


def test_owner_in_personal_export_and_erasure(client, db, as_user, settings, tmp_path):
    from app.models import Risk

    settings.storage_dir = str(tmp_path)
    pid = named(client, "Messagerie et agendas")["id"]
    owners = {o["name"]: o["id"] for o in client.get(f"/api/projects/{pid}/risk-owners").json()}
    risk = client.post(
        f"/api/projects/{pid}/risks",
        json={"label": "Disponibilité du réseau", "owner_id": owners["Thomas Roux"]},
    ).json()
    people = {p["user"]["name"]: p for p in client.get("/api/admin/people").json()}
    url = f"/api/admin/people/{people['Thomas Roux']['membership_id']}"
    mine = client.get(f"{url}/export").json()["data"]
    assert any(r["id"] == risk["id"] for r in mine.get("risk", []))
    full = zipfile.ZipFile(io.BytesIO(client.get("/api/admin/export").content))
    rows = json.loads(full.read("donnees.json"))["tables"]["risk"]
    assert next(r for r in rows if r["id"] == risk["id"])["owner_id"] == owners["Thomas Roux"]
    assert client.post(f"{url}/erase", json={"confirm_name": "Thomas Roux"}).status_code == 200
    with db() as s:
        import uuid

        kept = s.get(Risk, uuid.UUID(risk["id"]))
        assert kept is not None and kept.owner_id is None
