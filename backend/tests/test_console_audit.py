"""Console en lecture seule pour l'audit (lot AU3, rc.21, #167)."""

import pytest
from conftest import _app, link_login
from sqlalchemy import select

AUDITOR = "audit@setlines.fr"


@pytest.fixture()
def auditor(settings, client):
    """Un auditeur connecté par un vrai lien depuis l'organisation d'exploitation ; `factor`
    simule le double facteur passé (ou non) par la session."""
    from app.core.auth import login_link
    from app.core.db import get_session as dep
    from app.identity.security import limiter
    from app.models import AccountType, Membership, Tenant, User, UserSession

    settings.platform_admins = "ops@setlines.fr"
    settings.platform_auditors = AUDITOR
    limiter.reset()

    def make(factor: str | None):
        session = next(_app().dependency_overrides[dep]())
        user = session.scalar(select(User).where(User.email == AUDITOR))
        if user is None:
            tenant = Tenant(name="Setlines (audit)")
            user = User(email=AUDITOR, name="Audit Setlines")
            session.add_all([tenant, user])
            session.flush()
            session.add(
                Membership(tenant_id=tenant.id, user_id=user.id, account_type=AccountType.member)
            )
        link = login_link(session, settings, user)
        session.commit()
        c = link_login(link)
        for row in session.scalars(select(UserSession).where(UserSession.user_id == user.id)):
            row.factor = factor
        session.commit()
        return c

    return make


def test_the_auditor_reads_the_console_and_changes_nothing(auditor):
    c = auditor("totp")
    me = c.get("/api/auth/me").json()
    assert me["platform_admin"] is True and me["platform_read_only"] is True
    assert c.get("/api/platform/tenants").status_code == 200
    assert c.get("/api/platform/overview").status_code == 200
    refused = c.post("/api/platform/tenants", json={"name": "Essai", "admin_email": "a@b.fr"})
    assert refused.status_code == 403
    assert "lecture seule" in refused.json()["detail"]
    body = {
        "message": "Maintenance",
        "message_en": None,
        "starts_at": "2030-01-01T00:00:00Z",
        "ends_at": "2030-01-01T01:00:00Z",
    }
    assert c.post("/api/platform/maintenance", json=body).status_code == 403


def test_no_console_without_the_second_factor(auditor):
    c = auditor(None)
    assert c.get("/api/auth/me").json()["platform_admin"] is False
    assert c.get("/api/platform/tenants").status_code == 404


def test_an_operator_is_never_read_only(operator):
    me = operator.get("/api/auth/me").json()
    assert me["platform_admin"] is True and me["platform_read_only"] is False
