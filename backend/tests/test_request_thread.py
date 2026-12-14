"""Fil d'une demande (0.5.3, A10) : événements et messages au même endroit, l'ancienne route de
l'API écrit dans le fil, « Mes échanges » compte les messages, reprise des anciens commentaires."""

import importlib.util
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import Comment, RequestEvent, RequestEventMoved


@pytest.fixture()
def storage(settings, tmp_path):
    settings.storage_dir = str(tmp_path)
    return tmp_path


def deposit(client, title="Portail familles"):
    # Complète (P2, 0.6.5) : Direction, échéance et bénéfice attendu, pour pouvoir l'instruire
    unit = client.get("/api/requests/options").json()["org_units"][0]["id"]
    body = {"title": title, "need": "Inscriptions en ligne " * 2, "org_unit_id": unit}
    body |= {"desired_date": "2027-09-01", "benefits": "Moins de dossiers papier"}
    out = client.post("/api/requests", json=body)
    assert out.status_code == 201, out.text
    return out.json()


def test_the_thread_of_a_request_carries_its_events(as_user, storage):
    sandrine = as_user("Sandrine Leroy")
    r = deposit(sandrine)
    url = f"/api/threads/request/{r['id']}"
    sandrine.post(f"{url}/comments", json={"body": "<p>Qui instruit ?</p>"})
    sophie = as_user("Sophie Garnier")
    moved = sophie.post(
        f"/api/requests/{r['id']}/status", json={"status": "review", "comment": "Je la prends"}
    )
    assert moved.status_code == 200, moved.text
    thread = sophie.get(url).json()
    assert [e["status"] for e in thread["events"]] == ["submitted", "review"]
    assert thread["events"][1]["comment"] == "Je la prends"
    assert "user_id" not in thread["events"][0]  # sans identifiant des personnes
    assert [c["body"] for c in thread["comments"]] == ["<p>Qui instruit ?</p>"]
    assert thread["moved"] == []
    # Le fil d'un projet n'a pas d'événement
    project = sophie.get("/api/projects").json()[0]["id"]
    assert sophie.get(f"/api/threads/project/{project}").json()["events"] == []


def test_a_member_who_does_not_see_the_request_finds_no_thread(as_user, storage):
    r = deposit(as_user("Sandrine Leroy"))
    nadia = as_user("Nadia Haddad")  # ni demandeuse ni instructrice
    assert nadia.get(f"/api/threads/request/{r['id']}").status_code == 404
    assert nadia.post(f"/api/requests/{r['id']}/comments", json={"comment": "?"}).status_code == 404


def test_the_old_route_writes_a_message_of_the_thread(as_user, storage):
    sandrine = as_user("Sandrine Leroy")
    r = deposit(sandrine)
    out = sandrine.post(f"/api/requests/{r['id']}/comments", json={"comment": "<b>x</b>\nsuite"})
    assert out.status_code == 200, out.text
    assert out.json()["id"] == r["id"]  # même réponse qu'avant : la demande
    assert [e["status"] for e in out.json()["events"]] == ["submitted"]  # aucun événement de plus
    thread = sandrine.get(f"/api/threads/request/{r['id']}").json()
    # Texte brut : échappé et mis en paragraphe, jamais lu comme du HTML
    assert [c["body"] for c in thread["comments"]] == ["<p>&lt;b&gt;x&lt;/b&gt;<br>suite</p>"]
    # L'instruction est prévenue, comme par l'écran
    sophie = as_user("Sophie Garnier")
    titles = [n["title"] for n in sophie.get("/api/notifications").json()["items"]]
    assert f"D-{r['number']} : message de Sandrine Leroy" in titles


def test_my_exchanges_count_the_messages_of_a_request(as_user, storage):
    sandrine = as_user("Sandrine Leroy")
    r = deposit(sandrine)
    url = f"/api/threads/request/{r['id']}/comments"
    sandrine.post(url, json={"body": "Premier"})
    sandrine.post(url, json={"body": "Second message"})
    row = next(x for x in sandrine.get("/api/exchanges").json() if x["target_id"] == r["id"])
    assert row["messages"] == 2 and row["excerpt"] == "Second message"
    sophie = as_user("Sophie Garnier")
    sophie.post(url, json={"body": "Réponse"})
    row = next(x for x in sophie.get("/api/exchanges").json() if x["target_id"] == r["id"])
    assert row["messages"] == 3 and "wrote" in row["why"]


def _migration():
    path = next(
        Path(__file__).parents[1].glob("migrations/versions/*_fil_des_demandes_et_conformite.py")
    )
    spec = importlib.util.spec_from_file_location("reprise_fil", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_migration_moves_old_comments_into_the_thread_and_back(db, as_user):
    """Reprise (plan § 5) : montée, descente qui rend les événements à l'identique, remontée."""
    m = _migration()
    sophie = as_user("Sophie Garnier")
    r = deposit(sophie, "Demande ancienne")
    rid = uuid.UUID(r["id"])
    old, made = uuid.uuid4(), uuid.uuid4()
    with db() as s:
        s.add_all(
            [
                RequestEvent(id=old, request_id=rid, author="Julien", comment="<b>x</b>\n\nfin"),
                RequestEvent(id=made, request_id=rid, author="Julien", comment="Projet créé : P"),
            ]
        )
        s.commit()
        before = {
            e.id: (e.created_at, e.author, e.user_id, e.status, e.comment)
            for e in s.scalars(select(RequestEvent).where(RequestEvent.request_id == rid))
        }
    with db() as s:
        assert m.move_up(s.connection()) == 1
        s.commit()
    with db() as s:
        c = s.get(Comment, old)
        assert c.target_type == "request" and c.target_id == rid and c.author == "Julien"
        assert c.body == "<p>&lt;b&gt;x&lt;/b&gt;</p><p>fin</p>" and c.project_id is None
        assert s.get(RequestEvent, old) is None and s.get(RequestEvent, made) is not None
        assert s.get(RequestEventMoved, old).comment == "<b>x</b>\n\nfin"
    thread = sophie.get(f"/api/threads/request/{rid}").json()
    assert thread["moved"] == [str(old)] and len(thread["comments"]) == 1
    with db() as s:
        assert m.move_down(s.connection()) == 1
        s.commit()
    with db() as s:
        after = {
            e.id: (e.created_at, e.author, e.user_id, e.status, e.comment)
            for e in s.scalars(select(RequestEvent).where(RequestEvent.request_id == rid))
        }
        assert after == before
        assert s.get(Comment, old) is None and s.scalar(select(RequestEventMoved.id)) is None
    with db() as s:
        assert m.move_up(s.connection()) == 1
        s.commit()
