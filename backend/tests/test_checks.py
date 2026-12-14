"""Contrôles d'installation au démarrage."""

import pytest

from app.core.checks import UnsafeInstallation, check
from app.core.config import Settings


def prod(**extra):
    base = {
        "seed_demo": False,
        "demo_login": False,
        "public_url": "https://setline.commune.fr",
        "cookie_secure": True,
        "secret_key": "x" * 40,
        "smtp_host": "smtp.commune.fr",
        "links_in_log": False,
        "sso_bypass": False,
        "outbound_allow_private": True,
        "platform_admins": "",
    }
    return Settings(**{**base, **extra})


def test_a_clean_production_install_has_no_warning():
    assert check(prod(), real_organisations=1) == []


def test_demo_login_next_to_real_data_blocks_startup():
    with pytest.raises(UnsafeInstallation, match="SETLINE_DEMO_LOGIN"):
        check(prod(demo_login=True), real_organisations=2)
    # Démonstration seule : autorisée
    assert check(prod(demo_login=True), real_organisations=0) == []
    # Choix assumé
    assert check(prod(demo_login=True, allow_demo_with_real_data=True), real_organisations=2) == []


def test_missing_or_weak_settings_are_reported():
    warnings = check(
        prod(
            secret_key=None, cookie_secure=False, smtp_host=None, links_in_log=True, seed_demo=True
        ),
        real_organisations=1,
    )
    text = " ".join(warnings)
    for name in ("SECRET_KEY", "COOKIE_SECURE", "SMTP", "SEED_DEMO"):
        assert name in text
    assert any("32 caractères" in w for w in check(prod(secret_key="court"), 1))


def test_links_in_the_log_must_be_declared():
    """T-02 : sans SMTP, un lien de connexion au journal ouvre le compte à qui lit le journal."""
    with pytest.raises(UnsafeInstallation, match="SETLINE_LINKS_IN_LOG"):
        check(prod(smtp_host=None), real_organisations=0)
    assert any("SMTP" in w for w in check(prod(smtp_host=None, links_in_log=True), 0))
    # Démonstration : les profils se choisissent sans lien
    assert check(prod(smtp_host=None, demo_login=True), real_organisations=0)


def test_hosting_several_organisations_warns_about_internal_calls():
    """T-07 : plusieurs organisations sur un serveur, appels vers le réseau interne à fermer."""
    warned = check(prod(platform_admins="ops@setlines.fr"), real_organisations=2)
    assert any("SETLINE_OUTBOUND_ALLOW_PRIVATE" in w for w in warned)
    assert check(prod(platform_admins="ops@setlines.fr", outbound_allow_private=False), 2) == []
    assert any("SSO_BYPASS" in w for w in check(prod(sso_bypass=True), real_organisations=1))


def test_production_mode_blocks_on_any_warning():
    """B-08 (rc.25) : SETLINE_ENV=production rend bloquant tout avertissement ; la clé courte
    est vue même en HTTP."""
    assert check(prod(env="production"), real_organisations=1) == []
    with pytest.raises(UnsafeInstallation, match="SETLINE_SECRET_KEY trop courte"):
        check(prod(env="production", secret_key="court"), real_organisations=1)
    with pytest.raises(UnsafeInstallation, match="SETLINE_SECRET_KEY trop courte"):
        check(
            prod(env="production", secret_key="court", public_url="http://intranet"),
            real_organisations=1,
        )
    with pytest.raises(UnsafeInstallation, match="COOKIE_SECURE"):
        check(prod(env="production", cookie_secure=False), real_organisations=1)
    # Hors production : le même réglage n'est qu'un avertissement
    assert check(prod(secret_key="court"), real_organisations=1)


def test_api_documentation_only_in_development(anonymous):
    """B-08 (rc.25) : /docs et /openapi.json absents hors développement ; CORS sans « * »."""
    from fastapi.middleware.cors import CORSMiddleware

    from app.main import app

    assert anonymous.get("/docs").status_code == 404
    assert anonymous.get("/openapi.json").status_code == 404
    cors = next(m for m in app.user_middleware if m.cls is CORSMiddleware)
    assert "*" not in cors.kwargs["allow_headers"]


class _Account:
    """Session factice : connexion PostgreSQL d'un compte donné (B-19)."""

    def __init__(self, superuser: bool, bypass: bool = False):
        self.row = ("setline", superuser, bypass)

    def get_bind(self):
        return type("Bind", (), {"dialect": type("D", (), {"name": "postgresql"})()})()

    def execute(self, _query):
        return type("R", (), {"one": lambda _self: self.row})()


def test_superuser_connection_is_refused_outside_development():
    from app.core.checks import check_database_account

    with pytest.raises(UnsafeInstallation, match="setline_api"):
        check_database_account(_Account(superuser=True), Settings(env=""))
    with pytest.raises(UnsafeInstallation):
        check_database_account(_Account(superuser=False, bypass=True), Settings(env="production"))
    check_database_account(_Account(superuser=True), Settings(env="development"))
    check_database_account(_Account(superuser=False), Settings(env="production"))
