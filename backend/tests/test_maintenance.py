"""Bandeau de maintenance (rc.21.1, lot SF de #172) : créé par un opérateur, lu par tous, même
avant la connexion, dans la langue de l'écran ; copié pour la démonstration."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from test_console_audit import auditor  # noqa: F401  (fixture)

from app.main import app


def _body(**extra):
    start = datetime.now(UTC) + timedelta(hours=2)
    return {
        "message": "Mise à jour de Setlines : coupure de 10 minutes.",
        "message_en": "Setlines update: 10-minute interruption.",
        "starts_at": start.isoformat(),
        "ends_at": (start + timedelta(hours=1)).isoformat(),
        **extra,
    }


def test_only_operators_announce_a_maintenance(as_user, auditor, settings):  # noqa: F811
    settings.platform_admins = "operateur@exemple.fr"
    for name in ("Sophie Garnier", "Julie Bernard", "Karim Benali"):
        c = as_user(name)
        assert c.post("/api/platform/maintenance", json=_body()).status_code == 404
        assert c.get("/api/platform/maintenance").status_code == 404
    read_only = auditor("totp")
    assert read_only.get("/api/platform/maintenance").status_code == 200
    assert read_only.post("/api/platform/maintenance", json=_body()).status_code == 403


def test_announced_then_shown_everywhere_in_the_screen_language(operator, as_user, settings):
    made = operator.post("/api/platform/maintenance", json=_body())
    assert made.status_code == 201, made.text
    notice = made.json()[0]
    assert notice["ongoing"] is False and notice["author"] == "Équipe Setlines"
    # Avant la connexion, et pour toute personne connectée, sans l'auteur
    public = TestClient(app).get("/api/maintenance").json()
    assert public[0]["message"].startswith("Mise à jour") and "author" not in public[0]
    english = TestClient(app).get("/api/maintenance", headers={"X-Setline-Lang": "en"}).json()
    assert english[0]["message"] == "Setlines update: 10-minute interruption."
    assert as_user("Karim Benali").get("/api/maintenance").json()[0]["ongoing"] is False
    journal = operator.get("/api/platform/journal").json()["entries"]
    assert any(e["action"] == "Bandeau de maintenance" for e in journal)
    gone = operator.delete(f"/api/platform/maintenance/{notice['id']}")
    assert gone.status_code == 200 and gone.json() == []
    assert TestClient(app).get("/api/maintenance").json() == []


def test_dates_are_checked(operator):
    now = datetime.now(UTC)
    for bad in (
        {
            "ends_at": (now + timedelta(hours=1)).isoformat(),
            "starts_at": (now + timedelta(hours=2)).isoformat(),
        },
        {
            "starts_at": (now - timedelta(hours=3)).isoformat(),
            "ends_at": (now - timedelta(hours=1)).isoformat(),
        },
        {"starts_at": now.isoformat(), "ends_at": (now + timedelta(days=20)).isoformat()},
    ):
        assert operator.post("/api/platform/maintenance", json=_body(**bad)).status_code == 422
    assert operator.post("/api/platform/maintenance", json=_body(message="x")).status_code == 422
