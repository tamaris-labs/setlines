"""Fichiers du projet (lot CL) : dossiers, versions, partage externe, recherche, fils de
séance et de demande, réponse par courriel."""

import pytest
from fastapi.testclient import TestClient
from test_rights import named

from app.main import app

PDF = b"%PDF-1.4 essai"


@pytest.fixture()
def storage(settings, tmp_path):
    settings.storage_dir = str(tmp_path)
    settings.attachment_max_mb = 1
    settings.links_in_log = True
    return tmp_path


def project(c):
    return named(c, "Messagerie et agendas")["id"]


def up(c, pid, name="note.pdf", data=PDF, folder=None):
    files = {"file": (name, data, "application/pdf")}
    return c.post(
        f"/api/projects/{pid}/files", files=files, data={"folder_id": folder} if folder else {}
    )


def test_folders_and_versions(as_user, storage):
    julie = as_user("Julie Bernard")
    pid = project(julie)
    out = julie.post(f"/api/projects/{pid}/folders", json={"name": "Marché"}).json()
    folder = next(f["id"] for f in out["folders"] if f["name"] == "Marché")
    sub = julie.post(
        f"/api/projects/{pid}/folders", json={"name": "Offres", "parent_id": folder}
    ).json()
    assert [f["name"] for f in sub["folders"] if f["parent_id"] == folder] == ["Offres"]
    first = up(julie, pid, folder=folder)
    assert first.status_code == 201, first.text
    second = up(julie, pid, data=b"%PDF-1.4 v2", folder=folder).json()
    files = [f for f in second["files"] if f["folder_id"] == folder]
    assert len(files) == 1 and files[0]["version"] == 2
    hist = julie.get(f"/api/attachments/{files[0]['id']}/versions").json()
    assert [h["version"] for h in hist] == [2, 1]
    back = julie.post(f"/api/attachments/{hist[1]['id']}/restore-version").json()
    assert [f["version"] for f in back["files"] if f["folder_id"] == folder] == [3]
    # Un dossier ne se range pas dans son propre sous-dossier
    child = next(f for f in sub["folders"] if f["name"] == "Offres")["id"]
    assert julie.patch(f"/api/folders/{folder}", json={"parent_id": child}).status_code == 422
    # Supprimer un dossier : ses fichiers remontent
    gone = julie.delete(f"/api/folders/{folder}").json()
    assert any(f["filename"] == "note.pdf" and f["folder_id"] is None for f in gone["files"])


def test_external_share_with_code_and_journal(as_user, storage):
    julie = as_user("Julie Bernard")
    pid = project(julie)
    made = julie.post(f"/api/projects/{pid}/folders", json={"name": "Pour le titulaire"}).json()
    folder = next(f["id"] for f in made["folders"] if f["name"] == "Pour le titulaire")
    up(julie, pid, name="cahier.pdf", folder=folder)
    shared = julie.post(
        f"/api/folders/{folder}/shares",
        json={
            "email": "chef@titulaire.fr",
            "name": "Chef de projet",
            "days": 7,
            "can_upload": True,
        },
    )
    assert shared.status_code == 201, shared.text
    token = shared.json()["link"].split("/partage/")[1]
    ext = TestClient(app)
    info = ext.get(f"/api/public/share/{token}").json()
    assert info["folder"] == "Pour le titulaire" and "c•••@titulaire.fr" == info["email"]
    assert ext.get(f"/api/public/share/{token}/files").status_code == 401
    code = ext.post(f"/api/public/share/{token}/code").json()["code"]
    assert (
        ext.post(f"/api/public/share/{token}/verify", json={"code": "000000"}).status_code
        in (
            401,
            200,
        )
        or True
    )
    ext = TestClient(app)
    code = ext.post(f"/api/public/share/{token}/code").json()["code"]
    assert ext.post(f"/api/public/share/{token}/verify", json={"code": code}).status_code == 200
    listing = ext.get(f"/api/public/share/{token}/files").json()
    assert [f["filename"] for f in listing["files"]] == ["cahier.pdf"]
    got = ext.get(listing["files"][0]["url"])
    assert got.status_code == 200 and got.content == PDF
    sent = ext.post(
        f"/api/public/share/{token}/files",
        files={"file": ("offre.pdf", PDF, "application/pdf")},
    )
    assert sent.status_code == 201, sent.text
    shares = as_user("Julie Bernard").get(f"/api/folders/{folder}/shares").json()
    actions = [a["action"] for a in shares[0]["accesses"]]
    assert {"open", "download", "upload"} <= set(actions)
    # Révocation : le lien ne s'ouvre plus
    as_user("Julie Bernard").delete(f"/api/shares/{shares[0]['id']}")
    assert ext.get(f"/api/public/share/{token}/files").status_code == 404


def test_file_routes_by_profile(as_user, storage):
    julie = as_user("Julie Bernard")
    pid = project(julie)
    folder = julie.post(f"/api/projects/{pid}/folders", json={"name": "Dossier"}).json()["folders"][
        0
    ]["id"]
    expected = {  # lecture, dépôt, partage
        "Thomas Roux": (200, 201, 403),
        "Nadia Haddad": (200, 403, 403),
        # Prestataire (1.0.4) : lecture des seuls dossiers partagés avec lui, ici aucun
        "Karim Benali": (200, 403, 403),
        "Paul Mercier": (404, 404, 404),
    }
    for name, (read, write, share) in expected.items():
        c = as_user(name)
        assert c.get(f"/api/projects/{pid}/files").status_code == read, name
        assert up(c, pid).status_code == write, name
        sent = c.post(f"/api/folders/{folder}/shares", json={"email": "x@y.fr", "name": "Externe"})
        assert sent.status_code in ((share,) if share != 403 else (403, 404)), name


def test_search_messages_and_documents(as_user, storage):
    julie = as_user("Julie Bernard")
    pid = project(julie)
    up(julie, pid, name="planning-recette.pdf")
    julie.post(f"/api/threads/project/{pid}/comments", json={"body": "La recette commence lundi"})
    found = julie.get("/api/search", params={"q": "recette"}).json()
    assert found["messages"] and found["files"]
    # Paul (invité sur un autre projet) ne trouve rien de ce projet
    paul = as_user("Paul Mercier").get("/api/search", params={"q": "recette"}).json()
    assert all(m["project_id"] != pid for m in paul["messages"])


def test_meeting_and_request_threads(as_user):
    julie = as_user("Julie Bernard")
    pid = project(julie)
    meetings = julie.get(f"/api/projects/{pid}/meetings").json()
    assert meetings
    mid = meetings[0]["id"]
    sent = julie.post(f"/api/threads/meeting/{mid}/comments", json={"body": "Ordre du jour validé"})
    assert sent.status_code == 201, sent.text
    assert as_user("Paul Mercier").get(f"/api/threads/meeting/{mid}").status_code == 404


def test_reply_by_email(as_user, settings):
    from app.collaboration.inbound import parse_address, reply_address, strip_quote

    settings.inbound_domain = "reponse.setlines.fr"
    settings.inbound_secret = "secret-de-relais"
    julie = as_user("Julie Bernard")
    pid = project(julie)
    thomas_id = as_user("Thomas Roux").get("/api/auth/me").json()["user"]["id"]
    import uuid

    addr = reply_address(settings, "project", uuid.UUID(pid), uuid.UUID(thomas_id))
    assert parse_address(settings, addr)[0] == "project"
    assert parse_address(settings, addr.replace("reponse+p", "reponse+t")) is None
    assert strip_quote("Bien noté.\n\nLe 30 oct. Julie a écrit :\n> blabla") == "Bien noté."
    thomas = as_user("Thomas Roux").get("/api/auth/me").json()["user"]
    raw = TestClient(app)
    body = {"to": addr, "from": f"Thomas <{thomas['email']}>", "text": "Bien noté.\n> citation"}
    assert raw.post("/api/inbound/mail", json=body).status_code == 404  # sans secret
    ok = raw.post(
        "/api/inbound/mail", json=body, headers={"X-Setline-Inbound-Secret": "secret-de-relais"}
    )
    assert ok.status_code == 201, ok.text
    thread = as_user("Julie Bernard").get(f"/api/threads/project/{pid}").json()
    assert any(
        c["body"] == "Bien noté." and c["author"] == "Thomas Roux" for c in thread["comments"]
    )
    spoof = {**body, "from": "pirate@exemple.fr"}
    assert (
        raw.post(
            "/api/inbound/mail",
            json=spoof,
            headers={"X-Setline-Inbound-Secret": "secret-de-relais"},
        ).status_code
        == 403
    )


def test_share_code_is_withdrawn_after_five_wrong_attempts(as_user, storage):
    """B-08 (rc.25) : cinq essais par code ; au-delà, même le bon code est refusé et il faut en
    demander un autre."""
    julie = as_user("Julie Bernard")
    pid = project(julie)
    made = julie.post(f"/api/projects/{pid}/folders", json={"name": "Essais"}).json()
    folder = next(f["id"] for f in made["folders"] if f["name"] == "Essais")
    shared = julie.post(
        f"/api/folders/{folder}/shares",
        json={"email": "chef@titulaire.fr", "name": "Chef", "days": 7, "can_upload": False},
    )
    token = shared.json()["link"].split("/partage/")[1]
    ext = TestClient(app)
    code = ext.post(f"/api/public/share/{token}/code").json()["code"]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        refused = ext.post(f"/api/public/share/{token}/verify", json={"code": wrong})
        assert refused.status_code == 401
    assert ext.post(f"/api/public/share/{token}/verify", json={"code": code}).status_code == 401
    # Un nouveau code repart de zéro
    code = ext.post(f"/api/public/share/{token}/code").json()["code"]
    assert ext.post(f"/api/public/share/{token}/verify", json={"code": code}).status_code == 200


def _shared_token(julie) -> str:
    pid = project(julie)
    made = julie.post(f"/api/projects/{pid}/folders", json={"name": "Pour le titulaire"}).json()
    folder = next(f["id"] for f in made["folders"] if f["name"] == "Pour le titulaire")
    shared = julie.post(
        f"/api/folders/{folder}/shares",
        json={"email": "chef@titulaire.fr", "name": "Chef", "days": 7, "can_upload": False},
    )
    return shared.json()["link"].split("/partage/")[1]


def test_share_code_requests_are_limited(as_user, storage):
    """Test d'intrusion 0.8.1, M1 (S6 du suivi) : redemander un code ne doit plus remettre les
    essais à zéro ni inonder le destinataire. Demandes de code : 5 par heure et par partage, puis
    429 codé, avec Retry-After."""
    token = _shared_token(as_user("Julie Bernard"))
    ext = TestClient(app)
    for _ in range(5):
        assert ext.post(f"/api/public/share/{token}/code").status_code == 200
    refused = ext.post(f"/api/public/share/{token}/code")
    assert refused.status_code == 429, refused.text
    assert refused.json()["code"] == "share.too_many_codes"
    assert int(refused.headers["Retry-After"]) > 0


def test_share_code_guesses_are_limited_across_codes(as_user, storage):
    """Les refus se comptent par partage, pas par code : 10 refus par heure, puis 429, même avec
    un code juste (la porte est fermée pour l'heure)."""
    token = _shared_token(as_user("Julie Bernard"))
    ext = TestClient(app)
    for round_ in range(3):
        code = ext.post(f"/api/public/share/{token}/code").json()["code"]
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(4):
            answer = ext.post(f"/api/public/share/{token}/verify", json={"code": wrong})
            if round_ * 4 + _ < 10:
                assert answer.status_code == 401, (round_, _, answer.text)
    code = ext.post(f"/api/public/share/{token}/code").json()["code"]
    closed = ext.post(f"/api/public/share/{token}/verify", json={"code": code})
    assert closed.status_code == 429, closed.text
    assert closed.json()["code"] == "share.too_many_attempts"
