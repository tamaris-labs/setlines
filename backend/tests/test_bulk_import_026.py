"""Import des personnes (0.2.6, N24) : mise à jour d'une personne déjà là, annulation d'un import
(personnes ajoutées retirées, personnes mises à jour rétablies), tracées au journal."""

from test_bulk_import_0112 import _people

THOMAS = "thomas.roux@demo.setline.fr"


def _person(c, email):
    return next(p for p in c.get("/api/admin/people").json() if p["user"]["email"] == email)


def test_update_existing_person_then_undo(client):
    before = _person(client, THOMAS)
    text = (
        "Nom;Courriel;Fonction;Rôle;Équipe\n"
        f"Thomas Roux;{THOMAS};Chargé des réseaux;pilote;Infrastructure\n"
    )
    # Sans l'option : laissé tel quel, comme avant
    assert _people(client, text, False).json()["lines"][0]["outcome"] == "kept"
    trial = _people(client, text, False, update_existing="true").json()
    line = trial["lines"][0]
    assert line["outcome"] == "updated" and trial["updated"] == 1
    assert "« pilote »" in line["message"] and "Chargé des réseaux" in line["message"]
    done = _people(client, text, True, update_existing="true").json()
    assert done["applied"] and done["updated"] == 1 and done["import_id"]
    after = _person(client, THOMAS)
    assert after["tenant_role"] == "pilot"
    # Rejouer le même fichier : plus rien à changer
    again = _people(client, text, False, update_existing="true").json()["lines"][0]
    assert again["outcome"] == "kept" and "rien à changer" in again["message"]

    last = client.get("/api/import/people/last").json()
    assert last["id"] == done["import_id"] and last["undoable"]
    undone = client.post(f"/api/import/people/{done['import_id']}/undo")
    assert undone.status_code == 200, undone.text
    assert undone.json()["restored"] == 1
    restored = _person(client, THOMAS)
    assert restored["tenant_role"] == before["tenant_role"]
    assert restored["user"].get("title") == before["user"].get("title")
    assert client.post(f"/api/import/people/{done['import_id']}/undo").status_code == 409
    assert not client.get("/api/import/people/last").json()["undoable"]


def test_undo_removes_people_who_never_connected(client):
    text = "Nom;Courriel;Rôle\nZoé Nouvelle;zoe.nouvelle@exemple.fr;contributeur\n"
    done = _people(client, text, True).json()
    assert done["created"] == 1 and done["import_id"]
    assert _person(client, "zoe.nouvelle@exemple.fr")["tenant_role"] == "contributor"
    undone = client.post(f"/api/import/people/{done['import_id']}/undo").json()
    assert undone["removed"] == 1 and undone["deactivated"] == 0
    emails = {p["user"]["email"] for p in client.get("/api/admin/people").json()}
    assert "zoe.nouvelle@exemple.fr" not in emails
    journal = [e["summary"] for e in client.get("/api/admin/activity").json()]
    assert any("annulé" in s for s in journal)
    # Réimportable ensuite, comme une personne nouvelle
    assert _people(client, text, False).json()["lines"][0]["outcome"] == "created"


def test_administrator_role_is_never_changed_by_an_import(client):
    admin = next(p for p in client.get("/api/admin/people").json() if p["tenant_role"] == "admin")
    email = admin["user"]["email"]
    text = f"Nom;Courriel;Rôle\n{admin['user']['name']};{email};lecteur\n"
    line = _people(client, text, False, update_existing="true").json()["lines"][0]
    assert line["outcome"] == "kept" and "administrateur" in line["message"]


def test_unknown_import_is_not_found(client):
    r = client.post("/api/import/people/00000000-0000-0000-0000-000000000000/undo")
    assert r.status_code == 404
