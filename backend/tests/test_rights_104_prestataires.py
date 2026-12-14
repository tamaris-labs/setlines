"""Dossiers partagés avec les prestataires (1.0.4, choix « A » du 11/12).

Le responsable du projet désigne des dossiers ; un prestataire n'y voit et n'y dépose que là,
rien d'autre des fichiers du projet. Personne d'autre que le responsable ne désigne.
"""

import pytest
from test_files import project, up

VENDOR = "Karim Benali"


@pytest.fixture()
def storage(settings, tmp_path):
    settings.storage_dir = str(tmp_path)
    settings.attachment_max_mb = 1
    return tmp_path


def _folder(c, pid, name, parent=None):
    out = c.post(f"/api/projects/{pid}/folders", json={"name": name, "parent_id": parent})
    assert out.status_code == 201, out.text
    return next(f["id"] for f in out.json()["folders"] if f["name"] == name)


def _file(c, pid, name, folder):
    out = up(c, pid, name=name, folder=folder)
    assert out.status_code == 201, out.text
    return next(f for f in out.json()["files"] if f["filename"] == name)


def test_a_vendor_sees_and_drops_only_in_shared_folders(as_user, storage):
    julie = as_user("Julie Bernard")
    pid = project(julie)
    deliveries = _folder(julie, pid, "Livrables 1.0.4")
    inner = _folder(julie, pid, "Recette 1.0.4", deliveries)
    internal = _folder(julie, pid, "Interne 1.0.4")
    shared_file = _file(julie, pid, "cahier.pdf", inner)
    secret = _file(julie, pid, "budget.pdf", internal)
    root = _file(julie, pid, "note.pdf", None)

    karim = as_user(VENDOR)
    # Démonstration : « Échanges prestataire » lui est déjà ouvert, rien d'autre
    demo = ["Échanges prestataire"]
    assert [v["name"] for v in karim.get(f"/api/projects/{pid}/vendor-folders").json()] == demo
    listing = karim.get(f"/api/projects/{pid}/files").json()
    assert [f["name"] for f in listing["folders"]] == demo and listing["vendor"]
    assert listing["files"] == []
    # Seul le responsable du projet désigne
    body = {"folder_id": deliveries, "shared": True}
    for name in (VENDOR, "Nadia Haddad", "Thomas Roux"):
        c = as_user(name)
        assert c.put(f"/api/projects/{pid}/vendor-folders", json=body).status_code == 403, name
    assert as_user("Paul Mercier").put(
        f"/api/projects/{pid}/vendor-folders", json=body
    ).status_code in (403, 404)
    julie = as_user("Julie Bernard")
    shared = julie.put(f"/api/projects/{pid}/vendor-folders", json=body)
    assert shared.status_code == 200
    assert [v["name"] for v in shared.json()] == ["Livrables 1.0.4", *demo]
    seen = julie.get(f"/api/projects/{pid}/files").json()
    flags = {f["name"]: f["vendors"] for f in seen["folders"]}
    assert (flags["Livrables 1.0.4"], flags["Recette 1.0.4"], flags["Interne 1.0.4"]) == (
        True,
        True,
        False,
    )
    assert sum(flags.values()) == 3

    karim = as_user(VENDOR)
    listing = karim.get(f"/api/projects/{pid}/files").json()
    assert {f["name"] for f in listing["folders"]} == {"Livrables 1.0.4", "Recette 1.0.4", *demo}
    assert [f["filename"] for f in listing["files"]] == ["cahier.pdf"]
    assert all(f["shares"] == 0 for f in listing["folders"])
    # Lecture : le fichier partagé s'ouvre, les autres sont introuvables
    assert karim.get(f"/api/attachments/{shared_file['id']}").status_code == 200
    assert karim.get(f"/api/attachments/{secret['id']}").status_code == 404
    assert karim.get(f"/api/attachments/{root['id']}").status_code == 404
    # Dépôt : seulement dans un dossier partagé
    assert up(karim, pid, name="livrable.pdf", folder=inner).status_code == 201
    assert up(karim, pid, name="ailleurs.pdf", folder=internal).status_code == 403
    assert up(karim, pid, name="racine.pdf").status_code == 403
    # Même nom qu'un fichier de l'équipe : le sien prend « (2) », celui de l'équipe reste
    mine = up(karim, pid, name="cahier.pdf", folder=inner)
    assert mine.status_code == 201
    names = sorted(f["filename"] for f in mine.json()["files"])
    assert names == ["cahier (2).pdf", "cahier.pdf", "livrable.pdf"]
    kept = next(f for f in mine.json()["files"] if f["filename"] == "cahier.pdf")
    assert kept["id"] == shared_file["id"]
    # Version remplacée par l'équipe : plus ouverte, même par son identifiant
    assert up(as_user("Julie Bernard"), pid, name="cahier.pdf", folder=inner).status_code == 201
    karim = as_user(VENDOR)
    assert karim.get(f"/api/attachments/{shared_file['id']}").status_code == 404
    # Rien d'autre : ni dossier, ni version, ni déplacement, ni partage par lien
    assert (
        karim.post(
            f"/api/projects/{pid}/folders", json={"name": "Moi", "parent_id": deliveries}
        ).status_code
        == 403
    )
    assert karim.get(f"/api/attachments/{shared_file['id']}/versions").status_code == 403
    assert (
        karim.patch(
            f"/api/attachments/{shared_file['id']}/folder", json={"folder_id": None}
        ).status_code
        == 403
    )
    assert karim.post(
        f"/api/folders/{deliveries}/shares", json={"email": "x@y.fr", "name": "Externe"}
    ).status_code in (403, 404)
    # Retiré : il ne voit plus rien
    julie = as_user("Julie Bernard")
    off = julie.put(
        f"/api/projects/{pid}/vendor-folders", json={"folder_id": deliveries, "shared": False}
    )
    assert [v["name"] for v in off.json()] == demo
    karim = as_user(VENDOR)
    assert [f["name"] for f in karim.get(f"/api/projects/{pid}/files").json()["folders"]] == demo
    assert karim.get(f"/api/attachments/{shared_file['id']}").status_code == 404


def test_vendor_folders_are_read_by_team_and_vendors_only(as_user, storage):
    julie = as_user("Julie Bernard")
    pid = project(julie)
    _folder(julie, pid, "Livrables 1.0.4")
    expected = {"Julie Bernard": 200, "Nadia Haddad": 200, VENDOR: 200, "Paul Mercier": 404}
    for name, code in expected.items():
        got = as_user(name).get(f"/api/projects/{pid}/vendor-folders")
        assert got.status_code == code, (name, got.text)
