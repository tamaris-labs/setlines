"""Instances (lot L8) : séances, support figé, RIDA, registre, actions, notifications, audio."""

import pytest
from test_rights import named

AUDIO = ("seance.webm", b"\x1aE\xdf\xa3" + b"0" * 2048, "audio/webm")


def users(client):
    return {p["name"]: p["id"] for p in client.get("/api/directory").json()["people"]}


def m365(client):
    return named(client, "Messagerie et agendas")["id"]


def meetings(client, pid):
    response = client.get(f"/api/projects/{pid}/meetings")
    assert response.status_code == 200, response.text
    return {m["kind"]: m for m in response.json()}


@pytest.fixture()
def storage(settings, tmp_path):
    settings.storage_dir = str(tmp_path)
    return tmp_path


def test_a_closed_copil_is_frozen_and_filtered_for_its_reader(as_user):
    julie = as_user("Julie Bernard")
    pid = m365(julie)
    copil = meetings(julie, pid)["copil"]
    assert copil["status"] == "closed" and copil["decisions"] == 2 and copil["actions"] == 3
    full = julie.get(f"/api/meetings/{copil['id']}").json()
    assert full["support"]["budget"]["planned"] > 0 and full["support"]["risks"] is not None
    assert full["summary"] and not full["can_edit"]
    assert all(d["locked"] for d in full["decisions_list"])

    nadia = as_user("Nadia Haddad")  # lectrice : ni montants, ni audio
    seen = nadia.get(f"/api/meetings/{copil['id']}").json()
    assert seen["support"]["budget"] is None
    assert seen["support"]["project"]["name"] == "Messagerie et agendas"
    assert seen["recordings"] == []

    karim = as_user("Karim Benali")  # prestataire : pas d'instances
    assert karim.get(f"/api/meetings/{copil['id']}").status_code == 404
    assert karim.get(f"/api/projects/{pid}/meetings").status_code == 403
    assert karim.get(f"/api/projects/{pid}/decisions").status_code == 403


def test_preparing_holding_and_closing_a_meeting(as_user):
    julie = as_user("Julie Bernard")
    pid = m365(julie)
    people = users(julie)
    created = julie.post(
        f"/api/projects/{pid}/meetings",
        json={
            "kind": "copil",
            "scheduled_at": "2027-02-15T14:00:00",
            "participant_ids": [people["Thomas Roux"], people["Sophie Garnier"]],
            "guests": ["Élu au numérique"],
        },
    )
    assert created.status_code == 201, created.text
    m = created.json()
    assert m["status"] == "planned" and m["title"] == "Copil · Messagerie et agendas"
    assert {"Météo et avancement", "Budget : prévu et engagé", "Décisions attendues"} <= {
        a["title"] for a in m["agenda"]
    }
    assert len(m["participants"]) == 3
    mid = m["id"]

    # Support en direct puis figé : une modification du projet après la séance ne le change pas
    held = julie.post(f"/api/meetings/{mid}/freeze").json()
    assert held["status"] == "held" and held["frozen_at"]
    before = held["support"]["budget"]["planned"]
    # Le prévu est la somme des lignes de budget : on en ajoute une
    line = {"section": "investment", "fiscal_year": 2027, "label": "Avenant", "amount": 99_999}
    assert julie.post(f"/api/projects/{pid}/budget/lines", json=line).status_code == 201
    assert julie.get(f"/api/projects/{pid}").json()["budget_planned"] != before
    assert julie.get(f"/api/meetings/{mid}").json()["support"]["budget"]["planned"] == before

    # RIDA
    julie.post(f"/api/meetings/{mid}/notes", json={"text": "Pilote terminé"})
    julie.post(f"/api/meetings/{mid}/decisions", json={"text": "Généralisation validée"})
    act = julie.post(
        f"/api/meetings/{mid}/actions",
        json={
            "text": "Former les référents",
            "owner_id": people["Thomas Roux"],
            "due_date": "2027-03-01",
        },
    ).json()
    assert [n["text"] for n in act["notes"]] == ["Pilote terminé"]
    assert act["decisions_list"][0]["text"] == "Généralisation validée"
    assert act["actions_list"][0]["owner"] == "Thomas Roux"
    assert not act["decisions_list"][0]["locked"]

    assert julie.post(f"/api/meetings/{mid}/close", json={"summary": ""}).status_code == 422
    closed = julie.post(f"/api/meetings/{mid}/close", json={"summary": "Séance utile."}).json()
    assert closed["status"] == "closed" and closed["closed_by"] == "Julie Bernard"
    assert julie.post(f"/api/meetings/{mid}/notes", json={"text": "trop tard"}).status_code == 409
    decision = closed["decisions_list"][0]
    assert julie.delete(f"/api/decisions/{decision['id']}").status_code == 409

    # Thomas : invité, action confiée, compte rendu
    thomas = as_user("Thomas Roux")
    kinds = {n["kind"] for n in thomas.get("/api/notifications").json()["items"]}
    assert {"invitation", "action", "report"} <= kinds
    assert (
        thomas.post(
            f"/api/projects/{pid}/meetings",
            json={"kind": "team", "scheduled_at": "2027-02-20T09:00:00"},
        ).status_code
        == 403
    )


def test_participants_need_access_and_vendors_are_guests_only(as_user):
    julie = as_user("Julie Bernard")
    people = users(julie)
    portail = named(julie, "Portail citoyen")["id"]  # restreint
    refused = julie.post(
        f"/api/projects/{portail}/meetings",
        json={
            "kind": "coproj",
            "scheduled_at": "2027-02-15T10:00:00",
            "participant_ids": [people["Nadia Haddad"]],
        },
    )
    assert refused.status_code == 422
    vendor = julie.post(
        f"/api/projects/{m365(julie)}/meetings",
        json={
            "kind": "coproj",
            "scheduled_at": "2027-02-15T10:00:00",
            "participant_ids": [people["Karim Benali"]],
        },
    )
    assert vendor.status_code == 422


def test_the_register_keeps_replaced_decisions(as_user):
    julie = as_user("Julie Bernard")
    pid = m365(julie)
    register = julie.get(f"/api/projects/{pid}/decisions").json()
    old = next(d for d in register if "13 mars" in d["text"])
    new = julie.post(
        f"/api/projects/{pid}/decisions",
        json={
            "text": "La messagerie bascule le week-end du 20 mars 2027.",
            "replaces_id": old["id"],
        },
    )
    assert (
        new.status_code == 201 and new.json()["replaces_id"] == old["id"] and new.json()["locked"]
    )
    after = {d["id"]: d for d in julie.get(f"/api/projects/{pid}/decisions").json()}
    assert after[old["id"]]["replaced"] and len(after) == len(register) + 1
    again = julie.post(
        f"/api/projects/{pid}/decisions",
        json={"text": "Encore une autre date", "replaces_id": old["id"]},
    )
    assert again.status_code == 409
    nadia = as_user("Nadia Haddad")
    assert (
        nadia.post(f"/api/projects/{pid}/decisions", json={"text": "Je décide"}).status_code == 403
    )


def test_actions_are_checked_by_their_owner(as_user):
    thomas = as_user("Thomas Roux")
    pid = m365(thomas)
    actions = thomas.get(f"/api/projects/{pid}/actions").json()
    mine = next(a for a in actions if a["owner"] == "Thomas Roux")
    other = next(a for a in actions if a["owner"] == "Julie Bernard")
    assert mine["can_check"] and not other["can_check"]
    assert thomas.patch(f"/api/actions/{mine['id']}", json={"done": True}).json()["done"]
    assert (
        thomas.patch(f"/api/actions/{mine['id']}", json={"text": "Autre chose"}).status_code == 403
    )
    assert thomas.patch(f"/api/actions/{other['id']}", json={"done": True}).status_code == 403
    julie = as_user("Julie Bernard")
    late = [a for a in julie.get("/api/me/actions").json() if a["late"]]
    assert late and late[0]["text"].startswith("Planifier les sessions")
    assert any(m["kind"] == "coproj" for m in julie.get("/api/me/meetings").json())


def test_daily_watch_alerts_and_digests(as_user):
    sophie = as_user("Sophie Garnier")
    # Une décision sur une demande de Nadia : notification ordinaire, qui attend le résumé
    voirie = next(
        r for r in sophie.get("/api/requests").json() if r["title"].startswith("Application")
    )
    sophie.post(f"/api/requests/{voirie['id']}/status", json={"status": "arbitration"})
    run = sophie.post("/api/notifications/digest")
    assert run.status_code == 200, run.text
    assert run.json()["late_actions"] >= 1 and run.json()["digests"] >= 1
    nadia = as_user("Nadia Haddad")
    request_note = next(
        n for n in nadia.get("/api/notifications").json()["items"] if n["kind"] == "request"
    )
    assert not request_note["urgent"] and "à arbitrer" in request_note["title"]
    julie = as_user("Julie Bernard")
    assert julie.post("/api/notifications/digest").status_code == 403
    center = julie.get("/api/notifications").json()
    late = next(n for n in center["items"] if n["kind"] == "action-late")
    assert late["urgent"] and not late["read"] and center["unread"] >= 1
    # Une alerte n'est émise qu'une fois
    assert sophie_run(as_user)["late_actions"] == 0
    julie = as_user("Julie Bernard")
    read = julie.post("/api/notifications/read", json=[late["id"]]).json()
    assert next(n for n in read["items"] if n["id"] == late["id"])["read"]
    prefs = julie.put("/api/notifications/preferences", json={"notify_digest": False}).json()
    assert prefs["notify_digest"] is False and prefs["notify_urgent"] is True


def sophie_run(as_user):
    return as_user("Sophie Garnier").post("/api/notifications/digest").json()


def test_recording_needs_consent_and_is_kept_for_the_right_people(as_user, storage):
    julie = as_user("Julie Bernard")
    coproj = meetings(julie, m365(julie))["coproj"]
    mid = coproj["id"]
    m = julie.get(f"/api/meetings/{mid}").json()
    refused = julie.post(f"/api/meetings/{mid}/recordings", files={"file": AUDIO})
    assert refused.status_code == 409 and "Accord manquant" in refused.json()["detail"]
    for p in m["participants"]:
        body = {"consent": True} if p["name"] != "Sophie Garnier" else {"present": False}
        assert (
            julie.patch(f"/api/meetings/{mid}/participants/{p['id']}", json=body).status_code == 200
        )
    bad = julie.post(
        f"/api/meetings/{mid}/recordings", files={"file": ("x.txt", b"abc", "text/plain")}
    )
    assert bad.status_code == 422
    done = julie.post(f"/api/meetings/{mid}/recordings", files={"file": AUDIO})
    assert done.status_code == 201, done.text
    rec = done.json()["recordings"][0]
    assert set(rec["consents"]) == {"Julie Bernard", "Thomas Roux"}
    assert julie.get(f"/api/recordings/{rec['id']}/audio").status_code == 200
    assert as_user("Thomas Roux").get(f"/api/recordings/{rec['id']}/audio").status_code == 200
    assert as_user("Nadia Haddad").get(f"/api/recordings/{rec['id']}/audio").status_code == 404
    # Conservation par défaut : l'audio disparaît à la validation du compte rendu
    julie = as_user("Julie Bernard")
    closed = julie.post(f"/api/meetings/{mid}/close", json={"summary": "Fait."}).json()
    assert closed["recordings"][0]["deleted"]
    assert julie.get(f"/api/recordings/{rec['id']}/audio").status_code == 410
    assert not any(storage.rglob("*.webm"))
    log = julie.get(f"/api/projects/{m365(julie)}/activity").json()
    assert any("accord de" in e["summary"] for e in log)


@pytest.mark.parametrize(
    ("local", "utc"),
    [
        ("2026-11-04T14:00:00", "2026-11-04T13:00:00"),
        ("2027-06-15T14:00:00", "2027-06-15T12:00:00"),
    ],
)
def test_meeting_time_is_local_in_winter_and_summer(as_user, local, utc):
    """Une heure saisie sans fuseau est l'heure de Paris : 14:00 reste 14:00 (FUN-004)."""
    julie = as_user("Julie Bernard")
    pid = m365(julie)
    created = julie.post(
        f"/api/projects/{pid}/meetings", json={"kind": "copil", "scheduled_at": local}
    ).json()
    stored = created["scheduled_at"].replace("Z", "").replace("+00:00", "")
    assert stored.startswith(utc), created["scheduled_at"]
    # Une heure envoyée avec son fuseau (navigateur) donne le même instant
    aware = julie.post(
        f"/api/projects/{pid}/meetings",
        json={"kind": "coproj", "scheduled_at": f"{utc}Z"},
    ).json()
    assert aware["scheduled_at"].replace("Z", "").replace("+00:00", "").startswith(utc)


def test_invitation_mail_says_the_local_hour(as_user):
    from datetime import UTC, datetime

    from app.governance.instances import local_time

    assert f"{local_time(datetime(2026, 11, 4, 13, 0, tzinfo=UTC)):%H:%M}" == "14:00"
    assert f"{local_time(datetime(2027, 6, 15, 12, 0, tzinfo=UTC)):%H:%M}" == "14:00"


def test_programme_support_speaks_for_its_subprojects(client):
    """Copil d'un programme (audit 0.1.9) : météo, avancement, budget, jalons et risques de ses
    sous-projets, comme sa fiche, et non « Calme · 0 % » sans jalon ni risque."""
    pid = named(client, "Rénovation énergétique des écoles")["id"]
    copil = meetings(client, pid)["copil"]
    support = client.get(f"/api/meetings/{copil['id']}").json()["support"]
    # Groupe scolaire Sud (500 k€ sur 1,8 M€) en grosse mer : plus d'un quart du budget
    assert support["project"]["weather"] == "rough"
    assert support["budget"]["planned"] == 1_800_000
    assert support["milestones"] and any(" · " in m["name"] for m in support["milestones"])
    assert support["risks"]
