"""Mes notes de séance (rc.12, lot EG) : privées, conservées après validation, exportées."""


def flat(projects):
    for p in projects:
        yield p
        yield from flat(p.get("children", []))


def meeting_of(client):
    m365 = next(
        p for p in flat(client.get("/api/projects").json()) if "Messagerie et agendas" in p["name"]
    )
    return client.get(f"/api/projects/{m365['id']}/meetings").json()[0]["id"]


def test_notes_are_private_and_updatable(as_user):
    julie = as_user("Julie Bernard")
    meeting = meeting_of(julie)
    path = f"/api/meetings/{meeting}/my-notes"
    assert julie.put(path, json={"text": "Point budget à soulever\n"}).json()["text"] == (
        "Point budget à soulever"
    )
    assert julie.put(path, json={"text": "Point budget ; planning"}).status_code == 200
    assert julie.get(path).json()["text"] == "Point budget ; planning"
    # La séance elle-même ne les montre pas
    assert "Point budget" not in julie.get(f"/api/meetings/{meeting}").text
    assert as_user("Sophie Garnier").get(path).json()["text"] == ""


def test_notes_follow_the_personal_data_export(as_user):
    julie = as_user("Julie Bernard")
    meeting = meeting_of(julie)
    julie.put(f"/api/meetings/{meeting}/my-notes", json={"text": "À relire"})
    export = julie.get("/api/me/export")
    assert export.status_code == 200
    assert "À relire" in export.text
