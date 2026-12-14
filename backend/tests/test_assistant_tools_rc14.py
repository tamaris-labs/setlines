"""Outils de l'assistant ajoutés en rc.14 : recherche dans les échanges, lecture d'un document.

Les deux passent par les fonctions de l'API, avec les droits de la personne, fil par fil.
"""

import json

import pytest

from app.ai.providers import Reply
from app.ai.routes import get_provider
from app.main import app


def pid(c, name):
    def flat(ps):
        for p in ps:
            yield p
            yield from flat(p["children"])

    return next(p["id"] for p in flat(c.get("/api/projects").json()) if p["name"] == name)


class Scripted:
    name = "fake"

    def __init__(self, replies):
        self.replies = list(replies)
        self.received = []

    def complete(self, system, messages, tools):
        self.received.append(json.loads(json.dumps(messages)))
        return self.replies.pop(0)


@pytest.fixture()
def tool_result(anonymous):
    """Pose une question qui appelle un outil ; renvoie ce que l'outil a rendu au modèle."""

    def use(person, name, args):
        provider = Scripted(
            [
                Reply([{"type": "tool_use", "id": "c0", "name": name, "input": args}], "tool_use"),
                Reply([{"type": "text", "text": "fin"}]),
            ]
        )
        app.dependency_overrides[get_provider] = lambda: provider
        person.post("/api/ai/ask", json={"question": "?"})
        return provider.received[1][-1]["content"][0]["content"]

    yield use
    app.dependency_overrides.pop(get_provider, None)


@pytest.fixture()
def secret_message(client):
    """Un message sur le Portail citoyen, que Nadia et Karim ne voient pas."""
    portail = pid(client, "Portail citoyen")
    r = client.post(
        f"/api/threads/project/{portail}/comments",
        json={"body": "Arbitrage budgétaire du portail : décision reportée au Copil."},
    )
    assert r.status_code == 201, r.text
    return portail


def test_search_finds_readable_messages_only(as_user, secret_message):
    admin = as_user("Sophie Garnier")
    found = admin.get("/api/threads/search", params={"q": "arbitrage budgétaire"}).json()
    assert [m["thread"] for m in found] == ["Portail citoyen"]
    for name in ("Nadia Haddad", "Karim Benali", "Marc Lefèvre"):
        hidden = as_user(name).get("/api/threads/search", params={"q": "arbitrage budgétaire"})
        assert hidden.status_code == 200 and hidden.json() == [], name


def test_search_by_person_and_vendor_scope(as_user):
    julie = as_user("Julie Bernard")
    found = julie.get("/api/threads/search", params={"person": "karim"}).json()
    assert found and {m["author"] for m in found} == {"Karim Benali"}
    # Le prestataire ne lit que les fils de ses tâches
    karim = as_user("Karim Benali")
    mine = karim.get("/api/threads/search", params={"q": "incidents"}).json()
    assert all(m["kind"] == "task" for m in mine)


def test_search_needs_a_criterion_and_skips_deleted(as_user, client, secret_message):
    assert client.get("/api/threads/search").status_code == 422
    thread = client.get(f"/api/threads/project/{secret_message}").json()
    mine = next(c for c in thread["comments"] if "Arbitrage budgétaire" in c["body"])
    assert client.delete(f"/api/comments/{mine['id']}").status_code == 200
    assert client.get("/api/threads/search", params={"q": "arbitrage budgétaire"}).json() == []


def test_assistant_search_tool_applies_rights(as_user, tool_result, secret_message):
    nadia = tool_result(as_user("Nadia Haddad"), "search_exchanges", {"query": "budgétaire"})
    assert "Portail citoyen" not in nadia and "décision reportée" not in nadia
    admin = tool_result(as_user("Sophie Garnier"), "search_exchanges", {"query": "budgétaire"})
    assert "Portail citoyen" in admin and "décision reportée" in admin
    empty = tool_result(as_user("Sophie Garnier"), "search_exchanges", {})
    assert "Précisez" in empty


def test_read_document_with_rights(settings, tmp_path, as_user, tool_result, monkeypatch):
    settings.storage_dir = str(tmp_path)
    monkeypatch.setattr("app.core.config.get_settings", lambda: settings)
    julie = as_user("Julie Bernard")
    m365 = pid(julie, "Messagerie et agendas")
    sent = julie.post(
        f"/api/threads/project/{m365}/attachments",
        files={
            "file": ("bilan-pilote.md", b"# Bilan\n\nLe pilote a reuni 40 agents.", "text/markdown")
        },
    )
    assert sent.status_code == 201, sent.text
    args = {"project": "Messagerie et agendas", "filename": "bilan"}
    assert "40 agents" in tool_result(julie, "read_document", args)
    # Le prestataire ne lit pas le fil du projet, donc pas ses documents
    assert "40 agents" not in tool_result(as_user("Karim Benali"), "read_document", args)
    missing = tool_result(
        as_user("Julie Bernard"),
        "read_document",
        {"project": "Messagerie et agendas", "filename": "absent"},
    )
    assert "bilan-pilote.md" in missing


def test_search_route_by_profile(as_user):
    """Règle des droits : chaque nouvelle route a son test par profil."""
    for name in ("Sophie Garnier", "Nadia Haddad", "Karim Benali", "Paul Mercier", "Marc Lefèvre"):
        r = as_user(name).get("/api/threads/search", params={"q": "pilote"})
        assert r.status_code == 200, name


def test_assistant_finds_an_object_by_code_under_rights(as_user, tool_result):
    """0.8.4 : l'outil « retrouver par code » de l'assistant ; un objet invisible répond comme un
    code inexistant, et le prestataire ne cherche pas par code."""
    sophie = as_user("Sophie Garnier")
    portail = pid(sophie, "Portail citoyen")
    code = sophie.get(f"/api/projects/{portail}").json()["code"]
    found = tool_result(sophie, "find_by_code", {"code": code.lower()})
    assert code in found and "Portail citoyen" in found
    unknown = tool_result(sophie, "find_by_code", {"code": "P-999999"})
    for name in ("Nadia Haddad", "Karim Benali"):
        hidden = tool_result(as_user(name), "find_by_code", {"code": code})
        assert "Portail citoyen" not in hidden and hidden == unknown, name
    # Un risque (série R-) : même règle, par la même fonction que la route /api/codes
    sophie = as_user("Sophie Garnier")  # client partagé : la session revient à Sophie
    made = sophie.post(f"/api/projects/{portail}/risks", json={"label": "Recette du code R-"})
    assert made.status_code in (200, 201), made.text
    risk = made.json()
    assert risk["code"] in tool_result(sophie, "find_by_code", {"code": risk["code"]})
    hidden = tool_result(as_user("Karim Benali"), "find_by_code", {"code": risk["code"]})
    assert risk["label"] not in hidden
