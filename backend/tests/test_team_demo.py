"""Deuxième démonstration « Service numérique », en mode Équipe (lot W)."""

import pytest

from demo.seed_team import NAME, seed_team_demo


@pytest.fixture()
def team_demo(db):
    with db() as s:
        seed_team_demo(s)
        s.commit()


def test_two_demo_organisations_on_the_login_page(anonymous, team_demo):
    personas = anonymous.get("/api/auth/personas").json()
    organisations = [p["organisation"] for p in personas]
    assert organisations[0] == "Commune de démonstration"  # la commune d'abord
    small = [p for p in personas if p["organisation"] == NAME]
    assert len(small) == 4 and {p["preset"] for p in small} == {"equipe"}


def test_a_small_team_works_in_team_mode(anonymous, team_demo):
    personas = anonymous.get("/api/auth/personas").json()
    hugo = next(p for p in personas if p["user"]["name"] == "Hugo Lambert")
    assert anonymous.post("/api/auth/demo", json={"user_id": hugo["user"]["id"]}).status_code == 200
    me = anonymous.get("/api/auth/me").json()
    assert me["tenant"] == NAME and "peak" in me["hidden_modules"]
    projects = anonymous.get("/api/projects").json()
    assert len(projects) == 6
    # Ses temps des trois dernières semaines, sur les tâches en cours
    week = anonymous.get("/api/me/time").json()
    assert week["rows"]
    claire = next(p for p in personas if p["user"]["name"] == "Claire Morel")
    anonymous.post("/api/auth/demo", json={"user_id": claire["user"]["id"]})
    parc = next(
        p
        for p in anonymous.get("/api/projects").json()
        if p["name"] == "Renouvellement du parc (80 postes)"
    )
    summary = anonymous.get(f"/api/projects/{parc['id']}/time").json()
    assert summary["spent_days"] > 0 and summary["cost"] and summary["cost"] > 0


def test_the_team_demo_has_financial_gains(db, team_demo):
    """0.5.0, lot 7 : le Service numérique a des gains financiers, prévus et mesurés."""
    from sqlalchemy import select

    from app.models import Benefit, Tenant

    with db() as s:
        tenant = s.scalars(select(Tenant).where(Tenant.name == NAME)).one()
        gains = s.scalars(select(Benefit).where(Benefit.tenant_id == tenant.id)).all()
        assert sum(1 for b in gains if b.annual_value) == 2
        assert any(b.annual_value_actual for b in gains)
