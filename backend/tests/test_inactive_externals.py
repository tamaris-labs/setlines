"""Comptes externes inactifs (0.1.2, #164) : désactivé par défaut, avertir puis effacer."""

from datetime import UTC, datetime, timedelta

from app.core.privacy import inactive_step

NOW = datetime(2027, 6, 1, tzinfo=UTC)


def test_steps_are_pure():
    old = NOW - timedelta(days=400)
    assert inactive_step(NOW - timedelta(days=10), None, NOW, 365, 30) == "keep"
    assert inactive_step(old, None, NOW, 365, 30) == "warn"
    warned = NOW - timedelta(days=10)
    assert inactive_step(old, warned, NOW, 365, 30) == "keep"
    assert inactive_step(old, NOW - timedelta(days=30), NOW, 365, 30) == "erase"
    # Revenu après l'avertissement : on oublie l'avertissement
    assert inactive_step(NOW - timedelta(days=2), warned, NOW, 365, 30) == "reset"


def _real_organisation(db):
    from app.models import Tenant

    with db() as s:  # une organisation réelle (la démonstration est remise à zéro chaque nuit)
        s.query(Tenant).update({Tenant.is_demo: False})
        s.commit()


def _run(db, settings, now):
    from app.core.privacy import purge_inactive_externals

    with db() as session:
        result = purge_inactive_externals(session, settings, now)
        session.commit()
    return result


def _member(db, name):
    from sqlalchemy import select

    from app.models import Membership, User

    with db() as s:
        return s.scalar(select(Membership).join(User).where(User.name == name))


def test_disabled_by_default_then_warn_and_erase_externals_only(client, db, settings):
    later = datetime.now(UTC) + timedelta(days=400)
    assert client.get("/api/admin/privacy/inactive").json() == {
        "enabled": False,
        "warn_days": 365,
        "erase_days": 30,
    }
    # Désactivé : rien, même un an plus tard
    assert _run(db, settings, later) == {"warned": 0, "erased": 0}
    # Démonstration : on ne l'active pas
    on = {"enabled": True, "warn_days": 365, "erase_days": 30}
    assert client.put("/api/admin/privacy/inactive", json=on).status_code == 409
    _real_organisation(db)
    assert client.put("/api/admin/privacy/inactive", json=on).json()["enabled"] is True
    assert client.put("/api/admin/privacy/inactive", json={**on, "warn_days": 5}).status_code == 422

    first = _run(db, settings, later)
    assert first["warned"] >= 1 and first["erased"] == 0
    karim = _member(db, "Karim Benali")  # prestataire
    assert karim is not None and karim.inactive_warned_at is not None
    assert _member(db, "Julie Bernard").inactive_warned_at is None  # membre : jamais concernée
    # Une seule fois
    assert _run(db, settings, later + timedelta(days=1))["warned"] == 0
    # Le délai écoulé sans connexion : effacé, le reste de l'organisation intact
    gone = _run(db, settings, later + timedelta(days=31))
    assert gone["erased"] == first["warned"]
    assert _member(db, "Karim Benali") is None
    assert _member(db, "Julie Bernard") is not None
    journal = client.get("/api/admin/security").json()
    assert journal is not None
