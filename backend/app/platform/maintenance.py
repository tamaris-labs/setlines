"""Bandeau de maintenance (rc.21.1, lot SF de #172, point 20).

Un opérateur de la plateforme crée un message daté (début, fin) depuis la console de l'instance,
ou la Console Setlines le pose par la connexion de gestion (rc.22, lot CD) ; il s'affiche en
haut de l'application dans toutes les organisations, dès sa création et jusqu'à sa fin, avant
même la connexion. Chaque instance garde son propre bandeau : la copie par fichier de l'essai vers
la démonstration (rc.21.1) a cessé avec la rc.22 (lot CF), la console pose le bandeau sur chaque
instance.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from app.core.auth import SystemSession, aware, now
from app.core.i18n import REQUEST_LANG, clean
from app.models import MaintenanceNotice

logger = logging.getLogger("setline.maintenance")

router = APIRouter(prefix="/api/maintenance", tags=["maintenance"])

#: Au-delà, un message est une erreur de saisie plutôt qu'une maintenance
MAX_DURATION = timedelta(days=14)


class NoticeOut(BaseModel):
    id: uuid.UUID
    message: str
    message_en: str | None = None
    starts_at: datetime
    ends_at: datetime
    author: str | None = None
    #: La maintenance a commencé (sinon : annoncée)
    ongoing: bool = False


def _out(n: MaintenanceNotice | dict, at: datetime) -> NoticeOut:
    data = (
        n
        if isinstance(n, dict)
        else {
            "id": n.id,
            "message": n.message,
            "message_en": n.message_en,
            "starts_at": n.starts_at,
            "ends_at": n.ends_at,
            "author": n.author,
        }
    )
    out = NoticeOut.model_validate(data)
    out.starts_at, out.ends_at = aware(out.starts_at), aware(out.ends_at)
    out.ongoing = out.starts_at <= at
    return out


def current(session, at: datetime | None = None) -> list[NoticeOut]:
    """Les messages pas encore finis, le plus proche d'abord."""
    at = at or now()
    rows = session.scalars(
        select(MaintenanceNotice)
        .where(MaintenanceNotice.ends_at > at)
        .order_by(MaintenanceNotice.starts_at)
    )
    return [_out(n, at) for n in rows]


class PublicNotice(BaseModel):
    message: str
    starts_at: datetime
    ends_at: datetime
    ongoing: bool


@router.get("", response_model=list[PublicNotice])
def notices(session: SystemSession) -> list[PublicNotice]:
    """Lisible sans connexion (l'écran de connexion l'affiche aussi) : le message, ses dates,
    dans la langue de l'écran ; ni l'auteur ni l'identifiant."""
    at = now()
    rows = current(session, at)
    lang = clean(REQUEST_LANG.get()) or "fr"
    return [
        PublicNotice(
            message=(n.message_en if lang == "en" and n.message_en else n.message),
            starts_at=n.starts_at,
            ends_at=n.ends_at,
            ongoing=n.ongoing,
        )
        for n in rows
    ]
