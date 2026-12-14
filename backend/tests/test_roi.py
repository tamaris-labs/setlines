"""Retour sur investissement (lot RB, rc.21, #161)."""

import pytest

from app.portfolio.roi import Gain, compute, flows, irr, nature_of, npv


def test_simple_roi_and_payback():
    r = compute(100_000, None, [Gain(40_000, None, 5)])
    assert r["annual_gain"] == 40_000
    assert r["gain_over_period"] == 200_000
    assert r["roi_planned"] == 1.0  # (200 000 − 100 000) ÷ 100 000
    assert r["payback_years_planned"] == 2.5
    assert r["roi_actual"] is None


def test_measured_roi_uses_actual_cost_and_gain():
    r = compute(100_000, 120_000, [Gain(40_000, 30_000, None)])  # 5 ans à défaut
    assert r["annual_gain_actual"] == 30_000
    assert r["roi_actual"] == pytest.approx(0.25)  # (150 000 − 120 000) ÷ 120 000
    assert r["payback_years_actual"] == 4.0


def test_no_financial_benefit_gives_no_roi():
    r = compute(50_000, 10_000, [])
    assert r["annual_gain"] is None and r["roi_planned"] is None
    assert r["payback_years_planned"] is None


def test_no_cost_gives_no_ratio():
    r = compute(0, None, [Gain(10_000, None, 3)])
    assert r["roi_planned"] is None and r["payback_years_planned"] is None


def test_running_cost_is_deducted_from_the_gain_each_year():
    """rc.21.1 (SH, point 11) : maintenance et licences par an, déduites du gain."""
    r = compute(100_000, None, [Gain(30_000, None, 5)], running=5_000)
    assert r["annual_gain"] == 30_000 and r["net_annual_gain"] == 25_000
    assert r["gain_over_period"] == 125_000  # 5 × (30 000 − 5 000)
    assert r["roi_planned"] == 0.25 and r["payback_years_planned"] == 4.0
    # Un fonctionnement qui mange tout le gain : ni retour ni délai
    worse = compute(100_000, None, [Gain(5_000, None, 5)], running=8_000)
    assert worse["roi_planned"] is None and worse["payback_years_planned"] is None
    assert "npv" not in worse  # VAN et TRI désactivés par défaut


def test_flows_npv_and_irr():
    """rc.21.1 (SH, point 12) : flux par année, VAN au taux de l'organisation, TRI."""
    r = compute(100_000, None, [Gain(30_000, None, 5)], running=5_000, rate=0.05)
    assert r["cash_flows"] == [-100_000, 25_000, 25_000, 25_000, 25_000, 25_000]
    assert r["npv"] == pytest.approx(8_236.92, abs=0.01)
    assert r["irr"] == pytest.approx(0.0793, abs=1e-4)
    assert npv(r["irr"], r["cash_flows"]) == pytest.approx(0, abs=50)
    # Un gain plus court s'arrête à sa durée ; l'horizon suit le plus long
    assert flows(10_000, [Gain(4_000, None, 2), Gain(1_000, None, 4)]) == [
        -10_000,
        5_000,
        5_000,
        1_000,
        1_000,
    ]
    # Pas de TRI sans dépense et recette à la fois
    assert irr([-100, -10]) is None and irr([100, 10]) is None and irr([-100, 0, 0]) is None
    assert npv(0.0, [-100, 60, 60]) == 20


def test_nature_is_chosen_or_read_from_the_unit():
    assert nature_of("quality", "€/an") == "quality"
    assert nature_of(None, "€/an") == "financial"
    assert nature_of(None, "%") is None


def _project(c, name=None):
    projects = c.get("/api/projects").json()
    flat = [x for p in projects for x in [p, *p.get("children", [])]]
    return next(p for p in flat if not p.get("masked") and (name is None or p["name"] == name))


def test_a_project_puts_benefits_of_every_nature_in_front_of_its_cost(client):
    p = _project(client, "Messagerie et agendas")
    made = client.post(
        f"/api/projects/{p['id']}/benefits",
        json={
            "label": "Licences supprimées",
            "nature": "financial",
            "unit": "€/an",
            "annual_value": 30_000,
            "value_years": 4,
        },
    )
    assert made.status_code == 201, made.text
    assert made.json()["nature"] == "financial"
    client.post(
        f"/api/projects/{p['id']}/benefits",
        json={"label": "Démarches en ligne", "nature": "functional", "unit": "%", "target": 80},
    )
    roi = client.get(f"/api/projects/{p['id']}/roi").json()
    assert roi["amounts_hidden"] is False
    assert roi["annual_gain"] == 30_000 and roi["gain_over_period"] == 120_000
    assert roi["financial_benefits"] >= 1
    assert any(b["label"] == "Démarches en ligne" for b in roi["non_financial"])
    if roi["cost_planned"]:
        assert roi["payback_years_planned"] == pytest.approx(roi["cost_planned"] / 30_000, 0.01)
    summary = client.get("/api/roi/summary").json()
    assert any(r["id"] == p["id"] for r in summary["projects"])


def test_amounts_are_withdrawn_for_who_cannot_see_them(as_user):
    """Un seul client de test : on passe d'un profil à l'autre."""
    p = _project(as_user("Nadia Haddad"))
    sophie = as_user("Sophie Garnier")
    added = sophie.post(
        f"/api/projects/{p['id']}/benefits",
        json={"label": "Économie d'énergie", "nature": "financial", "annual_value": 12_000},
    )
    assert added.status_code == 201, added.text
    nadia = as_user("Nadia Haddad")
    roi = nadia.get(f"/api/projects/{p['id']}/roi").json()
    assert roi["amounts_hidden"] is True
    assert roi["annual_gain"] is None and roi["cost_planned"] is None
    benefit = next(
        b
        for b in nadia.get(f"/api/projects/{p['id']}/benefits").json()["benefits"]
        if b["label"] == "Économie d'énergie"
    )
    assert benefit["annual_value"] is None and benefit["amounts_hidden"] is True
    summary = nadia.get("/api/roi/summary").json()
    assert all(r["id"] != p["id"] for r in summary["projects"])


def test_a_hidden_project_is_not_found(as_user):
    hidden = _project(as_user("Sophie Garnier"), "Portail citoyen")
    nadia = as_user("Nadia Haddad")
    assert nadia.get(f"/api/projects/{hidden['id']}/roi").status_code == 404


def test_values_must_be_sensible(client):
    p = _project(client)
    bad = client.post(
        f"/api/projects/{p['id']}/benefits",
        json={"label": "Gain", "nature": "magic", "annual_value": -1},
    )
    assert bad.status_code == 422


# --- rc.21.1 (SH) : coût de fonctionnement, VAN et TRI ---


def test_running_cost_by_profile_and_deducted(as_user):
    p = _project(as_user("Sophie Garnier"))
    sophie = as_user("Sophie Garnier")
    sophie.post(
        f"/api/projects/{p['id']}/benefits",
        json={"label": "Serveurs retirés", "nature": "financial", "annual_value": 20_000},
    )
    out = sophie.put(
        f"/api/projects/{p['id']}/roi/running", json={"maintenance": 3_000, "licences": 2_000}
    )
    assert out.status_code == 200, out.text
    roi = out.json()
    assert roi["running_cost"] == 5_000 and roi["running_maintenance"] == 3_000
    assert roi["net_annual_gain"] == roi["annual_gain"] - 5_000
    assert roi["npv_enabled"] is False and roi["npv"] is None and roi["irr"] is None
    assert (
        sophie.put(f"/api/projects/{p['id']}/roi/running", json={"licences": -1}).status_code == 422
    )
    # Lectrice : ni écrire, ni lire le coût de fonctionnement
    nadia = as_user("Nadia Haddad")
    assert (
        nadia.put(f"/api/projects/{p['id']}/roi/running", json={"licences": 1}).status_code == 403
    )
    seen = nadia.get(f"/api/projects/{p['id']}/roi").json()
    assert seen["amounts_hidden"] is True and seen["running_cost"] is None
    # Prestataire : le projet n'est pas le sien
    karim = as_user("Karim Benali")
    assert karim.put(f"/api/projects/{p['id']}/roi/running", json={"licences": 1}).status_code in (
        403,
        404,
    )


def test_npv_is_off_by_default_not_recommended_for_the_public_sector(as_user):
    admin = as_user("Sophie Garnier")
    s = admin.get("/api/admin/roi-settings").json()
    assert s == {
        "npv_enabled": False,
        "discount_rate": 0.04,
        "sector": "public",
        "recommended": False,
    }
    for name in ("Julie Bernard", "Nadia Haddad", "Karim Benali", "Thomas Roux"):
        c = as_user(name)
        assert c.get("/api/admin/roi-settings").status_code == 403, name
        assert c.put("/api/admin/roi-settings", json={"npv_enabled": True}).status_code == 403
    admin = as_user("Sophie Garnier")
    assert (
        admin.put(
            "/api/admin/roi-settings", json={"npv_enabled": True, "discount_rate": 0.5}
        ).status_code
        == 422
    )
    on = admin.put("/api/admin/roi-settings", json={"npv_enabled": True, "discount_rate": 0.05})
    assert on.status_code == 200 and on.json()["npv_enabled"] is True
    p = _project(admin)
    admin.post(
        f"/api/projects/{p['id']}/benefits",
        json={
            "label": "Loyers évités",
            "nature": "financial",
            "annual_value": 50_000,
            "value_years": 3,
        },
    )
    roi = admin.get(f"/api/projects/{p['id']}/roi").json()
    assert roi["npv_enabled"] and roi["discount_rate"] == 0.05
    assert roi["cash_flows"][0] == -roi["cost_planned"] and len(roi["cash_flows"]) >= 4
    assert roi["npv"] is not None
    # Lectrice : VAN et flux retirés comme le reste des montants
    nadia = as_user("Nadia Haddad")
    hidden = nadia.get(f"/api/projects/{p['id']}/roi").json()
    assert hidden["npv"] is None and hidden["cash_flows"] is None and hidden["irr"] is None
