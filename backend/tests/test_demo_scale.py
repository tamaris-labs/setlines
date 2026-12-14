"""Le programme « Services en ligne » de la démonstration entreprise (0.6.6, Agile à l'échelle)."""

import pytest

from demo.seed_company import seed_company_demo
from demo.seed_company_scale import KANBAN, PROGRAMME, VCYCLE


@pytest.fixture()
def company_demo(db):
    with db() as s:
        assert seed_company_demo(s) is not None
        s.commit()


def _as(anonymous, name):
    personas = anonymous.get("/api/auth/personas").json()
    person = next(p for p in personas if p["user"]["name"] == name)
    assert (
        anonymous.post("/api/auth/demo", json={"user_id": person["user"]["id"]}).status_code == 200
    )
    return anonymous


def _flat(projects):
    for p in projects:
        yield p
        yield from _flat(p["children"])


def test_the_online_services_programme_runs_on_a_common_cadence(anonymous, company_demo):
    c = _as(anonymous, "Olivier Marchand")
    programme = next(p for p in _flat(c.get("/api/projects").json()) if p["name"] == PROGRAMME)
    scale = c.get(f"/api/projects/{programme['id']}/scale").json()
    assert scale["enabled"] and scale["iteration_count"] == 5 and scale["iteration_weeks"] == 2
    assert scale["increment"] and len(scale["increments"]) >= 1
    assert any(i["current"] for i in scale["iterations"])
    methods = sorted(t["method"] for t in scale["teams"])
    assert methods == ["kanban", "scrum", "scrum", "scrum"]
    assert next(t for t in scale["teams"] if t["name"] == KANBAN)["flow_done"] > 0
    assert [t["name"] for t in scale["off_cadence"]] == [VCYCLE]
    assert scale["off_cadence"][0]["milestone"]
    assert scale["summary"]["misaligned"] >= 1 and scale["summary"]["active_sprints"] == 3
    portal = next(t for t in scale["teams"] if t["name"] == "Équipe Portail")
    assert portal["misaligned"] == 1
    assert any(x["status"] == "closed" and x["done_points"] for x in portal["cells"])


def test_the_programme_has_features_objectives_and_a_demo(anonymous, company_demo):
    """0.6.7 : features (dont deux catalyseurs), objectifs par équipe, démonstration au planning."""
    c = _as(anonymous, "Olivier Marchand")
    programme = next(p for p in _flat(c.get("/api/projects").json()) if p["name"] == PROGRAMME)
    content = c.get(f"/api/projects/{programme['id']}/scale/content").json()
    assert len(content["features"]) == 5 and content["enablers"] == 2
    assert any(f["stories_done"] > 0 for f in content["features"])
    assert content["demo"] is not None and content["closed_at"] is None
    with_objectives = [t for t in content["teams"] if t["objectives"]]
    assert len(with_objectives) == 4
    assert all(t["predictability"] is None for t in content["teams"])  # pas encore clôturé
