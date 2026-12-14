"""Plafonds de l'assistant (1.0.4, revue des appels sortants).

- **Appels simultanés au fournisseur**, par processus : `ai_concurrency` places. Un appel attend
  au plus `WAIT` s une place, puis renonce avec un message lisible : une question longue d'une
  personne ne retient jamais les fils d'exécution des autres au-delà de ce plafond.
- **Une question à la fois par personne** : une seconde question pendant la première est
  refusée (429), sans rien appeler. Un double clic ou deux onglets ne doublent pas la dépense.

Mémoire propre au processus : des compteurs et des identifiants de personnes, jamais une
question ni une réponse (cahier des charges, 8 quater : rien de partagé entre personnes).
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import status

from app.core.refusals import Refusal

#: Attente au plus d'une place d'appel (s)
WAIT = 15.0

_lock = threading.Lock()
_calls: threading.BoundedSemaphore | None = None
_size = 0
_asking: set[uuid.UUID] = set()


class Busy(Exception):
    """Aucune place d'appel libérée à temps."""


def _semaphore(size: int) -> threading.BoundedSemaphore:
    global _calls, _size
    with _lock:
        if _calls is None or _size != size:
            _calls, _size = threading.BoundedSemaphore(max(1, size)), size
        return _calls


@contextmanager
def call_slot(size: int, wait: float = WAIT) -> Iterator[None]:
    """Une place d'appel au fournisseur ; lève Busy si aucune ne se libère à temps."""
    slots = _semaphore(size)
    if not slots.acquire(timeout=wait):
        raise Busy
    try:
        yield
    finally:
        slots.release()


@contextmanager
def one_question(user_id: uuid.UUID) -> Iterator[None]:
    """Une seule question en cours par personne (dans ce processus)."""
    with _lock:
        if user_id in _asking:
            raise Refusal(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "ai.pending",
                "L'assistant répond encore à votre demande précédente : attendez sa réponse",
            )
        _asking.add(user_id)
    try:
        yield
    finally:
        with _lock:
            _asking.discard(user_id)


def reset() -> None:
    """Remise à zéro (tests)."""
    global _calls, _size
    with _lock:
        _calls, _size = None, 0
        _asking.clear()
