"""« À traiter » de la synthèse du projet (audit du 30 octobre, A03, lot CU).

La synthèse disait « rien en attente » alors qu'une action RIDA était échue et qu'un jalon non
atteint avait sa date passée. Elle compte désormais les actions échues, les arbitrages en
attente, et distingue les jalons non atteints à date passée des dates protégées menacées.
"""

from datetime import UTC, date, datetime, timedelta

import pytest
from test_rights import named

import app.core.auth
from app.core.auth import org_today
from app.core.config import Settings

M365 = "Messagerie et agendas"
FORMATION = "Planifier les sessions de formation des agents de terrain"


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


def _formation(person, pid):
    return next(
        a for a in person.get(f"/api/projects/{pid}/actions").json() if a["text"] == FORMATION
    )


def test_org_day_follows_paris_not_the_server():
    paris = Settings(timezone="Europe/Paris")
    # Heure d'hiver depuis le 25 octobre 2026 : UTC+1
    assert org_today(paris, datetime(2026, 10, 26, 22, 59, tzinfo=UTC)) == date(2026, 10, 26)
    assert org_today(paris, datetime(2026, 10, 26, 23, 30, tzinfo=UTC)) == date(2026, 10, 27)
    # Heure d'été : UTC+2
    assert org_today(paris, datetime(2026, 7, 1, 22, 30, tzinfo=UTC)) == date(2026, 7, 2)
    assert org_today(Settings(timezone="UTC"), datetime(2026, 10, 26, 23, 30, tzinfo=UTC)) == date(
        2026, 10, 26
    )


def test_overdue_action_appears_and_leaves_once_done(as_user, today):
    julie = as_user("Julie Bernard")
    pid = named(julie, M365)["id"]
    due = date.fromisoformat(_formation(julie, pid)["due_date"])

    # Le jour de l'échéance, l'action n'est pas encore échue
    today.set(due)
    att = julie.get(f"/api/projects/{pid}").json()["attention"]
    assert att["today"] == due.isoformat()
    assert FORMATION not in [a["text"] for a in att["overdue_actions"]]

    # Le lendemain (minuit passé à Paris), elle l'est
    today.set(due + timedelta(days=1))
    att = julie.get(f"/api/projects/{pid}").json()["attention"]
    overdue = [a for a in att["overdue_actions"] if a["text"] == FORMATION]
    assert overdue and overdue[0]["owner"] == "Julie Bernard"
    assert overdue[0]["due_date"] == due.isoformat()
    assert set(att["checked"]) == {"risks", "milestones", "actions", "arbitrations"}
    # Les actions à venir ne sont pas échues
    assert all(
        date.fromisoformat(a["due_date"]) < due + timedelta(days=1) for a in att["overdue_actions"]
    )

    # Une action terminée quitte « À traiter »
    action = _formation(julie, pid)
    assert julie.patch(f"/api/actions/{action['id']}", json={"done": True}).status_code == 200
    att = julie.get(f"/api/projects/{pid}").json()["attention"]
    assert FORMATION not in [a["text"] for a in att["overdue_actions"]]


def test_my_overdue_action_is_listed_once(as_user, today):
    """Revue des parcours 0.9.2 : responsable du projet et porteuse de l'action en retard, Julie la
    voyait deux fois dans son travail (« action de votre projet » et « vous »)."""
    julie = as_user("Julie Bernard")
    pid = named(julie, M365)["id"]
    due = date.fromisoformat(_formation(julie, pid)["due_date"])
    today.set(due + timedelta(days=1))
    mine = [w for w in julie.get("/api/me/work").json() if w["title"] == FORMATION]
    assert len(mine) == 1
    assert mine[0]["via"] == "vous" and mine[0]["can_update"] is True


def test_action_without_due_date_is_never_overdue(as_user, today):
    julie = as_user("Julie Bernard")
    pid = named(julie, M365)["id"]
    created = julie.post(
        f"/api/projects/{pid}/actions", json={"text": "Action sans échéance", "due_date": None}
    )
    assert created.status_code == 201, created.text
    today.set(date(2030, 1, 1))
    att = julie.get(f"/api/projects/{pid}").json()["attention"]
    assert "Action sans échéance" not in [a["text"] for a in att["overdue_actions"]]
    assert FORMATION in [a["text"] for a in att["overdue_actions"]]


def test_milestone_past_its_date_is_overdue_not_threatened(as_user, today):
    """Recette, jalon interne non atteint dont la date est passée : « non atteint, date passée ».
    Le champ `late` ne concerne que les dates protégées menacées : il restait faux, d'où
    « aucun jalon en retard » à tort."""
    julie = as_user("Julie Bernard")
    pid = named(julie, M365)["id"]
    recette = next(
        m for m in julie.get(f"/api/projects/{pid}").json()["milestones"] if m["name"] == "Recette"
    )
    assert not recette["done"] and not recette["protected"]
    due = date.fromisoformat(recette["due_date"])

    today.set(due)
    m = next(
        m for m in julie.get(f"/api/projects/{pid}").json()["milestones"] if m["name"] == "Recette"
    )
    assert not m["overdue"]
    today.set(due + timedelta(days=1))
    m = next(
        m for m in julie.get(f"/api/projects/{pid}").json()["milestones"] if m["name"] == "Recette"
    )
    assert m["overdue"] and not m["late"]
    # Un jalon atteint n'est jamais en retard
    julie.patch(f"/api/milestones/{m['id']}", json={"done": True})
    m = next(
        m for m in julie.get(f"/api/projects/{pid}").json()["milestones"] if m["name"] == "Recette"
    )
    assert not m["overdue"]


def test_attention_by_profile(as_user, today):
    julie = as_user("Julie Bernard")
    pid = named(julie, M365)["id"]
    today.set(date.fromisoformat(_formation(julie, pid)["due_date"]) + timedelta(days=1))

    # Contributeur et lecteur : mêmes actions échues que l'onglet Gouvernance
    for name in ("Thomas Roux", "Nadia Haddad"):
        person = as_user(name)
        att = person.get(f"/api/projects/{pid}").json()["attention"]
        assert FORMATION in [a["text"] for a in att["overdue_actions"]], name
        assert {"actions", "arbitrations", "milestones"} <= set(att["checked"]), name

    # Prestataire : ni actions, ni arbitrages, ni risques ; la réponse dit ce qui a été vérifié
    karim = as_user("Karim Benali")
    detail = karim.get(f"/api/projects/{pid}").json()
    assert detail["risks"] == []
    assert detail["attention"]["checked"] == ["milestones"]
    assert detail["attention"]["overdue_actions"] == []
    assert detail["attention"]["pending_arbitrations"] == []

    # Invité : M365 lui est interdit (introuvable), sa cuisine centrale a sa propre synthèse
    paul = as_user("Paul Mercier")
    assert paul.get(f"/api/projects/{pid}").status_code == 404
    kitchen = named(paul, "Cuisine centrale")
    att = paul.get(f"/api/projects/{kitchen['id']}").json()["attention"]
    assert FORMATION not in [a["text"] for a in att["overdue_actions"]]
    assert "actions" in att["checked"]


def test_no_alert_from_a_forbidden_project(as_user, client, today):
    """Une action échue d'un projet restreint n'apparaît ni pour qui ne le lit pas, ni ailleurs."""
    portail = named(client, "Portail citoyen")["id"]
    created = client.post(
        f"/api/projects/{portail}/actions",
        json={"text": "Action confidentielle échue", "due_date": "2026-01-05"},
    )
    assert created.status_code == 201, created.text
    today.set(date(2026, 10, 30))
    assert "Action confidentielle échue" in [
        a["text"]
        for a in client.get(f"/api/projects/{portail}").json()["attention"]["overdue_actions"]
    ]
    nadia = as_user("Nadia Haddad")
    assert nadia.get(f"/api/projects/{portail}").status_code == 404
    m365 = named(nadia, M365)["id"]
    texts = [
        a["text"] for a in nadia.get(f"/api/projects/{m365}").json()["attention"]["overdue_actions"]
    ]
    assert "Action confidentielle échue" not in texts


def test_pending_arbitration_is_listed_until_answered(as_user, today):
    julie = as_user("Julie Bernard")
    pid = named(julie, M365)["id"]
    recipients = julie.get(f"/api/projects/{pid}/arbitrations/recipients").json()
    sophie = next(r for r in recipients if r["name"] == "Sophie Garnier")
    today.set(date(2026, 11, 10))  # avant l'échéance, quelle que soit la date réelle
    asked = julie.post(
        f"/api/projects/{pid}/arbitrations",
        json={
            "recipient_id": sophie["id"],
            "question": "Décaler la vague des écoles ?",
            "options": [{"label": "Oui"}, {"label": "Non"}],
            "due_date": "2026-11-20",
        },
    )
    assert asked.status_code == 201, asked.text
    today.set(date(2026, 11, 21))
    att = julie.get(f"/api/projects/{pid}").json()["attention"]
    pending = [
        r for r in att["pending_arbitrations"] if r["question"] == "Décaler la vague des écoles ?"
    ]
    assert pending and pending[0]["late"] and pending[0]["recipient"] == "Sophie Garnier"
    # Le prestataire n'en sait rien
    karim = as_user("Karim Benali")
    assert karim.get(f"/api/projects/{pid}").json()["attention"]["pending_arbitrations"] == []
    julie = as_user("Julie Bernard")
    julie.post(f"/api/arbitrations/{asked.json()['id']}/withdraw")
    att = julie.get(f"/api/projects/{pid}").json()["attention"]
    assert not [
        r for r in att["pending_arbitrations"] if r["question"] == "Décaler la vague des écoles ?"
    ]
