"""Programme créé directement (0.8.2, retour du 04/12 : « Je ne peux pas creer un programme
direct ? ») : créer un programme vide, le remplir par son « + », transformer un projet en
programme, rattacher un projet à un projet qui devient programme. Les droits par profil sont dans
test_rights.py (test_programme_direct_by_profile)."""

import uuid

from sqlalchemy import select
from test_attach import _attach, build

from app.models import Project, ProjectKind, Task


def _create(client, name: str, **extra):
    pf = client.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    body = {
        "name": name,
        "template_id": "simple",
        "start_date": "2027-01-04",
        "end_date": "2027-12-31",
        "portfolio_id": pf,
        **extra,
    }
    return client.post("/api/projects", json=body)


def test_create_an_empty_programme(as_user, db):
    marc = as_user("Marc Lefèvre")
    # Panel de la 0.8.2 (architecte) : un programme vide n'est pas une feuille des consolidations
    before = {u: marc.get(u).json() for u in ("/api/portfolio/summary", "/api/portfolio/week")}
    out = _create(marc, "Programme de mandat", program=True, budget_planned=50000)
    assert out.status_code == 201, out.text
    body = out.json()
    assert body["kind"] == "program"
    with db() as session:
        programme = session.get(Project, uuid.UUID(body["id"]))
        # Ni planning, ni budget propres : ses projets feront sa synthèse
        assert session.scalars(select(Task).where(Task.project_id == programme.id)).all() == []
        assert programme.budget_planned == 0 and programme.rank is not None
    # Les écrans qui consolident un programme le lisent vide, sans erreur
    pid = body["id"]
    for url in (
        f"/api/projects/{pid}",
        f"/api/projects/{pid}/timeline",
        "/api/projects",
        "/api/portfolio/summary",
    ):
        assert marc.get(url).status_code == 200, url
    listed = next(p for p in marc.get("/api/projects").json() if p["id"] == pid)
    assert listed["kind"] == "program"
    after = {u: marc.get(u).json() for u in before}
    assert after == before, "un programme vide a changé les totaux du portefeuille"


def test_programme_plus_creates_a_subproject(as_user):
    marc = as_user("Marc Lefèvre")
    programme = _create(marc, "Programme voirie", program=True).json()
    child = _create(marc, "Rue des Lilas", parent_id=programme["id"])
    assert child.status_code == 201, child.text
    assert child.json()["kind"] == "subproject"
    assert marc.get(f"/api/projects/{programme['id']}").json()["kind"] == "program"


def test_programme_plus_attaches_an_existing_project(as_user, db):
    ids = build(db)
    sophie = as_user("Sophie Garnier")
    names = {p["name"] for p in sophie.get(f"/api/projects/{ids['b']}/attachable").json()}
    assert "Projet seul" in names and "Programme imbriqué" in names
    assert "Programme B" not in names  # lui-même
    assert "Enfant de B" not in names  # déjà rattaché
    assert _attach(sophie, ids["alone"], ids["b"]).status_code == 200


def test_subprogramme_refused_under_agile_scale_at_creation(as_user, db):
    ids = build(db)
    sophie = as_user("Sophie Garnier")
    refused = _create(sophie, "Sous-programme", program=True, parent_id=str(ids["scaled"]))
    assert refused.status_code == 422
    assert refused.json()["code"] == "scaled_team.subprogramme_refused"
    # Une équipe, elle, s'y crée
    assert _create(sophie, "Équipe 2", parent_id=str(ids["scaled"])).status_code == 201


def test_transform_a_project_into_a_programme(as_user, db):
    ids = build(db)
    sophie = as_user("Sophie Garnier")
    out = sophie.post(f"/api/projects/{ids['alone']}/programme")
    assert out.status_code == 200, out.text
    assert out.json()["kind"] == "program"
    again = sophie.post(f"/api/projects/{ids['alone']}/programme")
    assert again.status_code == 422 and again.json()["code"] == "programme.already"
    activity = sophie.get(f"/api/projects/{ids['alone']}/activity").json()
    assert any("Transformé en programme" in a["summary"] for a in activity)


def test_a_project_with_its_own_work_does_not_become_a_programme(as_user, db):
    ids = build(db)
    sophie = as_user("Sophie Garnier")
    with db() as session:
        session.get(Project, ids["alone"]).budget_planned = 1000
        session.commit()
    refused = sophie.post(f"/api/projects/{ids['alone']}/programme")
    assert refused.status_code == 422
    assert refused.json()["code"] == "programme.project_has_work"
    # Ni en y rattachant un projet
    attached = _attach(sophie, ids["nested"], ids["alone"])
    assert attached.status_code == 422 and "a déjà son planning" in attached.json()["detail"]


def test_a_scaled_team_does_not_become_a_programme(as_user, db):
    ids = build(db)
    sophie = as_user("Sophie Garnier")
    with db() as session:
        team = session.scalar(select(Project.id).where(Project.parent_id == ids["scaled"]))
    refused = sophie.post(f"/api/projects/{team}/programme")
    assert refused.status_code == 422 and refused.json()["code"] == "programme.scaled_team"


def test_attach_to_a_project_makes_it_a_programme(as_user, db):
    ids = build(db)
    sophie = as_user("Sophie Garnier")
    out = _attach(sophie, ids["nested"], ids["alone"])
    assert out.status_code == 200, out.text
    with db() as session:
        alone = session.get(Project, ids["alone"])
        nested = session.get(Project, ids["nested"])
        # Il reste au classement des projets de premier niveau (renuméroté au rattachement)
        assert alone.kind == ProjectKind.program and alone.rank is not None
        assert nested.parent_id == alone.id and nested.kind == ProjectKind.program
    activity = sophie.get(f"/api/projects/{ids['alone']}/activity").json()
    assert any("Transformé en programme" in a["summary"] for a in activity)
