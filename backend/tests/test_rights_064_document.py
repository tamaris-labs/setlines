"""Document gardé à la création d'un projet (0.6.4, lot 4b), profil par profil.

L'interface joint le document choisi au projet créé par la route d'envoi usuelle : qui crée le
projet en est responsable et peut y déposer ; un invité ou un prestataire n'y arrive pas.
"""

import pytest
from test_rights import named

PDF = b"%PDF-1.4 note de cadrage"


@pytest.fixture()
def storage(settings, tmp_path):
    settings.storage_dir = str(tmp_path)
    settings.attachment_max_mb = 1
    return tmp_path


def upload(client, pid):
    return client.post(
        f"/api/projects/{pid}/files", files={"file": ("cadrage.pdf", PDF, "application/pdf")}
    )


def test_creator_keeps_the_document_in_the_new_project(as_user, storage):
    sophie = as_user("Sophie Garnier")
    options = sophie.get("/api/projects/new/options").json()
    created = sophie.post(
        "/api/projects",
        json={
            "name": "Projet depuis un document",
            "template_id": options["templates"][0]["id"],
            "start_date": options["today"],
            "end_date": "2099-01-01",
            "portfolio_id": options["portfolios"][0]["id"],
            "objective": "Description reprise du document",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["objective"] == "Description reprise du document"
    pid = created.json()["id"]
    assert upload(sophie, pid).status_code == 201
    names = [f["filename"] for f in sophie.get(f"/api/projects/{pid}/files").json()["files"]]
    assert names == ["cadrage.pdf"]


def test_guest_and_vendor_cannot_attach_a_document(as_user, storage):
    pid = named(as_user("Julie Bernard"), "Messagerie et agendas")["id"]
    for name in ("Paul Mercier", "Karim Benali", "Nadia Haddad"):
        refused = upload(as_user(name), pid)
        assert refused.status_code in (403, 404), name
    listing = as_user("Julie Bernard").get(f"/api/projects/{pid}/files").json()["files"]
    assert all(f["filename"] != "cadrage.pdf" for f in listing)
