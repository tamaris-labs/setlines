"""Droits de la reprise par fichier (0.6.3, lot 1), profil par profil.

Le backlog d'un projet agile se reprend par qui peut le modifier ; un projet invisible est
« introuvable » ; lecteur, contributeur, invité et prestataire n'écrivent rien. Le planning
importé à blanc suit les mêmes droits que l'import.
"""

import io
import json
import uuid
from datetime import date, timedelta

from conftest import link_login
from sqlalchemy import func, select
from test_rights import named

from app.models import Story

CSV = "Summary,Issue Type,Status\nPremière story,Story,To Do\nDeuxième story,Bug,To Do\n"
PLAN = "Nom;Début;Fin\nTâche A;04/01/2027;08/01/2027\nTâche B;11/01/2027;15/01/2027\n"


def backlog(client, pid, route="", **data):
    return client.post(
        f"/api/projects/{pid}/backlog/import{route}",
        files={"file": ("backlog.csv", io.BytesIO(CSV.encode()))},
        data=data,
    )


def stories(db, pid):
    with db() as s:
        return s.scalar(
            select(func.count()).select_from(Story).where(Story.project_id == uuid.UUID(str(pid)))
        )


def test_backlog_import_by_profile(as_user, db):
    """Chaque profil sur le projet agile « Portail citoyen » : seuls ceux qui le modifient
    reprennent un backlog ; les autres ne le voient pas ou n'y écrivent rien."""
    pid = named(as_user("Julie Bernard"), "Portail citoyen")["id"]
    expected = {
        "Sophie Garnier": 201,  # administratrice
        "Julie Bernard": 201,  # cheffe du projet
        "Thomas Roux": (403, 404),  # contributeur : il fait avancer, il n'organise pas
        "Nadia Haddad": (403, 404),  # lectrice
        "Marc Lefèvre": (403, 404),
        "Paul Mercier": (403, 404),  # invité d'un autre projet
        "Karim Benali": (403, 404),  # prestataire d'un autre projet
    }
    for name, code in expected.items():
        person = as_user(name)
        before = stories(db, pid)
        shown = backlog(person, pid, "/preview")
        written = backlog(person, pid)
        if code == 201:
            assert shown.status_code == 200, (name, shown.text)
            assert written.status_code == 201, (name, written.text)
            assert (
                stories(db, pid) >= before
            )  # le second profil reprend les mêmes titres : doublons
        else:
            assert shown.status_code in code and written.status_code in code, name
            assert stories(db, pid) == before, name


def test_a_reader_and_a_contributor_who_see_the_project_are_refused(as_user, db):
    """Thomas et Nadia lisent « Messagerie et agendas » : ils voient le projet, sans pouvoir le
    modifier (403, pas 404) ; le prestataire de ce projet est refusé lui aussi."""
    m365 = named(as_user("Julie Bernard"), "Messagerie et agendas")["id"]
    before = stories(db, m365)
    for name in ("Thomas Roux", "Nadia Haddad", "Karim Benali"):
        person = as_user(name)
        for route in ("/preview", ""):
            assert backlog(person, m365, route).status_code == 403, (name, route)
    assert stories(db, m365) == before


def test_a_guest_and_a_vendor_with_a_manager_role_are_refused(as_user, db):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Portail citoyen")["id"]
    for kind in ("guest", "vendor"):
        body = {
            "email": f"{kind}-reprise@example.org",
            "name": f"Externe {kind}",
            "company_name": "Azur Conseil",
            "account_type": kind,
            "role": "manager",
            "expires_on": (date.today() + timedelta(days=30)).isoformat(),
            "task_ids": [],
        }
        sent = julie.post(f"/api/projects/{pid}/invite", json=body)
        assert sent.status_code == 201, sent.text
        external = link_login(sent.json()["link"])
        before = stories(db, pid)
        for route in ("/preview", ""):
            got = backlog(external, pid, route)
            assert got.status_code == 403, (kind, route, got.status_code)
        assert backlog(external, pid, "", dry_run="true").status_code == 403, kind
        assert stories(db, pid) == before


def test_dry_run_planning_import_follows_the_import_rights(as_user, client):
    """Le rapport à blanc d'un planning demande les mêmes droits que l'import."""
    projects = {p["name"]: p for p in client.get("/api/projects").json()}
    portfolio = projects["Plan mercredi"]["portfolio"]["id"]
    target = {"project": {"name": "Essai à blanc", "portfolio_id": portfolio}}
    mapping = {"name": 0, "start": 1, "end": 2}

    def run(person, **extra):
        return person.post(
            "/api/import",
            files={"file": ("p.csv", io.BytesIO(PLAN.encode()))},
            data={"mapping": json.dumps(mapping), "target": json.dumps(target), **extra},
        )

    names_before = {p["name"] for p in client.get("/api/projects").json()}
    blank = run(client, dry_run="true")
    assert blank.status_code == 200, blank.text
    assert blank.json()["dry_run"] is True and blank.json()["project_id"] is None
    assert blank.json()["imported"] == 2
    assert {p["name"] for p in client.get("/api/projects").json()} == names_before
    real = run(client)
    assert real.status_code == 201 and real.json()["imported"] == blank.json()["imported"]
    for name in ("Nadia Haddad", "Karim Benali", "Paul Mercier"):
        assert run(as_user(name), dry_run="true").status_code == 403, name
