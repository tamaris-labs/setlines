"""Envoi par Microsoft 365 avec OAuth 2.0 (0.6.0, lot 0).

Microsoft coupe l'authentification simple (identifiant et mot de passe) de SMTP en fin d'année :
le serveur obtient alors un jeton d'application par le flux « client credentials » d'Entra ID
et le présente au serveur SMTP par le mécanisme XOAUTH2, sur le même chemin qu'aujourd'hui
(`open_smtp`). Réglé dans `.env` seulement, aucune colonne :

    SETLINE_SMTP_AUTH=oauth2
    SETLINE_SMTP_OAUTH_TENANT=<identifiant du locataire>
    SETLINE_SMTP_OAUTH_CLIENT_ID=<identifiant de l'application>
    SETLINE_SMTP_OAUTH_CLIENT_SECRET=<secret de l'application>
    SETLINE_SMTP_USER=<boîte d'envoi autorisée>

Le jeton reste en mémoire du processus et se renouvelle cinq minutes avant son expiration. Le
secret et le jeton ne sont jamais écrits au journal ni dans un message d'erreur.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from app.core.config import Settings

#: Modes d'authentification au serveur SMTP
AUTH_MODES = ("password", "oauth2")
#: Point d'émission des jetons d'Entra ID ; portée du serveur SMTP d'Exchange Online
TOKEN_URL = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
SCOPE = "https://outlook.office365.com/.default"
#: Marge avant l'expiration : un jeton qui finit dans moins de cinq minutes est renouvelé
MARGIN_S = 300


class MailTokenError(ValueError):
    """Jeton refusé ou réglage incomplet ; le message dit quoi corriger, sans secret."""


@dataclass
class _Token:
    value: str
    expires_at: float


_cache: dict[tuple[str, str], _Token] = {}
_lock = threading.Lock()


def auth_mode(settings: Settings) -> str:
    mode = (settings.smtp_auth or "password").strip().lower()
    if mode not in AUTH_MODES:
        raise MailTokenError(
            f"SETLINE_SMTP_AUTH « {settings.smtp_auth} » inconnu : password ou oauth2"
        )
    return mode


def missing(settings: Settings) -> list[str]:
    """Variables à renseigner pour le mode OAuth 2.0."""
    pairs = (
        ("SETLINE_SMTP_OAUTH_TENANT", settings.smtp_oauth_tenant),
        ("SETLINE_SMTP_OAUTH_CLIENT_ID", settings.smtp_oauth_client_id),
        ("SETLINE_SMTP_OAUTH_CLIENT_SECRET", settings.smtp_oauth_client_secret),
        ("SETLINE_SMTP_USER", settings.smtp_user),
    )
    return [name for name, value in pairs if not value]


Poster = Callable[[str, dict[str, str]], httpx.Response]


def _post(url: str, data: dict[str, str]) -> httpx.Response:
    return httpx.post(url, data=data, timeout=10)


def access_token(
    settings: Settings, post: Poster | None = None, now: Callable[[], float] = time.monotonic
) -> str:
    """Jeton d'application valide, pris dans le cache ou demandé à Entra ID."""
    post = post or _post
    absent = missing(settings)
    if absent:
        raise MailTokenError("Envoi par Microsoft 365 : renseignez " + ", ".join(absent) + ".")
    tenant = str(settings.smtp_oauth_tenant).strip()
    client = str(settings.smtp_oauth_client_id).strip()
    key = (tenant, client)
    with _lock:
        cached = _cache.get(key)
        if cached and cached.expires_at - MARGIN_S > now():
            return cached.value
        try:
            response = post(
                TOKEN_URL.format(tenant=tenant),
                {
                    "grant_type": "client_credentials",
                    "client_id": client,
                    "client_secret": str(settings.smtp_oauth_client_secret),
                    "scope": SCOPE,
                },
            )
        except httpx.HTTPError as exc:
            raise MailTokenError(
                "Microsoft 365 injoignable (login.microsoftonline.com) : "
                f"un pare-feu bloque peut-être la sortie ({type(exc).__name__})."
            ) from None
        try:
            body = response.json()
        except ValueError:
            body = {}
        if not isinstance(body, dict):
            body = {}
        if response.status_code != 200 or not body.get("access_token"):
            raise MailTokenError(explain_refusal(response.status_code, body))
        token = _Token(str(body["access_token"]), now() + float(body.get("expires_in") or 3600))
        _cache[key] = token
        return token.value


def explain_refusal(status: int, body: dict) -> str:
    """Refus d'Entra ID dit en clair ; seul le code d'erreur AADSTS est repris, jamais le secret."""
    code = str(body.get("error") or "")
    detail = str(body.get("error_description") or "")
    aadsts = detail.split(":", 1)[0] if detail.startswith("AADSTS") else ""
    ref = f" ({aadsts or code or status})"
    if code == "invalid_client":
        return (
            "Microsoft 365 refuse l'application : vérifiez SETLINE_SMTP_OAUTH_CLIENT_ID et "
            "SETLINE_SMTP_OAUTH_CLIENT_SECRET (secret expiré ?)" + ref
        )
    if code in ("invalid_request", "unauthorized_client") or aadsts == "AADSTS90002":
        return (
            "Microsoft 365 ne reconnaît pas le locataire ou l'application : vérifiez "
            "SETLINE_SMTP_OAUTH_TENANT et l'inscription de l'application dans Entra" + ref
        )
    return "Microsoft 365 a refusé le jeton d'envoi" + ref


def xoauth2(user: str, token: str) -> str:
    """Chaîne XOAUTH2 (avant encodage base64, fait par smtplib)."""
    return f"user={user}\x01auth=Bearer {token}\x01\x01"


def forget() -> None:
    """Vide le cache (tests, changement de réglage)."""
    with _lock:
        _cache.clear()
