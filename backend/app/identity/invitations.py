"""Démonstration sur invitation (rc.14) : un lien par testeur, une limite de questions par jour.

- Le propriétaire crée un lien par testeur (``deploy/ovh/invitation-demo.sh``) : le jeton reste
  dans le lien, le serveur ne garde que son empreinte (``SETLINE_DEMO_INVITES``), hors base, ce
  qui survit à la remise à zéro nocturne de la démonstration.
- Ouvrir le lien pose un cookie : l'assistant de la démonstration s'ouvre au testeur, et, avec
  ``SETLINE_DEMO_INVITE_ALL``, toute la démonstration.
- La limite de questions par jour compte par testeur (les profils de démonstration sont
  partagés), ou par personne hors démonstration.
"""

from __future__ import annotations

import hashlib
import hmac
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, status
from fastapi.responses import RedirectResponse

from app.core.auth import SettingsDep, SystemSession
from app.core.config import Settings
from app.identity.demo_access import PREFIX, link_of, read_state, record_visit

router = APIRouter(prefix="/api/demo")

COOKIE = "setline_invite"
MAX_AGE = 60 * 86_400
RESERVED = "L'assistant de la démonstration est réservé aux testeurs invités"


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def invites(settings: Settings) -> dict[str, str]:
    """Empreinte → prénom du testeur."""
    out: dict[str, str] = {}
    for item in settings.demo_invites.split(","):
        name, _, value = item.strip().partition(":")
        if name and len(value) == 64:
            out[value.lower()] = name.strip()[:40]
    return out


def links_on(settings: Settings) -> bool:
    """Liens personnels signés par l'essai (rc.19) : seulement dans une démonstration."""
    return settings.demo_login and bool(settings.demo_link_secret)


def active(settings: Settings) -> bool:
    """Invitations en vigueur : seulement dans une démonstration."""
    return settings.demo_login and (bool(invites(settings)) or links_on(settings))


def tester(settings: Settings, token: str | None) -> str | None:
    """Qui a ouvert la démonstration : prénom (invitation rc.14) ou « lien-<identifiant> »."""
    if not token or not active(settings):
        return None
    if links_on(settings):
        link = link_of(settings, token)
        if link is not None:
            return f"{PREFIX}{link}"
    wanted = digest(token)
    for value, name in invites(settings).items():
        if hmac.compare_digest(value, wanted):
            return name
    return None


InviteCookie = Annotated[str | None, Cookie(alias=COOKIE)]


def demo_closed(settings: Settings, token: str | None) -> bool:
    """Démonstration fermée sans lien valable : liens personnels (rc.19), ou invitations rc.14 avec
    SETLINE_DEMO_INVITE_ALL."""
    closed = links_on(settings) or (settings.demo_invite_all and bool(invites(settings)))
    return closed and settings.demo_login and tester(settings, token) is None


def require_demo_access(settings: Settings, token: str | None) -> None:
    if demo_closed(settings, token):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Démonstration sur invitation : ouvrez votre lien"
        )


def ai_reserved(settings: Settings, token: str | None) -> bool:
    """L'assistant est fermé à qui n'a pas d'invitation, dans une démonstration sur invitation, et
    à tous quand la console de l'essai l'a coupé (rc.19)."""
    return ai_closed_cause(settings, token) is not None


def ai_closed_cause(settings: Settings, token: str | None) -> str | None:
    """Pourquoi l'assistant est fermé (rc.25, B-13) : `no_link` (démonstration ouverte sans lien
    personnel valable) ou `link_closed` (lien valable, mais assistant coupé depuis la console) ;
    None : ouvert."""
    if not active(settings):
        return None
    if tester(settings, token) is None:
        return "no_link"
    if links_on(settings) and not read_state(settings).ai:
        return "link_closed"
    return None


@router.get("/invitation/{token}")
def open_invitation(
    token: str, settings: SettingsDep, session: SystemSession, lang: str = ""
) -> RedirectResponse:
    base = settings.public_url.rstrip("/")
    # Langue du lien (site anglais, rc.20) : gardée jusqu'à la démo, où l'interface la lit
    query = f"?lang={lang}" if lang in ("fr", "en") else ""
    name = tester(settings, token)
    if name is not None and name.startswith(PREFIX):
        record_visit(session, name.removeprefix(PREFIX), "lien", settings)
        session.commit()
    if name is None:
        return RedirectResponse(f"{base}/{query}#/connexion?invitation=invalide", status_code=303)
    response = RedirectResponse(f"{base}/{query}#/connexion?invitation=ok", status_code=303)
    response.set_cookie(
        COOKIE,
        token,
        max_age=MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )
    return response
