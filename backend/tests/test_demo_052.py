"""Démonstrations de la 0.5.2 : comité en séance et projets notés à la Commune, dirigeant lecteur
et scénario « remplacer » à Orvane (plan de la 0.5.2, lot 4)."""

from test_company_demo import _as, company_demo, flat  # noqa: F401
from test_rights import named

from demo.seed_052 import COMMITTEE, DECIDED, REPLACED, SCENARIO


def test_an_open_committee_holds_a_decision_noted_in_session(client):
    rows = client.get("/api/committees").json()
    row = next(r for r in rows if r["title"] == COMMITTEE)
    assert not row["closed"]
    detail = client.get(f"/api/committees/{row['id']}").json()
    taken = [d for d in detail["decisions"] if d["text"] == DECIDED[1]]
    assert taken and taken[0]["decided_on"] == row["held_on"]


def test_a_project_rated_twice_shows_its_trend(client):
    pid = named(client, "Messagerie et agendas")["id"]
    out = client.get(f"/api/projects/{pid}/scores").json()
    assert len(out["notations"]) == 2
    assert out["score"] is not None and out["previous"] is not None
    assert out["score"] != out["previous"]
    rated = [p for p in flat(client.get("/api/projects").json()) if p.get("score") is not None]
    assert len(rated) >= 3  # le Panorama les compare
    # Un programme ne se note pas : la démo note un de ses projets (0.5.3)
    assert not [p["name"] for p in rated if p["kind"] == "program"]
    assert "Sauvegardes et plan de reprise" in {p["name"] for p in rated}


def test_the_demo_in_place_loses_the_score_of_a_programme(db, client):
    """Démo en place (0.5.3) : la note posée par la 0.5.2 sur « Programme NIS2 » est retirée au
    redémarrage, et son projet « Sauvegardes et plan de reprise » reçoit la sienne."""
    import uuid

    from sqlalchemy import select

    from app.models import Project, ProjectKind, Tenant, User
    from app.requests.models import ProjectScore
    from demo.seed_052 import seed_commune_052

    programme = named(client, "Programme NIS2")
    with db() as session:
        p = session.get(Project, uuid.UUID(programme["id"]))
        assert p.kind == ProjectKind.program
        some = session.scalars(
            select(ProjectScore).where(ProjectScore.tenant_id == p.tenant_id)
        ).first()
        session.add(
            ProjectScore(
                tenant_id=p.tenant_id,
                project_id=p.id,
                criterion_id=some.criterion_id,
                criterion_name=some.criterion_name,
                weight=some.weight,
                value=3,
                scored_on=some.scored_on,
                author="Sophie Garnier",
            )
        )
        session.commit()
        tenant = session.get(Tenant, p.tenant_id)
        seed_commune_052(
            session, tenant, session.scalar(select(User).where(User.name == "Sophie Garnier"))
        )
        session.commit()
        left = session.scalars(select(ProjectScore).where(ProjectScore.project_id == p.id)).all()
        assert left == []


def test_the_company_director_reads_everything_and_asks_for_a_point(anonymous, company_demo):  # noqa: F811
    c = _as(anonymous, "Bertrand Roche")
    projects = [p for p in flat(c.get("/api/projects").json()) if not p["masked"]]
    assert projects and all(
        p["budget_planned"] is not None for p in projects if p["kind"] != "program"
    )
    access = projects[0]["access"]
    assert access["can_comment"] and not access["can_edit"] and not access["can_rank"]


def test_a_company_scenario_replaces_a_project(anonymous, company_demo):  # noqa: F811
    c = _as(anonymous, "Olivier Marchand")
    saved = next(s for s in c.get("/api/peak/scenarios").json() if s["name"] == SCENARIO[0])
    extra = saved["scenario"]["extras"][0]
    replaced = next(p for p in flat(c.get("/api/projects").json()) if p["name"] == REPLACED)
    assert extra["replaces"] == replaced["id"]


def test_a_blank_decision_and_a_rated_programme_are_refused(client):
    row = next(r for r in client.get("/api/committees").json() if r["title"] == COMMITTEE)
    pid = named(client, DECIDED[0])["id"]
    blank = {"project_id": pid, "text": "   "}
    assert client.post(f"/api/committees/{row['id']}/decisions", json=blank).status_code == 422
    programme = next(p for p in flat(client.get("/api/projects").json()) if p["kind"] == "program")
    out = client.get(f"/api/projects/{programme['id']}/scores").json()
    assert out["can_rate"] is False
    scores = {c["id"]: 3 for c in out["criteria"]}
    r = client.post(f"/api/projects/{programme['id']}/scores", json={"scores": scores})
    assert r.status_code == 422
