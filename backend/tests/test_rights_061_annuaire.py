"""Annuaire sans SCIM (0.6.1, lot 3) : groupes lus à la connexion, session bornée, externes.

Faux fournisseur OpenID Connect de `test_sso.py`. On vérifie qu'un groupe relié donne puis retire
son rôle et son équipe, sans jamais toucher à ce qui a été donné à la main ni au dernier
administrateur ; que le rôle d'administration se confirme ; que la session d'un fournisseur est
bornée ; que les réglages sont à l'administration seule, par profil, et cloisonnés.
"""

from datetime import timedelta

import pytest
from sqlalchemy import select
from test_sso import idp, login, provider  # noqa: F401  (fixtures du faux fournisseur)

from app.core.auth import now
from app.models import (
    AccountType,
    Company,
    CompanyKind,
    DirectoryGroupMap,
    Membership,
    Role,
    RoleAssignment,
    Scope,
    SsoProvider,
    Team,
    TeamMember,
    Tenant,
    User,
    UserSession,
)

ADMIN = "Sophie Garnier"
NAMES = (
    ADMIN,
    "Julie Bernard",
    "Thomas Roux",
    "Nadia Haddad",
    "Marc Lefèvre",
    "Paul Mercier",
    "Karim Benali",
)
JULIE = "julie.bernard@demo.setline.fr"


def _user(db, email):
    with db() as s:
        return s.scalar(select(User).where(User.email == email))


def _team(db):
    with db() as s:
        return s.scalars(select(Team).order_by(Team.name)).first()


def _map(as_user, provider_id, **body):
    sophie = as_user(ADMIN)
    out = sophie.post(f"/api/admin/sso/{provider_id}/groups", json=body)
    sophie.post("/api/auth/logout")
    return out


def _roles(db, user_id):
    with db() as s:
        return {
            (ra.role, ra.from_directory)
            for ra in s.scalars(
                select(RoleAssignment).where(
                    RoleAssignment.user_id == user_id, RoleAssignment.scope == Scope.tenant
                )
            )
        }


def _teams(db, user_id):
    with db() as s:
        return {
            (tm.team_id, tm.from_directory)
            for tm in s.scalars(select(TeamMember).where(TeamMember.user_id == user_id))
        }


def test_group_gives_then_takes_back_role_and_team(anonymous, idp, provider, as_user, db):  # noqa: F811
    p = provider()
    team = _team(db)
    julie = _user(db, JULIE)
    assert (
        _map(as_user, p["id"], group_id="g-pilotes", label="Pilotes", role="pilot").status_code
        == 201
    )
    assert (
        _map(
            as_user, p["id"], group_id="g-equipe", label="Équipe", team_id=str(team.id)
        ).status_code
        == 201
    )
    before = _roles(db, julie.id)

    back, _ = login(
        anonymous,
        idp,
        p["id"],
        {"preferred_username": JULIE, "groups": ["g-pilotes", "g-equipe", "g-autre"]},
    )
    assert back.headers["location"].endswith("/#/?accueil")
    assert (Role.pilot, True) in _roles(db, julie.id)
    assert (team.id, True) in _teams(db, julie.id) or (team.id, False) in _teams(db, julie.id)
    anonymous.post("/api/auth/logout")

    # Groupe retiré dans l'annuaire : le rôle donné par lui disparaît, le reste demeure
    login(anonymous, idp, p["id"], {"preferred_username": JULIE, "groups": []})
    assert (Role.pilot, True) not in _roles(db, julie.id)
    assert _roles(db, julie.id) == before
    assert all(not d for _, d in _teams(db, julie.id))


def test_groups_not_in_token_remove_nothing(anonymous, idp, provider, as_user, db):  # noqa: F811
    p = provider()
    julie = _user(db, JULIE)
    _map(as_user, p["id"], group_id="g-pilotes", label="Pilotes", role="pilot")
    login(anonymous, idp, p["id"], {"preferred_username": JULIE, "groups": ["g-pilotes"]})
    anonymous.post("/api/auth/logout")
    # Entra ID au-delà de 200 groupes : renvoi vers l'API Graph, groupes absents du jeton
    login(
        anonymous, idp, p["id"], {"preferred_username": JULIE, "_claim_names": {"groups": "src1"}}
    )
    assert (Role.pilot, True) in _roles(db, julie.id)


def test_admin_role_is_confirmed_and_last_admin_kept(anonymous, idp, provider, as_user, db):  # noqa: F811
    p = provider()
    refused = _map(as_user, p["id"], group_id="g-admin", label="Admins", role="admin")
    assert refused.status_code == 422 and "confirmez" in refused.json()["detail"]
    assert (
        _map(
            as_user, p["id"], group_id="g-admin", label="Admins", role="admin", confirm_admin=True
        ).status_code
        == 201
    )
    # Seule administratrice restante, donnée par l'annuaire : jamais retirée
    sophie = _user(db, "sophie.garnier@demo.setline.fr")
    with db() as s:
        for ra in s.scalars(select(RoleAssignment).where(RoleAssignment.role == Role.admin)):
            if ra.user_id == sophie.id:
                ra.from_directory = True
            else:
                s.delete(ra)
        s.commit()
    login(
        anonymous,
        idp,
        p["id"],
        {"preferred_username": "sophie.garnier@demo.setline.fr", "groups": []},
    )
    assert (Role.admin, True) in _roles(db, sophie.id)


def test_session_of_a_provider_is_bounded(anonymous, idp, provider, db):  # noqa: F811
    p = provider(session_hours=8)
    login(anonymous, idp, p["id"], {"preferred_username": JULIE})
    julie = _user(db, JULIE)
    with db() as s:
        row = s.scalars(
            select(UserSession)
            .where(UserSession.user_id == julie.id)
            .order_by(UserSession.created_at.desc())
        ).first()
        expires = (
            row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=now().tzinfo)
        )
    assert expires <= now() + timedelta(hours=8, minutes=1)


def test_external_accounts_by_provider(anonymous, idp, provider, as_user, db):  # noqa: F811
    with db() as s:
        tenant = s.scalars(select(Tenant)).first()
        company = Company(tenant_id=tenant.id, kind=CompanyKind.supplier, name="Prestataire SA")
        s.add(company)
        s.commit()
        company_id = company.id
    sophie = as_user(ADMIN)
    body = {
        "kind": "oidc",
        "label": "Partenaire",
        "issuer": "https://idp.exemple.fr",
        "client_id": "setline-app",
        "client_secret": "s",
        "enabled": True,
        "auto_create": True,
        "allowed_domains": "prestataire.fr",
        "trust_email": True,
        "account_type": "vendor",
    }
    assert "entreprise" in sophie.post("/api/admin/sso", json=body).json()["detail"]
    out = sophie.post("/api/admin/sso", json={**body, "company_id": str(company_id)})
    assert out.status_code == 201, out.text
    p = out.json()["providers"][-1]
    assert p["account_type"] == "vendor" and p["session_hours"] == 12
    sophie.post("/api/auth/logout")
    login(
        anonymous,
        idp,
        p["id"],
        {"sub": "ext1", "email": "luc@prestataire.fr", "name": "Luc Externe"},
    )
    luc = _user(db, "luc@prestataire.fr")
    with db() as s:
        m = s.scalar(select(Membership).where(Membership.user_id == luc.id))
        assert m.account_type == AccountType.vendor and m.company_id == company_id


@pytest.mark.parametrize("name", NAMES)
def test_group_settings_by_profile(as_user, provider, db, name):  # noqa: F811
    p = provider()
    c = as_user(name)
    read = c.get(f"/api/admin/sso/{p['id']}/groups")
    add = c.post(
        f"/api/admin/sso/{p['id']}/groups", json={"group_id": "g1", "label": "G", "role": "reader"}
    )
    if name == ADMIN:
        assert read.status_code == 200 and add.status_code == 201
        map_id = add.json()[0]["id"]
        assert c.delete(f"/api/admin/sso/{p['id']}/groups/{map_id}").json() == []
    else:
        assert read.status_code == 403 and add.status_code == 403
        assert c.delete(f"/api/admin/sso/{p['id']}/groups/{p['id']}").status_code == 403
        with db() as s:
            assert s.scalar(select(DirectoryGroupMap)) is None


def test_group_settings_stay_in_their_organisation(as_user, idp, settings, db):  # noqa: F811
    with db() as s:
        other = Tenant(name="Autre organisation")
        s.add(other)
        s.flush()
        foreign = SsoProvider(
            tenant_id=other.id, kind="oidc", label="Ailleurs", issuer="https://x.fr", client_id="c"
        )
        team = Team(tenant_id=other.id, name="Équipe d'ailleurs")
        s.add_all([foreign, team])
        s.commit()
        foreign_id, team_id = foreign.id, team.id
    settings.secret_key = "cle-de-test"
    sophie = as_user(ADMIN)
    assert sophie.get(f"/api/admin/sso/{foreign_id}/groups").status_code == 404
    assert (
        sophie.post(
            f"/api/admin/sso/{foreign_id}/groups",
            json={"group_id": "g", "label": "G", "role": "reader"},
        ).status_code
        == 404
    )
    # Une équipe d'une autre organisation n'est pas reliable
    mine = sophie.post(
        "/api/admin/sso",
        json={"kind": "oidc", "label": "Ici", "issuer": "https://idp.exemple.fr", "client_id": "c"},
    )
    assert mine.status_code == 201, mine.text
    pid = mine.json()["providers"][-1]["id"]
    assert (
        sophie.post(
            f"/api/admin/sso/{pid}/groups",
            json={"group_id": "g", "label": "G", "team_id": str(team_id)},
        ).status_code
        == 404
    )
