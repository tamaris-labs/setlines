"""Paramétrage des experts (rc.14) : administration seule ; l'éditeur n'est jamais exposé."""

import json
from unittest.mock import patch

import pytest

from app.ai.experts import PUBLISHER, offered

PROFILES = ["Nadia Haddad", "Karim Benali", "Paul Mercier", "Marc Lefèvre", "Julie Bernard"]


@pytest.mark.parametrize("name", PROFILES)
def test_expert_admin_routes_are_for_admins_only(as_user, name):
    person = as_user(name)
    assert person.get("/api/ai/experts/admin").status_code == 403
    assert person.get("/api/ai/experts/tools").status_code == 403
    assert person.get("/api/ai/experts/models").status_code == 403
    assert person.post("/api/ai/experts", json={"name": "Pirate"}).status_code == 403
    assert person.put("/api/ai/experts/dsi", json={"instructions": "x"}).status_code == 403
    assert person.get("/api/ai/experts/dsi/export").status_code == 403
    assert person.delete("/api/ai/experts/dsi").status_code == 403
    files = {"file": ("e.json", b"{}", "application/json")}
    assert person.post("/api/ai/experts/import", files=files).status_code == 403


def test_publisher_experts_are_listed_without_publisher_instructions(client):
    listed = client.get("/api/ai/experts/admin").json()
    # Commune de démonstration (public) : les experts du privé ne sont pas proposés (lot PG)
    assert [e["id"] for e in listed] == [k for k in PUBLISHER if offered(k, "public")]
    dumped = json.dumps(listed, ensure_ascii=False)
    for e in PUBLISHER.values():
        assert e.lines[:40] not in dumped


def test_complete_a_publisher_expert_then_export_only_what_the_organisation_wrote(client):
    saved = client.put(
        "/api/ai/experts/dsi",
        json={"instructions": "Notre schéma directeur court jusqu'en 2028.", "token_cap": 30000},
    ).json()
    assert saved["origin"] == "editeur" and saved["token_cap"] == 30000
    doc = client.post(
        "/api/ai/experts/dsi/documents",
        files={"file": ("schema-directeur.md", b"## Axes\n\nCloud souverain.", "text/markdown")},
    )
    assert doc.status_code == 201 and doc.json()["documents"][0]["title"] == "schema-directeur"
    exported = client.get("/api/ai/experts/dsi/export").json()
    assert exported["format"] == "setlines-expert" and exported["base"] == "dsi"
    assert exported["instructions"].startswith("Notre schéma directeur")
    assert exported["documents"][0]["content"].endswith("Cloud souverain.")
    assert PUBLISHER["dsi"].lines[:40] not in json.dumps(exported, ensure_ascii=False)
    # Masquer l'expert de l'éditeur : il sort de la liste proposée
    client.put("/api/ai/experts/dsi", json={"active": False})
    assert client.get("/api/ai/experts/admin").json()[0]["active"] is False


def test_create_export_import_and_delete_an_organisation_expert(client):
    created = client.post(
        "/api/ai/experts",
        json={
            "name": "Achats publics",
            "description": "Procédures et seuils",
            "instructions": "Rappelle les seuils.",
            "tools": ["list_projects", "get_budget"],
        },
    )
    assert created.status_code == 201
    eid = created.json()["id"]
    assert (
        client.post(
            "/api/ai/experts", json={"name": "Mauvais", "tools": ["supprimer_tout"]}
        ).status_code
        == 422
    )
    exported = client.get(f"/api/ai/experts/{eid}/export").content
    assert client.delete(f"/api/ai/experts/{eid}").status_code == 204
    assert client.get(f"/api/ai/experts/{eid}/export").status_code == 404
    imported = client.post(
        "/api/ai/experts/import", files={"file": ("achats.json", exported, "application/json")}
    )
    assert imported.status_code == 201, imported.text
    body = imported.json()
    assert body["name"] == "Achats publics" and body["tools"] == ["list_projects", "get_budget"]
    bad = client.post(
        "/api/ai/experts/import", files={"file": ("x.json", b'{"format": "autre"}', "x")}
    )
    assert bad.status_code == 422


def test_import_does_not_overwrite_an_existing_complement(client):
    client.put("/api/ai/experts/dgs", json={"instructions": "Déjà là"})
    payload = json.dumps(
        {"format": "setlines-expert", "base": "dgs", "name": "DGS", "instructions": "Autre"}
    ).encode()
    refused = client.post(
        "/api/ai/experts/import", files={"file": ("dgs.json", payload, "application/json")}
    )
    assert refused.status_code == 409
    listed = {e["id"]: e for e in client.get("/api/ai/experts/admin").json()}
    assert listed["dgs"]["instructions"] == "Déjà là"


def test_organisation_document_is_found_for_the_expert(client, db):
    """Recherche du référentiel : le document de l'organisation sort pour sa question."""
    from sqlalchemy import select

    from app.ai import knowledge
    from app.models import Expert

    client.put("/api/ai/experts/chef-de-projet", json={"instructions": None})
    client.post(
        "/api/ai/experts/chef-de-projet/documents",
        files={"file": ("guide.md", b"## Copil\n\nLe Copil se tient tous les deux mois.", "x")},
    )
    with db() as s:
        row = s.scalar(select(Expert).where(Expert.key == "chef-de-projet"))
        found = knowledge.organisation_passages(s, row.tenant_id, row.id, "fréquence du Copil")
        assert found and "deux mois" in found[0].text


def test_model_of_an_expert_is_saved_exported_and_checked(as_user):
    """Modèle par expert (rc.17) : réglé par l'administration, vide par défaut, contrôlé."""
    sophie = as_user("Sophie Garnier")
    assert sophie.get("/api/ai/experts/models").json()["default"] is not None
    saved = sophie.put("/api/ai/experts/rssi", json={"model": "un-modele:8b", "active": True})
    assert saved.status_code == 200 and saved.json()["model"] == "un-modele:8b"
    assert sophie.get("/api/ai/experts/rssi/export").json()["model"] == "un-modele:8b"
    refused = sophie.put("/api/ai/experts/rssi", json={"model": "pas bon", "active": True})
    assert refused.status_code == 422
    cleared = sophie.put("/api/ai/experts/rssi", json={"active": True})
    assert cleared.json()["model"] is None


def test_advised_models_are_shown_with_anthropic_only(as_user):
    """Paramétrage (rc.18) : le modèle conseillé de chaque expert livré, chez Anthropic seulement ;
    il n'est jamais écrit dans l'expert, qui reste « sans modèle » pour l'administration."""
    from app.ai.settings import Resolved

    sophie = as_user("Sophie Garnier")
    assert sophie.get("/api/ai/experts/models").json()["advised"] == {}
    anthropic = Resolved("organisation", True, "anthropic", None, None, "cle")
    with patch("app.ai.expert_admin.resolve", return_value=anthropic):
        advised = sophie.get("/api/ai/experts/models").json()["advised"]
    assert advised["dsi"] == "claude-opus-5-5" and advised["itil"] == "claude-sonnet-5-5"
    assert set(advised) == set(PUBLISHER)
    listed = {e["id"]: e for e in sophie.get("/api/ai/experts/admin").json()}
    assert listed["dsi"]["model"] is None
