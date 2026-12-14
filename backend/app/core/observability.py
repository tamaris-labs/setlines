"""Observabilité minimale (0.8.1, Solidité serveur, lot 4d ; plan `docs/plan-0.8.1-solidite.md`).

- **Identifiant de requête** : l'en-tête `X-Request-ID` reçu du frontal est repris s'il est sain
  (64 caractères au plus, lettres, chiffres, `.`, `_`, `:`, `-`), sinon un identifiant est créé.
  Il revient dans la réponse, dans la ligne de journal de la requête et dans le corps d'une
  erreur 500, pour relier ce que voit une personne à ce que lit l'exploitant.
- **Journal de requêtes** : une ligne JSON par requête sur le journal `setline.requests` :
  méthode, route en gabarit (`/api/projects/{project_id}`, jamais l'adresse remplie), statut,
  code stable d'un refus, durée, organisation. Aucune donnée personnelle, ni paramètre, ni
  contenu : ni adresse IP, ni personne, ni corps.
- **Compteurs d'erreurs** : chaque refus rendu (`app.core.refusals.on_refusal`) et chaque erreur
  500 sont comptés par jour, statut et code, en mémoire, puis versés dans `error_tally` au plus
  une minute après, et à l'arrêt du processus : plusieurs processus (`SETLINE_WORKERS`) s'y
  additionnent. Lus par l'agent de la machine (`GET /api/management/errors`, portée
  « observer »), jamais en public.

Les autres lignes du journal gardent leur forme : des scripts les lisent (liens de connexion de
la démonstration locale).
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import uuid
from collections import Counter
from contextvars import ContextVar
from datetime import UTC, date, datetime, timedelta

from starlette.datastructures import MutableHeaders

from app.core import refusals

logger = logging.getLogger("setline.requests")
# Une ligne JSON par requête sur la sortie d'erreur, comme le reste du journal du conteneur ;
# sans propagation, pour ne pas la doubler si l'hébergeur configure la racine
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

HEADER = "X-Request-ID"
_SAFE = re.compile(r"[A-Za-z0-9._:-]{1,64}")
#: Délai entre deux versements des compteurs d'un processus, en secondes
FLUSH_EVERY = 60.0
#: Jours de compteurs gardés
KEEP_DAYS = 30

#: État de la requête en cours : un dict partagé par référence, que les dépendances lancées dans
#: des fils (`db.scope`) peuvent compléter (organisation) et que la réponse relit
REQUEST: ContextVar[dict | None] = ContextVar("setline_request", default=None)

_pending: Counter[tuple[date, int, str]] = Counter()
_lock = threading.Lock()
_last_flush = time.monotonic()


def request_id() -> str | None:
    """L'identifiant de la requête en cours, ou rien hors requête."""
    state = REQUEST.get()
    return state["id"] if state else None


def note_tenant(tenant_id) -> None:
    """Organisation de la requête en cours, pour sa ligne de journal (appelé par `db.scope`)."""
    state = REQUEST.get()
    if state is not None:
        state["tenant"] = str(tenant_id)


def count(status: int, code: str) -> None:
    """Compte une réponse en erreur ; retient son code pour la ligne de journal de la requête."""
    state = REQUEST.get()
    if state is not None:
        state["code"] = code
    with _lock:
        _pending[(datetime.now(UTC).date(), status, code[:80])] += 1  # colonne de 80


refusals.on_refusal(count)


def _incoming(scope) -> str:
    for name, value in scope.get("headers") or []:
        if name == b"x-request-id":
            text = value.decode("latin-1").strip()
            if _SAFE.fullmatch(text):
                return text
            break
    return uuid.uuid4().hex


def _route(scope) -> str:
    route = scope.get("route")
    return getattr(route, "path", None) or "(hors route)"


class RequestLog:
    """Intergiciel le plus extérieur : identifiant, ligne de journal, erreur 500 comptée et
    rendue en JSON avec son identifiant. L'exception est relancée ensuite : le serveur la journalise
    avec sa trace, et les tests la voient."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.inner(scope, receive, send)
        rid = _incoming(scope)
        state = {"id": rid, "tenant": None, "code": None, "status": None}
        token = REQUEST.set(state)
        start = time.perf_counter()

        async def tagged(message):
            if message["type"] == "http.response.start":
                state["status"] = message["status"]
                MutableHeaders(scope=message)[HEADER] = rid
            await send(message)

        try:
            await self.inner(scope, receive, tagged)
        except Exception:
            count(500, "server_error")
            if state["status"] is None:
                body = json.dumps(
                    {"detail": "Erreur du serveur", "code": "server_error", "request_id": rid}
                ).encode()
                await tagged(
                    {
                        "type": "http.response.start",
                        "status": 500,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode()),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                state["status"] = 500
            # Réponse déjà commencée : le statut journalisé reste celui que le client a reçu
            raise
        finally:
            REQUEST.reset(token)
            _log(scope, state, time.perf_counter() - start)
            if time.monotonic() - _last_flush >= FLUSH_EVERY:
                await _flush_in_thread()


def _log(scope, state: dict, seconds: float) -> None:
    if scope.get("path") == "/api/health" or not logger.isEnabledFor(logging.INFO):
        return
    line = {
        "request_id": state["id"],
        "method": scope.get("method"),
        "route": _route(scope),
        "status": state["status"],
        "ms": round(seconds * 1000, 1),
    }
    if state["code"]:
        line["code"] = state["code"]
    if state["tenant"]:
        line["tenant"] = state["tenant"]
    logger.info(json.dumps(line, ensure_ascii=False))


async def _flush_in_thread() -> None:
    import anyio

    try:
        await anyio.to_thread.run_sync(flush)
    except Exception:  # un compteur perdu ne doit jamais faire échouer une réponse
        logging.getLogger(__name__).warning("Compteurs d'erreurs non versés", exc_info=True)


async def flush_periodically() -> None:
    """Versement chaque minute, même sans trafic (1.0.0) : un processus qui ne reçoit plus de
    requête versait ses compteurs seulement à l'arrêt. Tâche lancée par `main.lifespan`."""
    import anyio

    while True:
        await anyio.sleep(FLUSH_EVERY)
        if _pending:
            await _flush_in_thread()


def flush(session=None) -> int:
    """Verse les compteurs de ce processus dans `error_tally` ; rend le nombre de lignes. Sans
    session, en ouvre une (versement périodique, arrêt) ; avec, écrit et valide dans celle-ci
    (route de lecture, qui relit aussitôt)."""
    global _last_flush
    with _lock:
        batch = dict(_pending)
        _pending.clear()
        _last_flush = time.monotonic()
    if not batch:
        return 0
    try:
        if session is None:
            from app.core.db import SessionLocal

            with SessionLocal() as own:
                _write(own, batch)
        else:
            _write(session, batch)
    except Exception:
        with _lock:  # rendus au prochain versement
            _pending.update(batch)
        raise
    return len(batch)


def _write(session, batch: dict[tuple[date, int, str], int]) -> None:
    from sqlalchemy import delete
    from sqlalchemy.dialects import postgresql, sqlite

    from app.core.models import ErrorTally

    # Ajout atomique : deux processus qui versent la même ligne s'additionnent
    postgres = session.get_bind().dialect.name == "postgresql"
    insert = postgresql.insert if postgres else sqlite.insert
    # Même ordre dans tous les processus : deux versements simultanés ne s'interbloquent pas
    for (day, status, code), n in sorted(batch.items()):
        stmt = insert(ErrorTally).values(day=day, status=status, code=code, count=n)
        session.execute(
            stmt.on_conflict_do_update(
                index_elements=["day", "status", "code"],
                set_={"count": ErrorTally.count + stmt.excluded.count},
            )
        )
    oldest = datetime.now(UTC).date() - timedelta(days=KEEP_DAYS)
    session.execute(delete(ErrorTally).where(ErrorTally.day < oldest))
    session.commit()  # commit volontaire : hors du travail de la requête, compteurs d'instance
