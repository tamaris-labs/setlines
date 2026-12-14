"""Courriel par Microsoft 365 avec OAuth 2.0 (0.6.0, lot 0) : jeton d'application d'Entra ID,
gardé en mémoire et renouvelé avant expiration, présenté par XOAUTH2 ; refus dits en clair et
jamais le secret. Faux serveur d'authentification, rien sur un vrai locataire."""

from __future__ import annotations

import base64
import smtplib

import httpx
import pytest

from app.core import auth, mail_oauth
from app.core.config import Settings
from app.identity import mailtest

SECRET = "secret-de-test"


def oauth(**kw) -> Settings:
    base = {
        "database_url": "sqlite+pysqlite:///:memory:",
        "smtp_host": "smtp.office365.com",
        "smtp_auth": "oauth2",
        "smtp_oauth_tenant": "locataire-1",
        "smtp_oauth_client_id": "appli-1",
        "smtp_oauth_client_secret": SECRET,
        "smtp_user": "projets@commune.fr",
    }
    base.update(kw)
    return Settings(**base)


class Authority:
    """Faux point d'émission d'Entra ID : compte les demandes, répond ce qu'on lui dit."""

    def __init__(self, status=200, body=None, fail=False):
        self.calls: list[tuple[str, dict]] = []
        self.status, self.fail = status, fail
        self.body = body if body is not None else {"access_token": "jeton-1", "expires_in": 3600}

    def __call__(self, url, data):
        self.calls.append((url, data))
        if self.fail:
            raise httpx.ConnectError("injoignable")
        return httpx.Response(self.status, json=self.body)


@pytest.fixture(autouse=True)
def empty_cache():
    mail_oauth.forget()
    yield
    mail_oauth.forget()


def test_token_is_asked_with_client_credentials_and_kept_until_near_expiry():
    authority, clock = Authority(), [1000.0]
    token = mail_oauth.access_token(oauth(), post=authority, now=lambda: clock[0])
    assert token == "jeton-1"
    url, data = authority.calls[0]
    assert url == "https://login.microsoftonline.com/locataire-1/oauth2/v2.0/token"
    assert data["grant_type"] == "client_credentials"
    assert data["scope"] == "https://outlook.office365.com/.default"
    # Encore valide : pris dans le cache
    clock[0] += 3600 - 301
    mail_oauth.access_token(oauth(), post=authority, now=lambda: clock[0])
    assert len(authority.calls) == 1
    # Moins de cinq minutes avant l'expiration : renouvelé
    clock[0] += 2
    mail_oauth.access_token(oauth(), post=authority, now=lambda: clock[0])
    assert len(authority.calls) == 2


def test_missing_settings_are_named():
    with pytest.raises(mail_oauth.MailTokenError) as err:
        mail_oauth.access_token(oauth(smtp_oauth_client_secret=None, smtp_user=None))
    assert "SETLINE_SMTP_OAUTH_CLIENT_SECRET" in str(err.value)
    assert "SETLINE_SMTP_USER" in str(err.value)


def test_unknown_auth_mode_is_refused():
    with pytest.raises(mail_oauth.MailTokenError):
        mail_oauth.auth_mode(oauth(smtp_auth="ntlm"))


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (
            {"error": "invalid_client", "error_description": f"AADSTS7000215: bad {SECRET}"},
            "secret",
        ),
        ({"error": "invalid_request", "error_description": "AADSTS90002: Tenant"}, "locataire"),
        ({"error": "server_error"}, "refusé"),
    ],
)
def test_refusal_is_explained_without_the_secret(body, expected):
    with pytest.raises(mail_oauth.MailTokenError) as err:
        mail_oauth.access_token(oauth(), post=Authority(status=400, body=body))
    message = str(err.value)
    assert expected in message
    assert SECRET not in message


def test_unreachable_authority_says_so():
    with pytest.raises(mail_oauth.MailTokenError) as err:
        mail_oauth.access_token(oauth(), post=Authority(fail=True))
    assert "login.microsoftonline.com" in str(err.value)


class FakeSMTP:
    calls: list = []

    def __init__(self, host, port, timeout=None, **kw):
        FakeSMTP.calls.append(("open", host, port))

    def starttls(self, context=None):
        FakeSMTP.calls.append(("starttls",))

    def ehlo_or_helo_if_needed(self):
        pass

    def auth(self, mechanism, authobject, initial_response_ok=True):
        FakeSMTP.calls.append(("auth", mechanism, authobject()))
        if getattr(FakeSMTP, "refuse", False):
            raise smtplib.SMTPAuthenticationError(535, b"5.7.3 Authentication unsuccessful")

    def login(self, user, password):
        FakeSMTP.calls.append(("login", user))

    def send_message(self, message):
        FakeSMTP.calls.append(("send", message["To"]))

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture()
def fake_smtp(monkeypatch):
    FakeSMTP.calls, FakeSMTP.refuse = [], False
    monkeypatch.setattr(auth.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(mail_oauth, "_post", Authority())
    return FakeSMTP


def test_send_mail_presents_the_token_by_xoauth2(fake_smtp):
    assert auth.send_mail(oauth(), "dsi@commune.fr", "Objet", "Texte")
    kinds = [c[0] for c in fake_smtp.calls]
    assert kinds == ["open", "starttls", "auth", "send"]
    _, mechanism, payload = fake_smtp.calls[2]
    assert mechanism == "XOAUTH2"
    assert payload == "user=projets@commune.fr\x01auth=Bearer jeton-1\x01\x01"
    assert base64.b64encode(payload.encode())  # smtplib encode la chaîne
    assert not any(c[0] == "login" for c in fake_smtp.calls)


def test_password_mode_is_unchanged(fake_smtp):
    settings = oauth(smtp_auth="password", smtp_password="mdp")
    assert auth.send_mail(settings, "dsi@commune.fr", "Objet", "Texte")
    assert ("login", "projets@commune.fr") in fake_smtp.calls


def test_mail_test_explains_a_refused_token(fake_smtp):
    fake_smtp.refuse = True
    ok, message = mailtest.try_send(oauth(), "dsi@commune.fr")
    assert not ok
    assert "SMTP.SendAsApp" in message
    assert SECRET not in message


def test_mail_test_explains_a_refused_application(fake_smtp, monkeypatch):
    refusing = Authority(status=401, body={"error": "invalid_client"})
    monkeypatch.setattr(mail_oauth, "_post", refusing)
    ok, message = mailtest.try_send(oauth(), "dsi@commune.fr")
    assert not ok and "SETLINE_SMTP_OAUTH_CLIENT_ID" in message
