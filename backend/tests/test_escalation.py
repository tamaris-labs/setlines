"""Demande d'arbitrage hiérarchique : création, réponse, renvoi en instance, droits."""

from datetime import date, timedelta

import pytest
from sqlalchemy import delete
from test_instances import m365, meetings, users
from test_rights import named

SOON = (date.today() + timedelta(days=7)).isoformat()


def ask(client, pid, recipient_id, **extra):
    body = {
        "recipient_id": recipient_id,
        "question": "Faut-il décaler la généralisation au printemps ?",
        "options": [
            {"label": "Décaler", "delay": "+2 mois", "cost": "+12 000 €", "load": "-20 j/h"},
            {"label": "Maintenir", "delay": "aucun", "cost": "0 €", "load": "+15 j/h"},
        ],
        "recommended": 0,
        "rationale": "L'équipe support est saturée en janvier.",
        "due_date": SOON,
        **extra,
    }
    return client.post(f"/api/projects/{pid}/arbitrations", json=body)


def notifications(client):
    return client.get("/api/notifications").json()["items"]


def test_request_answer_and_register(as_user):
    pid = m365(as_user("Julie Bernard"))
    recipients = {
        p["name"]: p["id"]
        for p in as_user("Julie Bernard").get(f"/api/projects/{pid}/arbitrations/recipients").json()
    }
    assert "Marc Lefèvre" in recipients
    assert "Julie Bernard" not in recipients and "Karim Benali" not in recipients

    created = ask(as_user("Julie Bernard"), pid, recipients["Marc Lefèvre"])
    assert created.status_code == 201, created.text
    r = created.json()
    assert r["status"] == "pending" and r["recipient"] == "Marc Lefèvre"
    assert not r["can_answer"] and r["can_withdraw"]
    mine = as_user("Marc Lefèvre").get("/api/me/arbitrations").json()
    assert [m["id"] for m in mine] == [r["id"]] and mine[0]["can_answer"]
    assert any(n["kind"] == "arbitration" for n in notifications(as_user("Marc Lefèvre")))

    # Le demandeur ne répond pas à sa propre demande
    assert (
        as_user("Julie Bernard")
        .post(f"/api/arbitrations/{r['id']}/answer", json={"outcome": "decided", "option": 0})
        .status_code
        == 403
    )
    missing = as_user("Marc Lefèvre").post(
        f"/api/arbitrations/{r['id']}/answer", json={"outcome": "decided"}
    )
    assert missing.status_code == 422

    done = as_user("Marc Lefèvre").post(
        f"/api/arbitrations/{r['id']}/answer",
        json={"outcome": "decided", "option": 0, "answer": "Accord, à présenter au Copil."},
    )
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "decided" and done.json()["chosen"] == 0
    register = as_user("Julie Bernard").get(f"/api/projects/{pid}/decisions").json()
    decision = next(d for d in register if d["id"] == done.json()["decision_id"])
    assert decision["meeting_id"] is None and decision["author"] == "Marc Lefèvre"
    assert "Décaler" in decision["text"]
    assert any("Arbitrage rendu" in n["title"] for n in notifications(as_user("Julie Bernard")))
    assert as_user("Marc Lefèvre").get("/api/me/arbitrations").json() == []
    # Une seule réponse
    again = as_user("Marc Lefèvre").post(
        f"/api/arbitrations/{r['id']}/answer", json={"outcome": "deferred"}
    )
    assert again.status_code == 409


def test_deferred_goes_to_the_next_copil(as_user):
    pid = m365(as_user("Julie Bernard"))
    people = users(as_user("Julie Bernard"))
    r = ask(as_user("Julie Bernard"), pid, people["Marc Lefèvre"]).json()
    deferred = as_user("Marc Lefèvre").post(
        f"/api/arbitrations/{r['id']}/answer", json={"outcome": "deferred"}
    )
    assert deferred.status_code == 200 and deferred.json()["status"] == "deferred"
    # Pas de Copil à venir sur ce projet : la question s'inscrit au prochain qu'on prépare
    assert "copil" not in {
        m["kind"]
        for m in meetings(as_user("Julie Bernard"), pid).values()
        if m["status"] != "closed"
    }
    assert deferred.json()["meeting_id"] is None
    copil = (
        as_user("Julie Bernard")
        .post(
            f"/api/projects/{pid}/meetings",
            json={"kind": "copil", "scheduled_at": "2027-03-15T14:00:00"},
        )
        .json()
    )
    titles = [i["title"] for i in copil["agenda"] if i["kind"] == "decision"]
    assert any(r["question"][:30] in t for t in titles)
    listed = as_user("Julie Bernard").get(f"/api/projects/{pid}/arbitrations").json()
    assert listed[0]["meeting_id"] == copil["id"]


def test_withdraw_validation_and_amounts(as_user):
    pid = m365(as_user("Julie Bernard"))
    people = users(as_user("Julie Bernard"))
    assert ask(as_user("Julie Bernard"), pid, people["Julie Bernard"]).status_code == 422
    assert ask(as_user("Julie Bernard"), pid, people["Karim Benali"]).status_code == 422
    assert (
        ask(as_user("Julie Bernard"), pid, people["Marc Lefèvre"], recommended=3).status_code == 422
    )
    one = {"options": [{"label": "Seule option"}]}
    assert ask(as_user("Julie Bernard"), pid, people["Marc Lefèvre"], **one).status_code == 422
    past = (date.today() - timedelta(days=1)).isoformat()
    assert (
        ask(as_user("Julie Bernard"), pid, people["Marc Lefèvre"], due_date=past).status_code == 422
    )

    r = ask(as_user("Julie Bernard"), pid, people["Marc Lefèvre"]).json()
    seen = as_user("Nadia Haddad").get(f"/api/projects/{pid}/arbitrations").json()
    assert seen[0]["options"][0]["cost"] is None and seen[0]["options"][0]["delay"] == "+2 mois"
    assert (
        as_user("Julie Bernard")
        .get(f"/api/projects/{pid}/arbitrations")
        .json()[0]["options"][0]["cost"]
    )
    assert as_user("Nadia Haddad").post(f"/api/arbitrations/{r['id']}/withdraw").status_code == 403

    out = as_user("Julie Bernard").post(f"/api/arbitrations/{r['id']}/withdraw")
    assert out.status_code == 200 and out.json()["status"] == "withdrawn"
    assert as_user("Marc Lefèvre").get("/api/me/arbitrations").json() == []


def test_invisible_project_stays_unknown(as_user):
    portail = named(as_user("Sophie Garnier"), "Portail citoyen")["id"]
    assert as_user("Nadia Haddad").get(f"/api/projects/{portail}/arbitrations").status_code == 404


# --- Arbitrage qui tarde (lot ED, rc.12) ---


def test_lateness_and_levels_are_pure():
    import uuid

    from app.arbitrage.escalation import (
        ESCALATE_AFTER_DAYS,
        escalation_start,
        lateness,
        upper_levels,
    )
    from app.core.access import Place
    from app.models import Scope

    due = date(2027, 3, 10)
    assert lateness(due, due) == "on_time"
    assert lateness(due, due + timedelta(days=1)) == "late"
    assert lateness(due, due + timedelta(days=ESCALATE_AFTER_DAYS)) == "escalate"
    pf, unit, top = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    place = Place(project_ids=(uuid.uuid4(),), portfolio_id=pf, org_unit_ids=(unit, top))
    levels = upper_levels(place)
    assert levels == [
        (Scope.portfolio, pf),
        (Scope.org_unit, unit),
        (Scope.org_unit, top),
        (Scope.tenant, None),
    ]
    # Décideur sans rôle au-dessus : le plus proche ; pilote de la direction : celle d'au-dessus
    assert escalation_start(levels, []) == 0
    assert escalation_start(levels, [(Scope.org_unit, unit)]) == 2
    # Décideur au sommet : personne au-dessus
    assert escalation_start(levels, [(Scope.tenant, None)]) == len(levels)


@pytest.fixture(autouse=True)
def without_demo_arbitrations(db):
    """Les arbitrages de la démonstration (rc.12) sont retirés : chaque test compte les siens."""
    from app.models import ArbitrationRequest

    with db() as session:
        session.execute(delete(ArbitrationRequest))
        session.commit()


def run_watch(db, settings, today):
    from app.arbitrage.escalation import late_arbitrations

    with db() as session:
        result = late_arbitrations(session, settings, today)
        session.commit()
    return result


def titles_of(client):
    return [n["title"] for n in notifications(client) if n["kind"] == "arbitration"]


def test_late_arbitration_alerts_then_escalates_once(as_user, db, settings):
    from app.arbitrage.escalation import ESCALATE_AFTER_DAYS

    pid = m365(as_user("Julie Bernard"))
    people = users(as_user("Julie Bernard"))
    r = ask(as_user("Julie Bernard"), pid, people["Marc Lefèvre"]).json()
    due = date.fromisoformat(r["due_date"])

    # Dans les temps : rien
    assert run_watch(db, settings, due) == {"late": 0, "escalated": 0, "deferred": 0}
    # Échéance dépassée : le décideur et le demandeur, une seule fois
    assert run_watch(db, settings, due + timedelta(days=1)) == {
        "late": 2,
        "escalated": 0,
        "deferred": 0,
    }
    assert run_watch(db, settings, due + timedelta(days=2)) == {
        "late": 0,
        "escalated": 0,
        "deferred": 0,
    }
    assert any(t.startswith("Arbitrage en retard") for t in titles_of(as_user("Marc Lefèvre")))
    julie = titles_of(as_user("Julie Bernard"))
    assert any(t.startswith("Arbitrage toujours attendu") for t in julie)
    assert not any("souffrance" in t for t in titles_of(as_user("Sophie Garnier")))

    # Une semaine plus tard : le niveau au-dessus (ici l'organisation), une seule fois
    late = due + timedelta(days=ESCALATE_AFTER_DAYS)
    assert run_watch(db, settings, late) == {"late": 0, "escalated": 1, "deferred": 1}
    assert run_watch(db, settings, late + timedelta(days=1))["escalated"] == 0
    sophie = titles_of(as_user("Sophie Garnier"))
    assert any(t.startswith("Arbitrage en souffrance") for t in sophie)
    assert any("renvoyé en instance" in t for t in titles_of(as_user("Julie Bernard")))
    # Ni le décideur ni un prestataire ne reçoivent la remontée
    assert not any("souffrance" in t for t in titles_of(as_user("Marc Lefèvre")))
    assert titles_of(as_user("Karim Benali")) == []


def test_answered_arbitration_never_alerts(as_user, db, settings):
    pid = m365(as_user("Julie Bernard"))
    people = users(as_user("Julie Bernard"))
    r = ask(as_user("Julie Bernard"), pid, people["Marc Lefèvre"]).json()
    answer = {"outcome": "deferred"}
    as_user("Marc Lefèvre").post(f"/api/arbitrations/{r['id']}/answer", json=answer)
    due = date.fromisoformat(r["due_date"])
    assert run_watch(db, settings, due + timedelta(days=30)) == {
        "late": 0,
        "escalated": 0,
        "deferred": 0,
    }


def test_daily_watch_includes_late_arbitrations(as_user):
    run = as_user("Sophie Garnier").post("/api/notifications/digest")
    assert run.status_code == 200 and run.json()["arbitrations"] == {
        "late": 0,
        "escalated": 0,
        "deferred": 0,
    }


def test_overdue_arbitration_goes_to_the_next_copil_by_itself(as_user, db, settings):
    """0.1.2 (#164) : sans réponse au moment de la remontée, la question est renvoyée en instance
    d'elle-même, inscrite au prochain Copil prévu ; le décideur ne la tranche plus hors séance."""
    from app.arbitrage.escalation import ESCALATE_AFTER_DAYS

    julie = as_user("Julie Bernard")
    pid = m365(julie)
    people = users(julie)
    r = ask(julie, pid, people["Marc Lefèvre"]).json()
    copil = julie.post(
        f"/api/projects/{pid}/meetings",
        json={"kind": "copil", "scheduled_at": "2027-03-15T14:00:00"},
    ).json()
    due = date.fromisoformat(r["due_date"])
    result = run_watch(db, settings, due + timedelta(days=ESCALATE_AFTER_DAYS))
    assert result["deferred"] == 1
    listed = as_user("Julie Bernard").get(f"/api/projects/{pid}/arbitrations").json()
    mine = next(a for a in listed if a["id"] == r["id"])
    assert mine["status"] == "deferred" and mine["meeting_id"] == copil["id"]
    agenda = as_user("Julie Bernard").get(f"/api/meetings/{copil['id']}").json()["agenda"]
    assert any(r["question"][:30] in i["title"] for i in agenda if i["kind"] == "decision")
    late = as_user("Marc Lefèvre").post(
        f"/api/arbitrations/{r['id']}/answer", json={"outcome": "decided", "option": 0}
    )
    assert late.status_code == 409
    assert any("Copil du 15/03/2027" in n["body"] for n in notifications(as_user("Julie Bernard")))
