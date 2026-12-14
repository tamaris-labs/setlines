"""Envois en arrière-plan (1.0.4, revue des appels sortants).

Étude : `docs/etudes/appels-sortants-1.0.4.md`.

Règle commune : ce que la personne attend (lecture d'un dossier, réponse de l'assistant,
connexion unique) reste dans sa requête, borné par un délai total et un coupe-circuit
(`core/outbound`) ; ce qu'elle n'attend pas (courriel de connexion, notification urgente, canaux
Slack et Teams, courriels d'un lot) part ici, après la validation de l'écriture.

- **Après validation** : un envoi demandé pendant une transaction ne part qu'une fois celle-ci
  validée, jamais pour une écriture annulée ; hors transaction, il part tout de suite.
- **File bornée** : `WORKERS` fils par processus, `MAX_PENDING` envois en attente au plus ; au-delà,
  l'envoi est abandonné et journalisé (un serveur de courriel en panne ne fait pas grossir la
  mémoire). Rien n'est persistant : un redémarrage perd les envois en attente, comme avant pour
  les lots. Les webhooks gardent leur file en base, avec reprises (`pro/webhook_delivery`).
- **Voie de la connexion** (1.0.6, E2 de l'audit 1.0.5) : le lien de connexion a son propre fil
  (`lane="login"`), qu'un lot de 500 courriels ne retarde pas.
- **Nouveaux essais** (1.0.6, E3) : un courriel en échec (`mail`) est retenté deux fois, après
  `RETRY_DELAYS` ; une panne passagère du relais n'efface plus rien. Un redémarrage perd encore
  les essais en attente (la file en base, E1, attend l'hébergement de plusieurs clients).
- **Arrêt** (1.0.6, E9) : `drain` laisse jusqu'à `DRAIN_SECONDS` aux envois en cours avant que le
  processus s'arrête ; Docker accorde 30 s à l'API (`stop_grace_period`).
- **Base** : un travail qui écrit (`later_db`) reçoit sa propre session, sur la même base,
  cloisonnée à l'organisation de la requête ; il n'emporte aucun objet de la requête.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import event
from sqlalchemy.orm import Session

logger = logging.getLogger("setline.background")

WORKERS = 2
MAX_PENDING = 500
#: Voie réservée au lien de connexion (E2) : un fil, sa propre limite
LOGIN_WORKERS = 1
LOGIN_MAX_PENDING = 200
#: Courriel en échec : nouveaux essais après 30 s puis 2 min (E3)
RETRY_DELAYS: tuple[float, ...] = (30.0, 120.0)
#: Arrêt de l'API : temps laissé aux envois en cours (E9), sous les 30 s de Docker
DRAIN_SECONDS = 25.0
#: Clé des envois en attente de validation dans `Session.info`
KEY = "background:after_commit"
#: Tests : les envois partent aussitôt, dans le fil appelant (réglé par tests/conftest.py)
INLINE = False

LANES = {"common": (WORKERS, MAX_PENDING), "login": (LOGIN_WORKERS, LOGIN_MAX_PENDING)}

_lock = threading.Lock()
_pending: dict[str, int] = dict.fromkeys(LANES, 0)
_pools: dict[str, ThreadPoolExecutor] = {}
_timers: set[threading.Timer] = set()
_closing = False


def _executor(lane: str) -> ThreadPoolExecutor:
    with _lock:
        if lane not in _pools:
            prefix = "setline-connexion" if lane == "login" else "setline-envois"
            _pools[lane] = ThreadPoolExecutor(max_workers=LANES[lane][0], thread_name_prefix=prefix)
        return _pools[lane]


def _guarded(fn: Callable[[], object], lane: str, attempt: int, retry: bool) -> None:
    try:
        fn()
    except Exception as exc:  # un envoi en échec n'empêche pas les autres
        if retry and attempt < len(RETRY_DELAYS):
            delay = RETRY_DELAYS[attempt]
            logger.warning(
                "Envoi en arrière-plan en échec (%s), nouvel essai dans %d s",
                type(exc).__name__,
                delay,
            )
            _again(fn, lane, attempt + 1, delay)
        else:
            logger.exception("Envoi en arrière-plan en échec")
    finally:
        with _lock:
            _pending[lane] -= 1


def _again(fn: Callable[[], object], lane: str, attempt: int, delay: float) -> None:
    """Nouvel essai après `delay` secondes ; aussitôt dans les tests."""
    if INLINE or delay <= 0:
        _submit(fn, lane, attempt, retry=True)
        return

    def fire() -> None:
        # Minuteur ôté et envoi compté sous le même verrou : la vidange voit l'un ou l'autre
        with _lock:
            if _closing or timer not in _timers:
                return
            _timers.discard(timer)
            if not _reserve(lane):
                return
        _start(fn, lane, attempt, retry=True)

    timer = threading.Timer(delay, fire)
    timer.daemon = True
    with _lock:
        if _closing:
            logger.error("Nouvel essai d'envoi abandonné : arrêt du processus")
            return
        _timers.add(timer)
    timer.start()


def _reserve(lane: str) -> bool:
    """Une place dans la voie, sous `_lock` : False si la file est pleine."""
    if _pending[lane] >= LANES[lane][1]:
        logger.error("Envoi en arrière-plan abandonné : file pleine (%d)", LANES[lane][1])
        return False
    _pending[lane] += 1
    return True


def _submit(fn: Callable[[], object], lane: str, attempt: int, retry: bool) -> bool:
    with _lock:
        if not _reserve(lane):
            return False
    _start(fn, lane, attempt, retry)
    return True


def _start(fn: Callable[[], object], lane: str, attempt: int, retry: bool) -> None:
    if INLINE:
        _guarded(fn, lane, attempt, retry)
    else:
        _executor(lane).submit(_guarded, fn, lane, attempt, retry)


def submit(fn: Callable[[], object], *, lane: str = "common", retry: bool = False) -> bool:
    """Lance `fn` en arrière-plan, tout de suite. Rend False si la file est pleine.
    `lane="login"` : voie réservée au lien de connexion ; `retry` : deux nouveaux essais."""
    return _submit(fn, lane, 0, retry)


def later(
    session: Session, fn: Callable[[], object], *, lane: str = "common", retry: bool = False
) -> None:
    """Envoi sans base : après la validation de la transaction en cours, ou tout de suite."""
    if session.in_transaction():
        session.info.setdefault(KEY, []).append(lambda: submit(fn, lane=lane, retry=retry))
    else:
        submit(fn, lane=lane, retry=retry)


def mail(session: Session, send: Callable[[], object], *, login: bool = False) -> None:
    """Un courriel : après validation, retenté deux fois s'il échoue (E3) ; `login` : par la
    voie réservée au lien de connexion (E2)."""
    later(session, send, lane="login" if login else "common", retry=True)


def retry(fn: Callable[[], object]) -> None:
    """Un envoi qui vient d'échouer ailleurs (courriel d'un lot) : ses deux nouveaux essais (E3)."""
    if RETRY_DELAYS:
        _again(fn, "common", 1, RETRY_DELAYS[0])


def pending() -> int:
    """Envois en cours ou en attente, toutes voies ; les nouveaux essais programmés compris."""
    with _lock:
        return sum(_pending.values()) + len(_timers)


def drain(timeout: float | None = None) -> int:
    """Arrêt du processus (E9) : attend la fin des envois en cours, `DRAIN_SECONDS` au plus.
    Les nouveaux essais programmés sont abandonnés. Rend le nombre d'envois laissés."""
    global _closing
    with _lock:
        _closing = True
        dropped = len(_timers)
        for timer in _timers:
            timer.cancel()
        _timers.clear()
    if dropped:
        logger.error("Arrêt : %d nouvel(s) essai(s) d'envoi abandonné(s)", dropped)
    deadline = time.monotonic() + (DRAIN_SECONDS if timeout is None else timeout)
    while True:
        with _lock:
            left = sum(_pending.values())
        if not left or time.monotonic() >= deadline:
            break
        time.sleep(0.1)
    if left:
        logger.error("Arrêt : %d envoi(s) en arrière-plan non terminé(s)", left)
    return left


def later_db(session: Session, tenant_id: uuid.UUID, job: Callable[[Session], object]) -> None:
    """Envoi qui lit ou écrit la base : `job` reçoit une session neuve, cloisonnée à
    l'organisation, validée à la fin ; même moment que `later`."""
    bind = session.get_bind()

    def run() -> None:
        from app.core.db import scope

        with Session(bind=bind, autoflush=False, expire_on_commit=False) as own:
            scope(own, tenant_id)
            job(own)
            own.commit()  # commit volontaire : session à part, après la réponse

    later(session, run)


@event.listens_for(Session, "after_commit")
def _after_commit(session: Session) -> None:
    for start in session.info.pop(KEY, None) or []:
        start()


@event.listens_for(Session, "after_rollback")
def _after_rollback(session: Session) -> None:
    session.info.pop(KEY, None)
