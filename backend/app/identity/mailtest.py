"""Courriel d'essai (0.2.3, A7) : l'administrateur sait, avant de rester sans lien de connexion,
si la messagerie du serveur marche. Par la commande `python -m app.identity.mailtest adresse` (à
l'installation) et par un bouton dans Réglages. L'échec est dit en clair, sans mot de passe.
"""

from __future__ import annotations

import smtplib
import socket
import ssl
import sys
from email.message import EmailMessage
from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.auth import MAIL_ERRORS, Ctx, MailConfigError, SettingsDep, open_smtp, smtp_login
from app.core.config import Settings
from app.core.described import one_of
from app.core.mail_oauth import MailTokenError

router = APIRouter(prefix="/api", tags=["messagerie"])

SUBJECT = "Courriel d'essai de Setlines"
BODY = (
    "Ce message confirme que le serveur Setlines sait envoyer des courriels. "
    "Les liens de connexion vous parviendront à cette adresse."
)


def explain(settings: Settings, exc: BaseException) -> str:
    """Cause probable d'un échec d'envoi, dite à la personne qui règle la messagerie."""
    where = f"{settings.smtp_host}:{settings.smtp_port}"
    mode = (settings.smtp_security or "starttls").lower()
    oauth = (settings.smtp_auth or "").strip().lower() == "oauth2"
    if isinstance(exc, MailConfigError | MailTokenError):
        return str(exc)
    if isinstance(exc, smtplib.SMTPAuthenticationError) and oauth:
        return (
            "Le serveur de messagerie refuse le jeton de Microsoft 365 : la boîte "
            f"« {settings.smtp_user} » doit être autorisée pour l'application (droit "
            "SMTP.SendAsApp et accès à la boîte donné par l'administrateur Microsoft 365)."
        )
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return (
            "Le serveur de messagerie refuse l'identifiant ou le mot de passe "
            "(SETLINE_SMTP_USER, SETLINE_SMTP_PASSWORD). Microsoft 365 n'accepte plus "
            "l'authentification simple : passez à SETLINE_SMTP_AUTH=oauth2 (guide d'installation)."
        )
    if isinstance(exc, smtplib.SMTPNotSupportedError):
        return (
            f"Le serveur {where} ne propose pas le chiffrement STARTTLS. Essayez "
            "SETLINE_SMTP_SECURITY=ssl (port 465), ou aucun si c'est un relais interne."
        )
    if isinstance(exc, ssl.SSLError):
        hint = (
            "Essayez SETLINE_SMTP_SECURITY=starttls (port 587) : ce port ne parle pas TLS direct."
            if mode == "ssl"
            else "Le certificat du serveur de messagerie n'est pas reconnu."
        )
        return f"Échec du chiffrement avec {where}. {hint}"
    if isinstance(exc, smtplib.SMTPServerDisconnected):
        return (
            f"Le serveur {where} a coupé la connexion. Vérifiez le port et le mode de connexion "
            "(SETLINE_SMTP_PORT, SETLINE_SMTP_SECURITY : starttls sur 587, ssl sur 465)."
        )
    if isinstance(exc, smtplib.SMTPSenderRefused):
        return (
            "Le serveur refuse l'adresse d'expédition (SETLINE_SMTP_FROM) : "
            "utilisez une adresse qu'il autorise."
        )
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return "Le serveur refuse l'adresse de destination."
    if isinstance(exc, socket.gaierror):
        return f"Le nom du serveur de messagerie « {settings.smtp_host} » est introuvable."
    if isinstance(exc, ConnectionRefusedError):
        return (
            f"Rien n'écoute sur {where} : vérifiez l'adresse et le port du serveur de messagerie."
        )
    if isinstance(exc, TimeoutError | socket.timeout):
        return (
            f"Pas de réponse de {where} au bout de dix secondes : "
            "un pare-feu bloque peut-être la sortie."
        )
    if isinstance(exc, smtplib.SMTPException | OSError):
        return f"Le serveur de messagerie a refusé l'envoi ({type(exc).__name__})."
    return f"Échec de l'envoi ({type(exc).__name__})."


def try_send(settings: Settings, to: str) -> tuple[bool, str]:
    """Envoie le courriel d'essai. Retourne (réussi, message lisible)."""
    if not settings.smtp_host:
        return (
            False,
            "Aucun serveur de messagerie n'est réglé (SETLINE_SMTP_HOST) : "
            "les liens de connexion sont écrits au journal du serveur, pas envoyés.",
        )
    try:
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = settings.smtp_from, to, SUBJECT
        message.set_content(BODY)
        with open_smtp(settings) as smtp:
            smtp_login(smtp, settings)
            smtp.send_message(message)
    except MAIL_ERRORS as exc:
        return False, explain(settings, exc)
    return True, f"Courriel d'essai envoyé à {to}. Vérifiez qu'il est bien arrivé (et non en spam)."


class MailState(BaseModel):
    configured: bool
    host: str | None = None
    port: int | None = None
    security: str | None = None
    sender: str | None = None
    authenticated: bool = False
    #: « password » ou « oauth2 » (Microsoft 365), jamais le secret
    auth: Annotated[str, one_of("password", "oauth2")] = "password"


class MailResult(BaseModel):
    ok: bool
    message: str


@router.get("/admin/mail", response_model=MailState)
def mail_state(ctx: Ctx, settings: SettingsDep) -> MailState:
    """Réglage de la messagerie du serveur, sans identifiant ni mot de passe."""
    ctx.require_admin()
    if not settings.smtp_host:
        return MailState(configured=False)
    return MailState(
        configured=True,
        host=settings.smtp_host,
        port=settings.smtp_port,
        security=(settings.smtp_security or "starttls").lower(),
        sender=settings.smtp_from,
        authenticated=bool(settings.smtp_user),
        auth=(settings.smtp_auth or "password").strip().lower(),
    )


@router.post("/admin/mail/test", response_model=MailResult)
def mail_test(ctx: Ctx, settings: SettingsDep) -> MailResult:
    """Courriel d'essai, toujours à l'adresse de l'administrateur qui le demande."""
    ctx.require_admin()
    ok, message = try_send(settings, ctx.user.email)
    ctx.log("settings", "Courriel d'essai : " + ("envoyé" if ok else "échec"))
    return MailResult(ok=ok, message=message)


def main(argv: list[str] | None = None) -> int:
    """`python -m app.identity.mailtest adresse` : code 0 si le courriel est parti."""
    from app.core.config import get_settings

    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or "@" not in args[0]:
        print("Usage : python -m app.identity.mailtest adresse@exemple.fr")
        return 2
    ok, message = try_send(get_settings(), args[0])
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
