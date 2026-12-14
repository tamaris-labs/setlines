"""Démonstration sur demande (rc.19, lots SG et SI) : liens signés, état partagé, visites.

- L'essai signe un lien personnel avec `SETLINE_DEMO_LINK_SECRET` ; la démonstration, qui partage
  ce secret, le vérifie seule : ni réseau, ni base commune, rien à recopier à la main.
- Le lien porte seulement un identifiant aléatoire et une date de fin. Le nom et le courriel de
  la personne sont dans la Console Setlines (table `contact`, depuis la rc.22, lot CF).
- Un fichier d'état, que la démonstration écrit elle-même quand la Console Setlines le lui
  demande par l'agent (`PUT /api/management/demo-state`, rc.22, lot CF), porte l'interrupteur
  de l'assistant et les liens révoqués.
- La démonstration compte les visites par lien (`demo_visit`) ; le relevé de nuit les remonte.

    # lien de contrôle, non enregistré
    python -m app.identity.demo_access lien "Contrôle de publication" 1
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import org_today
from app.core.config import Settings, get_settings
from app.models import DemoVisit

logger = logging.getLogger("setline.demo")

PREFIX = "lien-"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(secret: str, payload: str) -> str:
    return _b64(hmac.new(secret.encode(), payload.encode(), hashlib.sha256).digest())


def new_link_id() -> str:
    return secrets.token_hex(16)


def make_token(settings: Settings, link_id: str, expires_at: datetime) -> str:
    if not settings.demo_link_secret:
        raise RuntimeError("SETLINE_DEMO_LINK_SECRET absent : aucun lien de démonstration possible")
    payload = _b64(json.dumps({"i": link_id, "e": int(expires_at.timestamp())}).encode())
    return f"{payload}.{_sign(settings.demo_link_secret, payload)}"


def link_url(settings: Settings, token: str) -> str:
    return f"{settings.demo_link_url.rstrip('/')}/api/demo/invitation/{token}"


#: Modèles que la Console Setlines peut choisir pour l'assistant de la démonstration (#199) :
#: liste fermée, avec un coût relatif indicatif (1 = le moins cher). Absent : SETLINE_AI_MODEL.
DEMO_MODELS: dict[str, int] = {
    "claude-haiku-5-5": 1,
    "claude-sonnet-5-5": 3,
    "claude-opus-5-5": 5,
}


@dataclass(frozen=True)
class State:
    #: Assistant ouvert aux liens personnels (s'il est configuré sur le serveur)
    ai: bool = True
    revoked: frozenset[str] = frozenset()
    #: Modèle choisi depuis la console (liste fermée) ; None : celui de la configuration
    model: str | None = None


_cache: dict[str, tuple[float, State]] = {}


def read_state(settings: Settings) -> State:
    """État partagé ; absent ou illisible : assistant selon le serveur, aucun lien révoqué."""
    if not settings.demo_state_file:
        return State()
    path = Path(settings.demo_state_file)
    try:
        stamp = path.stat().st_mtime
    except OSError:
        return State()
    hit = _cache.get(str(path))
    if hit and hit[0] == stamp:
        return hit[1]
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        model = raw.get("model")
        state = State(
            ai=bool(raw.get("ai", True)),
            revoked=frozenset(map(str, raw.get("revoked", []))),
            model=model if model in DEMO_MODELS else None,
        )
    except (OSError, ValueError, AttributeError):
        logger.warning("État de la démonstration illisible : %s", path)
        state = State()
    _cache[str(path)] = (stamp, state)
    return state


#: Liens d'audit (lot AU1, rc.21) : identifiant à part, pour compter leurs visites à part
AUDIT = "audit-"


def read_audits(settings: Settings) -> list[dict]:
    """Liens d'audit créés depuis la console : libellé, fin, auteur ; gardés dans le fichier d'état
    (jamais le lien lui-même, qui n'est montré qu'une fois)."""
    if not settings.demo_state_file:
        return []
    try:
        raw = json.loads(Path(settings.demo_state_file).read_text(encoding="utf-8"))
        return [a for a in raw.get("audits", []) if isinstance(a, dict) and a.get("id")]
    except (OSError, ValueError, AttributeError):
        return []


def write_state(
    settings: Settings,
    ai: bool,
    revoked: list[str],
    audits: list[dict] | None = None,
    model: str | None = None,
) -> None:
    """Écrit l'état d'un coup (fichier temporaire puis renommage) : jamais à moitié lu. Les liens
    d'audit déjà enregistrés sont gardés tant que `audits` n'est pas donné ; le modèle de
    l'assistant est toujours donné (la console remet l'état complet), None : la configuration."""
    path = Path(settings.demo_state_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    kept = read_audits(settings) if audits is None else audits
    body = {
        "ai": ai,
        "revoked": sorted(revoked),
        "audits": kept,
        "model": model if model in DEMO_MODELS else None,
        "updated_at": datetime.now(UTC).isoformat(),
    }
    tmp.write_text(json.dumps(body), encoding="utf-8")
    tmp.chmod(0o644)
    tmp.replace(path)


def demo_model(settings: Settings) -> str | None:
    """Modèle de l'assistant choisi depuis la console (#199), relu à chaque question : la
    démonstration en change sans redémarrer. None : SETLINE_AI_MODEL (ou le modèle par défaut du
    fournisseur)."""
    return read_state(settings).model


def link_of(settings: Settings, token: str | None, now: datetime | None = None) -> str | None:
    """Identifiant du lien s'il est signé, non expiré et non révoqué ; sinon None."""
    if not token or not settings.demo_link_secret or token.count(".") != 1:
        return None
    payload, signature = token.split(".")
    if not hmac.compare_digest(signature, _sign(settings.demo_link_secret, payload)):
        return None
    try:
        data = json.loads(_unb64(payload))
        link_id, expires = str(data["i"]), int(data["e"])
    except (ValueError, KeyError, TypeError):
        return None
    if expires < int((now or datetime.now(UTC)).timestamp()):
        return None
    if link_id in read_state(settings).revoked:
        return None
    return link_id


def record_visit(session: Session, link_id: str, profile: str, settings=None) -> None:
    """Une visite de plus pour ce lien, ce jour et ce profil (aucun contenu). Avec
    `SETLINE_DEMO_VISITS_FILE` (rc.21.1), la visite est aussi écrite tout de suite dans le
    fichier que lit la console de l'essai : elle n'attend plus le relevé de la nuit."""
    today, now = org_today(), datetime.now(UTC)
    if settings is not None and settings.demo_visits_file:
        line = json.dumps({"i": link_id, "p": profile[:120], "at": now.isoformat()})
        try:
            with open(settings.demo_visits_file, "a", encoding="utf-8") as live:
                live.write(line + "\n")
        except OSError as error:
            logger.warning("Visite non écrite pour la console : %s", str(error)[:200])
    row = session.scalar(
        select(DemoVisit).where(
            DemoVisit.link_id == link_id, DemoVisit.day == today, DemoVisit.profile == profile
        )
    )
    if row is None:
        row = DemoVisit(link_id=link_id, day=today, profile=profile[:120], count=0, first_at=now)
        session.add(row)
    row.count += 1
    row.last_at = now


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "lien":
        days = int(argv[2]) if len(argv) > 2 else 1
        settings = get_settings()
        expires = datetime.now(UTC) + timedelta(days=days)
        print(link_url(settings, make_token(settings, new_link_id(), expires)))
        return 0
    print('Usage : python -m app.identity.demo_access lien "<pour qui>" [jours]', file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
