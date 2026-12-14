"""0.2.3, session Application : adresse mal réglée (A3), mode de messagerie (A6), courriel
d'essai (A7), double facteur facultatif en évaluation (A9), copie hors du serveur (A17),
phrase des sauvegardes (S5)."""

import json
import smtplib
import ssl

import pytest
from test_second_factor import enrol, open_link, real, secret_of  # noqa: F401

from app.core import auth
from app.core.auth import MailConfigError, is_local_host, open_smtp
from app.core.config import Settings
from app.core.privacy import collect
from app.identity import mailtest

PHRASE = "phrase-de-test-tres-longue-et-secrete"


# --- A3 : adresse mal réglée ---


def test_login_page_explains_a_wrong_address(anonymous, settings):
    settings.public_url = "https://setline.ma-commune.fr"
    wrong = anonymous.get("/api/auth/verify?token=x", headers={"host": "192.168.1.20"})
    assert "class=warn" in wrong.text and "192.168.1.20" in wrong.text
    assert "https://setline.ma-commune.fr" in wrong.text and "SETLINE_PUBLIC_URL" in wrong.text
    assert 'type="submit"' in wrong.text  # le bouton reste


def test_login_page_is_quiet_with_the_right_address(anonymous, settings):
    settings.public_url = "https://setline.ma-commune.fr"
    forwarded = {"host": "web", "x-forwarded-host": "setline.ma-commune.fr"}
    right = anonymous.get("/api/auth/verify?token=x", headers=forwarded)
    assert "class=warn" not in right.text
    settings.public_url = "http://localhost:5173"
    local = anonymous.get("/api/auth/verify?token=x", headers={"host": "localhost:5173"})
    assert "class=warn" not in local.text


# --- A6 : mode de connexion ---


@pytest.mark.parametrize(
    ("host", "local"),
    [
        ("127.0.0.1", True),
        ("10.0.0.5", True),
        ("192.168.1.9", True),
        ("relais", True),
        ("smtp.interne.local", True),
        ("smtp.office365.com", False),
        ("8.8.8.8", False),
    ],
)
def test_local_hosts(host, local):
    assert is_local_host(host) is local


class FakeSMTP:
    calls: list = []

    def __init__(self, host, port, timeout=None, **kw):
        FakeSMTP.calls.append(("open", type(self).__name__, host, port))

    def starttls(self, context=None):
        FakeSMTP.calls.append(("starttls",))

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, user, password):
        FakeSMTP.calls.append(("login", user))

    def send_message(self, message):
        FakeSMTP.calls.append(("send", message["To"]))


class FakeSSL(FakeSMTP):
    pass


@pytest.fixture()
def fake_smtp(monkeypatch):
    FakeSMTP.calls = []
    monkeypatch.setattr(auth.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(auth.smtplib, "SMTP_SSL", FakeSSL)
    return FakeSMTP


def configured(**kw) -> Settings:
    kw.setdefault("smtp_host", "smtp.exemple.fr")
    return Settings(database_url="sqlite+pysqlite:///:memory:", **kw)


def test_smtp_modes(fake_smtp):
    with open_smtp(configured()):
        pass
    assert fake_smtp.calls == [("open", "FakeSMTP", "smtp.exemple.fr", 587), ("starttls",)]
    fake_smtp.calls.clear()
    with open_smtp(configured(smtp_security="ssl", smtp_port=465)):
        pass
    assert fake_smtp.calls == [("open", "FakeSSL", "smtp.exemple.fr", 465)]
    fake_smtp.calls.clear()
    with open_smtp(configured(smtp_security="none", smtp_host="relais", smtp_port=25)):
        pass
    assert fake_smtp.calls == [("open", "FakeSMTP", "relais", 25)]  # pas de starttls


def test_no_encryption_only_on_a_local_network(fake_smtp):
    with pytest.raises(MailConfigError, match="réseau local"):
        open_smtp(configured(smtp_security="none"))
    with pytest.raises(MailConfigError, match="inconnu"):
        open_smtp(configured(smtp_security="tls13"))
    assert fake_smtp.calls == []


def test_send_mail_uses_the_mode(fake_smtp):
    settings = configured(smtp_security="ssl", smtp_port=465, smtp_user="u", smtp_password="p")
    assert auth.send_mail(settings, "a@b.fr", "Sujet", "Corps") is True
    assert ("login", "u") in fake_smtp.calls and ("send", "a@b.fr") in fake_smtp.calls
    with pytest.raises(MailConfigError):
        auth.send_mail(configured(smtp_security="none"), "a@b.fr", "Sujet", "Corps")


# --- A7 : courriel d'essai ---


def test_test_mail_success_and_failures(fake_smtp, monkeypatch):
    ok, message = mailtest.try_send(configured(), "admin@ville.test")
    assert ok and "admin@ville.test" in message
    assert ("send", "admin@ville.test") in fake_smtp.calls
    no_host = Settings(database_url="sqlite+pysqlite:///:memory:")
    ok, message = mailtest.try_send(no_host, "a@b.fr")
    assert not ok and "SETLINE_SMTP_HOST" in message

    def refuse(exc):
        def boom(settings):
            raise exc

        monkeypatch.setattr(mailtest, "open_smtp", boom)
        return mailtest.try_send(configured(smtp_password="secret-smtp"), "a@b.fr")

    cases = [
        (smtplib.SMTPAuthenticationError(535, b"no"), "identifiant"),
        (smtplib.SMTPNotSupportedError("no"), "STARTTLS"),
        (ssl.SSLError("WRONG_VERSION_NUMBER"), "chiffrement"),
        (smtplib.SMTPServerDisconnected("x"), "coupé"),
        (ConnectionRefusedError(), "Rien n'écoute"),
        (TimeoutError(), "dix secondes"),
        (MailConfigError("réseau local"), "réseau local"),
    ]
    for exc, word in cases:
        ok, message = refuse(exc)
        assert not ok and word in message, (exc, message)
        assert "secret-smtp" not in message


def test_test_mail_command(fake_smtp, monkeypatch, capsys):
    monkeypatch.setattr("app.core.config.get_settings", lambda: configured())
    assert mailtest.main(["admin@ville.test"]) == 0
    assert "envoyé" in capsys.readouterr().out
    assert mailtest.main(["pas-une-adresse"]) == 2


def test_test_mail_route(real, db, settings, monkeypatch, fake_smtp):  # noqa: F811
    settings.env = ""
    settings.smtp_host = "smtp.exemple.fr"
    settings.smtp_password = "secret-smtp"
    alice, _ = open_link(db, settings, "admin@ville.test")
    state = alice.get("/api/admin/mail").json()
    assert state["configured"] and state["security"] == "starttls"
    assert "secret-smtp" not in json.dumps(state) and "password" not in state
    sent = alice.post("/api/admin/mail/test").json()
    assert sent["ok"] and ("send", "admin@ville.test") in fake_smtp.calls  # à l'administrateur
    chloe, _ = open_link(db, settings, "membre@ville.test")
    assert chloe.get("/api/admin/mail").status_code == 403
    assert chloe.post("/api/admin/mail/test").status_code == 403


# --- A9 : double facteur facultatif en évaluation ---


def test_second_factor_is_optional_in_evaluation(real, db, settings):  # noqa: F811
    settings.env = ""
    c, _ = open_link(db, settings, "admin@ville.test")
    me = c.get("/api/auth/me").json()
    assert not me["second_factor_due"] and not me["second_factor_enabled"]
    assert c.get("/api/admin/security").json()["second_factor"]["evaluation"] is True
    assert not c.get("/api/me/second-factor").json()["required"]
    # Il reste possible de l'activer
    enrol(c, secret_of(c))
    assert c.get("/api/me/second-factor").json()["enabled"]


def test_second_factor_still_required_in_production(real, db, settings):  # noqa: F811
    assert settings.env == "production"
    c, _ = open_link(db, settings, "admin@ville.test")
    assert c.get("/api/auth/me").json()["second_factor_due"]
    assert c.get("/api/admin/security").status_code == 403


# --- A17 : aucune copie hors du serveur ---


def test_backup_without_remote_copy_warns(client, settings, tmp_path):
    settings.backup_state_dir = str(tmp_path)
    (tmp_path / "sauvegarde.json").write_text('{"date": "2099-01-01T00:00:00Z"}', encoding="utf-8")
    backup = client.get("/api/admin/security").json()["backup"]
    assert backup["no_copy"] is True and backup["remote_at"] is None
    (tmp_path / "copie.json").write_text('{"date": "2099-01-01T00:10:00Z"}', encoding="utf-8")
    backup = client.get("/api/admin/security").json()["backup"]
    assert backup["no_copy"] is False


# --- S5 : phrase des sauvegardes ---


def test_backup_phrase_flow(real, db, settings):  # noqa: F811
    settings.env = ""
    settings.backup_passphrase = PHRASE
    alice, _ = open_link(db, settings, "admin@ville.test")
    state = alice.get("/api/admin/backup-phrase").json()
    assert state == {"applicable": True, "confirmed_at": None, "reminder": False}  # essai
    shown = alice.post("/api/admin/backup-phrase/show")
    assert shown.json() == {"phrase": PHRASE} and shown.headers["cache-control"] == "no-store"
    done = alice.post("/api/admin/backup-phrase/confirm").json()
    assert done["confirmed_at"] and done["applicable"]
    assert alice.get("/api/admin/backup-phrase").json()["confirmed_at"]
    # Jamais dans l'export de l'organisation ni dans le journal d'activité
    with db() as s:
        exported = json.dumps(collect(s, real["tenant_id"]), default=str, ensure_ascii=False)
    assert PHRASE not in exported
    assert "Phrase des sauvegardes consultée" in exported
    assert PHRASE not in alice.get("/api/admin/export").text


def test_backup_phrase_reminder_in_production(real, db, settings):  # noqa: F811
    settings.backup_passphrase = PHRASE
    alice, _ = open_link(db, settings, "admin@ville.test")
    enrol(alice, secret_of(alice))  # production : le double facteur d'abord
    assert alice.get("/api/admin/backup-phrase").json()["reminder"] is True
    alice.post("/api/admin/backup-phrase/confirm")
    assert alice.get("/api/admin/backup-phrase").json()["reminder"] is False


def test_backup_phrase_not_applicable(real, db, settings):  # noqa: F811
    settings.env = ""
    alice, _ = open_link(db, settings, "admin@ville.test")
    # Pas de phrase sur ce serveur
    assert alice.get("/api/admin/backup-phrase").json()["applicable"] is False
    assert alice.post("/api/admin/backup-phrase/show").status_code == 404
    # Serveur d'hébergement de plusieurs organisations : la phrase est celle de l'hébergeur
    settings.backup_passphrase = PHRASE
    settings.platform_admins = "operateur@hebergeur.fr"
    assert alice.get("/api/admin/backup-phrase").json()["applicable"] is False
    assert alice.post("/api/admin/backup-phrase/show").status_code == 404
    assert alice.post("/api/admin/backup-phrase/confirm").status_code == 404


def test_backup_phrase_by_profile(real, db, settings, anonymous):  # noqa: F811
    settings.env = ""
    settings.backup_passphrase = PHRASE
    chloe, _ = open_link(db, settings, "membre@ville.test")
    assert chloe.get("/api/admin/backup-phrase").status_code == 403
    assert chloe.post("/api/admin/backup-phrase/show").status_code == 403
    assert chloe.post("/api/admin/backup-phrase/confirm").status_code == 403
    anonymous.cookies.clear()
    assert anonymous.get("/api/admin/backup-phrase").status_code == 401
    assert anonymous.post("/api/admin/backup-phrase/show").status_code == 401
    assert anonymous.post("/api/admin/backup-phrase/confirm").status_code == 401
    assert anonymous.get("/api/admin/mail").status_code == 401
    assert anonymous.post("/api/admin/mail/test").status_code == 401


def test_phrase_is_not_in_the_settings_repr():
    assert PHRASE not in repr(Settings(backup_passphrase=PHRASE))
    assert Settings(BACKUP_PASSPHRASE=PHRASE).backup_passphrase == PHRASE


def test_certificate_warning(client, settings, tmp_path):
    from datetime import UTC, datetime, timedelta

    settings.backup_state_dir = str(tmp_path)
    assert client.get("/api/admin/security").json()["certificate"] is None  # fichier absent
    soon = (datetime.now(UTC) + timedelta(days=12)).isoformat()
    (tmp_path / "certificat.json").write_text(
        json.dumps({"mode": "client", "nom": "setline.x.fr", "expire_le": soon, "jours": 90}),
        encoding="utf-8",
    )
    cert = client.get("/api/admin/security").json()["certificate"]
    assert cert["warn"] is True and cert["days"] in (11, 12) and cert["mode"] == "client"
    later = (datetime.now(UTC) + timedelta(days=80)).isoformat()
    (tmp_path / "certificat.json").write_text(json.dumps({"expire_le": later}), encoding="utf-8")
    assert client.get("/api/admin/security").json()["certificate"]["warn"] is False
    (tmp_path / "certificat.json").write_text("pas du json", encoding="utf-8")
    assert client.get("/api/admin/security").json()["certificate"] is None


def test_aucun_is_the_french_name_of_none(fake_smtp):
    with open_smtp(configured(smtp_security="aucun", smtp_host="relais", smtp_port=25)):
        pass
    assert fake_smtp.calls == [("open", "FakeSMTP", "relais", 25)]
    with pytest.raises(MailConfigError, match="réseau local"):
        open_smtp(configured(smtp_security="aucun"))


def test_phrase_read_from_the_api_environment(monkeypatch):
    monkeypatch.setenv("SETLINE_BACKUP_PASSPHRASE", PHRASE)
    assert Settings().backup_passphrase == PHRASE
