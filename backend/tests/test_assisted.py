"""Accès accompagné temporaire (0.2.6, G13) : accordé et retiré par l'administrateur, limité dans
le temps, tracé au journal, jamais par défaut ; il passe par les droits comme tout le monde."""

import uuid
from datetime import timedelta

from conftest import link_login
from sqlalchemy import select

from app.core.auth import login_link, now
from app.models import ActivityLog, Membership, User

EMAIL = "assistance@editeur.test"


def _link(db, settings):
    with db() as s:
        user = s.scalar(select(User).where(User.email == EMAIL))
        link = login_link(s, settings, user)
        s.commit()
    return link


def test_never_by_default_then_granted_used_and_expired(client, db, settings):
    assert client.get("/api/admin/assisted-access").json() == []
    assert client.get("/api/auth/me").json()["assisted_open"] == []
    r = client.post(
        "/api/admin/assisted-access",
        json={"name": "Assistance Éditeur", "email": EMAIL, "hours": 2},
    )
    assert r.status_code == 201, r.text
    grant = r.json()[0]
    assert grant["open"] and grant["role"] == "reader"
    assert [a["name"] for a in client.get("/api/auth/me").json()["assisted_open"]] == [
        "Assistance Éditeur"
    ]
    helper = link_login(_link(db, settings))
    me = helper.get("/api/auth/me").json()
    assert me["assisted_until"] and not me["is_admin"]
    assert helper.get("/api/projects").status_code == 200
    assert helper.get("/api/admin/people").status_code == 403
    assert helper.get("/api/admin/assisted-access").status_code == 403
    # Fin atteinte : la session ne vaut plus, et le lien n'ouvre plus rien
    with db() as s:
        m = s.get(Membership, uuid.UUID(grant["membership_id"]))
        m.assisted_until = now() - timedelta(minutes=1)
        s.commit()
    ended = helper.get("/api/projects")
    assert ended.status_code == 401 and "terminé" in ended.json()["detail"]
    late = link_login(_link(db, settings))
    assert late.get("/api/auth/me").status_code == 401
    assert not client.get("/api/admin/assisted-access").json()[0]["open"]


def test_revoked_at_once_and_logged(client, db, settings):
    r = client.post(
        "/api/admin/assisted-access",
        json={"name": "Assistance Éditeur", "email": EMAIL, "hours": 24, "role": "contributor"},
    )
    grant = r.json()[0]
    assert grant["role"] == "contributor"
    helper = link_login(_link(db, settings))
    assert helper.get("/api/projects").status_code == 200
    out = client.delete(f"/api/admin/assisted-access/{grant['membership_id']}")
    assert out.status_code == 200 and not out.json()[0]["open"]
    assert helper.get("/api/projects").status_code == 401
    with db() as s:
        logged = [
            a.summary
            for a in s.scalars(select(ActivityLog).where(ActivityLog.action == "assisted_access"))
        ]
    assert any("accordé" in a for a in logged) and any("retiré" in a for a in logged)
    # Accordé de nouveau plus tard : la même personne retrouve un accès neuf
    again = client.post(
        "/api/admin/assisted-access",
        json={"name": "Assistance Éditeur", "email": EMAIL, "hours": 1},
    )
    assert again.status_code == 201 and again.json()[0]["open"]


def test_limits(client):
    base = {"name": "Assistance Éditeur", "email": EMAIL}
    assert client.post("/api/admin/assisted-access", json={**base, "hours": 0}).status_code == 422
    assert client.post("/api/admin/assisted-access", json={**base, "hours": 169}).status_code == 422
    admin = {**base, "role": "admin"}
    assert client.post("/api/admin/assisted-access", json=admin).status_code == 422
    member = client.post(
        "/api/admin/assisted-access",
        json={"name": "Thomas Roux", "email": "thomas.roux@demo.setline.fr"},
    )
    assert member.status_code == 409
