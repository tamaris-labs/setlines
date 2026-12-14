"""Langue du compte (lot LA, rc.21, #167)."""

from conftest import ADMIN, login
from sqlalchemy import select

from app.models import Tenant, User


def _real(db) -> None:
    """L'organisation de démonstration devient une vraie organisation."""
    with db() as s:
        s.scalar(select(Tenant).where(Tenant.is_demo)).is_demo = False
        s.commit()


def test_the_language_is_kept_in_the_account(anonymous, db):
    c = login(anonymous, ADMIN)
    _real(db)
    assert c.get("/api/auth/me").json()["language"] is None
    r = c.put("/api/auth/me/language", json={"language": "en"})
    assert r.status_code == 200, r.text
    assert r.json()["language"] == "en"
    assert c.get("/api/auth/me").json()["language"] == "en"
    with db() as s:
        assert s.scalar(select(User.language).where(User.name == ADMIN)) == "en"


def test_only_french_and_english(anonymous, db):
    c = login(anonymous, ADMIN)
    _real(db)
    assert c.put("/api/auth/me/language", json={"language": "de"}).status_code == 422
    assert c.put("/api/auth/me/language", json={"language": "pseudo"}).status_code == 422


def test_a_demo_profile_keeps_no_language(client, db):
    """En démonstration, un profil sert à plusieurs visiteurs : rien n'est enregistré."""
    r = client.put("/api/auth/me/language", json={"language": "en"})
    assert r.status_code == 200
    assert r.json()["language"] is None
    with db() as s:
        assert s.scalar(select(User.language).where(User.name == ADMIN)) is None


def test_anonymous_cannot_set_a_language(anonymous):
    assert anonymous.put("/api/auth/me/language", json={"language": "en"}).status_code == 401


def test_the_organisation_journal_is_read_in_english(client):
    """Vérification des profils 1.1.3 : en anglais, le journal de l'organisation écrivait
    « Connexion : … ». Il se relit dans la langue de l'écran, comme celui du projet."""
    english = client.get("/api/admin/activity", headers={"X-Setline-Lang": "en"}).json()
    assert any(e["summary"].startswith("Sign-in: ") for e in english)
    assert not any(e["summary"].startswith("Connexion : ") for e in english)
    french = client.get("/api/admin/activity").json()
    assert any(e["summary"].startswith("Connexion : ") for e in french)
