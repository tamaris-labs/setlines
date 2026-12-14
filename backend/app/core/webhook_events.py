"""Événements des webhooks (0.6.1, lot 6) : le socle dit ce qui change, la Pro l'envoie.

Un seul point d'écriture, toutes origines confondues (écran, API, assistant, import, veille) :
après chaque écriture en base, on relève les changements de météo, de jalon, de décision, de
demande et de budget, et on les passe au crochet « webhook_emit » du registre d'extensions. Sans
la Pro, le crochet n'existe pas et rien ne se passe ; le socle n'importe jamais `app.pro`.

Un événement est léger : sorte, identifiant de l'objet (et du projet s'il y en a un), date. Ni
contenu, ni nom de personne ; l'outil qui le reçoit relit l'objet par l'API, avec ses droits.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from app.core.extensions import hook

#: Familles d'événements auxquelles on s'abonne (clé → type envoyé)
EVENTS: dict[str, str] = {
    "weather": "weather.changed",
    "milestone": "milestone.changed",
    "decision": "decision.changed",
    "request": "request.changed",
    "budget": "budget.changed",
}


@dataclass(frozen=True)
class Event:
    family: str
    tenant_id: uuid.UUID
    object_id: uuid.UUID
    project_id: uuid.UUID | None
    occurred_at: datetime

    @property
    def type(self) -> str:
        return EVENTS[self.family]


def _family(obj, new: bool) -> str | None:
    table = getattr(obj, "__tablename__", None)
    if table == "project":
        # Seule la météo du projet compte, et seulement quand elle change
        if new:
            return None
        return "weather" if inspect(obj).attrs.weather.history.has_changes() else None
    if table == "task":
        return "milestone" if str(getattr(obj, "kind", "")).endswith("milestone") else None
    if table in ("decision", "request"):
        return table
    if table == "budget_line":
        return "budget"
    return None


def changes(session: Session) -> list[Event]:
    """Événements de l'écriture en cours (état d'avant l'écriture : new, dirty, deleted)."""
    at = datetime.now(UTC)
    seen: dict[tuple[str, uuid.UUID], Event] = {}
    groups = ((session.new, "new"), (session.dirty, "dirty"), (session.deleted, "deleted"))
    for objects, state in groups:
        new = state == "new"
        for obj in objects:
            if state == "dirty" and not session.is_modified(obj):
                continue
            family = _family(obj, new)
            tenant_id, object_id = getattr(obj, "tenant_id", None), getattr(obj, "id", None)
            if family is None or tenant_id is None or object_id is None:
                continue
            project_id = obj.id if family == "weather" else getattr(obj, "project_id", None)
            seen[(family, object_id)] = Event(family, tenant_id, object_id, project_id, at)
    return list(seen.values())


def emit(session: Session, events: list[Event]) -> None:
    """Passe les événements à la Pro, s'il y en a une ; ne fait rien sinon."""
    handler = hook("webhook_emit")
    if handler is not None and events:
        handler(session, events)


SEEN = "webhook_seen"


@event.listens_for(Session, "after_flush")
def _after_flush(session: Session, _context) -> None:
    if hook("webhook_emit") is None:
        return
    # Un avis par objet et par transaction, même si l'écriture flushe plusieurs fois
    seen: set = session.info.setdefault(SEEN, set())
    fresh = [e for e in changes(session) if (e.family, e.object_id) not in seen]
    seen.update((e.family, e.object_id) for e in fresh)
    emit(session, fresh)


@event.listens_for(Session, "after_commit")
@event.listens_for(Session, "after_soft_rollback")
def _forget(session: Session, *_args) -> None:
    session.info.pop(SEEN, None)
