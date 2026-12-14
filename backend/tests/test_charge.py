"""Charge par personne, affectation en %, calendrier par personne (0.4.2).

Plan `docs/plan-0.4.2.md`, décisions du propriétaire du 26/11 : la charge nominative est vue par
la personne, son responsable d'équipe, le PMO et le chef de projet pour ses seuls projets ; un
projet que le lecteur ne voit pas compte dans « Autres engagements », sans nom.
"""

from __future__ import annotations

import importlib.util
import json
from datetime import date
from pathlib import Path

from sqlalchemy import func, select, text

from app.models import Task, TaskAssignment
from app.planning.assignments import parse_owner
from app.resources.weekly import capacity_weeks, load_weeks, verdict
from app.resources.workload import Away, Work

MONDAY = date(2026, 11, 30)


def _flat(projects):
    return [x for p in projects for x in [p, *_flat(p.get("children") or [])]]


def _project(c, name):
    return next(p for p in _flat(c.get("/api/projects").json()) if p["name"] == name)


def _open_task(c, project_id):
    plan = c.get(f"/api/projects/{project_id}/plan").json()
    return next(t for t in plan["tasks"] if t["kind"] == "task" and t["progress"] < 100)


def _person(c, name):
    return next(p for p in c.get("/api/load/people").json()["people"] if p["name"] == name)


# --- Module pur ---


def test_weekly_load_follows_the_share_of_each_person():
    # 10 j/h sur deux semaines pleines, à 50 % : 2,5 j par semaine
    work = Work(MONDAY, date(2026, 12, 11), 0, 10.0, share=0.5)
    assert load_weeks([work], MONDAY, MONDAY, 3) == [2.5, 2.5, 0.0]
    # Une tâche en retard s'étale sur les deux semaines qui viennent
    late = Work(date(2026, 11, 2), date(2026, 11, 13), 50, 8.0)
    assert load_weeks([late], MONDAY, MONDAY, 3) == [2.0, 2.0, 0.0]


def test_weekly_capacity_part_time_days_and_absence():
    # Semaine du 30 novembre 2026 : cinq jours ouvrés
    assert capacity_weeks([], MONDAY, MONDAY, 1, 100, 0) == [5.0]
    # Du lundi au jeudi, à 80 % : 4 × 0,8
    assert capacity_weeks([], MONDAY, MONDAY, 1, 80, 0, "1234") == [3.2]
    away = [Away(date(2026, 12, 1), date(2026, 12, 2))]
    assert capacity_weeks(away, MONDAY, MONDAY, 1, 100, 0) == [3.0]
    # Un vendredi absent ne compte pas pour qui ne travaille pas le vendredi
    friday = [Away(date(2026, 12, 4), date(2026, 12, 4))]
    assert capacity_weeks(friday, MONDAY, MONDAY, 1, 100, 0, "1234") == [4.0]
    # Réserve de l'activité courante
    assert capacity_weeks([], MONDAY, MONDAY, 1, 100, 30) == [3.5]


def test_verdict_counts_weeks_over_the_threshold():
    v = verdict([6.0, 4.0, 2.0], [5.0, 5.0, 0.0], 100)
    # 120 % la première semaine ; la troisième, sans capacité mais chargée, est surchargée
    assert v.peak_pct == 120 and v.over_weeks == 2
    assert verdict([6.0], [5.0], 150).over_weeks == 0


def test_parse_owner_reads_imported_shares():
    assert parse_owner("Alice Martin (50 %), Bob") == [("Alice Martin", 50), ("Bob", 100)]
    assert parse_owner("Thomas Roux 30 %") == [("Thomas Roux", 30)]
    assert parse_owner(None) == []


# --- Migration ---


def test_migration_copies_each_assignee_at_full_share(db):
    """Lot 1 : chaque tâche qui a une personne reçoit une affectation à 100 % ; rien n'est
    supprimé ni modifié, `assignee_id` reste le responsable."""
    path = next(Path(__file__).parents[1].glob("migrations/versions/e4b6d8f0a2c3_*.py"))
    spec = importlib.util.spec_from_file_location("migration_042", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with db() as s:
        before = s.scalar(
            select(func.count()).select_from(Task).where(Task.assignee_id.is_not(None))
        )
        assert before > 0
        s.execute(
            text(module.COPY.format(uuid="lower(hex(randomblob(16)))", now="CURRENT_TIMESTAMP"))
        )
        s.commit()
        rows = s.scalars(select(TaskAssignment)).all()
        assert len(rows) == before
        assert {r.allocation_pct for r in rows} == {100}
        tasks = {t.id: t for t in s.scalars(select(Task))}
        assert all(tasks[r.task_id].assignee_id == r.user_id for r in rows)
        assert (
            s.scalar(select(func.count()).select_from(Task).where(Task.assignee_id.is_not(None)))
            == before
        )


# --- Droits par profil ---


def test_person_load_by_profile(as_user):
    """La personne, son responsable d'équipe, le PMO ; prestataire et invité n'y ont pas accès."""
    sophie = as_user("Sophie Garnier").get("/api/load/people").json()
    names = {p["name"] for p in sophie["people"]}
    assert sophie["scope"] == "all" and sophie["threshold"] == 100
    assert {"Thomas Roux", "Julie Bernard", "Nadia Haddad"} <= names
    assert all(len(p["weeks"]) == 12 for p in sophie["people"])
    # Les surcharges d'abord
    overs = [p["over_weeks"] for p in sophie["people"]]
    assert overs == sorted(overs, reverse=True)
    aurelie = {
        p["name"] for p in as_user("Aurélie Martin").get("/api/load/people").json()["people"]
    }
    assert "Thomas Roux" in aurelie and "Nadia Haddad" not in aurelie
    thomas = as_user("Thomas Roux").get("/api/load/people").json()
    assert [p["name"] for p in thomas["people"]] == ["Thomas Roux"] and thomas["scope"] == "mine"
    helene = as_user("Hélène Vidal").get("/api/load/people").json()
    assert [p["name"] for p in helene["people"]] == ["Hélène Vidal"]
    for name in ("Paul Mercier", "Karim Benali"):
        c = as_user(name)
        assert c.get("/api/load/people").status_code == 403, name
        assert c.get("/api/load/me").status_code == 403, name
        assert c.get("/api/load/teams").status_code == 403, name
    me = as_user("Nadia Haddad").get("/api/load/me?weeks=4").json()
    assert me["name"] == "Nadia Haddad" and len(me["weeks"]) == 4
    assert as_user("Nadia Haddad").get("/api/load/me?weeks=60").status_code == 422


def test_person_detail_hides_what_the_reader_does_not_see(as_user):
    """Le chef de projet voit les personnes de ses projets, ses seuls projets nommés ; le reste
    est compté dans « Autres engagements », sans nom, et le total reste juste."""
    admin = as_user("Sophie Garnier")
    thomas_id = _person(admin, "Thomas Roux")["user_id"]
    julie_id = _person(admin, "Julie Bernard")["user_id"]
    nadia_id = _person(admin, "Nadia Haddad")["user_id"]
    messagerie = _project(admin, "Messagerie et agendas")["id"]
    task = _open_task(admin, messagerie)
    changes = {
        "updates": [
            {
                "id": task["id"],
                "assignments": [
                    {"user_id": thomas_id, "allocation_pct": 50},
                    {"user_id": julie_id, "allocation_pct": 50},
                ],
            }
        ],
        "add_dependencies": [],
        "remove_dependencies": [],
    }
    saved = admin.post(f"/api/projects/{messagerie}/plan", json=changes)
    assert saved.status_code == 200, saved.text
    shown = next(t for t in saved.json()["tasks"] if t["id"] == task["id"])
    assert {a["user_id"] for a in shown["assignments"]} == {thomas_id, julie_id}
    assert shown["assignee_id"] in (thomas_id, julie_id)

    own = as_user("Thomas Roux").get(f"/api/load/people/{thomas_id}").json()
    julie = as_user("Julie Bernard")
    seen = julie.get(f"/api/load/people/{thomas_id}")
    assert seen.status_code == 200, seen.text
    detail = seen.json()
    named = {p["name"] for p in detail["projects"] if p["project_id"]}
    assert "Messagerie et agendas" in named
    assert named <= {"Messagerie et agendas", "Portail citoyen"}
    others = [p for p in own["projects"] if p["name"] not in named]
    if others:
        assert any(
            p["project_id"] is None and p["name"] == "Autres engagements"
            for p in detail["projects"]
        )
        text = json.dumps(detail, ensure_ascii=False)
        for p in others:
            if p["project_id"]:
                assert p["name"] not in text
    # Même total, quel que soit le lecteur
    assert [w["load"] for w in detail["weeks"]] == [w["load"] for w in own["weeks"]]
    assert not detail["can_set_calendar"]
    # Une personne hors de ses équipes et de ses projets : introuvable
    assert julie.get(f"/api/load/people/{nadia_id}").status_code == 404
    assert as_user("Thomas Roux").get(f"/api/load/people/{nadia_id}").status_code == 404


def test_assignments_are_set_by_the_project_manager_only(as_user):
    admin = as_user("Sophie Garnier")
    thomas_id = _person(admin, "Thomas Roux")["user_id"]
    print(sorted(p["name"] for p in admin.get("/api/load/people").json()["people"]))
    nadia_id = _person(admin, "Nadia Haddad")["user_id"]
    messagerie = _project(admin, "Messagerie et agendas")["id"]
    task = _open_task(admin, messagerie)
    body = {
        "updates": [
            {"id": task["id"], "assignments": [{"user_id": thomas_id, "allocation_pct": 40}]}
        ],
        "add_dependencies": [],
        "remove_dependencies": [],
    }
    for name in ("Thomas Roux", "Hélène Vidal", "Nadia Haddad"):
        r = as_user(name).post(f"/api/projects/{messagerie}/plan", json=body)
        assert r.status_code in (403, 404), name
    julie = as_user("Julie Bernard")
    assert julie.post(f"/api/projects/{messagerie}/plan", json=body).status_code == 200
    # Pas de pas de 5 %, ou une personne deux fois : refusé
    bad = json.loads(json.dumps(body))
    bad["updates"][0]["assignments"][0]["allocation_pct"] = 33
    assert julie.post(f"/api/projects/{messagerie}/plan", json=bad).status_code == 422
    twice = json.loads(json.dumps(body))
    twice["updates"][0]["assignments"] *= 2
    assert julie.post(f"/api/projects/{messagerie}/plan", json=twice).status_code == 422
    # La personne de la tâche change : l'affectation suit, avec sa part
    moved = {
        "updates": [{"id": task["id"], "assignee_id": nadia_id}],
        "add_dependencies": [],
        "remove_dependencies": [],
    }
    assert julie.post(f"/api/projects/{messagerie}/plan", json=moved).status_code == 200
    plan = julie.get(f"/api/projects/{messagerie}/plan").json()
    shown = next(t for t in plan["tasks"] if t["id"] == task["id"])
    # Une seule personne : affichée comme avant, sans pourcentage
    assert shown["assignee_id"] == nadia_id and shown["assignments"] == []


def test_alert_threshold_is_set_by_the_administration(as_user):
    assert (
        as_user("Thomas Roux")
        .put("/api/admin/load-alert", json={"load_alert_pct": 120})
        .status_code
        == 403
    )
    assert as_user("Marc Lefèvre").get("/api/admin/load-alert").status_code == 403
    admin = as_user("Sophie Garnier")
    assert admin.get("/api/admin/load-alert").json() == {"load_alert_pct": 100}
    assert admin.put("/api/admin/load-alert", json={"load_alert_pct": 40}).status_code == 422
    assert admin.put("/api/admin/load-alert", json={"load_alert_pct": 120}).status_code == 200
    assert admin.get("/api/load/people").json()["threshold"] == 120


def test_three_figures_by_team_never_by_person(as_user):
    admin = as_user("Sophie Garnier").get("/api/load/teams").json()
    assert admin and all(len(t["months"]) == 6 for t in admin)
    month = admin[0]["months"][0]
    assert {"requested", "arbitrated", "assigned", "capacity"} <= set(month)
    thomas = [t["name"] for t in as_user("Thomas Roux").get("/api/load/teams").json()]
    assert thomas == ["Infrastructure"]
    # Moins de trois membres : le chiffre affecté reconnaîtrait la personne
    for team in admin:
        members = len(as_user("Sophie Garnier").get(f"/api/teams/{team['id']}").json()["members"])
        if members < 3:
            assert all(m["assigned"] is None for m in team["months"]), team["name"]


def test_my_monthly_plan_follows_the_share(as_user):
    """Le plan mensuel (Mon travail, fiche d'équipe) compte la part de chaque affectation."""
    admin = as_user("Sophie Garnier")
    julie_id = _person(admin, "Julie Bernard")["user_id"]
    messagerie = _project(admin, "Messagerie et agendas")["id"]
    task = _open_task(admin, messagerie)

    thomas_id = _person(admin, "Thomas Roux")["user_id"]

    def assign(*people):
        body = {
            "updates": [
                {
                    "id": task["id"],
                    "effort": 20,
                    "assignments": [{"user_id": u, "allocation_pct": p} for u, p in people],
                }
            ],
            "add_dependencies": [],
            "remove_dependencies": [],
        }
        assert admin.post(f"/api/projects/{messagerie}/plan", json=body).status_code == 200
        return sum(m["load"] for m in as_user("Julie Bernard").get("/api/me/load").json()["months"])

    # Seule, elle porte tout l'effort ; à deux, l'effort se partage au prorata (unités de MS
    # Project) : deux personnes à 100 % ne le comptent pas deux fois
    full = assign((julie_id, 100))
    shared = assign((julie_id, 100), (thomas_id, 100))
    assert full > shared > 0
    assert abs(assign((julie_id, 50), (thomas_id, 50)) - shared) < 0.2
    # Retirer l'une des deux : la personne restante repasse à 100 %, rien ne reste caché
    assert assign((julie_id, 50)) == full
    plan = admin.get(f"/api/projects/{messagerie}/plan").json()
    assert next(t for t in plan["tasks"] if t["id"] == task["id"])["assignments"] == []


def test_a_story_owned_weighs_on_the_weekly_load(as_user, db):
    """Vérification par profils 0.4.2 (N°1) : la charge par semaine compte, comme le plan mensuel,
    une story de sprint portée par la personne et non découpée."""
    from sqlalchemy import select

    from app.models import Project, ProjectStatus, Sprint, SprintStatus, Story, User

    def total():
        weeks = as_user("Thomas Roux").get("/api/load/me?weeks=26").json()["weeks"]
        return sum(w["load"] for w in weeks)

    before = total()
    with db() as s:
        thomas = s.scalar(select(User).where(User.name == "Thomas Roux"))
        sprint = s.scalars(
            select(Sprint)
            .join(Project, Project.id == Sprint.project_id)
            .where(
                Project.status == ProjectStatus.active,
                Sprint.status.in_([SprintStatus.active, SprintStatus.planned]),
                Sprint.end_date >= date.today(),
            )
        ).first()
        assert sprint is not None
        s.add(
            Story(
                tenant_id=sprint.tenant_id,
                project_id=sprint.project_id,
                sprint_id=sprint.id,
                title="Story de Thomas",
                owner_id=thomas.id,
            )
        )
        s.commit()
    assert total() > before


def test_an_import_naming_one_person_keeps_her_at_full_time():
    """Revue 0.4.2 : « Alice (50 %) » seule ne crée pas une affectation cachée à 50 % ; deux
    personnes nommées gardent chacune leur part."""
    import uuid

    from app.models import Task
    from app.planning.assignments import assign_imported

    class Added(list):
        def add(self, row):
            self.append(row)

    alice, bob = uuid.uuid4(), uuid.uuid4()
    people = {"alice": alice, "bob": bob}
    alone = Task(id=uuid.uuid4(), tenant_id=uuid.uuid4(), owner="Alice (50 %)")
    pair = Task(id=uuid.uuid4(), tenant_id=alone.tenant_id, owner="Alice (50 %), Bob 50 %")
    rows = Added()
    assert assign_imported(rows, [alone, pair], people, str.lower) == 1
    assert {(r.task_id, r.user_id, r.allocation_pct) for r in rows} == {
        (pair.id, alice, 50),
        (pair.id, bob, 50),
    }
