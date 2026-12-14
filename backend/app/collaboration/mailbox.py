"""Réponses par courriel relevées dans une boîte existante de l'organisation (lot DN).

Plutôt qu'un sous-domaine, un MX et un relais (lot CL), l'organisation règle une boîte qu'elle
a déjà (`setlines@exemple.fr`) : les courriels de mention portent
`Reply-To: setlines+<référence signée>@exemple.fr` et `[ref:<référence>]` dans l'objet, en
repli pour les serveurs qui ne gardent pas le « + ». `python -m app.collaboration.mailbox` relève,
en IMAP
sur TLS (certificat vérifié), les messages non lus de chaque boîte activée ; chacun passe par
les contrôles du relais (`inbound.accept_reply`), puis est marqué lu et rangé dans
`Setlines/traités` ou `Setlines/rejetés`.

Rien n'est exécuté : seul le texte est lu (HTML converti en texte), les pièces jointes sont
ignorées, la taille est bornée. Une boîte en panne n'arrête pas les autres ; l'erreur, sans
secret, s'affiche dans le réglage.
"""

from __future__ import annotations

import email
import email.policy
import imaplib
import logging
import re
import ssl
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import getaddresses
from html.parser import HTMLParser
from typing import Protocol

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collaboration.inbound import (
    Ref,
    Rejected,
    accept_reply,
    parse_plus,
    parse_subject,
    reference,
)
from app.core.auth import Ctx, SettingsDep, scope
from app.core.config import Settings
from app.core.crypto import SecretMissing, decrypt, encrypt
from app.models import MailboxSetting

logger = logging.getLogger("setline.mailbox")
router = APIRouter(prefix="/api/admin/mailbox", tags=["courriel"])

MAX_BYTES = 2_000_000  # au-delà, le message n'est pas lu
MAX_TEXT = 50_000
MAX_PER_PASS = 50
TIMEOUT = 20
DONE, REJECTED = "traités", "rejetés"
RECIPIENTS = ("To", "Cc", "Delivered-To", "X-Original-To", "Envelope-To")


# --- Lecture d'un message : fonctions pures ---


class _Text(HTMLParser):
    """HTML → texte : on garde les mots, jamais les scripts ni les styles."""

    BLOCKS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "blockquote", "hr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0
        self.quote = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head", "title"):
            self.skip += 1
        if tag == "blockquote" and not self.quote:
            # La citation commence : un repère que strip_quote reconnaît
            self.parts.append("\n> ")
            self.quote = True
        if tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head", "title") and self.skip:
            self.skip -= 1
        if tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = _Text()
    parser.feed(html)
    parser.close()
    text = "".join(parser.parts).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def body_text(message: EmailMessage) -> str:
    """Texte du message : text/plain, sinon le HTML converti ; pièces jointes ignorées."""
    plain, html = None, None
    for part in message.walk():
        if part.is_multipart() or part.get_content_disposition() == "attachment":
            continue
        ctype = part.get_content_type()
        if ctype not in ("text/plain", "text/html"):
            continue
        try:
            content = part.get_content()
        except (LookupError, ValueError):
            continue
        if ctype == "text/plain" and plain is None:
            plain = content
        elif ctype == "text/html" and html is None:
            html = content
    text = plain if plain is not None else html_to_text(html) if html is not None else ""
    return text[:MAX_TEXT]


@dataclass
class Incoming:
    ref: Ref | None
    sender: str
    text: str
    automatic: bool
    spoofed: bool


def find_ref(settings: Settings, message: EmailMessage) -> Ref | None:
    """La référence : adresses destinataires en « + », puis objet entre crochets."""
    for header in RECIPIENTS:
        values = [str(v) for v in message.get_all(header, [])]
        for _, address in getaddresses(values):
            ref = parse_plus(settings, address)
            if ref:
                return ref
    return parse_subject(settings, str(message.get("Subject", "")))


def read_message(settings: Settings, raw: bytes) -> Incoming:
    message = email.message_from_bytes(raw, policy=email.policy.default)
    auto = str(message.get("Auto-Submitted", "no")).strip().lower()
    precedence = str(message.get("Precedence", "")).strip().lower()
    results = " ".join(str(v) for v in message.get_all("Authentication-Results", [])).lower()
    return Incoming(
        ref=find_ref(settings, message),
        sender=str(message.get("From", "")),
        text=body_text(message),
        automatic=auto != "no" or precedence in ("bulk", "junk", "auto_reply", "list"),
        spoofed="dmarc=fail" in results,
    )


def handle(session: Session, settings: Settings, tenant_id: uuid.UUID, raw: bytes) -> str | None:
    """Traite un message ; renvoie None s'il est ajouté au fil, sinon la raison du rejet."""
    if len(raw) > MAX_BYTES:
        return "Message trop volumineux"
    incoming = read_message(settings, raw)
    if incoming.automatic:
        return "Réponse automatique"
    if incoming.spoofed:
        return "Expéditeur non authentifié"
    if incoming.ref is None:
        return "Référence absente ou fausse"
    try:
        accept_reply(session, incoming.ref, incoming.sender, incoming.text, tenant_id=tenant_id)
    except Rejected as error:
        session.rollback()
        return error.message
    session.commit()
    return None


# --- Adresse de réponse des mentions ---


def plus_address(address: str, ref: str) -> str:
    local, _, domain = address.strip().rpartition("@")
    return f"{local}+{ref}@{domain}"


@dataclass
class ReplyHint:
    reply_to: str | None
    subject_ref: str | None


def reply_for(
    session: Session,
    settings: Settings,
    tenant_id: uuid.UUID,
    kind: str,
    target_id: uuid.UUID,
    user_id: uuid.UUID,
) -> ReplyHint:
    """Boîte de l'organisation réglée et activée : adresse en « + » et repère dans l'objet.
    Sinon, comportement du lot CL : relais si configuré, rien autrement."""
    from app.collaboration.inbound import reply_address

    box = session.scalar(select(MailboxSetting).where(MailboxSetting.tenant_id == tenant_id))
    if box is not None and box.enabled and box.password_enc and "@" in box.address:
        ref = reference(settings, kind, target_id, user_id)
        if ref:
            return ReplyHint(plus_address(box.address, ref), f"[ref:{ref}]")
    return ReplyHint(reply_address(settings, kind, target_id, user_id), None)


# --- Client IMAP ---


class Mailbox(Protocol):
    def unseen(self) -> list[bytes]: ...
    def size(self, uid: bytes) -> int: ...
    def fetch(self, uid: bytes) -> bytes: ...
    def mark_read(self, uid: bytes) -> None: ...
    def ensure_folder(self, name: str) -> str | None: ...
    def move(self, uid: bytes, folder: str) -> bool: ...
    def close(self) -> None: ...


def utf7(name: str) -> str:
    """Nom de dossier IMAP en UTF-7 modifié (RFC 3501, 5.1.3) : « traités » → « trait&AOk-s »."""
    import base64

    out, buf = [], []

    def flush():
        if buf:
            data = "".join(buf).encode("utf-16-be")
            out.append("&" + base64.b64encode(data).decode().rstrip("=").replace("/", ",") + "-")
            buf.clear()

    for ch in name:
        if 0x20 <= ord(ch) <= 0x7E:
            flush()
            out.append("&-" if ch == "&" else ch)
        else:
            buf.append(ch)
    flush()
    return "".join(out)


def _quoted(name: str) -> str:
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


class ImapError(Exception):
    """Erreur lisible, sans secret."""


class ImapBox:
    """Boîte relevée par imaplib, en TLS avec vérification du certificat et du nom."""

    def __init__(self, host: str, port: int, username: str, password: str, folder: str):
        context = ssl.create_default_context()
        try:
            self.imap = imaplib.IMAP4_SSL(host, port, ssl_context=context, timeout=TIMEOUT)
        except ssl.SSLCertVerificationError as error:
            raise ImapError("Certificat du serveur non vérifiable") from error
        except ssl.SSLError as error:
            raise ImapError("Échange TLS impossible (le port attend-il bien du TLS ?)") from error
        except TimeoutError as error:
            raise ImapError("Serveur injoignable (délai dépassé)") from error
        except OSError as error:
            raise ImapError(f"Serveur injoignable ({error.__class__.__name__})") from error
        try:
            self.imap.login(username, password)
        except imaplib.IMAP4.error as error:
            self.close()
            raise ImapError(
                "Identifiants refusés par le serveur (mot de passe d'application ? IMAP activé ?)"
            ) from error
        typ, _ = self.imap.select(_quoted(utf7(folder)))
        if typ != "OK":
            self.close()
            raise ImapError(f"Dossier « {folder} » introuvable")
        self.delimiter = self._delimiter()
        self.capabilities = {c.upper() for c in self.imap.capabilities}

    def _delimiter(self) -> str:
        try:
            typ, data = self.imap.list('""', '""')
            m = re.search(rb'\) "(.)"', data[0] or b"") if typ == "OK" and data else None
            return m.group(1).decode() if m else "/"
        except imaplib.IMAP4.error:
            return "/"

    def unseen(self) -> list[bytes]:
        typ, data = self.imap.uid("SEARCH", "UNSEEN")
        return (data[0] or b"").split() if typ == "OK" and data else []

    def size(self, uid: bytes) -> int:
        typ, data = self.imap.uid("FETCH", uid, "(RFC822.SIZE)")
        m = re.search(rb"RFC822\.SIZE (\d+)", data[0] or b"") if typ == "OK" and data else None
        return int(m.group(1)) if m else MAX_BYTES + 1

    def fetch(self, uid: bytes) -> bytes:
        typ, data = self.imap.uid("FETCH", uid, "(BODY.PEEK[])")
        for item in data or []:
            if isinstance(item, tuple):
                return item[1]
        return b""

    def mark_read(self, uid: bytes) -> None:
        self.imap.uid("STORE", uid, "+FLAGS", "(\\Seen)")

    def ensure_folder(self, name: str) -> str | None:
        full = utf7(f"Setlines{self.delimiter}{name}")
        try:
            typ, data = self.imap.list('""', _quoted(full))
            if typ == "OK" and data and data[0]:
                return full
            self.imap.create(_quoted("Setlines"))  # le parent d'abord ; souvent déjà là
            typ, _ = self.imap.create(_quoted(full))
        except imaplib.IMAP4.error:
            return None
        return full if typ == "OK" else None

    def move(self, uid: bytes, folder: str) -> bool:
        # Sans MOVE, on ne copie ni n'efface rien : le message reste, marqué lu
        if "MOVE" not in self.capabilities:
            return False
        try:
            typ, _ = self.imap.uid("MOVE", uid, _quoted(folder))
        except imaplib.IMAP4.error:
            return False
        return typ == "OK"

    def close(self) -> None:
        try:
            self.imap.logout()
        except Exception:  # noqa: BLE001
            pass


def open_box(settings: Settings, box: MailboxSetting) -> Mailbox:
    from app.core.outbound import Forbidden, check

    password = decrypt(settings, box.password_enc)
    if not password:
        raise ImapError("Mot de passe illisible : enregistrez-le à nouveau")
    try:
        check(settings, f"https://{box.host}")  # jamais d'adresse réservée (métadonnées…)
    except Forbidden as error:
        raise ImapError(str(error)) from error
    return ImapBox(box.host, box.port, box.username, password, box.folder)


#: Remplacé dans les tests par un faux client (aucun réseau)
connect = open_box


# --- Relevé ---


def poll_box(session: Session, settings: Settings, box: MailboxSetting) -> dict:
    """Relève une boîte ; lève ImapError si elle est injoignable."""
    tenant_id, box_id = box.tenant_id, box.id
    client = connect(settings, box)
    added = rejected = 0
    try:
        folders: dict[str, str | None] = {}
        for uid in client.unseen()[:MAX_PER_PASS]:
            if client.size(uid) > MAX_BYTES:
                reason = "Message trop volumineux"
            else:
                scope(session, tenant_id)  # une réponse ne sort jamais de l'organisation
                try:
                    reason = handle(session, settings, tenant_id, client.fetch(uid))
                except Exception:  # noqa: BLE001
                    session.rollback()
                    logger.exception("Réponse illisible")
                    reason = "Message illisible"
            outcome = DONE if reason is None else REJECTED
            if reason is None:
                added += 1
            else:
                rejected += 1
                logger.info("Réponse par courriel rejetée : %s", reason)
            client.mark_read(uid)
            if outcome not in folders:
                folders[outcome] = client.ensure_folder(outcome)
            if folders[outcome]:
                client.move(uid, folders[outcome])
    finally:
        client.close()
    from app.core.db import system

    system(session)  # accept_reply a cloisonné la session à l'organisation du fil
    box = session.get(MailboxSetting, box_id)
    box.last_polled_at = datetime.now(UTC)
    box.last_error = None
    box.last_summary = f"{added} réponse(s) ajoutée(s), {rejected} rejetée(s)"
    session.commit()
    return {"added": added, "rejected": rejected}


def poll_all(session: Session, settings: Settings) -> dict[str, dict | str]:
    """Une passe sur toutes les organisations activées ; une erreur n'arrête pas les autres."""
    from app.core.db import system

    system(session)
    ids = session.scalars(
        select(MailboxSetting.id).where(
            MailboxSetting.enabled, MailboxSetting.password_enc.is_not(None)
        )
    ).all()
    result: dict[str, dict | str] = {}
    for box_id in ids:
        system(session)
        box = session.get(MailboxSetting, box_id)
        try:
            result[str(box.tenant_id)] = poll_box(session, settings, box)
        except Exception as error:  # noqa: BLE001
            session.rollback()
            if isinstance(error, ImapError):
                message = str(error)
            elif isinstance(error, imaplib.IMAP4.error | OSError):
                message = f"Connexion interrompue ({error.__class__.__name__})"
            else:
                message = "Relevé impossible"
            if not isinstance(error, ImapError):
                logger.exception("Relevé de boîte impossible")
            system(session)
            box = session.get(MailboxSetting, box_id)
            box.last_polled_at = datetime.now(UTC)
            box.last_error = message[:300]
            session.commit()
            result[str(box.tenant_id)] = message
    return result


# --- Réglage (administration de l'organisation) ---


class MailboxOut(BaseModel):
    configured: bool
    address: str = ""
    host: str = ""
    port: int = 993
    username: str = ""
    folder: str = "INBOX"
    enabled: bool = False
    password_set: bool = False
    updated_by: str | None = None
    last_polled_at: datetime | None = None
    last_summary: str | None = None
    last_error: str | None = None


HOST = r"^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$"


class MailboxIn(BaseModel):
    address: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s+]+@[^@\s]+\.[^@\s]+$")
    host: str = Field(min_length=1, max_length=253, pattern=HOST)
    port: int = Field(default=993, ge=1, le=65535)
    username: str = Field(min_length=1, max_length=254)
    #: Vide : on garde le mot de passe enregistré
    password: str = Field(default="", max_length=500)
    folder: str = Field(default="INBOX", min_length=1, max_length=200)
    enabled: bool = False


def _box(ctx) -> MailboxSetting | None:
    return ctx.session.scalar(
        select(MailboxSetting).where(MailboxSetting.tenant_id == ctx.tenant.id)
    )


def _out(box: MailboxSetting | None) -> MailboxOut:
    if box is None:
        return MailboxOut(configured=False)
    return MailboxOut(
        configured=True,
        address=box.address,
        host=box.host,
        port=box.port,
        username=box.username,
        folder=box.folder,
        enabled=box.enabled,
        password_set=bool(box.password_enc),
        updated_by=box.updated_by,
        last_polled_at=box.last_polled_at,
        last_summary=box.last_summary,
        last_error=box.last_error,
    )


@router.get("", response_model=MailboxOut)
def get_mailbox(ctx: Ctx) -> MailboxOut:
    ctx.require_admin()
    return _out(_box(ctx))


@router.put("", response_model=MailboxOut)
def save_mailbox(body: MailboxIn, ctx: Ctx, settings: SettingsDep) -> MailboxOut:
    ctx.require_admin()
    box = _box(ctx)
    if box is None:
        box = MailboxSetting(tenant_id=ctx.tenant.id, updated_by=ctx.user.name)
        ctx.session.add(box)
    if body.password:
        try:
            box.password_enc = encrypt(settings, body.password)
        except SecretMissing as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    if body.enabled and not box.password_enc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Mot de passe à renseigner")
    box.address = body.address.strip().lower()
    box.host = body.host.strip().lower()
    box.port = body.port
    box.username = body.username.strip()
    box.folder = body.folder.strip()
    box.enabled = body.enabled
    box.updated_by = ctx.user.name
    box.updated_at = datetime.now(UTC)
    box.last_error = None
    state = "activée" if body.enabled else "désactivée"
    ctx.log("mailbox", f"Réponses par courriel : boîte {box.address} {state}")
    ctx.session.commit()
    return _out(box)


@router.delete("", status_code=204)
def delete_mailbox(ctx: Ctx) -> None:
    ctx.require_admin()
    box = _box(ctx)
    if box is not None:
        ctx.log("mailbox", f"Réponses par courriel : boîte {box.address} retirée")
        ctx.session.delete(box)
        ctx.session.commit()


@router.post("/test")
def test_mailbox(ctx: Ctx, settings: SettingsDep) -> dict:
    ctx.require_admin()
    box = _box(ctx)
    if box is None or not box.password_enc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Enregistrez d'abord la boîte")
    try:
        client = connect(settings, box)
    except ImapError as error:
        return {"ok": False, "message": str(error)}
    except Exception:  # noqa: BLE001
        logger.exception("Test de boîte impossible")
        return {"ok": False, "message": "Connexion impossible"}
    try:
        count = len(client.unseen())
    finally:
        client.close()
    return {
        "ok": True,
        "message": f"Connexion réussie : {count} message(s) non lu(s) dans {box.folder}",
    }


if __name__ == "__main__":  # pragma: no cover
    from app.core.config import get_settings
    from app.core.db import SessionLocal, system
    from app.core.extensions import load_pro
    from app.core.nightly import run_background

    logging.basicConfig(level=logging.INFO)
    with system(SessionLocal()) as session:  # toutes les organisations (db.SYSTEM_USES)
        outcome = poll_all(session, get_settings())
        if outcome:
            print(outcome)
        # Travaux de fond de la Pro (envoi des webhooks, 0.6.1), au même rythme que la relève
        if load_pro():
            done = run_background(session, get_settings())
            session.commit()  # commit volontaire : travail de fond, hors requête
            if any(done.values()):
                print(done)
