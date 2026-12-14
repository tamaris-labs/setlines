"""Certificat du relais de courriel vérifié (#299) : un relais au certificat autosigné est refusé,
rien ne part (lien de connexion compris)."""

from __future__ import annotations

import ssl

import pytest
from fake_relay import start

from app.core.auth import open_smtp, send_mail
from app.core.config import Settings


def _settings(port: int) -> Settings:
    return Settings(
        database_url="sqlite+pysqlite:///:memory:",
        smtp_host="127.0.0.1",
        smtp_port=port,
        smtp_security="starttls",
        smtp_from="setlines@exemple.fr",
    )


def test_starttls_refuse_un_certificat_invalide(tmp_path):
    port, state = start(tmp_path)
    with pytest.raises(ssl.SSLError):
        with open_smtp(_settings(port)) as smtp:
            smtp.sendmail("a@exemple.fr", ["b@exemple.fr"], "x")
    assert state["mail"] is False


def test_le_lien_ne_part_pas_vers_un_relais_douteux(tmp_path):
    port, state = start(tmp_path)
    with pytest.raises(ssl.SSLError):
        send_mail(_settings(port), "b@exemple.fr", "Lien", "corps")
    assert state["mail"] is False
