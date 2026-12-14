"""Contrôles du démarrage propres au kit (0.2.3) : valeurs d'exemple, concordance du nom, du
certificat et de l'adresse publique, échéance du certificat de l'organisation."""

import json

import pytest

from app.core.checks import (
    UnsafeInstallation,
    certificate_notice,
    check,
    check_example_values,
    check_tls,
)
from app.core.config import Settings


def kit(**extra):
    base = {
        "seed_demo": False,
        "demo_login": False,
        "public_url": "https://setline.commune.fr",
        "cookie_secure": True,
        "secret_key": "x" * 40,
        "smtp_host": "smtp.commune.fr",
        "smtp_from": "Setlines <no-reply@commune.fr>",
        "links_in_log": False,
        "admin_email": "dsi@commune.fr",
        "admin_name": "Camille Martin",
        "organisation": "Commune de Saint-Essai",
        "env": "evaluation",
    }
    return Settings(**{**base, **extra})


HTTPS = {"SETLINE_TLS": "interne", "SETLINE_DOMAIN": "setline.commune.fr"}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("public_url", "https://setline.ma-commune.fr"),
        ("admin_email", "dsi@ma-commune.fr"),
        ("admin_name", "Prénom Nom"),
        ("organisation", "Commune de Ma-Commune"),
        ("smtp_from", "Setlines <no-reply@ma-commune.fr>"),
    ],
)
def test_example_values_block_startup(field, value):
    """A2, B1, G1 : les valeurs d'exemple de .env.example ne démarrent pas, avant toute écriture."""
    env_name = "SETLINE_" + field.upper()
    with pytest.raises(UnsafeInstallation, match=env_name):
        check_example_values(kit(**{field: value}))
    # En production, aussi sur une instance déjà en service
    with pytest.raises(UnsafeInstallation, match="exemple"):
        check(kit(env="production", **{field: value}), real_organisations=1, environ=HTTPS)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("admin_email", "dsi@ma-commune.fr"),
        ("admin_name", "Prénom Nom"),
        ("organisation", "Commune de Ma-Commune"),
    ],
)
def test_an_instance_in_service_is_warned_not_refused(field, value):
    """Mise à jour d'une 0.2.2 qui avait gardé un nom d'exemple : avertie, pas arrêtée."""
    warnings = check(kit(**{field: value}), real_organisations=1, environ=HTTPS)
    assert any("SETLINE_" + field.upper() in w for w in warnings)
    assert check_example_values(kit(**{field: value}), first_start=False)


def test_example_public_address_is_always_refused():
    with pytest.raises(UnsafeInstallation, match="SETLINE_PUBLIC_URL"):
        check(kit(public_url="https://setline.ma-commune.fr"), real_organisations=1, environ={})


def test_example_values_are_accepted_in_development_and_a_real_install_starts():
    check_example_values(kit(env="development", admin_email="dsi@ma-commune.fr"))
    assert check(kit(), real_organisations=1, environ=HTTPS) == []
    # Expéditeur d'exemple sans serveur d'envoi : rien n'est envoyé, rien à refuser
    check_example_values(kit(smtp_host=None, smtp_from="x <a@ma-commune.fr>"))


@pytest.mark.parametrize("mode", ["letsencrypt", "client", "interne"])
def test_https_modes_require_the_public_url_to_match_the_served_name(mode):
    environ = {"SETLINE_TLS": mode, "SETLINE_DOMAIN": "setline.commune.fr"}
    assert check_tls(kit(), environ) == []
    assert check_tls(kit(public_url="https://setline.commune.fr:443/"), environ) == []
    for url in (
        "https://192.168.1.20",
        "http://setline.commune.fr",
        "https://setline.commune.fr:8443",
        "https://autre.commune.fr",
    ):
        with pytest.raises(UnsafeInstallation, match="SETLINE_PUBLIC_URL"):
            check_tls(kit(public_url=url), environ)
    with pytest.raises(UnsafeInstallation, match="SETLINE_DOMAIN est vide"):
        check_tls(kit(), {"SETLINE_TLS": mode, "SETLINE_DOMAIN": ""})


def test_internal_certificate_serves_an_ip_address():
    environ = {"SETLINE_TLS": "interne", "SETLINE_DOMAIN": "192.168.1.20"}
    assert check_tls(kit(public_url="https://192.168.1.20"), environ) == []


def test_local_mode_is_http_on_the_machine_only_and_blocked_in_production():
    environ = {"SETLINE_TLS": "local", "SETLINE_DOMAIN": ""}
    local = kit(public_url="http://localhost:8080", cookie_secure=False)
    assert any("dépannage" in w for w in check_tls(local, environ))
    with pytest.raises(UnsafeInstallation, match="http://localhost"):
        check_tls(kit(public_url="http://192.168.1.20:8080"), environ)
    with pytest.raises(UnsafeInstallation, match="production"):
        check(
            kit(public_url="http://localhost:8080", cookie_secure=False, env="production"),
            real_organisations=1,
            environ=environ,
        )


def test_unknown_mode_is_refused_and_older_installs_are_left_alone():
    with pytest.raises(UnsafeInstallation, match="inconnu"):
        check_tls(kit(), {"SETLINE_TLS": "auto", "SETLINE_DOMAIN": "setline.commune.fr"})
    # Avant la 0.2.3, ou derrière le frontal du VPS : aucun SETLINE_TLS
    assert check_tls(kit(public_url="http://serveur:8080"), {}) == []


def test_https_with_insecure_cookie_blocks_production():
    with pytest.raises(UnsafeInstallation, match="COOKIE_SECURE"):
        check(kit(cookie_secure=False, env="production"), real_organisations=1, environ=HTTPS)


def test_certificate_close_to_expiry_is_logged_without_blocking(tmp_path, caplog):
    state = tmp_path / "certificat.json"
    settings = kit(backup_state_dir=str(tmp_path), env="production")
    assert certificate_notice(settings) is None  # pas de relevé : rien
    state.write_text(json.dumps({"nom": "setline.commune.fr", "jours": 120}), encoding="utf-8")
    assert certificate_notice(settings) is None
    state.write_text(json.dumps({"nom": "setline.commune.fr", "jours": 12}), encoding="utf-8")
    assert "expire dans 12 jour" in certificate_notice(settings)
    # Même en production, un certificat qui expire n'empêche pas de redémarrer pour le remplacer
    assert check(settings, real_organisations=1, environ=HTTPS) == []
    assert "certs/cert.pem" in caplog.text
    state.write_text(json.dumps({"nom": "setline.commune.fr", "jours": -1}), encoding="utf-8")
    assert "a expiré" in certificate_notice(settings)
    state.write_text("illisible", encoding="utf-8")
    assert certificate_notice(settings) is None
