"""Échanges et documents (V1) : chacun lit et écrit selon ses droits sur l'objet commenté."""

import pytest


def flat(projects):
    out = []
    for p in projects:
        out += [p, *flat(p["children"])]
    return out


def pid(client, name):
    return next(p["id"] for p in flat(client.get("/api/projects").json()) if p["name"] == name)


@pytest.fixture()
def storage(settings, tmp_path):
    settings.storage_dir = str(tmp_path)
    settings.attachment_max_mb = 1
    return tmp_path


@pytest.fixture()
def ids(client):
    m365 = pid(client, "Messagerie et agendas")
    plan = client.get(f"/api/projects/{m365}/plan").json()["tasks"]
    pilote = next(t["id"] for t in plan if t["name"] == "Pilote")
    other = next(t["id"] for t in plan if t["kind"] == "task" and not t["vendor"])
    people = {p["user"]["name"]: p["user"]["id"] for p in client.get("/api/auth/personas").json()}
    return {
        "m365": m365,
        "portail": pid(client, "Portail citoyen"),
        "pilote": pilote,
        "other": other,
        "people": people,
    }


def test_comment_with_mentions_only_for_readers(as_user, ids, storage):
    julie = as_user("Julie Bernard")
    thread = julie.get(f"/api/threads/project/{ids['m365']}").json()
    names = {p["name"] for p in thread["mentionable"]}
    assert "Thomas Roux" in names and "Karim Benali" not in names  # prestataire : pas ce fil
    out = julie.post(
        f"/api/threads/project/{ids['m365']}/comments",
        json={
            "body": "<p>@Thomas Roux peux-tu vérifier la recette ?</p>",
            "mentions": [ids["people"]["Thomas Roux"], ids["people"]["Karim Benali"]],
        },
    )
    assert out.status_code == 201
    comment = out.json()["comments"][-1]
    assert [m["name"] for m in comment["mentions"]] == ["Thomas Roux"]
    thomas = as_user("Thomas Roux")
    items = thomas.get("/api/notifications").json()["items"]
    assert any(n["kind"] == "mention" and "Julie Bernard" in n["title"] for n in items)
    # Le message est en texte riche : la notification le donne sans balises (audit 0.1.18)
    mention = next(n for n in items if n["kind"] == "mention" and "Julie Bernard" in n["title"])
    assert "<p>" not in mention["body"] and "peux-tu vérifier" in mention["body"]
    karim = as_user("Karim Benali")
    assert not any(n["kind"] == "mention" for n in karim.get("/api/notifications").json()["items"])


def test_mention_notification_is_plain_text(as_user, ids, storage):
    """Audit du 16/11 (développeur H2) : la notification montrait le HTML de l'éditeur."""
    julie = as_user("Julie Bernard")
    out = julie.post(
        f"/api/threads/project/{ids['m365']}/comments",
        json={
            "body": "<p><strong>@Thomas Roux</strong> regarde la trace</p><p>Merci</p>",
            "mentions": [ids["people"]["Thomas Roux"]],
        },
    )
    assert out.status_code == 201
    items = as_user("Thomas Roux").get("/api/notifications").json()["items"]
    body = next(n["body"] for n in items if n["kind"] == "mention" and "regarde" in n["body"])
    assert "<" not in body and "@Thomas Roux regarde la trace" in body


def test_readers_read_but_do_not_write(as_user, ids, storage):
    nadia = as_user("Nadia Haddad")
    thread = nadia.get(f"/api/threads/project/{ids['m365']}")
    assert thread.status_code == 200 and not thread.json()["can_write"]
    refused = nadia.post(f"/api/threads/project/{ids['m365']}/comments", json={"body": "Bonjour"})
    assert refused.status_code == 403
    assert nadia.get(f"/api/threads/project/{ids['portail']}").status_code == 404
    paul = as_user("Paul Mercier")
    assert paul.get(f"/api/threads/task/{ids['pilote']}").status_code == 404


def test_vendor_sees_only_its_tasks_threads(as_user, ids, storage):
    karim = as_user("Karim Benali")
    assert karim.get(f"/api/threads/project/{ids['m365']}").status_code == 404
    assert karim.get(f"/api/threads/task/{ids['other']}").status_code == 404
    thread = karim.get(f"/api/threads/task/{ids['pilote']}").json()
    assert thread["can_write"]
    out = karim.post(
        f"/api/threads/task/{ids['pilote']}/attachments",
        files={"file": ("rapport-pilote.pdf", b"%PDF-1.4 test", "application/pdf")},
    )
    assert out.status_code == 201
    counts = karim.get(f"/api/projects/{ids['m365']}/threads").json()
    assert set(counts) == {ids["pilote"]}


def test_attachments_upload_download_and_limits(as_user, ids, storage):
    julie = as_user("Julie Bernard")
    url = f"/api/threads/project/{ids['m365']}/attachments"
    ok = julie.post(url, files={"file": ("../Note de cadrage.docx", b"PK\x03\x04doc", "text/html")})
    assert ok.status_code == 201
    # La démo porte déjà des documents (retour du 12 novembre) : on suit celui qu'on dépose
    doc = next(a for a in ok.json()["attachments"] if a["filename"] == "Note de cadrage.docx")
    assert doc["filename"] == "Note de cadrage.docx"  # chemin retiré
    assert doc["content_type"].endswith("wordprocessingml.document")  # type déduit, pas déclaré
    got = julie.get(doc["url"])
    assert got.content == b"PK\x03\x04doc"
    assert got.headers["x-content-type-options"] == "nosniff"
    assert got.headers["content-disposition"].startswith("attachment")
    html = julie.post(url, files={"file": ("page.html", b"<script>", "text/html")})
    assert html.status_code == 422 and "non accepté" in html.json()["detail"]
    big = julie.post(url, files={"file": ("gros.pdf", b"0" * (1024 * 1024 + 1), "application/pdf")})
    assert big.status_code == 413
    nadia = as_user("Nadia Haddad")
    assert nadia.get(doc["url"]).status_code == 200  # lectrice du projet ouvert
    paul = as_user("Paul Mercier")
    assert paul.get(doc["url"]).status_code == 404
    julie = as_user("Julie Bernard")
    gone = julie.delete(doc["url"]).json()
    # Retirer n'efface plus rien : le document passe dans la corbeille du fil
    left = {a["id"] for a in gone["attachments"]}
    assert doc["id"] not in left and list(storage.rglob("*.docx"))
    assert [r["filename"] for r in gone["removed"]] == ["Note de cadrage.docx"]
    assert julie.get(doc["url"]).status_code == 404


def test_edit_and_moderate_comments(as_user, ids, storage):
    thomas = as_user("Thomas Roux")
    out = thomas.post(f"/api/threads/project/{ids['m365']}/comments", json={"body": "Premier jet"})
    mine = out.json()["comments"][-1]
    edited = thomas.patch(f"/api/comments/{mine['id']}", json={"body": "Version corrigée"}).json()
    assert edited["comments"][-1]["body"] == "Version corrigée"
    assert edited["comments"][-1]["edited_at"]
    julie = as_user("Julie Bernard")
    hers = julie.post(f"/api/threads/project/{ids['m365']}/comments", json={"body": "Merci"})
    her_id = hers.json()["comments"][-1]["id"]
    thomas = as_user("Thomas Roux")
    assert thomas.delete(f"/api/comments/{her_id}").status_code == 403
    assert thomas.patch(f"/api/comments/{her_id}", json={"body": "x"}).status_code == 403
    julie = as_user("Julie Bernard")  # responsable : modère le fil
    out = julie.delete(f"/api/comments/{mine['id']}").json()
    removed = next(c for c in out["comments"] if c["id"] == mine["id"])
    assert removed["deleted"] and removed["body"] is None


def test_request_attachments(as_user, storage):
    sophie = as_user("Sophie Garnier")
    # Une demande dont Nadia n'est pas l'autrice (elle a demandé l'intranet, lot DD)
    requests = sophie.get("/api/requests").json()
    request = next(r for r in requests if r["requester_name"] != "Nadia Haddad")
    url = f"/api/threads/request/{request['id']}/attachments"
    ok = sophie.post(url, files={"file": ("devis.pdf", b"%PDF-1.4", "application/pdf")})
    assert ok.status_code == 201 and ok.json()["comments"] == []
    nadia = as_user("Nadia Haddad")
    assert nadia.get(f"/api/threads/request/{request['id']}").status_code == 404


def journal(client, project_id):
    return [e["summary"] for e in client.get(f"/api/projects/{project_id}/activity").json()]


def test_removed_documents_can_be_restored_then_purged(as_user, ids, storage, settings):
    """Corbeille : retirer, restaurer, supprimer définitivement ; trace à chaque étape."""
    thomas = as_user("Thomas Roux")  # contributeur : dépose et retire ses propres documents
    url = f"/api/threads/project/{ids['m365']}/attachments"
    doc = thomas.post(url, files={"file": ("relevé.xlsx", b"PK\x03\x04x", "application/zip")})
    doc = doc.json()["attachments"][0]
    out = thomas.delete(doc["url"]).json()
    [trash] = out["removed"]
    assert trash["can_purge"] and trash["restorable_until"] > trash["removed_at"]
    # La corbeille n'est visible que de l'auteur et du responsable
    nadia = as_user("Nadia Haddad")
    assert nadia.get(f"/api/threads/project/{ids['m365']}").json()["removed"] == []
    assert nadia.post(f"/api/attachments/{doc['id']}/restore").status_code == 404
    julie = as_user("Julie Bernard")
    assert len(julie.get(f"/api/threads/project/{ids['m365']}").json()["removed"]) == 1
    # L'auteur restaure : le fichier et ses droits reviennent
    thomas = as_user("Thomas Roux")
    back = thomas.post(f"/api/attachments/{doc['id']}/restore")
    assert back.status_code == 200 and back.json()["attachments"][0]["id"] == doc["id"]
    assert thomas.get(doc["url"]).content == b"PK\x03\x04x"
    assert as_user("Nadia Haddad").get(doc["url"]).status_code == 200
    # Retrait puis suppression définitive : le fichier quitte le stockage, la trace reste
    thomas = as_user("Thomas Roux")
    thomas.delete(doc["url"])
    purged = thomas.post(f"/api/attachments/{doc['id']}/purge").json()
    assert purged["removed"] == [] and not list(storage.rglob("*.xlsx"))
    assert thomas.post(f"/api/attachments/{doc['id']}/restore").status_code == 404
    summaries = journal(as_user("Julie Bernard"), ids["m365"])
    for word in ("ajouté : relevé.xlsx", "retiré : relevé.xlsx", "restauré : relevé.xlsx"):
        assert any(word in x for x in summaries), word
    assert any("supprimé définitivement : relevé.xlsx" in x for x in summaries)


def test_expired_removals_are_purged_by_the_daily_watch(as_user, ids, storage, settings):
    from datetime import UTC, datetime, timedelta

    from app.collaboration.watch import purge_expired
    from app.core.db import get_session as dep
    from app.main import app

    julie = as_user("Julie Bernard")
    url = f"/api/threads/project/{ids['m365']}/attachments"
    doc = julie.post(url, files={"file": ("vieux.pdf", b"%PDF-1.4", "application/pdf")})
    doc = doc.json()["attachments"][0]
    julie.delete(doc["url"])
    gen = app.dependency_overrides[dep]()
    session = next(gen)
    later = datetime.now(UTC) + timedelta(days=settings.attachment_retention_days + 1)
    assert purge_expired(session, settings, later) == 1
    session.commit()
    assert not list(storage.rglob("*.pdf"))
    assert julie.get(f"/api/threads/project/{ids['m365']}").json()["removed"] == []


def test_request_removals_and_comment_removals_are_logged(as_user, ids, storage):
    sophie = as_user("Sophie Garnier")
    request = sophie.get("/api/requests").json()[0]
    url = f"/api/threads/request/{request['id']}/attachments"
    doc = sophie.post(url, files={"file": ("devis.pdf", b"%PDF-1.4", "application/pdf")})
    sophie.delete(doc.json()["attachments"][0]["url"])
    logged = [e["summary"] for e in sophie.get("/api/admin/activity").json()]
    assert any("retiré : devis.pdf" in x and request["title"] in x for x in logged)
    # Retrait de son propre message : tracé comme la modération
    thomas = as_user("Thomas Roux")
    out = thomas.post(f"/api/threads/project/{ids['m365']}/comments", json={"body": "Brouillon"})
    thomas.delete(f"/api/comments/{out.json()['comments'][-1]['id']}")
    assert any("retiré par son auteur" in x for x in journal(as_user("Julie Bernard"), ids["m365"]))


def test_request_messages_reach_the_other_side(as_user, storage):
    """Audit demandeur du 12 novembre : la DSI est prévenue du dépôt, et les messages des
    Échanges d'une demande s'affichent et préviennent l'autre partie sans mention."""
    sandrine = as_user("Sandrine Leroy")
    request = sandrine.post(
        "/api/requests", json={"title": "Portail familles", "need": "Inscriptions en ligne " * 2}
    ).json()
    url = f"/api/threads/request/{request['id']}"
    out = sandrine.post(f"{url}/comments", json={"body": "Qui instruit notre demande ?"})
    assert out.status_code == 201
    assert [c["body"] for c in out.json()["comments"]] == ["Qui instruit notre demande ?"]
    sophie = as_user("Sophie Garnier")
    titles = [n["title"] for n in sophie.get("/api/notifications").json()["items"]]
    number = request["number"]
    assert f"D-{number} : nouvelle demande" in titles
    assert f"D-{number} : message de Sandrine Leroy" in titles
    assert [c["body"] for c in sophie.get(url).json()["comments"]] == [
        "Qui instruit notre demande ?"
    ]
    sophie.post(f"{url}/comments", json={"body": "Sophie, sous quinze jours."})
    sandrine = as_user("Sandrine Leroy")
    titles = [n["title"] for n in sandrine.get("/api/notifications").json()["items"]]
    assert f"D-{number} : message de Sophie Garnier" in titles
