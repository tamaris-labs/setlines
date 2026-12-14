"""Contrôle de la démo réelle après déploiement (0.6.3, lot 0) : profils ouverts avec leurs droits,
modules de la licence, échec dit sans s'arrêter au premier."""

from app.core.extensions import FEATURES, REGISTRY
from app.platform import controle_demo


def test_demo_profiles_open_and_licence_modules(db, settings):
    with db() as session:
        result = controle_demo.check(session, settings)
        session.rollback()
    assert result["ok"], result
    orgs = result["organisations"]
    assert orgs and all(o["profils"] > 0 and o["echecs"] == 0 for o in orgs)
    if REGISTRY.present:  # licence ouverte par la fixture des tests de l'image Pro
        assert all(o["modules"] == sorted(FEATURES) for o in orgs)
        assert controle_demo.missing(result, set(FEATURES)) == []


def test_missing_modules_without_licence(db, settings, no_licence):
    with db() as session:
        result = controle_demo.check(session, settings)
        session.rollback()
    assert all(o["modules"] == [] for o in result["organisations"])
    gaps = controle_demo.missing(result, {"webhooks"})
    assert gaps and all(g.endswith(": webhooks") for g in gaps)


def test_failing_profile_is_reported(db, settings, monkeypatch):
    import app.portfolio.api as api

    def broken(ctx, *args, **kwargs):
        raise RuntimeError("panne simulée")

    monkeypatch.setattr(api, "portfolio_summary", broken)
    with db() as session:
        result = controle_demo.check(session, settings)
        session.rollback()
    assert not result["ok"]
    assert any(o["erreurs"].get("RuntimeError") for o in result["organisations"])


def test_trial_instance_without_demo(db, settings):
    from sqlalchemy import update

    from app.models import Tenant

    with db() as session:
        session.execute(update(Tenant).values(is_demo=False))
        assert not controle_demo.check(session, settings)["ok"]
        trial = controle_demo.check(session, settings, demo=False)
        session.rollback()
    assert trial["ok"] and len(trial["organisations"]) == 1
