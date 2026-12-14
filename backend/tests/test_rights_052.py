"""Droits de la 0.5.2 sur l'assistant branché (MCP) : la note d'un projet en cours se lit avec
`portfolio` et `project` (`include: scores`), jamais son auteur ; un prestataire n'en lit aucune."""

import pytest
from test_rights import named
from test_rights_034 import ADMIN, VENDOR, _rates, ok, open_for, people, rows_of  # noqa: F401


def rate(client) -> str:
    pid = named(client, "Messagerie et agendas")["id"]
    criteria = client.get(f"/api/projects/{pid}/scores").json()["criteria"]
    r = client.post(f"/api/projects/{pid}/scores", json={"scores": {c["id"]: 4 for c in criteria}})
    assert r.status_code == 201, r.text
    return pid


def test_the_connected_assistant_reads_the_score_without_its_author(people, db):  # noqa: F811
    rate(people[ADMIN])
    c = open_for(people, db, ADMIN)
    rows = rows_of(ok(c, "portfolio", limit=60, sort="name"))
    row = next(r for r in rows if r["name"] == "Messagerie et agendas")
    assert row["score"] == 80 and row["scored_on"]
    detail = ok(c, "project", project="Messagerie et agendas", include=["scores"])
    assert detail["scores"]["score"] == 80
    assert "Sophie Garnier" not in str(detail["scores"])
    assert all("author" not in n for n in detail["scores"]["notations"])


def test_a_vendor_reads_no_score(people, db):  # noqa: F811
    rate(people[ADMIN])
    try:
        c = open_for(people, db, VENDOR)
    except AssertionError:
        pytest.skip("outils externes fermés au prestataire")
    out = ok(c, "portfolio", limit=60)
    assert all(r.get("score") is None for r in rows_of(out))
    detail = ok(c, "project", project="Messagerie et agendas", include=["scores"])
    assert "refused" in detail["scores"]
