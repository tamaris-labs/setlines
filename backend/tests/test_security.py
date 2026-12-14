"""Sécurité (V1) : journal des connexions, sessions, limitation des tentatives, en-têtes."""

import pytest
from conftest import login, open_link
from fastapi.testclient import TestClient

from app.identity.security import limiter
from app.main import app


@pytest.fixture(autouse=True)
def fresh_limiter():
    limiter.reset()
    yield
    limiter.reset()


def second_device(name: str) -> TestClient:
    """Un autre navigateur de la même personne (les dépendances de test restent actives)."""
    c = TestClient(app, headers={"user-agent": "Telephone de test"})
    return login(c, name)


def test_login_is_journaled_with_method_and_device(client):
    view = client.get("/api/admin/security").json()
    login_ev = next(e for e in view["events"] if e["kind"] == "login")
    assert login_ev["name"] == "Sophie Garnier" and login_ev["method"] == "démonstration"
    mine = next(s for s in view["sessions"] if s["current"])
    assert mine["user"] == "Sophie Garnier" and mine["method"] == "démonstration"
    assert mine["last_seen_at"]


def test_failures_are_counted(client, anonymous, db, settings):
    from app.core.auth import login_link
    from app.models import User

    out = open_link(anonymous, "token=nimporte")
    assert out.status_code == 303 and "expire" in out.headers["location"]
    with db() as s:
        user = s.query(User).filter(User.name == "Thomas Roux").one()
        link = login_link(s, settings, user)
        s.commit()
    path = link[link.index("/api/auth/verify") :]
    # Ouvrir le lien (une passerelle de messagerie qui l'analyse) ne le consomme pas
    page = anonymous.get(path)
    assert page.status_code == 200 and 'method="post"' in page.text
    assert "setline_session" not in page.cookies
    assert open_link(anonymous, link).status_code == 303  # connecté
    again = open_link(anonymous, link)  # le même lien, une seconde fois
    assert "expire" in again.headers["location"]
    view = login(anonymous, "Sophie Garnier").get("/api/admin/security").json()
    # Le lien inconnu ne désigne aucune organisation ; le lien réutilisé de Thomas, si.
    assert view["failures_24h"] == 1
    failure = next(e for e in view["events"] if e["kind"] == "failure")
    assert failure["name"] == "Thomas Roux" and "déjà utilisé" in failure["detail"]
    assert any(e["kind"] == "login" and e["method"] == "lien par courriel" for e in view["events"])


def test_people_see_and_close_their_own_sessions(as_user):
    julie = as_user("Julie Bernard")
    phone = second_device("Julie Bernard")
    sessions = julie.get("/api/me/sessions").json()
    assert len(sessions) == 2 and sum(s["current"] for s in sessions) == 1
    other = next(s for s in sessions if not s["current"])
    assert other["user_agent"] == "Telephone de test"
    left = julie.delete(f"/api/me/sessions/{other['id']}").json()
    assert len(left) == 1 and left[0]["current"]
    assert phone.get("/api/auth/me").status_code == 401  # le téléphone est déconnecté
    # On ne ferme pas la session de quelqu'un d'autre
    thomas_phone = second_device("Thomas Roux")
    theirs = thomas_phone.get("/api/me/sessions").json()[0]["id"]
    julie = as_user("Julie Bernard")
    assert julie.delete(f"/api/me/sessions/{theirs}").status_code == 404


def test_admin_revokes_a_person(client, as_user):
    phone = second_device("Thomas Roux")
    sophie = as_user("Sophie Garnier")
    people = sophie.get("/api/admin/people").json()
    thomas = next(p for p in people if p["user"]["name"] == "Thomas Roux")
    out = sophie.post(f"/api/admin/people/{thomas['membership_id']}/sessions/revoke")
    assert out.status_code == 200
    assert not any(s["user"] == "Thomas Roux" for s in out.json()["sessions"])
    revoked = [e for e in out.json()["events"] if e["kind"] == "revoked"]
    assert revoked and revoked[0]["name"] == "Thomas Roux"
    assert "Sophie Garnier" in revoked[0]["detail"]
    assert phone.get("/api/projects").status_code == 401


def test_security_view_is_for_admins_only(as_user):
    for name in ("Julie Bernard", "Paul Mercier", "Karim Benali"):
        c = as_user(name)
        assert c.get("/api/admin/security").status_code == 403
        assert c.get("/api/me/sessions").status_code == 200


def test_logout_is_journaled(as_user):
    phone = second_device("Thomas Roux")
    assert phone.post("/api/auth/logout").status_code == 204
    sophie = as_user("Sophie Garnier")
    events = sophie.get("/api/admin/security").json()["events"]
    assert any(e["kind"] == "logout" and e["name"] == "Thomas Roux" for e in events)


def test_login_links_are_rate_limited(anonymous):
    codes = [
        anonymous.post("/api/auth/login", json={"email": "quelquun@exemple.fr"}).status_code
        for _ in range(6)
    ]
    assert codes[:5] == [200] * 5 and codes[5] == 429
    # Le refus dit combien de temps attendre (rc.25, B-04) : l'interface l'affiche
    refused = anonymous.post("/api/auth/login", json={"email": "quelquun@exemple.fr"})
    assert refused.status_code == 429
    assert 1 <= int(refused.headers["retry-after"]) <= 600
    # Une autre adresse depuis le même poste reste possible
    other = anonymous.post("/api/auth/login", json={"email": "autre@exemple.fr"})
    assert other.status_code == 200


def test_a_demo_room_can_open_ten_profiles_in_two_minutes(anonymous):
    """Salle de démonstration (rc.25, B-04, S-07) : une seule adresse, dix connexions de profil
    d'affilée, sans 429. Seuil : aucune limite applicative sur /api/auth/demo ni /api/auth/me
    (celle du frontal, 30 requêtes par minute par adresse, est dans deploy/)."""
    personas = anonymous.get("/api/auth/personas").json()
    assert len(personas) >= 3
    for i in range(10):
        user_id = personas[i % len(personas)]["user"]["id"]
        opened = anonymous.post("/api/auth/demo", json={"user_id": user_id})
        assert opened.status_code == 200, (i, opened.text)
        assert anonymous.get("/api/auth/me").status_code == 200


def test_security_headers(anonymous):
    r = anonymous.get("/api/auth/personas")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"
    assert "camera=()" in r.headers["permissions-policy"]


def test_purge_keeps_one_year(db):
    from datetime import timedelta

    from app.core.auth import now
    from app.identity.security import purge
    from app.models import LoginEvent

    with db() as s:
        s.add(LoginEvent(kind="login", name="Ancien", created_at=now() - timedelta(days=400)))
        s.add(LoginEvent(kind="login", name="Récent", created_at=now() - timedelta(days=10)))
        s.commit()
        assert purge(s)["login_events"] == 1
        s.commit()
        names = {e.name for e in s.query(LoginEvent)}
        assert "Récent" in names and "Ancien" not in names


def test_idle_session_closes(as_user, db, settings):
    """Audit RSSI du 12 novembre : une session sans activité depuis 12 h ne vaut plus."""
    from datetime import timedelta

    from sqlalchemy import update

    from app.core.auth import now
    from app.models import UserSession

    thomas = as_user("Thomas Roux")
    assert thomas.get("/api/projects").status_code == 200
    # RGAA 13.1 (0.9.2) : l'interface connaît le délai, pour prévenir avant la fermeture
    assert thomas.get("/api/auth/me").json()["session_idle_hours"] == 12
    with db() as s:
        s.execute(update(UserSession).values(last_seen_at=now() - timedelta(hours=13)))
        s.commit()
    assert thomas.get("/api/projects").status_code == 401
    settings.session_idle_hours = 0
    assert thomas.get("/api/projects").status_code == 200


def test_admin_sees_the_last_backup(client, settings, tmp_path):
    """E24 : l'administration voit la dernière sauvegarde de l'installation, sans la console."""
    # Démonstration : un état fictif plausible (N25), jamais en retard
    demo = client.get("/api/admin/security").json()["backup"]
    assert demo["tracked"] and demo["last_at"] and demo["remote_at"] and not demo["late"]
    # Hors démonstration, rien de relevé : l'écran le dit
    from types import SimpleNamespace

    from app.identity.security import _backup_brief

    assert _backup_brief(settings, SimpleNamespace(is_demo=False)).tracked is False
    settings.backup_state_dir = str(tmp_path)
    (tmp_path / "sauvegarde.json").write_text('{"date": "2020-01-01T00:00:00Z"}', encoding="utf-8")
    backup = client.get("/api/admin/security").json()["backup"]
    assert backup["late"] is True and backup["last_at"].startswith("2020-01-01")
    assert backup["remote_at"] is None
