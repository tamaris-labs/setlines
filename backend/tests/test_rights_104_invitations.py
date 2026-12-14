"""Invitation à accepter (1.0.4, test d'intrusion 0.8.1, C1 bis).

Une adresse déjà inscrite dans une autre organisation n'est rattachée qu'après l'accord de la
personne, et l'organisation qui invite n'apprend pas qu'elle existe : même réponse, même nom
(celui qu'elle a saisi), que pour une personne neuve.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest
from conftest import ADMIN, link_login
from sqlalchemy import select
from test_rights import named

from app.core.auth import login_link
from app.models import Membership, RoleAssignment, Tenant, User
from app.organisation import joining

ELSEWHERE = "camille.ailleurs@exemple.fr"


@pytest.fixture()
def known(db):
    """Une personne inscrite dans une autre organisation, sous son propre nom."""
    with db() as s:
        other = Tenant(name="Organisation d'ailleurs")
        user = User(email=ELSEWHERE, name="Camille Vraienom", title="Directrice")
        s.add_all([other, user])
        s.flush()
        s.add(Membership(tenant_id=other.id, user_id=user.id, account_type="member"))
        s.commit()
        return user.id


@pytest.fixture()
def mails(monkeypatch):
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        joining, "send_mail", lambda settings, to, subject, text: sent.append((to, subject, text))
    )
    return sent


def _person(people, email):
    return next(p for p in people if p["user"]["email"] == email)


def _session_of(db, settings, user_id):
    with db() as s:
        link = login_link(s, settings, s.get(User, user_id))
        s.commit()
    return link_login(link)


def test_an_account_from_elsewhere_waits_for_consent(as_user, db, settings, known, mails):
    sophie = as_user(ADMIN)
    added = sophie.post(
        "/api/admin/people",
        json={"email": ELSEWHERE, "name": "Camille Saisie", "tenant_role": "pilot"},
    )
    assert added.status_code == 201, added.text
    fresh = sophie.post(
        "/api/admin/people",
        json={"email": "neuve@exemple.fr", "name": "Personne Neuve", "tenant_role": "pilot"},
    )
    camille = _person(added.json(), ELSEWHERE)
    neuve = _person(fresh.json(), "neuve@exemple.fr")
    # Rien ne distingue l'adresse connue ailleurs d'une adresse neuve
    assert camille["user"]["name"] == "Camille Saisie" and camille["user"]["title"] is None
    for key in ("invited", "active", "seat"):
        assert camille[key] == neuve[key], key
    assert camille["invited"] is True
    assert "Vraienom" not in added.text
    # Courriel d'invitation sans lien de connexion
    assert [to for to, _, _ in mails] == [ELSEWHERE]
    assert "token=" not in mails[0][2] and "accepte" in mails[0][2]
    # Pas d'accès tant qu'elle n'a pas accepté, ni pour l'administration de l'activer
    with db() as s:
        waiting = s.scalar(
            select(Membership).where(Membership.user_id == known, Membership.active.is_(False))
        )
        tenant_id = waiting.tenant_id
    # « Réactiver » ne dit rien et ne change rien (relecture sécurité 1.0.4 : pas d'oracle)
    again = sophie.patch(f"/api/admin/people/{waiting.id}", json={"active": True})
    assert again.status_code == 200
    assert _person(again.json(), ELSEWHERE)["active"] is True
    with db() as s:
        assert s.get(Membership, waiting.id).active is False
    camille_session = _session_of(db, settings, known)
    assert camille_session.get("/api/auth/me").json()["tenant"] == "Organisation d'ailleurs"
    # L'organisation qui invite n'est pas encore parmi les siennes
    assert len(camille_session.get("/api/auth/me").json()["organisations"]) == 1
    # Elle voit l'invitation et l'accepte
    received = camille_session.get("/api/me/invitations").json()
    assert len(received) == 1 and received[0]["account_type"] == "member"
    assert camille_session.post(f"/api/me/invitations/{received[0]['id']}/accept").json() == []
    with db() as s:
        m = s.scalar(
            select(Membership).where(Membership.user_id == known, Membership.tenant_id == tenant_id)
        )
        assert m.active and m.invited_at is None
    assert len(camille_session.get("/api/auth/me").json()["organisations"]) == 2
    # L'organisation voit désormais son vrai nom
    camille = _person(sophie.get("/api/admin/people").json(), ELSEWHERE)
    assert camille["user"]["name"] == "Camille Vraienom" and camille["invited"] is False


def test_a_declined_invitation_leaves_nothing(as_user, db, settings, known, mails):
    sophie = as_user(ADMIN)
    sophie.post(
        "/api/admin/people",
        json={"email": ELSEWHERE, "name": "Camille Saisie", "tenant_role": "pilot"},
    )
    camille_session = _session_of(db, settings, known)
    invitation = camille_session.get("/api/me/invitations").json()[0]
    assert camille_session.post(f"/api/me/invitations/{invitation['id']}/decline").json() == []
    with db() as s:
        assert len(s.scalars(select(Membership).where(Membership.user_id == known)).all()) == 1
        assert s.scalar(select(RoleAssignment).where(RoleAssignment.user_id == known)) is None
    people = sophie.get("/api/admin/people").json()
    assert all(p["user"]["email"] != ELSEWHERE for p in people)


def test_invitations_belong_to_their_person(as_user, db, settings, known, mails):
    """Personne d'autre ne voit, n'accepte ni ne refuse l'invitation d'une autre."""
    sophie = as_user(ADMIN)
    sophie.post("/api/admin/people", json={"email": ELSEWHERE, "name": "Camille Saisie"})
    camille_session = _session_of(db, settings, known)
    iid = camille_session.get("/api/me/invitations").json()[0]["id"]
    for name in (ADMIN, "Julie Bernard", "Karim Benali"):
        other = as_user(name)
        assert other.get("/api/me/invitations").json() == []
        accept = other.post(f"/api/me/invitations/{iid}/accept")
        decline = other.post(f"/api/me/invitations/{iid}/decline")
        assert accept.status_code == decline.status_code == 404, name
    assert len(camille_session.get("/api/me/invitations").json()) == 1


def test_a_project_invitation_waits_too(as_user, db, settings, known, mails):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    body = {
        "email": ELSEWHERE,
        "name": "Camille Saisie",
        "account_type": "vendor",
        "company_name": "Hexa Réseaux",
        "role": "contributor",
        "expires_on": (date.today() + timedelta(days=90)).isoformat(),
        "task_ids": [],
    }
    response = julie.post(f"/api/projects/{pid}/invite", json=body)
    assert response.status_code == 201, response.text
    assert response.json()["link"] is None
    assert "Vraienom" not in response.text
    names = [m["user"]["name"] for m in response.json()["crew"]["members"] if m["user"]]
    assert "Camille Saisie" in names
    assert [to for to, _, _ in mails] == [ELSEWHERE]
    camille_session = _session_of(db, settings, known)
    assert len(camille_session.get("/api/me/invitations").json()) == 1


def test_deactivated_before_first_login_stays_off(as_user, db, settings, known, mails):
    """Désactiver une invitation la retire : « Accepter » n'y rouvre rien, et la désactivation
    se montre comme pour une personne neuve (relecture 1.0.4)."""
    sophie = as_user(ADMIN)
    added = sophie.post("/api/admin/people", json={"email": ELSEWHERE, "name": "Camille Saisie"})
    fresh = sophie.post("/api/admin/people", json={"email": "neuve@exemple.fr", "name": "Neuve"})
    camille_id = _person(added.json(), ELSEWHERE)["membership_id"]
    neuve_id = _person(fresh.json(), "neuve@exemple.fr")["membership_id"]
    off_c = sophie.patch(f"/api/admin/people/{camille_id}", json={"active": False})
    off_n = sophie.patch(f"/api/admin/people/{neuve_id}", json={"active": False})
    assert off_c.status_code == off_n.status_code == 200
    assert _person(off_c.json(), ELSEWHERE)["active"] is False
    assert _person(off_n.json(), "neuve@exemple.fr")["active"] is False
    camille_session = _session_of(db, settings, known)
    assert camille_session.get("/api/me/invitations").json() == []
    with db() as s:
        assert s.get(Membership, uuid.UUID(camille_id)).active is False
    # Réactiver une personne jamais venue et inscrite ailleurs redemande son accord
    mails.clear()
    back = sophie.patch(f"/api/admin/people/{camille_id}", json={"active": True})
    assert _person(back.json(), ELSEWHERE)["active"] is True
    assert [to for to, _, _ in mails] == [ELSEWHERE]
    with db() as s:
        assert s.get(Membership, uuid.UUID(camille_id)).active is False
    assert len(camille_session.get("/api/me/invitations").json()) == 1


def test_the_typed_name_is_the_only_one_shown(as_user, db, settings, known, mails):
    """Mise en équipe, journal et export : jamais le nom du compte d'ailleurs (relecture 1.0.4)."""
    sophie = as_user(ADMIN)
    added = sophie.post("/api/admin/people", json={"email": ELSEWHERE, "name": "Camille Saisie"})
    mid = _person(added.json(), ELSEWHERE)["membership_id"]
    sophie.patch(f"/api/admin/people/{mid}", json={"expires_on": str(date.today() + timedelta(30))})
    export = sophie.get(f"/api/admin/people/{mid}/export")
    assert export.status_code == 200
    assert "Vraienom" not in export.text
    assert export.json()["person"] == {
        **export.json()["person"],
        "name": "Camille Saisie",
        "title": None,
    }
    pid = named(sophie, "Messagerie et agendas")["id"]
    crew = sophie.post(f"/api/projects/{pid}/crew", json={"user_id": str(known), "role": "reader"})
    assert crew.status_code == 422
    assert "Vraienom" not in sophie.get("/api/admin/activity").text


def test_exports_of_a_known_and_a_new_address_look_alike(as_user, db, settings, known, mails):
    """Export par l'administration : rien ne dit que l'adresse a un compte ailleurs (1.0.4)."""
    sophie = as_user(ADMIN)
    added = sophie.post("/api/admin/people", json={"email": ELSEWHERE, "name": "Camille Saisie"})
    fresh = sophie.post(
        "/api/admin/people", json={"email": "neuve@exemple.fr", "name": "Neuve Saisie"}
    )
    exports = [
        sophie.get(f"/api/admin/people/{_person(r.json(), e)['membership_id']}/export").json()
        for r, e in ((added, ELSEWHERE), (fresh, "neuve@exemple.fr"))
    ]
    shapes = [
        (sorted(x["data"]), sorted(x["data"]["membership"][0]), x["person"]["title"])
        for x in exports
    ]
    assert shapes[0] == shapes[1]
    assert "activity_log" in exports[0]["data"]
    with db() as s:
        invited = s.scalar(
            select(Membership.invited_at).where(
                Membership.user_id == known, Membership.invited_at.is_not(None)
            )
        )
    assert exports[0]["person"]["created_at"][:16] == invited.isoformat()[:16]
