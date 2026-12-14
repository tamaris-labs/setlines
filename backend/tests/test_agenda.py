"""Agenda (lot DL) : format iCalendar, contenu selon les droits, abonnement par lien secret."""

import json
import re
import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from app.governance.ical import CRLF, Candidate, Event, calendar, escape, fold, pick


def flat(projects):
    out = []
    for p in projects:
        out += [p, *flat(p["children"])]
    return out


def named(client, name):
    return next(p for p in flat(client.get("/api/projects").json()) if p["name"] == name)


# --- Format (module pur) ---


def test_escape_follows_rfc5545():
    assert escape("a,b;c\\d\ne") == "a\\,b\\;c\\\\d\\ne"
    assert escape("ligne\r\nsuite") == "ligne\\nsuite"


def test_fold_at_75_octets_without_cutting_a_character():
    line = "SUMMARY:" + "é" * 100  # deux octets par caractère
    folded = fold(line)
    parts = folded.split(CRLF)
    assert len(parts) > 1
    assert all(len(p.encode("utf-8")) <= 75 for p in parts)
    assert all(p.startswith(" ") for p in parts[1:])
    assert "".join([parts[0]] + [p[1:] for p in parts[1:]]) == line
    assert fold("court") == "court"


def test_calendar_uses_crlf_dates_and_stable_uids():
    stamp = datetime(2026, 10, 31, 12, 0, tzinfo=UTC)
    events = [
        Event(
            uid="milestone-1@setlines",
            kind="milestone",
            title="Jalon, test",
            start=date(2026, 11, 3),
        ),
        Event(
            uid="meeting-2@setlines",
            kind="meeting",
            title="Copil",
            start=datetime(2026, 11, 4, 13, 0, tzinfo=UTC),
            location="Salle du conseil; 1er étage",
            link="#/seances/2",
        ),
    ]
    text = calendar(
        events, "Setlines · mes projets", stamp=stamp, base_url="https://app.exemple.fr"
    )
    assert text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n")
    assert "\n" not in text.replace("\r\n", "")
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))
    assert "X-WR-CALNAME:Setlines · mes projets" in text
    assert "DTSTART;VALUE=DATE:20261103\r\nDTEND;VALUE=DATE:20261104" in text
    assert "DTSTART:20261104T130000Z\r\nDTEND:20261104T140000Z" in text
    assert "SUMMARY:Jalon\\, test" in text and "LOCATION:Salle du conseil\\; 1er étage" in text
    assert "URL:https://app.exemple.fr/#/seances/2" in text
    assert text == calendar(
        events, "Setlines · mes projets", stamp=stamp, base_url="https://app.exemple.fr"
    )
    assert text.count("BEGIN:VEVENT") == 2 and "UID:milestone-1@setlines" in text


def test_pick_mine_or_my_projects_within_a_window():
    def ev(uid, day, mine=False):
        return Event(uid=uid, kind="milestone", title=uid, start=day, mine=mine)

    cands = [
        Candidate(ev("a", date(2026, 11, 2), mine=True)),
        Candidate(ev("b", date(2026, 11, 1)), in_my_projects=True),
        Candidate(ev("c", date(2026, 11, 3))),
        Candidate(ev("d", date(2027, 1, 1), mine=True)),
    ]
    assert [e.uid for e in pick(cands, "mine")] == ["a", "d"]
    assert [e.uid for e in pick(cands, "projects")] == ["b", "a", "d"]
    assert [e.uid for e in pick(cands, "projects", date(2026, 11, 2), date(2026, 12, 31))] == ["a"]


# --- Vue Agenda ---

WINDOW = {"start": "2026-09-01", "end": "2026-10-31"}


def _all_year(client, scope="all"):
    out = []
    day = date(2026, 6, 1)
    while day < date(2028, 1, 1):
        end = day + timedelta(days=60)
        r = client.get(
            "/api/me/agenda",
            params={"start": day.isoformat(), "end": end.isoformat(), "scope": scope},
        )
        assert r.status_code == 200, r.text
        out += r.json()
        day = end + timedelta(days=1)
    return out


def test_agenda_window_is_bounded(client):
    r = client.get("/api/me/agenda", params={"start": "2026-01-01", "end": "2026-12-31"})
    assert r.status_code == 422


def test_agenda_shows_only_what_the_person_can_read(as_user):
    secret = "Requalification de l'avenue"
    sophie = as_user("Sophie Garnier")
    seen = _all_year(sophie)
    kinds = {e["kind"] for e in seen}
    assert {"milestone", "meeting"} <= kinds
    # L'administratrice ne voit pas le confidentiel, même nommé nulle part
    assert secret not in json.dumps(seen, ensure_ascii=False)
    readable = {p["id"] for p in flat(sophie.get("/api/projects").json()) if not p["masked"]}
    assert {e["project_id"] for e in seen if e["project_id"]} <= readable
    # Ni montant, ni risque
    for e in seen:
        assert not ({"budget", "risk", "amount", "risks"} & set(e))

    antoine = as_user("Antoine Pagès")  # équipage du confidentiel
    assert secret in {e["project"] for e in _all_year(antoine)}

    # Prestataire : les jalons de son projet et ses tâches ; ni séance, ni sprint, ni action
    karim = as_user("Karim Benali")
    k = _all_year(karim)
    assert {e["kind"] for e in k} <= {"milestone", "task"}
    assert {e["project"] for e in k} <= {"Messagerie et agendas"}

    # Lectrice : projets ouverts seulement, rien du projet restreint
    nadia = as_user("Nadia Haddad")
    n = _all_year(nadia)
    assert "Portail citoyen" not in {e["project"] for e in n}
    assert not [e for e in _all_year(nadia, "mine") if not e["mine"]]


def test_agenda_of_another_organisation_shows_nothing_of_the_commune(as_user, db):
    from demo.seed_team import seed_team_demo

    with db() as s:
        seed_team_demo(s)
        s.commit()
    commune = {p["name"] for p in flat(as_user("Sophie Garnier").get("/api/projects").json())}
    claire = as_user("Claire Morel")
    names = {e["project"] for e in _all_year(claire) if e["project"]}
    assert not (names & commune)


def test_project_turned_invisible_leaves_the_agenda(as_user):
    julie = as_user("Julie Bernard")
    m365 = named(julie, "Messagerie et agendas")
    nadia = as_user("Nadia Haddad")
    assert "Messagerie et agendas" in {e["project"] for e in _all_year(nadia)}
    julie = as_user("Julie Bernard")
    r = julie.patch(f"/api/projects/{m365['id']}", json={"visibility": "restricted"})
    assert r.status_code == 200, r.text
    nadia = as_user("Nadia Haddad")
    assert "Messagerie et agendas" not in {e["project"] for e in _all_year(nadia)}


# --- Un événement seul ---


def test_meeting_and_milestone_ics_follow_the_rights(as_user):
    julie = as_user("Julie Bernard")
    meetings = [e for e in _all_year(julie) if e["kind"] == "meeting"]
    milestones = [e for e in _all_year(julie) if e["kind"] == "milestone"]
    meeting, milestone = meetings[0], milestones[0]
    r = julie.get(f"/api/meetings/{meeting['item_id']}/ics")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/calendar")
    assert r.text.count("BEGIN:VEVENT") == 1 and f"UID:{meeting['uid']}" in r.text
    r = julie.get(f"/api/milestones/{milestone['item_id']}/ics")
    assert r.status_code == 200 and "VALUE=DATE" in r.text
    # Prestataire : pas de séance
    karim = as_user("Karim Benali")
    assert karim.get(f"/api/meetings/{meeting['item_id']}/ics").status_code == 404
    assert karim.get(f"/api/meetings/{uuid.uuid4()}/ics").status_code == 404


# --- Abonnement ---


def _token(url: str) -> str:
    return url.rsplit("/", 1)[1].removesuffix(".ics")


def test_feed_token_shown_once_hash_only_stored(as_user, db):
    from app.core.auth import digest
    from app.models import CalendarFeed

    julie = as_user("Julie Bernard")
    assert julie.get("/api/me/calendar-feed").json() == {
        "allowed": True,
        "active": False,
        "scope": None,
        "created_at": None,
        "last_read_at": None,
        "url": None,
    }
    made = julie.post("/api/me/calendar-feed", json={"scope": "projects"}).json()
    assert made["active"] and made["url"].endswith(".ics")
    token = _token(made["url"])
    assert julie.get("/api/me/calendar-feed").json()["url"] is None  # montré une seule fois
    with db() as s:
        rows = list(s.scalars(select(CalendarFeed)))
        assert len(rows) == 1 and rows[0].token_hash == digest(token)
        assert token not in json.dumps({k: str(v) for k, v in vars(rows[0]).items()})

    julie.post("/api/auth/logout")
    feed = julie.get(f"/api/calendar/{token}.ics")
    assert feed.status_code == 200
    assert feed.headers["content-type"].startswith("text/calendar")
    assert "X-WR-CALNAME:Setlines · mes projets" in feed.text
    assert "Messagerie et agendas" in feed.text
    assert "Requalification" not in feed.text
    assert "€" not in feed.text


def test_feed_regenerate_revoke_and_disabled_person(as_user, db):
    from app.models import Membership, User

    julie = as_user("Julie Bernard")
    first = _token(julie.post("/api/me/calendar-feed", json={}).json()["url"])
    second = _token(julie.post("/api/me/calendar-feed", json={"scope": "mine"}).json()["url"])
    assert julie.get(f"/api/calendar/{first}.ics").status_code == 404  # régénéré
    assert julie.get(f"/api/calendar/{second}.ics").status_code == 200
    assert julie.delete("/api/me/calendar-feed").json()["active"] is False
    assert julie.get(f"/api/calendar/{second}.ics").status_code == 404  # révoqué
    assert julie.get("/api/calendar/inconnu-mais-assez-long-pour-passer.ics").status_code == 404

    third = _token(julie.post("/api/me/calendar-feed", json={}).json()["url"])
    with db() as s:
        user = s.scalar(select(User).where(User.name == "Julie Bernard"))
        m = s.scalar(select(Membership).where(Membership.user_id == user.id))
        m.active = False
        s.commit()
    assert julie.get(f"/api/calendar/{third}.ics").status_code == 404  # désactivée


def test_feed_is_computed_with_the_rights_at_read_time(as_user):
    nadia = as_user("Nadia Haddad")
    token = _token(nadia.post("/api/me/calendar-feed", json={"scope": "projects"}).json()["url"])
    # Lectrice sans rôle projet : « mes projets » ne contient que ce qui est à elle
    assert "Portail citoyen" not in nadia.get(f"/api/calendar/{token}.ics").text

    julie = as_user("Julie Bernard")
    t2 = _token(julie.post("/api/me/calendar-feed", json={"scope": "projects"}).json()["url"])
    before = julie.get(f"/api/calendar/{t2}.ics").text
    assert "Messagerie et agendas" in before
    karim = as_user("Karim Benali")
    tk = _token(karim.post("/api/me/calendar-feed", json={"scope": "projects"}).json()["url"])
    text = karim.get(f"/api/calendar/{tk}.ics").text
    assert "CATEGORIES:Séance" not in text and "CATEGORIES:Sprint" not in text


def test_organisation_can_turn_feeds_off(as_user):
    julie = as_user("Julie Bernard")
    token = _token(julie.post("/api/me/calendar-feed", json={}).json()["url"])
    sophie = as_user("Sophie Garnier")
    off = sophie.put("/api/admin/calendar", json={"enabled": False})
    assert off.status_code == 200 and off.json() == {"enabled": False, "feeds": 1}
    assert sophie.get(f"/api/calendar/{token}.ics").status_code == 404
    julie = as_user("Julie Bernard")
    assert julie.get("/api/me/calendar-feed").json()["allowed"] is False
    assert julie.post("/api/me/calendar-feed", json={}).status_code == 403
    sophie = as_user("Sophie Garnier")
    sophie.put("/api/admin/calendar", json={"enabled": True})
    assert sophie.get(f"/api/calendar/{token}.ics").status_code == 200


def test_personal_export_never_carries_the_token(as_user):
    julie = as_user("Julie Bernard")
    token = _token(julie.post("/api/me/calendar-feed", json={}).json()["url"])
    exported = julie.get("/api/me/export")
    assert exported.status_code == 200
    data = exported.json()["data"]
    assert data.get("calendar_feed") and "token_hash" not in data["calendar_feed"][0]
    assert token not in exported.text


def test_a_sprint_opens_the_sprint_itself(as_user):
    """rc.21.1 (SG) : « Ouvrir » sur un sprint de l'agenda mène au sprint, plus seulement au
    projet (docs/etudes/liens-vers-objet.md)."""
    sprints = [e for e in _all_year(as_user("Sophie Garnier")) if e["kind"].startswith("sprint")]
    assert sprints
    for e in sprints:
        assert re.fullmatch(r"#/projets/[0-9a-f-]+/agile\?sprint=[0-9a-f-]+", e["link"]), e["link"]
