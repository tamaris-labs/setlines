"""« À traiter » (lot DI, rc.10) : une notification porte son projet et son fil ; on y répond
depuis la liste, par les fonctions et les droits des échanges ; le nom du projet ne sort que
pour qui peut le lire au moment de la lecture."""

import uuid

import pytest
from sqlalchemy import select

from app.collaboration.notify import notify
from app.core.config import Settings
from app.models import AccountType, Membership, Notification, Project, Tenant, User


def flat(projects):
    out = []
    for p in projects:
        out += [p, *flat(p["children"])]
    return out


def pid(client, name):
    return next(p["id"] for p in flat(client.get("/api/projects").json()) if p["name"] == name)


@pytest.fixture()
def ids(client):
    m365 = pid(client, "Messagerie et agendas")
    plan = client.get(f"/api/projects/{m365}/plan").json()["tasks"]
    pilote = next(t["id"] for t in plan if t["name"] == "Pilote")
    people = {p["user"]["name"]: p["user"]["id"] for p in client.get("/api/auth/personas").json()}
    return {"m365": m365, "pilote": pilote, "people": people}


def plant(db, person: str, *, project: str | None, thread: tuple[str, str] | None) -> str:
    """Une notification posée directement (cas que la démo ne produit pas d'elle-même)."""
    with db() as s:
        user = s.scalar(select(User).where(User.name == person))
        tenant = s.scalar(select(Tenant).where(Tenant.is_demo))
        project_id = (
            s.scalar(select(Project.id).where(Project.name == project)) if project else None
        )
        n = notify(
            s,
            Settings(),
            tenant.id,
            user.id,
            key=f"essai:{uuid.uuid4()}",
            kind="mention",
            title="Essai",
            project_id=project_id,
            thread=(thread[0], uuid.UUID(thread[1])) if thread else None,
        )
        s.commit()
        return str(n.id)


def items(client):
    return client.get("/api/notifications").json()["items"]


def item(client, notification_id):
    return next(n for n in items(client) if n["id"] == notification_id)


def test_a_mention_carries_its_project_and_thread(as_user, ids, db):
    julie = as_user("Julie Bernard")
    julie.post(
        f"/api/threads/project/{ids['m365']}/comments",
        json={"body": "@Thomas Roux un avis ?", "mentions": [ids["people"]["Thomas Roux"]]},
    )
    with db() as s:
        n = s.scalar(select(Notification).where(Notification.kind == "mention"))
        assert str(n.project_id) == ids["m365"]
        assert (n.thread_type, str(n.thread_id)) == ("project", ids["m365"])
    mention = next(n for n in items(as_user("Thomas Roux")) if n["kind"] == "mention")
    assert mention["project_name"] == "Messagerie et agendas"
    assert mention["can_reply"] and mention["thread_type"] == "project"


def test_a_request_notification_is_answered_in_its_history(as_user, db):
    sophie = as_user("Sophie Garnier")
    requests = sophie.get("/api/requests").json()
    voirie = next(r for r in requests if r["title"].startswith("Application"))
    sophie.post(f"/api/requests/{voirie['id']}/status", json={"status": "arbitration"})
    with db() as s:
        n = s.scalar(select(Notification).where(Notification.kind == "request"))
        assert (n.thread_type, str(n.thread_id)) == ("request", voirie["id"])
    nadia = as_user("Nadia Haddad")
    note = next(n for n in items(nadia) if n["kind"] == "request")
    assert note["can_reply"]  # la demandeuse échange sur sa demande
    sent = nadia.post(f"/api/notifications/{note['id']}/reply", json={"body": "Je complète."})
    assert sent.status_code == 201, sent.text
    assert next(n for n in sent.json()["items"] if n["id"] == note["id"])["read"]
    # Fil de la demande (0.5.3) : la réponse y entre comme un message
    thread = nadia.get(f"/api/threads/request/{voirie['id']}").json()
    last = thread["comments"][-1]
    assert ("Je complète." in last["body"], last["author"]) == (True, "Nadia Haddad")


def test_meeting_invitation_carries_its_project_and_thread(as_user, db):
    julie = as_user("Julie Bernard")
    m365 = pid(julie, "Messagerie et agendas")
    people = {p["user"]["name"]: p["user"]["id"] for p in julie.get("/api/auth/personas").json()}
    made = julie.post(
        f"/api/projects/{m365}/meetings",
        json={
            "kind": "team",
            "scheduled_at": "2027-02-20T09:00:00",
            "participant_ids": [people["Thomas Roux"]],
        },
    )
    assert made.status_code == 201, made.text
    invite = next(n for n in items(as_user("Thomas Roux")) if n["kind"] == "invitation")
    assert invite["project_id"] == m365
    assert (invite["thread_type"], invite["thread_id"]) == ("meeting", made.json()["id"])


def test_reply_writes_in_the_right_thread_and_marks_read(as_user, ids):
    julie = as_user("Julie Bernard")
    julie.post(
        f"/api/threads/task/{ids['pilote']}/comments",
        json={"body": "@Karim Benali date ?", "mentions": [ids["people"]["Karim Benali"]]},
    )
    karim = as_user("Karim Benali")
    note = next(n for n in items(karim) if n["kind"] == "mention")
    assert note["can_reply"]
    assert (note["thread_type"], note["thread_id"]) == ("task", ids["pilote"])
    sent = karim.post(f"/api/notifications/{note['id']}/reply", json={"body": "Jeudi matin."})
    assert sent.status_code == 201, sent.text
    assert next(n for n in sent.json()["items"] if n["id"] == note["id"])["read"]
    last = karim.get(f"/api/threads/task/{ids['pilote']}").json()["comments"][-1]
    assert (last["author"], last["body"]) == ("Karim Benali", "Jeudi matin.")
    # Rien n'a été écrit dans le fil du projet
    project = as_user("Julie Bernard").get(f"/api/threads/project/{ids['m365']}").json()
    assert all(c["body"] != "Jeudi matin." for c in project["comments"])
    karim = as_user("Karim Benali")
    empty = karim.post(f"/api/notifications/{note['id']}/reply", json={"body": ""})
    assert empty.status_code == 422


def test_vendor_cannot_reply_outside_its_tasks(as_user, ids, db):
    nid = plant(
        db, "Karim Benali", project="Messagerie et agendas", thread=("project", ids["m365"])
    )
    karim = as_user("Karim Benali")
    got = item(karim, nid)
    assert not got["can_reply"] and got["thread_id"] is None
    assert karim.post(f"/api/notifications/{nid}/reply", json={"body": "Essai"}).status_code == 404


def test_reader_cannot_reply(as_user, ids, db):
    nid = plant(
        db, "Nadia Haddad", project="Messagerie et agendas", thread=("project", ids["m365"])
    )
    nadia = as_user("Nadia Haddad")
    got = item(nadia, nid)
    assert got["project_name"] == "Messagerie et agendas" and not got["can_reply"]
    assert nadia.post(f"/api/notifications/{nid}/reply", json={"body": "Essai"}).status_code == 403
    thread = as_user("Julie Bernard").get(f"/api/threads/project/{ids['m365']}").json()
    assert all(c["body"] != "Essai" for c in thread["comments"])


def test_someone_elses_or_another_organisations_notification_is_not_found(as_user, ids, db):
    nid = plant(db, "Thomas Roux", project="Messagerie et agendas", thread=("project", ids["m365"]))
    julie = as_user("Julie Bernard")
    assert julie.post(f"/api/notifications/{nid}/reply", json={"body": "Essai"}).status_code == 404
    # Julie, membre aussi d'une autre organisation : sa notification là-bas reste là-bas
    with db() as s:
        other = Tenant(name="Agglomération témoin")
        s.add(other)
        s.flush()
        user = s.scalar(select(User).where(User.name == "Julie Bernard"))
        s.add(Membership(tenant_id=other.id, user_id=user.id, account_type=AccountType.member))
        n = notify(
            s, Settings(), other.id, user.id, key="ailleurs", kind="mention", title="Ailleurs",
            project_id=uuid.UUID(ids["m365"]), thread=("project", uuid.UUID(ids["m365"])),
        )  # fmt: skip
        s.commit()
        foreign = str(n.id)
    julie = as_user("Julie Bernard")
    assert all(i["id"] != foreign for i in items(julie))
    refused = julie.post(f"/api/notifications/{foreign}/reply", json={"body": "Essai"})
    assert refused.status_code == 404


def test_a_project_that_became_invisible_is_neither_named_nor_answerable(as_user, db):
    sophie = as_user("Sophie Garnier")
    wifi = pid(sophie, "Wi-Fi des bâtiments communaux")
    nid = plant(
        db, "Nadia Haddad", project="Wi-Fi des bâtiments communaux", thread=("project", wifi)
    )
    assert item(as_user("Nadia Haddad"), nid)["project_name"] == "Wi-Fi des bâtiments communaux"
    sophie = as_user("Sophie Garnier")
    changed = sophie.patch(f"/api/projects/{wifi}", json={"visibility": "restricted"})
    assert changed.status_code == 200
    nadia = as_user("Nadia Haddad")
    got = item(nadia, nid)
    assert got["project_id"] is None and got["project_name"] is None and not got["can_reply"]
    assert "Wi-Fi des bâtiments" not in nadia.get("/api/notifications").text
    assert nadia.post(f"/api/notifications/{nid}/reply", json={"body": "Essai"}).status_code == 404


def test_confidential_project_is_named_only_for_its_members(as_user, db):
    secret = "Requalification de l'avenue"
    marc_note = plant(db, "Marc Lefèvre", project=secret, thread=None)
    antoine_note = plant(db, "Antoine Pagès", project=secret, thread=None)
    marc = as_user("Marc Lefèvre")  # pilote au-dessus : ligne masquée, jamais nommée
    assert item(marc, marc_note)["project_name"] is None
    assert secret not in marc.get("/api/notifications").text
    assert item(as_user("Antoine Pagès"), antoine_note)["project_name"] == secret


def test_a_notification_without_thread_has_no_reply(as_user, db):
    nid = plant(db, "Thomas Roux", project="Messagerie et agendas", thread=None)
    thomas = as_user("Thomas Roux")
    got = item(thomas, nid)
    assert got["project_name"] == "Messagerie et agendas" and not got["can_reply"]
    assert thomas.post(f"/api/notifications/{nid}/reply", json={"body": "Essai"}).status_code == 409
