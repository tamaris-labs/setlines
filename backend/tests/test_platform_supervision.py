"""Supervision depuis la console (rc.21.1, lot SE de #172) : journal des actions, retours de
toutes les organisations, activité par organisation (agrégats) et sessions d'opérateur."""

import uuid
from datetime import UTC, datetime, timedelta

from conftest import OPS
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_console_audit import auditor  # noqa: F401  (fixture)

from app.main import app
from app.models import Feedback, FeedbackKind, Tenant, User, UserSession

ROUTES = [
    ("get", "/api/platform/journal"),
    ("get", "/api/platform/activity"),
    ("get", "/api/platform/sessions"),
    ("get", "/api/platform/feedback?status=new"),
]


def test_supervision_is_for_operators_only(as_user, settings):
    settings.platform_admins = "operateur@exemple.fr"
    for name in ("Sophie Garnier", "Julie Bernard", "Karim Benali", "Thomas Roux"):
        c = as_user(name)
        for method, url in ROUTES:
            assert getattr(c, method)(url).status_code == 404, (name, url)
    anonymous = TestClient(app)
    for method, url in ROUTES:
        assert getattr(anonymous, method)(url).status_code in (401, 404)


def test_the_auditor_reads_but_neither_marks_nor_revokes(auditor, db):  # noqa: F811
    c = auditor("totp")
    for _, url in ROUTES:
        assert c.get(url).status_code == 200, url
    with db() as s:
        f = s.scalars(select(Feedback)).first()
        fid = f.id if f else "00000000-0000-0000-0000-000000000000"
    assert (
        c.post(f"/api/platform/feedback/{fid}/status", json={"status": "done"}).status_code == 403
    )


def test_feedback_filter_mark_done_and_github_link(operator, db):
    with db() as s:
        tenant = s.scalar(select(Tenant).where(Tenant.name.not_like("Setlines%")))
        f = Feedback(
            tenant_id=tenant.id,
            kind=FeedbackKind(next(iter(FeedbackKind.__members__.values()))),
            title="Le Gantt se fige",
            message="détail personnel",
            github_issue_url="https://github.com/tamaris-labs/setlines/issues/999",
        )
        s.add(f)
        s.commit()
        fid = str(f.id)
    new = operator.get("/api/platform/feedback?status=new").json()
    row = next(r for r in new if r["id"] == fid)
    assert row["github_issue_url"].endswith("/issues/999") and "message" not in row
    assert operator.get("/api/platform/feedback?status=nimporte").status_code == 422
    done = operator.post(f"/api/platform/feedback/{fid}/status", json={"status": "done"})
    assert done.status_code == 200 and done.json()["status"] == "done"
    assert all(r["id"] != fid for r in operator.get("/api/platform/feedback?status=new").json())
    journal = operator.get("/api/platform/journal").json()
    assert any(e["action"] == "Retour marqué done" and e["tenant"] for e in journal["entries"])
    only = operator.get("/api/platform/journal", params={"action": "Retour marqué done"}).json()
    assert only["entries"] and {e["action"] for e in only["entries"]} == {"Retour marqué done"}
    assert "Retour marqué done" in only["actions"]


def test_operations_are_journaled_without_an_organisation(operator, settings, tmp_path):
    settings.operations_dir = str(tmp_path)
    assert operator.post("/api/platform/operations", json={"action": "controle"}).status_code == 200
    entry = operator.get("/api/platform/journal").json()["entries"][0]
    assert entry["tenant"] is None and entry["who"] == "Équipe Setlines"
    assert entry["action"] == "Contrôle de la plateforme"


def test_activity_counts_people_and_flags_a_sleeping_trial(operator, db):
    with db() as s:
        tenant = s.scalar(
            select(Tenant).where(Tenant.name.not_like("Setlines%"), Tenant.is_demo.is_(False))
        )
        if tenant is None:
            tenant = Tenant(name="Essai qui dort")
            s.add(tenant)
        tenant.expires_at = datetime.now(UTC) + timedelta(days=20)
        s.commit()
        tid = str(tenant.id)
    rows = {r["id"]: r for r in operator.get("/api/platform/activity").json()}
    row = rows[tid]
    assert row["trial"] is True and row["asleep"] is True and row["active_7"] == 0
    assert set(row) >= {"members", "active_30", "last_seen", "storage_mb", "ai_questions_30"}
    # Ni contenu ni nom de personne : des nombres et des dates
    assert not any(isinstance(v, str) and "@" in v for v in row.values())


def test_operator_sessions_list_and_revoke(operator, db, settings):
    mine = operator.get("/api/platform/sessions").json()
    assert mine and all(s["role"] == "operateur" for s in mine)
    current = next(s for s in mine if s["current"])
    refused = operator.post(f"/api/platform/sessions/{current['id']}/revoke")
    assert refused.status_code == 409
    # Une seconde connexion du même opérateur, sur un autre appareil
    with db() as s:
        user = s.scalar(select(User).where(User.email == OPS))
        other = UserSession(
            tenant_id=s.scalar(select(UserSession.tenant_id).where(UserSession.user_id == user.id)),
            user_id=user.id,
            token_hash="x" * 64,
            expires_at=datetime.now(UTC) + timedelta(days=1),
            method="lien",
            user_agent="Mozilla/5.0 Firefox/130",
        )
        s.add(other)
        s.commit()
        other_id = str(other.id)
    listed = {s["id"]: s for s in operator.get("/api/platform/sessions").json()}
    assert listed[other_id]["browser"] == "Firefox" and not listed[other_id]["current"]
    after = operator.post(f"/api/platform/sessions/{other_id}/revoke")
    assert after.status_code == 200 and other_id not in {s["id"] for s in after.json()}
    with db() as s:
        assert s.get(UserSession, uuid.UUID(other_id)) is None
    assert operator.post(f"/api/platform/sessions/{other_id}/revoke").status_code == 404
    journal = operator.get("/api/platform/journal").json()["entries"]
    assert any(e["action"] == "Session révoquée" for e in journal)
