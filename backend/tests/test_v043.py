"""0.4.3 : feuille de temps validée, compétences, import des absences, vues (plan 0.4.3).

Les droits par profil des routes d'écriture sont dans `test_rights.py` ; ici, le fonctionnement.
"""

from __future__ import annotations

from datetime import date, timedelta

from conftest import SOCLE_OFF, needs_pro
from sqlalchemy import select
from test_rights import _person, named
from test_timesheet import last_weekday, m365_task

from app.collaboration.timesheet_reminders import monday_reminders
from app.models import (
    Absence,
    Notification,
    Project,
    SavedView,
    Tenant,
    TimesheetWeek,
    User,
)
from app.organisation.modules import DEFAULT_OFF, PRESETS, hidden_of
from app.resources.absence_import import parse_csv, parse_ical
from app.resources.approvals import planned_half_days

M365 = "Messagerie et agendas"


def _people(as_user):
    return _person(as_user, "Julie Bernard"), _person(as_user, "Thomas Roux")


def _validation_on(julie):
    m365 = named(julie, M365)["id"]
    out = julie.patch(f"/api/projects/{m365}", json={"time_validation": True})
    assert out.status_code == 200, out.text
    return m365


# --- Feuille de temps validée ---


def test_week_is_sent_locked_returned_then_approved(as_user):
    julie, thomas = _people(as_user)
    _, task = m365_task(thomas, "Retour d'expérience")
    day = last_weekday()
    body = {"task_id": task["id"], "day": day.isoformat(), "half_days": 2}
    assert thomas.put("/api/time", json=body).status_code == 200
    # Sans l'option : rien à envoyer, rien de verrouillé
    assert thomas.post("/api/me/time/submit", json={"start": day.isoformat()}).status_code == 422
    _validation_on(julie)
    week = thomas.get(f"/api/me/time?start={day.isoformat()}").json()
    assert [w["status"] for w in week["weeks"] if w["project"] == M365] == ["draft"]
    sent = thomas.post("/api/me/time/submit", json={"start": day.isoformat()})
    assert sent.status_code == 200 and sent.json()["sent"] == [M365]
    # Envoyée : le temps ne change plus, écran comme API
    assert thomas.put("/api/time", json={**body, "half_days": 1}).status_code == 409
    row = next(
        r
        for r in thomas.get(f"/api/me/time?start={day}").json()["rows"]
        if r["task_id"] == task["id"]
    )
    assert row["locked"] and row["validation"]
    assert thomas.get(f"/api/tasks/{task['id']}/time").json()["locked_weeks"]
    # Le contributeur ne valide pas ; le responsable du projet voit la semaine
    assert thomas.get("/api/time/approvals").json()["items"] == []
    items = julie.get("/api/time/approvals").json()["items"]
    item = next(i for i in items if i["person"] == "Thomas Roux")
    assert item["days"] >= 1 and item["lines"]
    url = f"/api/time/approvals/{item['id']}"
    assert julie.post(url, json={"decision": "return"}).status_code == 422
    back = julie.post(url, json={"decision": "return", "reason": "Une journée de trop"})
    assert back.status_code == 200
    # Renvoyée : modifiable de nouveau, la personne est prévenue avec le motif
    assert thomas.put("/api/time", json={**body, "half_days": 1}).status_code == 200
    notes = thomas.get("/api/notifications").json()["items"]
    assert any("renvoyée" in n["title"] for n in notes)
    week = thomas.get(f"/api/me/time?start={day}").json()
    mine = next(w for w in week["weeks"] if w["project"] == M365)
    assert mine["status"] == "returned" and mine["reason"] == "Une journée de trop"
    assert thomas.post("/api/me/time/submit", json={"start": day.isoformat()}).status_code == 200
    item = next(
        i for i in julie.get("/api/time/approvals").json()["items"] if i["person"] == "Thomas Roux"
    )
    assert (
        julie.post(f"/api/time/approvals/{item['id']}", json={"decision": "approve"}).status_code
        == 200
    )
    assert (
        julie.post(f"/api/time/approvals/{item['id']}", json={"decision": "approve"}).status_code
        == 409
    )
    assert thomas.put("/api/time", json={**body, "half_days": 0}).status_code == 409


def test_prefill_follows_assignments():
    assert [planned_half_days(p) for p in (100, 80, 75, 50, 25, 20, 0)] == [2, 2, 2, 1, 1, 0, 0]


def test_prefill_never_overwrites(as_user):
    thomas = as_user("Thomas Roux")
    day = last_weekday()
    before = thomas.get(f"/api/me/time?start={day}").json()
    out = thomas.post("/api/me/time/prefill", json={"start": day.isoformat()})
    assert out.status_code == 200
    after = thomas.get(f"/api/me/time?start={day}").json()
    for d, total in after["totals"].items():
        assert total <= 2 and total >= before["totals"].get(d, 0)
    # Rejouer ne double rien
    again = thomas.post("/api/me/time/prefill", json={"start": day.isoformat()}).json()
    assert again["filled"] == 0


def test_monday_reminder_once_per_person_and_preference(as_user, db, settings):
    julie, thomas = _people(as_user)
    _validation_on(julie)
    _, task = m365_task(thomas, "Retour d'expérience")
    monday = date.today() - timedelta(days=date.today().weekday())
    worked = monday - timedelta(days=5)  # mercredi de la semaine passée
    if worked < date.today() - timedelta(days=60):
        return
    thomas.put("/api/time", json={"task_id": task["id"], "day": worked.isoformat(), "half_days": 2})
    with db() as s:
        assert monday_reminders(s, settings, monday - timedelta(days=1)) == 0  # un dimanche
        made = monday_reminders(s, settings, monday)
        again = monday_reminders(s, settings, monday)
        s.commit()
        assert made >= 1 and again == 0
        uid = s.scalar(select(User.id).where(User.name == "Thomas Roux"))
        sent = s.scalars(
            select(Notification).where(
                Notification.user_id == uid, Notification.kind == "monday-summary"
            )
        ).all()
        assert len(sent) == 1 and "Retour" not in (sent[0].body or "")
    # Coupé dans les préférences : plus de rappel
    assert (
        thomas.put("/api/notifications/preferences", json={"notify_timesheet": False}).json()[
            "notify_timesheet"
        ]
        is False
    )


def test_validated_time_stays_anonymised_after_erasure(as_user, db):
    julie, thomas = _people(as_user)
    _validation_on(julie)
    _, task = m365_task(thomas, "Retour d'expérience")
    day = last_weekday()
    thomas.put("/api/time", json={"task_id": task["id"], "day": day.isoformat(), "half_days": 2})
    thomas.post("/api/me/time/submit", json={"start": day.isoformat()})
    item = next(
        i for i in julie.get("/api/time/approvals").json()["items"] if i["person"] == "Thomas Roux"
    )
    julie.post(f"/api/time/approvals/{item['id']}", json={"decision": "approve"})
    config = {"columns": ["name"], "filters": {}}
    made = thomas.post("/api/views", json={"name": "Mes projets à moi", "config": config}).json()
    view = next(v for v in made["views"] if v["name"] == "Mes projets à moi")
    sophie = _person(as_user, "Sophie Garnier")
    member = next(
        p for p in sophie.get("/api/admin/people").json() if p["user"]["name"] == "Thomas Roux"
    )
    url = f"/api/admin/people/{member['membership_id']}/erase"
    assert sophie.post(url, json={"confirm_name": "Thomas Roux"}).status_code == 200
    with db() as s:
        kept = s.get(TimesheetWeek, __import__("uuid").UUID(item["id"]))
        assert kept is not None and kept.user_id is None and kept.status == "approved"
        assert kept.person_name != "Thomas Roux"
        assert s.get(SavedView, __import__("uuid").UUID(view["id"])) is None


# --- Compétences ---


@needs_pro
def test_skills_list_starter_person_task_and_capacity(as_user):
    julie, thomas = _people(as_user)
    sophie = _person(as_user, "Sophie Garnier")
    preview = sophie.get("/api/skills/starter?sector=public").json()
    assert preview["sector"] == "public"
    assert "Informatique" in [d["domain"] for d in preview["domains"]]
    loaded = sophie.post(
        "/api/skills/starter", json={"sector": "public", "domains": ["Informatique"]}
    )
    assert loaded.status_code == 200
    skills = loaded.json()["skills"]
    # La démo en a déjà dans d'autres domaines (0.4.3) : la liste chargée s'y ajoute
    assert any(s["domain"] == "Informatique" for s in skills)
    # Recharger ne double rien
    again = sophie.post(
        "/api/skills/starter", json={"sector": "public", "domains": ["Informatique"]}
    )
    assert len(again.json()["skills"]) == len(skills)
    assert sophie.post("/api/skills", json={"name": skills[0]["name"]}).status_code == 409
    added = sophie.post("/api/skills", json={"name": "Archivage", "domain": "Juridique et marchés"})
    assert added.status_code == 201
    # Tout membre lit la liste pour choisir ; ne la tient pas
    assert thomas.get("/api/skills").json()["can_manage"] is False
    # Une compétence de la liste chargée que personne n'a encore (la démo en tient déjà)
    skill = next(s for s in skills if s["domain"] == "Informatique" and s["people"] == 0)
    # Compétences d'une personne : elle-même
    me = thomas.get("/api/auth/me").json()["user"]["id"]
    put = thomas.put(
        f"/api/people/{me}/skills", json={"items": [{"skill_id": skill["id"], "level": 3}]}
    )
    assert put.status_code == 200 and put.json()["items"][0]["level"] == 3
    # Compétence demandée par une tâche (chef de projet)
    m365, task = m365_task(julie, "Retour d'expérience")
    change = {
        "updates": [{"id": task["id"], "skill_id": skill["id"]}],
        "add_dependencies": [],
        "remove_dependencies": [],
    }
    assert julie.post(f"/api/projects/{m365}/plan", json=change).status_code == 200
    plan = julie.get(f"/api/projects/{m365}/plan").json()
    assert next(t for t in plan["tasks"] if t["id"] == task["id"])["skill_id"] == skill["id"]
    # Vue capacité et besoin : par domaine puis compétence, jamais nominative
    view = sophie.get("/api/skills/capacity").json()
    assert len(view["months"]) == 6 and view["tasks_with_skill"] >= 1
    informatique = next(d for d in view["domains"] if d["domain"] == "Informatique")
    row = next(s for s in informatique["skills"] if s["skill_id"] == skill["id"])
    # Une seule personne : sa capacité ne paraît pas seule, elle compte au domaine (0.5.0)
    assert row["people"] == 1 and row["capacity"] is None and "full" not in row
    assert "Thomas Roux" not in str(view)
    # Retirer une compétence la retire des tâches
    sophie.delete(f"/api/skills/{skill['id']}")
    plan = julie.get(f"/api/projects/{m365}/plan").json()
    assert next(t for t in plan["tasks"] if t["id"] == task["id"])["skill_id"] is None


# --- Import des absences ---

CSV = (
    "Courriel;Début;Fin;Motif;Identifiant\n"
    "thomas.roux@demo.setline.fr;01/12/2026;03/12/2026;Arrêt maladie;A-1\n"
    "inconnu@exemple.fr;01/12/2026;01/12/2026;Congé;A-2\n"
    "thomas.roux@demo.setline.fr;pas une date;;Congé;A-3\n"
)


def test_csv_reads_no_reason():
    rows = parse_csv(CSV)
    assert [r.external_id for r in rows] == ["A-1", "A-2", "A-3"]
    assert "maladie" not in repr(rows).lower() and rows[2].error


def test_ical_reads_dates_uid_and_attendee_only():
    ics = (
        "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:x-1\r\nSUMMARY:Maladie\r\n"
        "DTSTART;VALUE=DATE:20261207\r\nDTEND;VALUE=DATE:20261209\r\n"
        "ATTENDEE;CN=Thomas:mailto:Thomas.Roux@demo.setline.fr\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
    )
    [row] = parse_ical(ics)
    assert (row.start, row.end) == (date(2026, 12, 7), date(2026, 12, 8))
    assert row.email == "thomas.roux@demo.setline.fr" and row.external_id == "x-1"
    assert "maladie" not in repr(row).lower()


def test_absence_import_preview_then_apply_then_same(as_user, db):
    sophie = as_user("Sophie Garnier")
    body = {"format": "csv", "content": CSV}
    preview = sophie.post("/api/absences/import/preview", json=body).json()
    assert [r["status"] for r in preview["rows"]] == ["new", "unknown", "invalid"]
    assert not preview["applied"] and "Motif" not in str(preview) and "maladie" not in str(preview)
    with db() as s:
        assert s.scalar(select(Absence).where(Absence.source == "csv")) is None
    done = sophie.post("/api/absences/import", json=body).json()
    assert done["added"] == 1 and done["skipped"] == 2
    again = sophie.post("/api/absences/import", json=body).json()
    assert again["added"] == 0 and again["rows"][0]["status"] == "same"
    with db() as s:
        imported = s.scalars(select(Absence).where(Absence.source == "csv")).all()
        assert len(imported) == 1


# --- Vues ---


def test_views_personal_shared_copy_and_export(as_user):
    julie, thomas = _people(as_user)
    sophie = _person(as_user, "Sophie Garnier")
    config = {
        "columns": ["rank", "name", "status"],
        "sort": {"key": "name", "dir": "asc"},
        "filters": {},
    }
    mine = thomas.post("/api/views", json={"name": "Les miens", "config": config})
    assert mine.status_code == 201
    assert (
        thomas.post(
            "/api/views", json={"name": "Pour tous", "config": config, "shared": True}
        ).status_code
        == 403
    )
    shared = sophie.post("/api/views", json={"name": "Comité", "config": config, "shared": True})
    assert shared.status_code == 201
    seen = thomas.get("/api/views").json()["views"]
    assert {v["name"] for v in seen} == {"Les miens", "Comité"}
    comite = next(v for v in seen if v["name"] == "Comité")
    assert not comite["editable"] and comite["created_by"] == "Sophie Garnier"
    assert thomas.patch(f"/api/views/{comite['id']}", json={"name": "x"}).status_code == 403
    copied = thomas.post(f"/api/views/{comite['id']}/copy").json()["views"]
    assert any(v["name"] == "Comité (copie)" and v["editable"] for v in copied)
    # Une vue personnelle est introuvable pour les autres
    perso = next(v for v in seen if v["name"] == "Les miens")
    assert julie.patch(f"/api/views/{perso['id']}", json={"name": "x"}).status_code == 404
    assert {v["name"] for v in julie.get("/api/views").json()["views"]} == {"Comité"}
    sheet = thomas.post(
        "/api/views/export",
        json={
            "title": "Les miens",
            "columns": ["Projet", "Statut"],
            "rows": [["=1+1", "En cours"]],
        },
    )
    assert sheet.status_code == 200 and sheet.content[:2] == b"PK"


# --- Modules coupés par défaut, simple sans les options ---


def test_new_modules_are_off_outside_portefeuille(db):
    assert DEFAULT_OFF <= PRESETS["equipe"] and DEFAULT_OFF <= PRESETS["structure"]
    assert not DEFAULT_OFF & PRESETS["portefeuille"]

    class T:
        def __init__(self, hidden, shown=None):
            self.hidden_modules, self.shown_modules, self.size = hidden, shown, None

    # Organisation antérieure en taille Structure : rien de nouveau ne paraît
    structure = sorted(PRESETS["structure"] - DEFAULT_OFF)
    assert DEFAULT_OFF <= hidden_of(T(structure))
    # Montré par l'administration : il paraît
    assert "skills" not in hidden_of(T(structure, ["skills"])) - SOCLE_OFF
    # Portefeuille : proposés d'emblée (au socle seul, sauf les fonctions Pro)
    assert not (DEFAULT_OFF - SOCLE_OFF) & hidden_of(T([]))


def test_dashboard_accepts_the_new_cards(as_user):
    thomas = as_user("Thomas Roux")
    out = thomas.put("/api/dashboard/layout", json={"order": ["my_load", "my_week"], "hidden": []})
    assert out.status_code == 200, out.text
    assert out.json()["order"][:1] == ["my_load"]


def test_project_exposes_time_validation(as_user):
    julie = as_user("Julie Bernard")
    m365 = _validation_on(julie)
    assert named(julie, M365)["time_validation"] is True
    assert julie.get(f"/api/projects/{m365}").json().get("time_validation", True) is True
    _ = Project


# --- Flux iCal des absences (relu chaque nuit) ---

FEED = (
    "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:flux-1\r\nSUMMARY:Arrêt maladie\r\n"
    "DTSTART;VALUE=DATE:20261214\r\nDTEND;VALUE=DATE:20261216\r\n"
    "ATTENDEE:mailto:thomas.roux@demo.setline.fr\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
)


@needs_pro
def test_absence_feed_refuses_internal_addresses(as_user, settings):
    """SSRF : métadonnées du nuage toujours refusées ; réseau interne refusé quand le serveur
    héberge plusieurs organisations ; adresse publique en HTTPS acceptée."""
    settings.secret_key = "cle-de-test"
    sophie = as_user("Sophie Garnier")
    put = lambda url: sophie.put("/api/absences/feed", json={"url": url})  # noqa: E731
    assert put("http://169.254.169.254/latest/meta-data").status_code == 422
    assert put("file:///etc/passwd").status_code == 422
    assert put("http://93.184.216.34/absences.ics").status_code == 422  # HTTPS hors réseau interne
    settings.outbound_allow_private = False
    try:
        assert put("http://10.0.0.5/absences.ics").status_code == 422
    finally:
        settings.outbound_allow_private = True
    ok = put("https://93.184.216.34/absences.ics")
    assert ok.status_code == 200 and ok.json()["url"] == "https://93.184.216.34/…"
    with_token = put("https://93.184.216.34/absences.ics?token=secret")
    assert "secret" not in with_token.text


@needs_pro
def test_absence_feed_read_now_and_at_night_without_reason(as_user, db, settings, monkeypatch):
    from app.core.nightly import run as nightly
    from app.core.outbound import Fetched, Forbidden
    from app.pro import absence_feed

    calls = []
    settings.secret_key = "cle-de-test"

    def fake_fetch(settings_, url, **kw):
        calls.append((url, kw["timeout"], kw["max_bytes"]))
        return Fetched(200, FEED.encode(), {})

    monkeypatch.setattr(absence_feed, "fetch", fake_fetch)
    sophie = as_user("Sophie Garnier")
    assert sophie.post("/api/absences/feed/read").status_code == 422  # aucun flux enregistré
    sophie.put("/api/absences/feed", json={"url": "https://93.184.216.34/absences.ics"})
    done = sophie.post("/api/absences/feed/read")
    assert done.status_code == 200 and done.json()["added"] == 1
    assert calls[0][1:] == (absence_feed.TIMEOUT, absence_feed.MAX_BYTES)
    state = sophie.get("/api/absences/feed").json()
    assert state["read_at"] and state["status"].startswith("1 ajoutées")
    with db() as s:
        assert nightly(s, settings, date(2026, 12, 1))["absence_feeds"] == 1
        s.commit()
        rows = s.scalars(select(Absence).where(Absence.source == "feed")).all()
        assert len(rows) == 1 and "maladie" not in repr(vars(rows[0])).lower()

    def too_big(*a, **kw):
        raise Forbidden("Réponse trop volumineuse")

    monkeypatch.setattr(absence_feed, "fetch", too_big)
    failed = sophie.post("/api/absences/feed/read")
    assert failed.status_code == 422 and "volumineuse" in failed.json()["detail"]
    with db() as s:  # une nuit en échec n'arrête pas la veille
        assert nightly(s, settings, date(2026, 12, 2))["absence_feeds"] == 0
    assert sophie.put("/api/absences/feed", json={"url": ""}).json()["url"] is None


@needs_pro
def test_absence_feed_night_isolates_each_organisation(as_user, db, settings, monkeypatch):
    """Une organisation dont la lecture casse (erreur imprévue) n'empêche pas les autres."""
    from app.core.crypto import encrypt
    from app.core.nightly import run as nightly
    from app.core.outbound import Fetched
    from app.pro import absence_feed

    settings.secret_key = "cle-de-test"

    def fetch(settings_, url, **kw):
        if "casse" in url:
            raise RuntimeError("imprévu")
        return Fetched(200, FEED.encode(), {})

    monkeypatch.setattr(absence_feed, "fetch", fetch)
    sophie = as_user("Sophie Garnier")
    assert (
        sophie.put("/api/absences/feed", json={"url": "https://93.184.216.34/a.ics"}).status_code
        == 200
    )
    with db() as s:
        other = Tenant(name="Autre organisation (flux)")
        other.absence_feed_url_enc = encrypt(settings, "https://93.184.216.34/casse.ics")
        s.add(other)
        s.commit()
        try:
            assert nightly(s, settings, date(2026, 12, 1))["absence_feeds"] == 1
            s.commit()
            s.refresh(other)
            assert other.absence_feed_status == "Lecture impossible"
            assert s.scalars(select(Absence).where(Absence.source == "feed")).all()
        finally:
            s.delete(other)
            s.commit()
