from app.collaboration import feedback as feedback_module

BUG = {
    "kind": "bug",
    "title": "Le Gantt ne défile pas",
    "message": "Sur tablette, impossible de faire défiler le planning horizontalement.",
    "page": "/planning",
    "context": {"style": "tech", "theme": "dark", "secret": "ignoré"},
}


def test_create_list_and_markdown(client):
    created = client.post("/api/feedback", json=BUG)
    assert created.status_code == 201
    item = created.json()
    assert item["status"] == "new"
    assert item["context"] == {"style": "tech", "theme": "dark"}  # clés inconnues écartées

    assert [f["id"] for f in client.get("/api/feedback").json()] == [item["id"]]

    markdown = client.get(f"/api/feedback/{item['id']}/markdown").text
    assert markdown.startswith("## Anomalie : Le Gantt ne défile pas")
    assert "- Page : /planning" in markdown
    assert "- style : tech" in markdown


def test_export_contains_only_open_feedback(client):
    first = client.post("/api/feedback", json=BUG).json()
    client.post("/api/feedback", json={**BUG, "kind": "idea", "title": "Vue par thème"})
    client.patch(f"/api/feedback/{first['id']}", json={"status": "done"})

    export = client.get("/api/feedback/export.md").text
    assert export.startswith("# Retours Setlines à traiter (1)")
    assert "Idée : Vue par thème" in export
    assert "Le Gantt ne défile pas" not in export


def test_validation(client):
    assert client.post("/api/feedback", json={**BUG, "title": "x"}).status_code == 422
    assert client.post("/api/feedback", json={**BUG, "kind": "autre"}).status_code == 422


def test_github_requires_configuration(client):
    item = client.post("/api/feedback", json=BUG).json()
    response = client.post(f"/api/feedback/{item['id']}/github")
    assert response.status_code == 409
    assert client.get("/api/feedback/config").json()["github_enabled"] is False


def test_github_issue_created_once(client, settings, monkeypatch):
    settings.github_token = "jeton"
    settings.github_repo = "tamaris-labs/setlines"
    calls = []

    def fake_issue(cfg, item):
        calls.append(item.title)
        return "https://github.com/tamaris-labs/setlines/issues/1"

    monkeypatch.setattr(feedback_module, "create_github_issue", fake_issue)
    item = client.post("/api/feedback", json=BUG).json()

    sent = client.post(f"/api/feedback/{item['id']}/github").json()
    assert sent["status"] == "sent"
    assert sent["github_issue_url"].endswith("/issues/1")
    client.post(f"/api/feedback/{item['id']}/github")
    assert calls == ["Le Gantt ne défile pas"]  # pas de doublon


def test_everyone_sends_only_the_admin_reads(as_user):
    """Tout le monde peut envoyer un retour, signé de son nom ; seul l'administrateur les traite."""
    karim = as_user("Karim Benali")
    sent = karim.post("/api/feedback", json=BUG)
    assert sent.status_code == 201 and sent.json()["author"] == "Karim Benali"
    assert karim.get("/api/feedback").status_code == 403
    assert karim.get("/api/feedback/config").json()["admin_required"] is True
    admin = as_user("Sophie Garnier")
    assert admin.get("/api/feedback/config").json()["admin_required"] is False
    assert len(admin.get("/api/feedback").json()) == 1


def test_sending_requires_a_session(anonymous):
    assert anonymous.post("/api/feedback", json=BUG).status_code == 401


def test_editor_address_for_pilots(client, settings):
    """Une installation chez une collectivité peut transmettre ses retours à l'éditeur."""
    assert client.get("/api/feedback/config").json()["editor_email"] is None
    settings.editor_email = "contact@setlines.fr"
    config = client.get("/api/feedback/config").json()
    assert config["editor_email"] == "contact@setlines.fr" and config["version"]
