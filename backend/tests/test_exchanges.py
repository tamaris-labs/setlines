"""Échanges (lot DK, rc.10) : réglage « Discussions » de l'organisation, liens « Discuter »
vers l'outil délégué, et « Mes échanges », toujours dans les droits du moment."""

import uuid
from urllib.parse import parse_qs, unquote, urlparse

import pytest
from sqlalchemy import select

from app.collaboration.exchanges import build_link
from app.collaboration.notify import notify
from app.core.config import Settings
from app.models import Membership, Project, Task, Tenant, User


def flat(projects):
    out = []
    for p in projects:
        out += [p, *flat(p["children"])]
    return out


def pid(client, name):
    return next(p["id"] for p in flat(client.get("/api/projects").json()) if p["name"] == name)


def delegate(db, tool="teams", template=None):
    with db() as s:
        t = s.scalar(select(Tenant).where(Tenant.is_demo))
        t.discussion_mode, t.discussion_tool, t.discussion_template = "delegated", tool, template
        s.commit()


def real_org(db):
    with db() as s:  # une organisation réelle (la démonstration partagée ne se règle pas)
        s.query(Tenant).update({Tenant.is_demo: False})
        s.commit()


@pytest.fixture()
def pilote(as_user, db):
    """La tâche « Pilote » de Messagerie et agendas, affectée à Thomas Roux."""
    julie = as_user("Julie Bernard")
    m365 = pid(julie, "Messagerie et agendas")
    tasks = julie.get(f"/api/projects/{m365}/plan").json()["tasks"]
    task_id = next(t["id"] for t in tasks if t["name"] == "Pilote")
    with db() as s:
        thomas = s.scalar(select(User).where(User.name == "Thomas Roux"))
        s.get(Task, uuid.UUID(task_id)).assignee_id = thomas.id
        s.commit()
    return {"m365": m365, "task": task_id}


# --- Réglage ---


def test_setting_is_for_administrators_only(as_user, db):
    for name in ("Julie Bernard", "Nadia Haddad", "Karim Benali", "Paul Mercier"):
        person = as_user(name)
        assert person.get("/api/admin/discussions").status_code == 403
        refused = person.put("/api/admin/discussions", json={"mode": "delegated", "tool": "teams"})
        assert refused.status_code == 403
    sophie = as_user("Sophie Garnier")
    assert sophie.get("/api/admin/discussions").json()["mode"] == "internal"
    assert sophie.get("/api/auth/me").json()["discussion_mode"] == "internal"
    real_org(db)  # une fois connectée : la démonstration partagée ne se règle pas
    done = sophie.put("/api/admin/discussions", json={"mode": "delegated", "tool": "teams"})
    assert done.status_code == 200, done.text
    me = sophie.get("/api/auth/me").json()
    assert (me["discussion_mode"], me["discussion_tool"]) == ("delegated", "teams")
    back = sophie.put("/api/admin/discussions", json={"mode": "internal"}).json()
    assert back["mode"] == "internal" and back["tool"] is None


def test_shared_demo_is_not_changed(client):
    refused = client.put("/api/admin/discussions", json={"mode": "delegated", "tool": "teams"})
    assert refused.status_code == 409


@pytest.mark.parametrize(
    "template",
    [
        "javascript:alert(1)",
        "http://chat.exemple.fr/{emails}",
        "https://chat.exemple.fr/{inconnu}",
        "https://{url}/x",
        "https://chat.exemple.fr/x?a=<b>",
        "https://jean@chat.exemple.fr/{emails}",
        "https://chat.exemple.fr/x?u=javascript:alert(1)",
        "data:text/html,x",
    ],
)
def test_template_must_be_a_plain_https_link(client, db, template):
    real_org(db)
    body = {"mode": "delegated", "tool": "other", "template": template}
    assert client.put("/api/admin/discussions", json=body).status_code == 422


def test_template_is_required_outside_teams(client, db):
    real_org(db)
    body = {"mode": "delegated", "tool": "slack"}
    assert client.put("/api/admin/discussions", json=body).status_code == 422
    body["template"] = "https://exemple.slack.com/app_redirect?team=T1&topic={topic}&u={url}"
    saved = client.put("/api/admin/discussions", json=body)
    assert saved.status_code == 200 and saved.json()["template"] == body["template"]


def test_setting_stays_in_its_organisation(db, client):
    real_org(db)
    with db() as s:
        other = Tenant(name="Agglomération témoin")
        s.add(other)
        s.flush()
        julie = s.scalar(select(User).where(User.name == "Julie Bernard"))
        from app.models import AccountType

        s.add(Membership(tenant_id=other.id, user_id=julie.id, account_type=AccountType.member))
        s.commit()
        other_id = other.id
    client.put("/api/admin/discussions", json={"mode": "delegated", "tool": "teams"})
    with db() as s:
        assert s.get(Tenant, other_id).discussion_mode == "internal"


# --- Liens ---


def test_teams_link_is_encoded():
    link = build_link(
        "teams",
        None,
        ["thomas.roux@exemple.fr", "lea@exemple.fr"],
        "Pilote & recette #2",
        "https://setlines.exemple.fr/#/projets/x/planning?tache=y",
    )
    parsed = urlparse(link)
    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == (
        "https://teams.microsoft.com/l/chat/0/0"
    )
    q = parse_qs(parsed.query)
    assert q["users"] == ["thomas.roux@exemple.fr,lea@exemple.fr"]
    assert q["topicName"] == ["Pilote & recette #2"]
    assert q["message"] == ["https://setlines.exemple.fr/#/projets/x/planning?tache=y"]
    assert "#" not in parsed.query and parsed.fragment == ""


def test_template_values_cannot_escape_their_place():
    link = build_link(
        "other",
        "https://chat.exemple.fr/new?to={emails}&t={topic}&m={url}",
        ["a@exemple.fr"],
        "x&to=pirate@exemple.fr",
        "https://s.exemple.fr/#/a",
    )
    q = parse_qs(urlparse(link).query)
    assert q["to"] == ["a@exemple.fr"] and q["t"] == ["x&to=pirate@exemple.fr"]
    assert unquote(q["m"][0]) == "https://s.exemple.fr/#/a"


def test_internal_mode_has_no_discuss(as_user, pilote):
    julie = as_user("Julie Bernard")
    assert julie.get(f"/api/discuss/task/{pilote['task']}").status_code == 409


def test_discuss_a_task_joins_its_assignee_and_only_its_title(as_user, db, pilote):
    delegate(db)
    julie = as_user("Julie Bernard")
    out = julie.get(f"/api/discuss/task/{pilote['task']}")
    assert out.status_code == 200, out.text
    body = out.json()
    assert body["people"] == ["Thomas Roux"] and body["tool"] == "teams"
    q = parse_qs(urlparse(body["url"]).query)
    assert q["users"] == ["thomas.roux@demo.setline.fr"]
    assert q["topicName"] == ["Pilote"]
    assert q["message"][0].endswith(f"/#/projets/{pilote['m365']}/planning?tache={pilote['task']}")
    assert set(q) == {"users", "topicName", "message"}


def test_discuss_a_project_joins_only_people_who_can_read_it(as_user, db, pilote):
    delegate(db)
    out = as_user("Julie Bernard").get(f"/api/discuss/project/{pilote['m365']}").json()
    # L'équipage visible : Thomas (par son équipe) ; jamais le prestataire, qui ne lit pas le
    # projet, ni soi-même
    assert "Thomas Roux" in out["people"]
    assert "Karim Benali" not in out["people"] and "Julie Bernard" not in out["people"]
    assert "karim" not in out["url"] and "julie" not in out["url"]
    for word in ("budget", "risque", "%E2%82%AC"):
        assert word not in out["url"].lower()


def test_confidential_project_is_never_discussed_from_outside(as_user, db):
    delegate(db)
    with db() as s:
        secret = s.scalar(select(Project).where(Project.name == "Requalification de l'avenue"))
        sid = str(secret.id)
    for name in ("Marc Lefèvre", "Sophie Garnier", "Nadia Haddad", "Karim Benali"):
        refused = as_user(name).get(f"/api/discuss/project/{sid}")
        assert refused.status_code == 404
        assert "Requalification" not in refused.text
    antoine = as_user("Antoine Pagès").get(f"/api/discuss/project/{sid}")
    assert antoine.status_code == 200


def test_vendor_discusses_only_its_own_tasks(as_user, db, pilote):
    delegate(db)
    karim = as_user("Karim Benali")
    assert karim.get(f"/api/discuss/task/{pilote['task']}").status_code == 200
    assert karim.get(f"/api/discuss/project/{pilote['m365']}").status_code == 404
    with db() as s:
        thomas = s.scalar(select(User).where(User.name == "Thomas Roux"))
        tid = thomas.id
        other = s.scalar(
            select(Task).where(
                Task.project_id == uuid.UUID(pilote["m365"]), Task.company_id.is_(None)
            )
        )
        other_id = other.id
    assert karim.get(f"/api/discuss/task/{other_id}").status_code == 404
    assert karim.get(f"/api/discuss/person/{tid}").status_code == 403


def test_discuss_a_person(as_user, db):
    delegate(db, "mattermost", "https://chat.exemple.fr/messages/{emails}")
    with db() as s:
        thomas = s.scalar(select(User).where(User.name == "Thomas Roux")).id
    julie = as_user("Julie Bernard")
    out = julie.get(f"/api/discuss/person/{thomas}").json()
    assert out["url"] == "https://chat.exemple.fr/messages/thomas.roux@demo.setline.fr"
    assert julie.get(f"/api/discuss/person/{uuid.uuid4()}").status_code == 404
    assert as_user("Paul Mercier").get(f"/api/discuss/person/{thomas}").status_code == 403


# --- Mes échanges ---


def exchanges(client):
    response = client.get("/api/exchanges")
    assert response.status_code == 200, response.text
    return response.json()


def test_my_exchanges_gather_written_and_mentioned_threads(as_user, pilote):
    julie = as_user("Julie Bernard")
    people = {p["user"]["name"]: p["user"]["id"] for p in julie.get("/api/auth/personas").json()}
    julie.post(f"/api/threads/project/{pilote['m365']}/comments", json={"body": "Point lundi."})
    julie.post(
        f"/api/threads/task/{pilote['task']}/comments",
        json={"body": "@Thomas Roux une date ?", "mentions": [people["Thomas Roux"]]},
    )
    mine = exchanges(as_user("Julie Bernard"))
    assert [(e["kind"], e["title"]) for e in mine[:2]] == [
        ("task", "Pilote"),
        ("project", "Messagerie et agendas"),
    ]
    assert all("wrote" in e["why"] for e in mine[:2])
    thomas = exchanges(as_user("Thomas Roux"))
    task = next(e for e in thomas if e["kind"] == "task")
    assert "mentioned" in task["why"] and task["unread_ids"]
    assert task["excerpt"] == "@Thomas Roux une date ?" and task["last_author"] == "Julie Bernard"
    assert task["project_name"] == "Messagerie et agendas" and task["can_write"]
    # Le plus récent d'abord : la tâche, puis le fil du projet où Thomas a déjà échangé
    assert thomas[0]["kind"] == "task"


def test_a_thread_that_became_unreadable_disappears(as_user, db):
    sophie = as_user("Sophie Garnier")
    wifi = pid(sophie, "Wi-Fi des bâtiments communaux")
    nadia = as_user("Nadia Haddad")
    with db() as s:
        user = s.scalar(select(User).where(User.name == "Nadia Haddad"))
        tenant = s.scalar(select(Tenant).where(Tenant.is_demo))
        notify(
            s, Settings(), tenant.id, user.id, key="suivi", kind="mention", title="Suivi",
            project_id=uuid.UUID(wifi), thread=("project", uuid.UUID(wifi)),
        )  # fmt: skip
        s.commit()
    assert any(e["target_id"] == wifi for e in exchanges(nadia))
    sophie = as_user("Sophie Garnier")
    changed = sophie.patch(f"/api/projects/{wifi}", json={"visibility": "restricted"})
    assert changed.status_code == 200
    nadia = as_user("Nadia Haddad")
    after = nadia.get("/api/exchanges")
    assert all(e["target_id"] != wifi for e in after.json())
    assert "Wi-Fi des bâtiments" not in after.text


def test_vendor_exchanges_stay_on_its_tasks(as_user, pilote):
    julie = as_user("Julie Bernard")
    people = {p["user"]["name"]: p["user"]["id"] for p in julie.get("/api/auth/personas").json()}
    julie.post(
        f"/api/threads/task/{pilote['task']}/comments",
        json={"body": "@Karim Benali livraison ?", "mentions": [people["Karim Benali"]]},
    )
    julie.post(
        f"/api/threads/project/{pilote['m365']}/comments",
        json={"body": "Note interne", "mentions": [people["Karim Benali"]]},
    )
    karim = exchanges(as_user("Karim Benali"))
    assert [e["kind"] for e in karim] == ["task"]
    assert "Note interne" not in str(karim)


def test_confidential_thread_never_named_outside_its_members(as_user, db):
    antoine = as_user("Antoine Pagès")
    secret = pid(antoine, "Requalification de l'avenue")
    antoine.post(f"/api/threads/project/{secret}/comments", json={"body": "Foncier : point."})
    assert any(e["target_id"] == secret for e in exchanges(as_user("Antoine Pagès")))
    with db() as s:
        marc = s.scalar(select(User).where(User.name == "Marc Lefèvre"))
        tenant = s.scalar(select(Tenant).where(Tenant.is_demo))
        notify(
            s, Settings(), tenant.id, marc.id, key="secret", kind="mention", title="x",
            project_id=uuid.UUID(secret), thread=("project", uuid.UUID(secret)),
        )  # fmt: skip
        s.commit()
    response = as_user("Marc Lefèvre").get("/api/exchanges")
    assert "Requalification" not in response.text and "Foncier" not in response.text


def test_project_tab_counts_my_unread_messages_of_its_thread(as_user, pilote):
    """Compteur de l'onglet Échanges (rc.17) : mes non-lus du fil du projet, rien d'autre."""
    # La démonstration lui laisse déjà une mention à traiter sur ce fil (audit technicien, C12)
    seeded = as_user("Thomas Roux").get(f"/api/projects/{pilote['m365']}").json()
    before = len(seeded["unread_exchange_ids"])
    julie = as_user("Julie Bernard")
    people = {p["user"]["name"]: p["user"]["id"] for p in julie.get("/api/auth/personas").json()}
    thomas_id = people["Thomas Roux"]
    julie.post(
        f"/api/threads/project/{pilote['m365']}/comments",
        json={"body": "@Thomas Roux un avis ?", "mentions": [thomas_id]},
    )
    # Une mention sur une tâche n'est pas dans cet onglet : elle ne compte pas
    julie.post(
        f"/api/threads/task/{pilote['task']}/comments",
        json={"body": "@Thomas Roux une date ?", "mentions": [thomas_id]},
    )
    assert as_user("Julie Bernard").get(f"/api/projects/{pilote['m365']}").json()[
        "unread_exchange_ids"
    ] == []  # fmt: skip
    thomas = as_user("Thomas Roux")
    ids = thomas.get(f"/api/projects/{pilote['m365']}").json()["unread_exchange_ids"]
    assert len(ids) == before + 1
    assert thomas.post("/api/notifications/read", json=ids).status_code == 200
    assert thomas.get(f"/api/projects/{pilote['m365']}").json()["unread_exchange_ids"] == []
