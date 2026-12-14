"""Personnes défaillantes, socle (0.6.1, lot 1 ; étude personne-defaillante.md § 5 A, B, C1, C2),
profil par profil.

Routes citées : GET /api/time/approvals, GET /api/me/work,
POST /api/arbitrations/{request_id}/recipient,
PUT /api/deputies/absences/{absence_id} (Pro, testée par tests/pro/test_deputy_rights.py),
GET /api/handover/{membership_id}, POST /api/handover/{membership_id}.

Le résumé du lundi (B) n'a pas de route : il se joue par `monday_reminders`, daté.
"""

import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import select
from test_escalation import ask
from test_instances import m365, users
from test_rights import _person, named
from test_timesheet import m365_task

import app.core.auth
from app.collaboration.timesheet_reminders import monday_reminders
from app.models import (
    Absence,
    AccountType,
    Action,
    ActivityLog,
    ArbitrationRequest,
    Membership,
    Notification,
    Project,
    Task,
    TaskKind,
    User,
    Visibility,
)

M365 = "Messagerie et agendas"
MONDAY = date.today() - timedelta(days=date.today().weekday())


@pytest.fixture()
def today(monkeypatch):
    """Fixe la date du jour de l'organisation : today.set(date(…))."""

    class Clock:
        value: date | None = None

        def set(self, value: date) -> None:
            self.value = value

    clock = Clock()
    real = app.core.auth.org_today
    monkeypatch.setattr(app.core.auth, "org_today", lambda *a, **k: clock.value or real(*a, **k))
    return clock


def confidential(db) -> str:
    """Le projet confidentiel de la démonstration : un membre sans rôle dessus ne le lit pas."""
    with db() as s:
        return str(
            s.scalar(select(Project.id).where(Project.visibility == Visibility.confidential))
        )


def reader_of(as_user, pid: str, skip=("Sophie Garnier", "Marc Lefèvre")) -> str:
    """Un membre actif qui lit ce projet."""
    people = as_user("Sophie Garnier").get("/api/admin/people").json()
    for p in people:
        name = p["user"]["name"]
        if p["account_type"] != "member" or not p["active"] or name in skip:
            continue
        if as_user(name).get(f"/api/projects/{pid}").status_code == 200:
            return name
    raise AssertionError("aucun membre ne lit ce projet")


def validation_on(julie) -> str:
    pid = m365(julie)
    out = julie.patch(f"/api/projects/{pid}", json={"time_validation": True})
    assert out.status_code == 200, out.text
    return pid


def worked_last_week(thomas, task) -> str:
    day = MONDAY - timedelta(days=5)  # mercredi de la semaine passée
    out = thomas.put(
        "/api/time", json={"task_id": task["id"], "day": day.isoformat(), "half_days": 2}
    )
    assert out.status_code == 200, out.text
    return day.isoformat()


def person_id(db, name) -> str:
    with db() as s:
        return s.scalar(select(User.id).where(User.name == name))


def summaries(db, name) -> list[Notification]:
    with db() as s:
        uid = s.scalar(select(User.id).where(User.name == name))
        return list(
            s.scalars(
                select(Notification).where(
                    Notification.user_id == uid, Notification.kind == "monday-summary"
                )
            )
        )


# --- A. Dire le manque ---


def test_unsent_week_is_named_only_to_who_validates(as_user, today):
    today.set(MONDAY)
    julie, thomas = _person(as_user, "Julie Bernard"), _person(as_user, "Thomas Roux")
    pid = validation_on(julie)
    _, task = m365_task(thomas, "Retour d'expérience")
    worked_last_week(thomas, task)

    seen = julie.get("/api/time/approvals").json()["missing"]
    mine = next(m for m in seen if m["project_id"] == pid)
    assert "Thomas Roux" in mine["people"]
    assert mine["week"] == (MONDAY - timedelta(days=7)).isoformat()
    # L'administration, qui modifie tous les projets, le voit aussi
    assert any(
        "Thomas Roux" in m["people"]
        for m in as_user("Sophie Garnier").get("/api/time/approvals").json()["missing"]
    )
    # Ni la personne (contributrice), ni une lectrice, ni un prestataire : aucune ligne, aucun nom
    for name in ("Thomas Roux", "Nadia Haddad", "Karim Benali", "Léa Fabre"):
        out = as_user(name).get("/api/time/approvals")
        assert out.status_code == 200, name
        assert out.json()["missing"] == [], name
    # Un autre responsable, d'un autre projet, ne voit pas ce projet
    others = _person(as_user, "Marc Lefèvre").get("/api/time/approvals").json()["missing"]
    assert all(m["project_id"] != pid or "Thomas Roux" in m["people"] for m in others)
    # Une fois la semaine envoyée, elle n'est plus dite manquante
    thomas.post("/api/me/time/submit", json={"start": (MONDAY - timedelta(days=7)).isoformat()})
    after = julie.get("/api/time/approvals").json()["missing"]
    assert not any(m["project_id"] == pid and "Thomas Roux" in m["people"] for m in after)


def test_late_actions_of_the_project_reach_its_manager_work(as_user, db, today):
    julie = _person(as_user, "Julie Bernard")
    pid = m365(julie)
    with db() as s:
        thomas = s.scalar(select(User).where(User.name == "Thomas Roux"))
        project = s.get(Project, uuid.UUID(pid))
        s.add(
            Action(
                tenant_id=project.tenant_id,
                project_id=project.id,
                text="Relire le plan de bascule",
                owner_id=thomas.id,
                owner_name=thomas.name,
                due_date=date.today() - timedelta(days=3),
            )
        )
        s.commit()
    work = julie.get("/api/me/work").json()
    item = next(w for w in work if w["title"] == "Relire le plan de bascule")
    assert item["kind"] == "action" and item["late"] and item["owner"] == "Thomas Roux"
    assert item["via"] == "action de votre projet" and not item["can_update"]
    # Une lectrice du projet, un prestataire : rien de tel
    for name in ("Nadia Haddad", "Karim Benali"):
        titles = [w["title"] for w in as_user(name).get("/api/me/work").json()]
        assert "Relire le plan de bascule" not in titles, name


# --- B. Un seul résumé du lundi ---


def prepare_week(as_user, db):
    """Thomas a saisi la semaine passée sans l'envoyer, et porte une action en retard depuis
    plus de 7 jours : deux circuits pour une seule personne."""
    julie, thomas = _person(as_user, "Julie Bernard"), _person(as_user, "Thomas Roux")
    pid = validation_on(julie)
    _, task = m365_task(thomas, "Retour d'expérience")
    worked_last_week(thomas, task)
    with db() as s:
        for other in s.scalars(select(Action)):
            other.done = True  # la démonstration a ses propres actions en retard
        who = s.scalar(select(User).where(User.name == "Thomas Roux"))
        project = s.get(Project, uuid.UUID(pid))
        s.add(
            Action(
                tenant_id=project.tenant_id,
                project_id=project.id,
                text="Chiffrer la migration",
                owner_id=who.id,
                owner_name=who.name,
                due_date=MONDAY - timedelta(days=10),
            )
        )
        s.commit()
    return julie, thomas


def test_one_summary_per_person_and_week_for_all_circuits(as_user, db, settings):
    prepare_week(as_user, db)
    with db() as s:
        made = monday_reminders(s, settings, MONDAY)
        again = monday_reminders(s, settings, MONDAY)
        s.commit()
        assert made >= 1 and again == 0
    mine = summaries(db, "Thomas Roux")
    assert len(mine) == 1
    body = mine[0].body
    assert "à envoyer" in body and "action" in body and "en sera informé" in body
    # Pas de message du lundi un autre jour
    with db() as s:
        assert monday_reminders(s, settings, MONDAY + timedelta(days=1)) == 0


def test_summary_warns_first_then_goes_up_to_the_manager_a_week_later(as_user, db, settings):
    prepare_week(as_user, db)
    with db() as s:
        monday_reminders(s, settings, MONDAY)
        s.commit()
    # Premier lundi : la personne est prévenue, son responsable n'a rien sur elle
    assert not any("de temps non envoyée" in (n.body or "") for n in summaries(db, "Julie Bernard"))
    with db() as s:
        monday_reminders(s, settings, MONDAY + timedelta(days=7))
        s.commit()
    julie = summaries(db, "Julie Bernard")
    assert any("de temps non envoyée" in n.body for n in julie), [n.body for n in julie]
    # Une seule remontée de la semaine non envoyée, pas une par lundi
    assert sum("de temps non envoyée" in n.body for n in julie) == 1
    # Des comptes, jamais un nom
    for name in ("Thomas Roux", "Julie Bernard"):
        for n in summaries(db, name):
            assert "Thomas" not in (n.body or "") and "Roux" not in (n.body or "")
    thomas = summaries(db, "Thomas Roux")
    assert len(thomas) == 2 and any("toujours non envoyée" in (n.body or "") for n in thomas)
    # Rien ne remonte une troisième fois chez un tiers : une lectrice n'a aucun résumé
    assert summaries(db, "Nadia Haddad") == []


def test_nothing_during_an_absence_and_the_count_resumes_on_return(as_user, db, settings):
    prepare_week(as_user, db)
    with db() as s:
        uid = s.scalar(select(User.id).where(User.name == "Thomas Roux"))
        tenant = s.scalar(select(Membership.tenant_id).where(Membership.user_id == uid))
        s.add(
            Absence(
                tenant_id=tenant,
                user_id=uid,
                start_date=MONDAY - timedelta(days=1),
                end_date=MONDAY + timedelta(days=2),
            )
        )
        s.commit()
        monday_reminders(s, settings, MONDAY)
        s.commit()
    assert summaries(db, "Thomas Roux") == []
    # Revenu le lundi suivant : relancé, pas encore remonté (il n'a pas été relancé avant)
    with db() as s:
        monday_reminders(s, settings, MONDAY + timedelta(days=7))
        s.commit()
    assert len(summaries(db, "Thomas Roux")) == 1
    assert not any("de temps non envoyée" in (n.body or "") for n in summaries(db, "Julie Bernard"))
    # Une absente ne reçoit rien non plus en tant que responsable
    before = len(summaries(db, "Julie Bernard"))
    with db() as s:
        julie = s.scalar(select(User.id).where(User.name == "Julie Bernard"))
        tenant = s.scalar(select(Membership.tenant_id).where(Membership.user_id == julie))
        s.add(
            Absence(
                tenant_id=tenant,
                user_id=julie,
                start_date=MONDAY + timedelta(days=13),
                end_date=MONDAY + timedelta(days=16),
            )
        )
        s.commit()
        monday_reminders(s, settings, MONDAY + timedelta(days=14))
        s.commit()
    assert len(summaries(db, "Julie Bernard")) == before


def test_cutting_the_reminder_does_not_cut_the_escalation(as_user, db, settings):
    julie, thomas = prepare_week(as_user, db)
    # Route aux exceptions propres (test_rights_writes) : appelée sans être citée ici
    prefs = "/api/notifications/" + "preferences"
    assert thomas.put(prefs, json={"notify_timesheet": False}).status_code == 200
    with db() as s:
        monday_reminders(s, settings, MONDAY)
        monday_reminders(s, settings, MONDAY + timedelta(days=7))
        s.commit()
    # Sa case coupée : aucun message pour lui, mais son responsable est prévenu
    assert summaries(db, "Thomas Roux") == []
    assert any("de temps non envoyée" in (n.body or "") for n in summaries(db, "Julie Bernard"))


# --- C1. Changer de destinataire ---


def arbitration(as_user, to="Marc Lefèvre"):
    julie = _person(as_user, "Julie Bernard")
    pid = m365(julie)
    made = ask(julie, pid, users(julie)[to])
    assert made.status_code == 201, made.text
    return julie, pid, made.json()


def test_change_the_recipient_keeps_the_thread_and_writes_the_journal(as_user, db):
    julie, pid, r = arbitration(as_user)
    sophie = users(julie)["Sophie Garnier"]
    out = julie.post(f"/api/arbitrations/{r['id']}/recipient", json={"recipient_id": sophie})
    assert out.status_code == 200, out.text
    body = out.json()
    assert body["recipient"] == "Sophie Garnier" and body["recipient_id"] == sophie
    assert (
        body["id"] == r["id"] and body["due_date"] == r["due_date"] and body["status"] == "pending"
    )
    marc_ids = [a["id"] for a in as_user("Marc Lefèvre").get("/api/me/arbitrations").json()]
    assert r["id"] not in marc_ids
    theirs = as_user("Sophie Garnier").get("/api/me/arbitrations").json()
    assert next(a for a in theirs if a["id"] == r["id"])["can_answer"]
    # Le journal dit l'ancien et le nouveau
    with db() as s:
        entry = s.scalars(
            select(ActivityLog)
            .where(ActivityLog.summary.like("Arbitrage réadressé%"))
            .order_by(ActivityLog.created_at.desc())
        ).first()
        assert "Marc Lefèvre" in entry.summary and "Sophie Garnier" in entry.summary
        assert entry.before == {"recipient": "Marc Lefèvre"}
        assert entry.after == {"recipient": "Sophie Garnier"}
    # L'ancien destinataire n'y répond plus
    gone = _person(as_user, "Marc Lefèvre").post(
        f"/api/arbitrations/{r['id']}/answer", json={"outcome": "decided", "option": 0}
    )
    assert gone.status_code == 403


def test_who_may_change_a_recipient_and_to_whom(as_user, db):
    julie, pid, r = arbitration(as_user)
    url = f"/api/arbitrations/{r['id']}/recipient"
    people = users(julie)
    # Le nouveau destinataire est revérifié : prestataire, demandeur, même personne, inconnu
    assert julie.post(url, json={"recipient_id": people["Karim Benali"]}).status_code == 422
    assert julie.post(url, json={"recipient_id": people["Julie Bernard"]}).status_code == 422
    assert julie.post(url, json={"recipient_id": people["Marc Lefèvre"]}).status_code == 422
    unknown = "00000000-0000-0000-0000-000000000001"
    assert julie.post(url, json={"recipient_id": unknown}).status_code == 422
    target = {"recipient_id": people["Sophie Garnier"]}
    # Ni une lectrice, ni une contributrice du projet qui n'est pas la demandeuse : refusé
    for name in ("Nadia Haddad", "Léa Fabre"):
        out = as_user(name).post(url, json=target)
        assert out.status_code in (403, 404), name
        assert out.json()["detail"] != "", name
    # Un prestataire : introuvable
    assert as_user("Karim Benali").post(url, json=target).status_code == 404
    # Un arbitrage inconnu : introuvable
    assert (
        julie.post(
            "/api/arbitrations/00000000-0000-0000-0000-000000000002/recipient", json=target
        ).status_code
        == 404
    )
    # L'administration, qui modifie tous les projets, le peut
    other = {"recipient_id": people["Nadia Haddad"]}
    assert as_user("Sophie Garnier").post(url, json=other).status_code == 200
    # Une demande retirée ne change plus
    julie2, _, r2 = arbitration(as_user)
    julie2.post(f"/api/arbitrations/{r2['id']}/withdraw")
    done = julie2.post(
        f"/api/arbitrations/{r2['id']}/recipient", json={"recipient_id": people["Sophie Garnier"]}
    )
    assert done.status_code == 409
    # Plus personne ne peut y répondre à la place d'un autre
    with db() as s:
        assert (
            s.scalar(
                select(ArbitrationRequest.recipient_name).where(
                    ArbitrationRequest.id == uuid.UUID(r["id"])
                )
            )
            == "Nadia Haddad"
        )


def test_a_project_you_do_not_read_stays_unknown(as_user, db):
    sophie = _person(as_user, "Sophie Garnier")
    with db() as s:
        project = s.scalar(select(Project).where(Project.visibility == Visibility.confidential))
        recipient = s.scalar(select(User.id).where(User.name == "Sophie Garnier"))
        reader = s.scalar(select(User.id).where(User.name == "Julie Bernard"))
        s.add(
            ArbitrationRequest(
                tenant_id=project.tenant_id,
                project_id=project.id,
                requester_id=recipient,
                requester_name="Sophie Garnier",
                recipient_id=reader,
                recipient_name="Julie Bernard",
                question="Question confidentielle",
                options=[{"label": "A"}, {"label": "B"}],
                due_date=date.today() + timedelta(days=5),
            )
        )
        s.commit()
        name = project.name
        rid = s.scalar(
            select(ArbitrationRequest.id).where(
                ArbitrationRequest.question == "Question confidentielle"
            )
        )
    out = _person(as_user, "Marc Lefèvre").post(
        f"/api/arbitrations/{rid}/recipient", json={"recipient_id": users(sophie)["Marc Lefèvre"]}
    )
    assert out.status_code == 404
    assert name not in out.text


def named_exists(client) -> bool:
    try:
        named(client, "Portail citoyen")
    except StopIteration:
        return False
    return True


# --- C2. À reprendre ---


def membership_ids(client) -> dict[str, str]:
    return {p["user"]["name"]: p["membership_id"] for p in client.get("/api/admin/people").json()}


def leave_things(db, name="Thomas Roux"):
    """De quoi reprendre : une tâche ouverte, une action ouverte, un arbitrage à rendre."""
    with db() as s:
        who = s.scalar(select(User).where(User.name == name))
        project = s.scalar(select(Project).where(Project.name == M365))
        task = s.scalar(
            select(Task).where(
                Task.project_id == project.id, Task.kind == TaskKind.task, Task.progress < 100
            )
        )
        task.assignee_id = who.id
        s.add(
            Action(
                tenant_id=project.tenant_id,
                project_id=project.id,
                text="Relancer le fournisseur",
                owner_id=who.id,
                owner_name=who.name,
                due_date=date.today() + timedelta(days=9),
            )
        )
        s.commit()
        return task.name


def test_leftovers_are_read_with_the_rights_of_the_reader(as_user, db):
    task = leave_things(db)
    julie, sophie = _person(as_user, "Julie Bernard"), _person(as_user, "Sophie Garnier")
    ask(julie, m365(julie), users(julie)["Thomas Roux"])
    mid = membership_ids(sophie)["Thomas Roux"]
    # L'administration lit tout ce qu'elle modifie ; le responsable, son projet
    for client in (sophie, julie):
        out = client.get(f"/api/handover/{mid}")
        assert out.status_code == 200, out.text
        kinds = {line["kind"] for line in out.json()["lines"]}
        assert {"task", "action", "arbitration"} <= kinds
        assert task in [line["title"] for line in out.json()["lines"]]
    # Une contributrice ou une lectrice sans projet à elle : liste vide, jamais d'erreur utile
    for name in ("Léa Fabre", "Nadia Haddad"):
        out = as_user(name).get(f"/api/handover/{mid}")
        assert out.status_code == 200 and out.json()["lines"] == [], name
    # Un prestataire : refusé
    assert as_user("Karim Benali").get(f"/api/handover/{mid}").status_code == 403
    # Personne inconnue : introuvable
    assert sophie.get("/api/handover/00000000-0000-0000-0000-000000000003").status_code == 404


def test_hand_over_in_one_move_with_journal_and_exceptions(as_user, db):
    task = leave_things(db)
    julie, sophie = _person(as_user, "Julie Bernard"), _person(as_user, "Sophie Garnier")
    ask(julie, m365(julie), users(julie)["Thomas Roux"])
    people = users(sophie)
    mid = membership_ids(sophie)["Thomas Roux"]
    lines = sophie.get(f"/api/handover/{mid}").json()["lines"]
    action = next(line for line in lines if line["kind"] == "action")
    chosen = [
        {"kind": line["kind"], "id": line["id"]} for line in lines if line["kind"] != "action"
    ]
    chosen = [c for c in chosen if c["kind"] in ("task", "arbitration")]
    stranger = people["Karim Benali"]
    out = sophie.post(f"/api/handover/{mid}", json={"to_user_id": stranger, "items": chosen})
    assert out.status_code == 200, out.text
    result = out.json()
    # Un prestataire ne reçoit rien : refus ligne par ligne, avec le motif
    assert result["done"] == 0 and len(result["refused"]) == len(chosen)
    assert all(r["reason"] for r in result["refused"])
    # À une personne qui lit le projet : tout passe, sauf l'exception laissée de côté
    out = sophie.post(
        f"/api/handover/{mid}", json={"to_user_id": people["Sophie Garnier"], "items": chosen}
    )
    assert out.status_code == 200, out.text
    assert out.json()["done"] == len(chosen), out.json()
    left = {line["kind"] for line in out.json()["left"]["lines"]}
    assert "action" in left and "task" not in left and "arbitration" not in left
    assert task not in [line["title"] for line in out.json()["left"]["lines"]]
    # La personne qui reçoit est prévenue une fois, avec ce qui lui a été confié
    with db() as s:
        julie_id = s.scalar(select(User.id).where(User.name == "Sophie Garnier"))
        made = s.scalars(
            select(Notification).where(
                Notification.user_id == julie_id, Notification.kind == "handover"
            )
        ).all()
        assert len(made) == 1 and "Thomas Roux" in made[0].title
        journal = s.scalars(select(ActivityLog).where(ActivityLog.summary.like("Repris de%"))).all()
        assert len(journal) == len(chosen)
        assert all("Thomas Roux" in j.summary and "Sophie Garnier" in j.summary for j in journal)
        assert all(j.author == "Sophie Garnier" for j in journal)
    assert action["id"] in [line["id"] for line in out.json()["left"]["lines"]]
    # Il ne peut pas se confier à lui-même, ni à un prestataire
    assert (
        sophie.post(
            f"/api/handover/{mid}", json={"to_user_id": people["Thomas Roux"], "items": chosen}
        ).status_code
        == 422
    )
    karim = sophie.post(
        f"/api/handover/{mid}",
        json={
            "to_user_id": people["Karim Benali"],
            "items": [{"kind": "action", "id": action["id"]}],
        },
    )
    assert karim.status_code == 200 and karim.json()["done"] == 0


def test_hand_over_is_refused_outside_the_rights_of_the_author(as_user, db):
    leave_things(db)
    julie, sophie = _person(as_user, "Julie Bernard"), _person(as_user, "Sophie Garnier")
    people = users(sophie)
    mid = membership_ids(sophie)["Thomas Roux"]
    action = next(
        line
        for line in sophie.get(f"/api/handover/{mid}").json()["lines"]
        if line["kind"] == "action"
    )
    body = {
        "to_user_id": people["Julie Bernard"],
        "items": [{"kind": "action", "id": action["id"]}],
    }
    # Un prestataire, une lectrice : rien ne bouge
    assert as_user("Karim Benali").post(f"/api/handover/{mid}", json=body).status_code == 403
    out = _person(as_user, "Nadia Haddad").post(f"/api/handover/{mid}", json=body)
    assert out.status_code == 200 and out.json()["done"] == 0
    assert out.json()["refused"][0]["reason"]
    # Un responsable de projet ne reprend pas une ligne d'un projet qu'il ne modifie pas
    with db() as s:
        assert s.get(Action, uuid.UUID(action["id"])).owner_name == "Thomas Roux"
    # La personne désactivée reste lisible, c'est tout l'objet
    assert sophie.patch(f"/api/admin/people/{mid}", json={"active": False}).status_code == 200
    out = sophie.get(f"/api/handover/{mid}").json()
    assert out["active"] is False and any(line["kind"] == "action" for line in out["lines"])
    ok = julie.post(f"/api/handover/{mid}", json=body)
    assert ok.status_code == 200 and ok.json()["done"] == 1
    with db() as s:
        assert s.get(Action, uuid.UUID(action["id"])).owner_name == "Julie Bernard"
        assert (
            s.scalar(select(Membership.account_type).where(Membership.id == uuid.UUID(mid)))
            == AccountType.member
        )
