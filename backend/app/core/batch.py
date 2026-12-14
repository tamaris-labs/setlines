"""Actions groupées (0.8.0, étude `docs/etudes/actions-groupees.md` § 3).

Une action groupée n'a aucun droit propre : chaque objet passe par la fonction de l'action
unitaire, avec l'identité de la personne, dans son propre point de reprise. Un refus n'empêche
pas les autres ; un objet introuvable (inexistant ou illisible) n'est cité nulle part, pour ne
rien dire d'un objet que la personne ne voit pas.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import date

from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.auth import HELD_SENDS, Context

logger = logging.getLogger("setline.batch")

#: Un lot est plafonné (étude, § 3.2)
MAX_BATCH = 200


class BatchBefore(BaseModel):
    """Valeurs d'un objet avant l'action, renvoyées telles quelles pour « Annuler »."""

    progress: int | None = None
    start_date: date | None = None
    end_date: date | None = None
    assignee_id: uuid.UUID | None = None
    #: Personne retirée : la tâche n'était confiée à personne
    unassigned: bool | None = None
    #: Mis à la corbeille : l'élément à restaurer
    trash_id: uuid.UUID | None = None


class BatchRefused(BaseModel):
    id: uuid.UUID
    #: Raison du refus, celle que donnerait l'action unitaire
    reason: str


class BatchOut(BaseModel):
    done: list[uuid.UUID]
    refused: list[BatchRefused]
    #: Valeurs d'avant de chaque objet réussi, par identifiant : de quoi défaire le lot
    before: dict[str, BatchBefore] = Field(default_factory=dict)


def run_batch(
    ctx: Context,
    ids: list[uuid.UUID],
    one: Callable[[uuid.UUID], BatchBefore | None],
) -> BatchOut:
    """Applique `one` à chaque objet, un point de reprise par objet. `one` lève l'erreur de
    l'action unitaire (404 introuvable, 403 interdit, 409, 422) et rend les valeurs d'avant."""
    done: list[uuid.UUID] = []
    refused: list[BatchRefused] = []
    before: dict[str, BatchBefore] = {}
    # Courriels retenus objet par objet : ceux d'un objet annulé ne partent jamais, ceux des
    # objets faits partent une fois le lot écrit (relecture sécurité de la 0.8.0)
    outer = HELD_SENDS.get()
    sends: list[Callable[[], object]] = []
    for object_id in dict.fromkeys(ids):  # un identifiant répété ne compte qu'une fois
        held: list[Callable[[], object]] = []
        token = HELD_SENDS.set(held)
        try:
            with ctx.session.begin_nested():
                was = one(object_id)
        except HTTPException as exc:
            if exc.status_code != status.HTTP_404_NOT_FOUND:
                refused.append(BatchRefused(id=object_id, reason=str(exc.detail)))
            continue
        except Exception:
            # Une erreur imprévue sur un objet n'emporte pas les autres ni leur écriture
            logger.exception("Action groupée : objet %s en échec", object_id)
            refused.append(BatchRefused(id=object_id, reason="Action impossible sur cet élément"))
            continue
        finally:
            HELD_SENDS.reset(token)
        done.append(object_id)
        sends += held
        if was is not None:
            before[str(object_id)] = was
    ctx.session.flush()
    if outer is not None:
        outer.extend(sends)
    elif sends:
        # Après la validation du lot en base, et en arrière-plan : la réponse n'attend pas le
        # serveur de courriel, et rien ne part pour un lot finalement annulé (panel « après »
        # de la 0.8.0, sécurité ; 1.0.0)
        ctx.session.info.setdefault(AFTER_COMMIT, []).extend(sends)
    return BatchOut(done=done, refused=refused, before=before)


#: Envois en attente de la validation de la session (clé de `Session.info`)
AFTER_COMMIT = "batch:after_commit"


def _start(sends: list[Callable[[], object]]) -> None:
    """Envoie en arrière-plan, par la file commune (`core/background`, 1.0.4)."""
    from app.core import background

    background.submit(lambda: _send_all(sends))


def _send_all(sends: list[Callable[[], object]]) -> None:
    for send in sends:
        try:
            send()
        except Exception:  # un courriel en échec n'empêche pas les autres
            logger.exception("Action groupée : courriel en échec, deux nouveaux essais")
            from app.core import background

            background.retry(send)  # 1.0.6, E3 de l'audit 1.0.5


@event.listens_for(Session, "after_commit")
def _after_commit(session: Session) -> None:
    sends = session.info.pop(AFTER_COMMIT, None)
    if sends:
        _start(sends)


@event.listens_for(Session, "after_rollback")
def _after_rollback(session: Session) -> None:
    session.info.pop(AFTER_COMMIT, None)
