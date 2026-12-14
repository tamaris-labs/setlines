"""Droits des routes de la 0.3.1 (PR C, équipes de développement) : product owner, lien avec le
dépôt de code, comptes de formation. Chaque route est jouée par profil ; les routes de lecture d'un
projet sont déjà couvertes par le balayage des liens directs (test_rights_sweep.py)."""

import uuid

import pytest
from conftest import login, needs_pro
from fastapi.testclient import TestClient
from test_rights import named

from app.main import app
from app.models import Tenant

ADMIN = "Sophie Garnier"
MANAGER = "Julie Bernard"  # responsable du Portail citoyen (Scrum)
OUTSIDERS = ("Nadia Haddad", "Marc Lefèvre", "Karim Benali")


@pytest.fixture()
def people(anonymous, db):
    """Un client par profil, ouverts avant que l'organisation devienne « réelle » (les routes
    d'administration refusent la démonstration partagée)."""
    clients = {
        name: login(TestClient(app), name) for name in (ADMIN, MANAGER, "Thomas Roux", *OUTSIDERS)
    }
    with db() as s:
        s.query(Tenant).update({Tenant.is_demo: False})
        s.commit()
    return clients


def status_of(response):
    return response.status_code


@needs_pro
def test_code_link_administration_is_for_administrators_only(people):
    zero = "00000000-0000-0000-0000-000000000000"
    calls = [
        ("get", "/api/admin/code-link", None),
        ("put", "/api/admin/code-link", {"enabled": True}),
        ("post", "/api/admin/code-repos", {"kind": "gitea", "url": "https://git.exemple.fr/a/b"}),
        ("patch", f"/api/admin/code-repos/{zero}", {"active": False}),
        ("delete", f"/api/admin/code-repos/{zero}", None),
        ("post", f"/api/admin/code-repos/{zero}/test", None),
    ]
    for name in (MANAGER, "Thomas Roux", *OUTSIDERS):
        for method, path, body in calls:
            response = getattr(people[name], method)(path, **({"json": body} if body else {}))
            assert response.status_code == 403, (name, method, path, response.status_code)
    # L'administratrice passe (le dépôt inconnu est « introuvable », pas « interdit »)
    admin = people[ADMIN]
    assert admin.get("/api/admin/code-link").status_code == 200
    assert admin.patch(f"/api/admin/code-repos/{zero}", json={"active": False}).status_code == 404
    assert admin.delete(f"/api/admin/code-repos/{zero}").status_code == 404
    assert admin.post(f"/api/admin/code-repos/{zero}/test").status_code in (404, 409)


@needs_pro
def test_a_repository_of_another_organisation_is_not_found(people, db):
    """Un dépôt d'une autre organisation répond « introuvable », même à son administration."""

    from app.models import CodeRepo

    with db() as s:
        other = Tenant(name="Autre organisation")
        s.add(other)
        s.flush()
        repo = CodeRepo(
            id=uuid.uuid4(),
            tenant_id=other.id,
            kind="github",
            name="autre",
            url="https://github.com/a/b",
        )
        s.add(repo)
        s.commit()
        repo_id = str(repo.id)
    admin = people[ADMIN]
    assert (
        admin.patch(f"/api/admin/code-repos/{repo_id}", json={"active": False}).status_code == 404
    )
    assert admin.delete(f"/api/admin/code-repos/{repo_id}").status_code == 404
    assert repo_id not in admin.get("/api/admin/code-link").text
    manager = people[MANAGER]
    pid = named(manager, "Portail citoyen")["id"]
    admin.put("/api/admin/code-link", json={"enabled": True})
    assert manager.put(f"/api/projects/{pid}/code", json={"repo_id": repo_id}).status_code == 404


@needs_pro
def test_project_code_routes_follow_the_project_rights(people):
    manager = people[MANAGER]
    pid = named(manager, "Portail citoyen")["id"]
    # Lire : tous ceux qui lisent le projet ; les autres ne le trouvent pas
    assert manager.get(f"/api/projects/{pid}/code").status_code == 200
    for name in OUTSIDERS:
        assert people[name].get(f"/api/projects/{pid}/code").status_code in (403, 404), name
    # Relier et relire : le responsable ; ni un contributeur ni un lecteur
    for name in ("Thomas Roux", *OUTSIDERS):
        assert people[name].put(
            f"/api/projects/{pid}/code", json={"repo_id": None}
        ).status_code in (
            403,
            404,
        ), name
        assert people[name].post(f"/api/projects/{pid}/code/sync").status_code in (403, 404), name
    # Connecteur coupé : le responsable est informé, rien ne bouge
    assert manager.put(f"/api/projects/{pid}/code", json={"repo_id": None}).status_code == 409
    assert manager.post(f"/api/projects/{pid}/code/sync").status_code == 409


@needs_pro
def test_task_code_route_follows_the_project_rights(people, db):
    from sqlalchemy import select

    from app.models import Task

    manager = people[MANAGER]
    pid = named(manager, "Portail citoyen")["id"]
    with db() as s:
        task = s.scalars(select(Task).where(Task.project_id == uuid.UUID(pid))).first()
        task_id = str(task.id)
    assert manager.get(f"/api/tasks/{task_id}/code").status_code == 200
    for name in OUTSIDERS:
        assert people[name].get(f"/api/tasks/{task_id}/code").status_code in (403, 404), name
    assert manager.get("/api/tasks/00000000-0000-0000-0000-000000000000/code").status_code == 404


def test_the_product_owner_is_named_by_the_manager_only(people):
    manager = people[MANAGER]
    pid = named(manager, "Portail citoyen")["id"]
    sprint = manager.get(f"/api/projects/{pid}/agile").json()["current_sprint_id"]
    me = manager.get("/api/auth/me").json()["user"]["id"]
    for name in ("Thomas Roux", *OUTSIDERS):
        response = people[name].put(f"/api/sprints/{sprint}/product-owner", json={"user_id": me})
        assert response.status_code in (403, 404), name
    assert (
        manager.put(f"/api/sprints/{sprint}/product-owner", json={"user_id": me}).status_code == 200
    )
    # La conclusion de la rétrospective est celle du responsable aussi
    for name in ("Thomas Roux", *OUTSIDERS):
        response = people[name].patch(f"/api/sprints/{sprint}", json={"retro_summary": "x"})
        assert response.status_code in (403, 404), name


def test_training_routes_are_for_administrators_only(people):
    zero = "00000000-0000-0000-0000-000000000000"
    body = {"session_name": "Essai", "groups": [{"role": "reader", "count": 1}]}
    calls = [
        ("get", "/api/admin/training", None),
        ("post", "/api/admin/training", body),
        ("post", f"/api/admin/training/accounts/{zero}/reset", None),
        ("delete", f"/api/admin/training/accounts/{zero}", None),
        ("post", "/api/admin/training/close", {"session_name": "Essai"}),
    ]
    for name in (MANAGER, "Thomas Roux", *OUTSIDERS):
        for method, path, payload in calls:
            response = getattr(people[name], method)(path, **({"json": payload} if payload else {}))
            assert response.status_code == 403, (name, method, path, response.status_code)
    admin = people[ADMIN]
    assert admin.get("/api/admin/training").status_code == 200
    assert admin.post(f"/api/admin/training/accounts/{zero}/reset").status_code == 404
    assert admin.delete(f"/api/admin/training/accounts/{zero}").status_code == 404


@needs_pro
def test_a_trainee_cannot_administer_anything(people):
    admin = people[ADMIN]
    created = admin.post(
        "/api/admin/training",
        json={
            "session_name": "Droits",
            "groups": [{"role": "manager", "count": 1}],
            "project_id": admin.get("/api/projects").json()[0]["id"],
        },
    ).json()
    from conftest import link_login

    trainee = link_login(created["links"][0]["link"])
    for path in ("/api/admin/training", "/api/admin/code-link", "/api/admin/people"):
        assert trainee.get(path).status_code == 403, path
    assert (
        trainee.post(
            "/api/admin/training",
            json={"session_name": "Moi", "groups": [{"role": "reader", "count": 1}]},
        ).status_code
        == 403
    )
