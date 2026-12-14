"""Réponse par courriel à une mention (lots CL et DN).

Le courriel d'une mention porte une référence signée : `<objet>.<id>.<personne>.<signature>`.
Deux façons de la recevoir :
- un relais de messagerie (Postfix, Mailgun, Brevo…) transmet chaque réponse adressée à
  `reponse+<référence>@<domaine>` à `POST /api/inbound/mail` avec le secret partagé (lot CL) ;
- ou Setlines relève une boîte existante de l'organisation (lot DN,
  `app/collaboration/mailbox.py`) : la réponse arrive à `<boîte>+<référence>@<domaine de la
  boîte>`, ou porte `[ref:<référence>]` dans son objet.
Dans les deux cas, `accept_reply` fait les mêmes contrôles : signature, expéditeur = la
personne, droit d'écrire encore dans ce fil ; la citation est retirée et la réponse s'ajoute
au fil comme un message.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import uuid
from datetime import date

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import Context, SettingsDep, SystemSession, load_actor, scope
from app.core.config import Settings
from app.models import Comment, Membership, Tenant, User

router = APIRouter(prefix="/api/inbound", tags=["courriel"])

KINDS = {"project": "p", "task": "t", "request": "r", "meeting": "m", "story": "s"}
BACK = {v: k for k, v in KINDS.items()}


def _key(settings: Settings) -> bytes | None:
    """Clé de signature : le secret du relais, sinon une clé dérivée de SETLINE_SECRET_KEY."""
    if settings.inbound_secret:
        return settings.inbound_secret.encode()
    if settings.secret_key:
        return hashlib.sha256(b"setline-inbound:" + settings.secret_key.encode()).digest()
    return None


def _sign(settings: Settings, payload: str) -> str:
    key = _key(settings)
    if key is None:
        raise ValueError("Aucune clé de signature")
    return hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()[:16]


Ref = tuple[str, uuid.UUID, uuid.UUID]
REF = r"([prtm])\.([0-9a-f]{32})\.([0-9a-f]{32})\.([0-9a-f]{16})"


def reference(
    settings: Settings, kind: str, target_id: uuid.UUID, user_id: uuid.UUID
) -> str | None:
    """Référence signée d'un fil pour une personne ; None sans clé de signature."""
    if kind not in KINDS or _key(settings) is None:
        return None
    payload = f"{KINDS[kind]}.{target_id.hex}.{user_id.hex}"
    return f"{payload}.{_sign(settings, payload)}"


def _verified(settings: Settings, m: re.Match) -> Ref | None:
    if _key(settings) is None:
        return None
    payload = f"{m.group(1)}.{m.group(2)}.{m.group(3)}"
    if not hmac.compare_digest(_sign(settings, payload), m.group(4)):
        return None
    return BACK[m.group(1)], uuid.UUID(m.group(2)), uuid.UUID(m.group(3))


def reply_address(settings, kind: str, target_id: uuid.UUID, user_id: uuid.UUID) -> str | None:
    """Adresse du relais (lot CL) : seulement si son domaine et son secret sont réglés."""
    if not settings.inbound_domain or not settings.inbound_secret:
        return None
    ref = reference(settings, kind, target_id, user_id)
    return f"reponse+{ref}@{settings.inbound_domain}" if ref else None


def parse_address(settings, address: str) -> Ref | None:
    m = re.search(r"reponse\+" + REF + "@", address.lower())
    return _verified(settings, m) if m else None


def parse_plus(settings: Settings, address: str) -> Ref | None:
    """Référence portée par une adresse en « + » : `<local>+<référence>@<domaine>`."""
    m = re.search(r"\+" + REF + "@", address.lower())
    return _verified(settings, m) if m else None


def parse_subject(settings: Settings, subject: str) -> Ref | None:
    """Repli : référence entre crochets dans l'objet, `[ref:<référence>]`."""
    m = re.search(r"\[ref:" + REF + r"\]", subject.lower())
    return _verified(settings, m) if m else None


QUOTE = re.compile(r"^(>|Le .+ a écrit ?:|On .+ wrote:|-----|De ?: |From: )")
WROTE = re.compile(r"^(a écrit ?:|wrote:)$")


def strip_quote(text: str) -> str:
    """Garde la réponse, sans la citation ni la signature habituelle."""
    lines = text.replace("\r\n", "\n").split("\n")
    out = []
    for i, line in enumerate(lines):
        if QUOTE.match(line.strip()) or line.strip() == "--":
            break
        # En-tête de citation coupé en deux lignes : « Le …, Julie <…> » puis « a écrit : »
        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        if re.match(r"^(Le|On) ", line.strip()) and WROTE.match(nxt):
            break
        out.append(line)
    return "\n".join(out).strip()


class Rejected(Exception):
    """Réponse refusée : code HTTP et raison lisible, sans détail sur le fil."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


SENDER = re.compile(r"[\w.+'-]+@[\w.-]+")


def accept_reply(
    session: Session,
    ref: Ref,
    sender: str,
    text: str,
    *,
    tenant_id: uuid.UUID | None = None,
) -> Comment:
    """Contrôles et écriture communs au relais et au relevé de boîte.

    `tenant_id` : la réponse n'est acceptée que dans cette organisation (celle de la boîte).
    La session arrive en accès système ; elle est cloisonnée à l'organisation du fil.
    """
    kind, target_id, user_id = ref
    user = session.get(User, user_id)
    found = SENDER.search(sender or "")
    if user is None or found is None or found.group(0).lower() != user.email.lower():
        raise Rejected(status.HTTP_403_FORBIDDEN, "Expéditeur non reconnu")
    query = select(Membership).where(Membership.user_id == user.id)
    if tenant_id is not None:
        query = query.where(Membership.tenant_id == tenant_id)
    for membership in session.scalars(query).all():
        tenant = session.get(Tenant, membership.tenant_id)
        if tenant is None or tenant.suspended_at is not None:
            continue
        actor = load_actor(session, membership)
        if not actor.valid(date.today()):
            continue
        scope(session, tenant.id)
        ctx = Context(session=session, tenant=tenant, user=user, membership=membership, actor=actor)
        from app.collaboration.discussion import target_of

        try:
            t = target_of(ctx, kind, target_id)
        except HTTPException:
            continue
        if not t.can_write:
            raise Rejected(status.HTTP_403_FORBIDDEN, "Vous ne pouvez plus écrire dans ce fil")
        reply = strip_quote(text)
        if not reply:
            raise Rejected(status.HTTP_422_UNPROCESSABLE_CONTENT, "Réponse vide")
        comment = Comment(
            tenant_id=tenant.id,
            project_id=t.project.id if t.project else None,
            target_type=t.kind,
            target_id=t.id,
            user_id=user.id,
            author=user.name,
            body=reply[:5000],
            mentions=[],
        )
        session.add(comment)
        return comment
    raise Rejected(status.HTTP_404_NOT_FOUND, "Fil introuvable")


class InboundIn(BaseModel):
    to: str = Field(max_length=500)
    sender: str = Field(max_length=320, alias="from")
    text: str = Field(max_length=50_000)


@router.post("/mail", status_code=201)
def inbound_mail(
    body: InboundIn,
    session: SystemSession,
    settings: SettingsDep,
    x_setline_inbound_secret: str = Header(default=""),
) -> dict:
    # Comparé en octets : un en-tête non ASCII levait une erreur 500 (intrusion 0.8.1, droits F5)
    if not settings.inbound_secret or not hmac.compare_digest(
        x_setline_inbound_secret.encode("utf-8", "replace"),
        settings.inbound_secret.encode("utf-8"),
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Introuvable")
    parsed = parse_address(settings, body.to)
    if parsed is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Adresse de réponse inconnue")
    try:
        accept_reply(session, parsed, body.sender, body.text)
    except Rejected as error:
        raise HTTPException(error.code, error.message) from error
    session.commit()
    return {"ok": True}
