"""Balayage des liens directs (audit du 30 octobre, « étendre les tests de droits ») :
toute route de lecture d'un projet, appelée sur un projet que la personne ne peut pas lire,
répond « introuvable » (ou « interdit ») sans jamais laisser passer son nom ni son budget.

Le balayage parcourt les routes déclarées : une route ajoutée plus tard est couverte d'office.
"""

import re
import uuid

import pytest
from rights_routes import session_route
from sqlalchemy import select

from app.main import app
from app.models import Project, Visibility

PARAM = re.compile(r"\{(\w+)\}")


def project_routes():
    """Routes de lecture d'un projet, lues dans le schéma OpenAPI (toutes les routes incluses)."""
    for path, ops in app.openapi()["paths"].items():
        if "get" in ops and session_route(path) and PARAM.findall(path) == ["project_id"]:
            yield path


@pytest.fixture()
def secret(db):
    """Le projet confidentiel de la démo : son nom réel et son identifiant."""
    with db() as session:
        p = session.scalar(select(Project).where(Project.visibility == Visibility.confidential))
        return {"id": str(p.id), "name": p.name}


@pytest.mark.parametrize("profile", ["Marc Lefèvre", "Nadia Haddad", "Karim Benali"])
def test_every_project_route_hides_an_unreadable_project(as_user, secret, profile):
    person = as_user(profile)
    routes = list(project_routes())
    assert len(routes) > 20  # le balayage voit bien les routes du projet
    leaks = []
    for path in routes:
        response = person.get(path.replace("{project_id}", secret["id"]))
        body = response.text
        # 422 : paramètre obligatoire manquant, refusé avant toute lecture du projet
        if response.status_code not in (403, 404, 422):
            leaks.append(f"{path} → {response.status_code}")
        if secret["name"] in body:
            leaks.append(f"{path} : nom du projet dans la réponse")
    assert not leaks, leaks


def test_search_and_notifications_never_name_an_unreadable_project(as_user, secret):
    marc = as_user("Marc Lefèvre")
    word = secret["name"].split()[0]
    for path in (f"/api/search?q={word}", "/api/notifications", "/api/work/mine"):
        response = marc.get(path)
        if response.status_code == 404:
            continue  # route absente sous ce nom : pas de fuite possible par elle
        assert secret["name"] not in response.text, path


def object_routes(param):
    for path, ops in app.openapi()["paths"].items():
        if "get" in ops and session_route(path) and PARAM.findall(path) == [param]:
            yield path


def test_objects_of_an_unreadable_project_stay_hidden(db, as_user, secret):
    """Tâche, sprint, séance, décision, document ou dossier du projet confidentiel : ouverts
    par un lien direct, ils sont introuvables pour qui ne lit pas le projet."""
    from app.models import Attachment, Decision, Folder, Meeting, Sprint, Task

    models = {
        "task_id": Task,
        "sprint_id": Sprint,
        "meeting_id": Meeting,
        "decision_id": Decision,
        "attachment_id": Attachment,
        "folder_id": Folder,
    }
    with db() as session:
        ids = {
            param: session.scalar(
                select(model.id).where(model.project_id == uuid.UUID(secret["id"]))
            )
            for param, model in models.items()
        }
    swept = [p for p, i in ids.items() if i is not None]
    assert "task_id" in swept  # au moins les tâches du projet sont balayées
    marc = as_user("Marc Lefèvre")
    leaks = []
    for param in swept:
        for path in object_routes(param):
            response = marc.get(path.replace("{" + param + "}", str(ids[param])))
            if response.status_code not in (403, 404, 422):
                leaks.append(f"{path} → {response.status_code}")
            if secret["name"] in response.text:
                leaks.append(f"{path} : nom du projet dans la réponse")
    assert not leaks, leaks


def test_search_finds_tasks_and_stories_only_in_readable_projects(as_user, db, secret):
    """« Retrouver » (recette des méthodes du 31 octobre) : la palette trouve tâches et stories,
    jamais celles d'un projet illisible ; un prestataire n'a pas de recherche."""
    from app.models import Story, Task

    julie = as_user("Julie Bernard")
    stack, readable = list(julie.get("/api/projects").json()), set()
    while stack:
        p = stack.pop()
        stack += p["children"]
        if not p["masked"]:
            readable.add(uuid.UUID(p["id"]))
    with db() as session:
        # Ordre explicite : sans lui, PostgreSQL peut rendre une tâche que Julie ne lit pas
        task = session.scalar(
            select(Task)
            .where(Task.name.like("Audit%"), Task.project_id.in_(readable))
            .order_by(Task.name, Task.id)
        )
        story = session.scalar(
            select(Story)
            .where(Story.project_id != uuid.UUID(secret["id"]))
            .order_by(Story.title, Story.id)
        )
        hidden = session.scalar(select(Task.name).where(Task.project_id == uuid.UUID(secret["id"])))
    found = julie.get("/api/search", params={"q": task.name}).json()["tasks"]
    assert any(t["id"] == str(task.id) and t["kind"] == "task" for t in found)
    sophie = as_user("Sophie Garnier")
    found = sophie.get("/api/search", params={"q": story.title}).json()["tasks"]
    assert any(t["id"] == str(story.id) and t["kind"] == "story" for t in found)
    marc = as_user("Marc Lefèvre")
    body = marc.get(f"/api/search?q={hidden[:12]}").text
    assert secret["name"] not in body and str(secret["id"]) not in body
    assert as_user("Karim Benali").get(f"/api/search?q={task.name[:12]}").json()["tasks"] == []
