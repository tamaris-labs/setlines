"""Charte de l'API (relecture 1.0.7, ajout 1.0.8) : on ne l'accepte que si l'API est ouverte. API
fermée par l'organisation, sur le serveur ou dans la démonstration : refus, pour chaque profil,
sans rien inscrire au compte ni au journal."""

import pytest
from conftest import login
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core import auth
from app.core.config import get_settings
from app.main import app
from app.models import Membership, Tenant, User

ADMIN = "Sophie Garnier"
MANAGER = "Julie Bernard"
CONTRIBUTOR = "Thomas Roux"
READER = "Nadia Haddad"
GUEST = "Paul Mercier"
VENDOR = "Karim Benali"
MEMBERS = (ADMIN, MANAGER, CONTRIBUTOR, READER)
NAMES = (*MEMBERS, GUEST, VENDOR)


@pytest.fixture()
def people(anonymous, db):
    auth.reset_rates()
    clients = {name: login(TestClient(app), name) for name in NAMES}
    with db() as s:
        s.query(Tenant).update({Tenant.is_demo: False})
        s.commit()
    return clients


def _charter_at(db, name: str):
    with db() as s:
        return s.scalar(select(Membership.api_charter_at).join(User).where(User.name == name))


def test_charter_refused_while_the_organisation_keeps_the_api_closed(people, db):
    with db() as s:
        s.query(Tenant).update({Tenant.api_policy: "off"})
        s.commit()
    for name in NAMES:
        out = people[name].post("/api/me/api-charter")
        assert out.status_code == 403, (name, out.text)
        assert _charter_at(db, name) is None, name
    assert people[MANAGER].post("/api/me/api-charter").json()["code"] == "api.not_enabled"


def test_charter_refused_when_the_server_closes_the_api(people, db, monkeypatch):
    assert people[ADMIN].put("/api/admin/api-access", json={"enabled": True}).status_code == 200
    monkeypatch.setattr(get_settings(), "api_enabled", False)
    for name in MEMBERS:
        out = people[name].post("/api/me/api-charter")
        assert out.status_code == 403, (name, out.text)
        assert _charter_at(db, name) is None, name


def test_charter_refused_in_the_demonstration(people, db):
    assert people[ADMIN].put("/api/admin/api-access", json={"enabled": True}).status_code == 200
    with db() as s:
        s.query(Tenant).update({Tenant.is_demo: True})
        s.commit()
    assert people[MANAGER].post("/api/me/api-charter").status_code == 403
    assert _charter_at(db, MANAGER) is None


def test_charter_accepted_by_members_once_the_api_is_open(people, db):
    assert people[ADMIN].put("/api/admin/api-access", json={"enabled": True}).status_code == 200
    for name in MEMBERS:
        out = people[name].post("/api/me/api-charter")
        assert out.status_code == 200, (name, out.text)
        assert _charter_at(db, name) is not None, name
    for name in (GUEST, VENDOR):
        assert people[name].post("/api/me/api-charter").status_code == 403, name
