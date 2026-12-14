"""Dépendances entre projets (priorité 3) : déclaration, garde-fous, effet sur Peak."""

from datetime import date


def flat(rows):
    for row in rows:
        yield row
        yield from flat(row.get("children") or [])


def test_a_dependency_moves_a_project_in_peak(client):
    view = client.get("/api/peak").json()
    today = date.today().isoformat()
    free = [
        p
        for p in view["projects"]
        if p["state"] == "planned"
        and not p["protected"]
        and not p["children"]
        and p["start"]
        and p["start"] > today
        and not p["no_load"]
    ]
    ends = [p for p in view["projects"] if p["end"] and p["state"] == "planned"]
    successor = free[0]
    predecessor = max((p for p in ends if p["id"] != successor["id"]), key=lambda p: p["end"])
    sent = client.post(
        f"/api/projects/{successor['id']}/dependencies",
        json={"predecessor_id": predecessor["id"], "note": "Mêmes équipes"},
    )
    assert sent.status_code == 201, sent.text
    assert sent.json()["waits_for"][0]["name"] == predecessor["name"]
    after = {p["id"]: p for p in client.get("/api/peak").json()["projects"]}
    moved = after[successor["id"]]
    assert [a["name"] for a in moved["after"]] == [predecessor["name"]]
    assert moved["state"] == "unplannable" or moved["start"] > after[predecessor["id"]]["end"]
    # Vue depuis le prédécesseur
    blocks = client.get(f"/api/projects/{predecessor['id']}/dependencies").json()["blocks"]
    assert [b["name"] for b in blocks] == [successor["name"]]


def test_guards(client):
    # Deux projets de premier niveau sans lien : le premier de la liste est un programme, qui
    # ne peut pas attendre son propre sous-projet
    projects = client.get("/api/projects").json()
    a, b = projects[1]["id"], projects[2]["id"]
    url = f"/api/projects/{a}/dependencies"
    assert client.post(url, json={"predecessor_id": a}).status_code == 422  # lui-même
    assert client.post(url, json={"predecessor_id": b}).status_code == 201
    assert client.post(url, json={"predecessor_id": b}).status_code == 409  # doublon
    back = client.post(f"/api/projects/{b}/dependencies", json={"predecessor_id": a})
    assert back.status_code == 422 and "boucle" in back.json()["detail"]
    # Un programme et ses sous-projets
    program = next(p for p in projects if p.get("children"))
    child = program["children"][0]["id"]
    sent = client.post(
        f"/api/projects/{child}/dependencies", json={"predecessor_id": program["id"]}
    )
    assert sent.status_code == 422
    dep = client.get(url).json()["waits_for"][0]["id"]
    assert client.delete(f"{url}/{dep}").json()["waits_for"] == []
