"""Lot SL (rc.19) : fil d'échanges et pièces jointes sur une story Scrum, avec ses droits."""

import pytest
from sqlalchemy import select

from app.models import Story


@pytest.fixture()
def storage(settings, tmp_path):
    settings.storage_dir = str(tmp_path)
    return tmp_path


@pytest.fixture()
def story(client, db):
    with db() as s:
        row = s.scalars(select(Story)).first()
        assert row is not None, "le jeu de démonstration doit contenir une story"
        return str(row.id), str(row.project_id)


def test_a_story_has_its_thread_and_documents(client, story, storage):
    sid, pid = story
    url = f"/api/threads/story/{sid}"
    thread = client.get(url)
    assert thread.status_code == 200, thread.text
    assert thread.json()["can_write"]
    sent = client.post(f"{url}/comments", json={"body": "Critères d'acceptation relus"})
    assert sent.status_code == 201, sent.text
    filed = client.post(
        f"{url}/attachments", files={"file": ("maquette.png", b"\x89PNG\r\n\x1a\nxx", "image/png")}
    )
    assert filed.status_code == 201, filed.text
    assert filed.json()["attachments"][0]["filename"] == "maquette.png"


def test_a_vendor_never_reads_a_story_thread(as_user, story):
    sid, _ = story
    karim = as_user("Karim Benali")
    assert karim.get(f"/api/threads/story/{sid}").status_code == 404
    assert karim.post(f"/api/threads/story/{sid}/comments", json={"body": "x"}).status_code == 404


def test_an_unknown_story_is_not_found(client):
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/api/threads/story/{missing}").status_code == 404
