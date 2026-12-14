"""Antivirus des fichiers déposés (lot RE, rc.18) : analyse au dépôt par ClamAV.

- Disponibilité : décidée par le serveur (`SETLINE_CLAMAV_HOST`, port 3310 par défaut). Sans
  elle, le réglage se voit dans Réglages · Sécurité mais reste grisé.
- Piloté depuis la console (rc.20, #159) : avec `SETLINE_ANTIVIRUS_DIR`, le service n'est
  disponible que si l'état écrit par le serveur (`etat.json`) dit « marche », signatures du jour
  chargées. La console écrit une demande ; aucun conteneur n'accède au socket Docker.
- Réglage par organisation (`tenant.file_scan`) : désactivé par défaut ; seule l'administration
  le change.
- Activé et disponible : chaque fichier déposé (fichiers du projet, nouvelle version, dépôt par
  un lien de partage, document d'un fil d'échanges) est analysé avant d'être écrit. Infecté :
  refusé, avec une entrée au journal de l'organisation. Service injoignable : refusé aussi
  (« réessayez »), choix prudent à relire.

Le client clamd n'a aucune dépendance : protocole INSTREAM sur TCP, délai borné.
"""

from __future__ import annotations

import json
import socket
import struct
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.core.auth import Ctx, SettingsDep
from app.core.config import Settings
from app.core.refusals import Refusal
from app.models import ActivityLog

router = APIRouter(prefix="/api", tags=["sécurité"])

CHUNK = 64 * 1024


class ScanError(Exception):
    """Analyse impossible : service injoignable, délai dépassé, réponse d'erreur."""


@dataclass(frozen=True)
class Verdict:
    clean: bool
    signature: str | None = None


def _read_reply(sock: socket.socket) -> str:
    out = b""
    while not out.endswith(b"\0"):
        part = sock.recv(4096)
        if not part:
            break
        out += part
    return out.rstrip(b"\0").decode("utf-8", "replace").strip()


def _connect(host: str, port: int, timeout: float) -> socket.socket:
    try:
        return socket.create_connection((host, port), timeout=timeout)
    except OSError as e:
        raise ScanError(f"antivirus injoignable ({e.__class__.__name__})") from e


def ping(host: str, port: int = 3310, timeout: float = 2.0) -> bool:
    """Le service répond-il ? (affiché dans les Réglages)"""
    try:
        with _connect(host, port, timeout) as s:
            s.sendall(b"zPING\0")
            return _read_reply(s) == "PONG"
    except (OSError, ScanError):
        return False


def version(host: str, port: int = 3310, timeout: float = 2.0) -> str | None:
    """Version des signatures chargées par clamd (zVERSION : « ClamAV 1.4.3/28173/date »)."""
    try:
        with _connect(host, port, timeout) as s:
            s.sendall(b"zVERSION\0")
            reply = _read_reply(s)
    except (OSError, ScanError):
        return None
    parts = reply.split("/")
    return parts[1].strip() if len(parts) >= 2 and parts[1].strip().isdigit() else None


def parse(reply: str) -> Verdict:
    """Réponse de clamd à INSTREAM : « stream: OK » ou « stream: <signature> FOUND »."""
    body = reply.split(":", 1)[1].strip() if ":" in reply else reply.strip()
    if body == "OK":
        return Verdict(clean=True)
    if body.endswith(" FOUND"):
        return Verdict(clean=False, signature=body[: -len(" FOUND")].strip() or "inconnu")
    raise ScanError(f"réponse de l'antivirus inattendue : {reply[:120]}")


def scan(data: bytes, host: str, port: int = 3310, timeout: float = 30.0) -> Verdict:
    """Analyse un contenu en mémoire (INSTREAM) ; lève ScanError si l'analyse n'a pas eu lieu."""
    try:
        with _connect(host, port, timeout) as s:
            s.sendall(b"zINSTREAM\0")
            for i in range(0, len(data), CHUNK):
                piece = data[i : i + CHUNK]
                s.sendall(struct.pack("!L", len(piece)) + piece)
            s.sendall(struct.pack("!L", 0))
            reply = _read_reply(s)
    except ScanError:
        raise
    except OSError as e:  # délai dépassé, connexion coupée (taille refusée par clamd…)
        raise ScanError(f"analyse interrompue ({e.__class__.__name__})") from e
    if not reply:
        raise ScanError("aucune réponse de l'antivirus")
    return parse(reply)


# --- Contrôle au dépôt ---


#: États écrits par deploy/ovh/antivirus.sh dans etat.json
STATES = ("marche", "arret", "demarrage", "arret_en_cours", "erreur")


def server_state(settings: Settings) -> dict:
    """État appliqué par le serveur (etat.json) ; vide s'il n'est pas piloté ou illisible."""
    if not settings.antivirus_dir:
        return {}
    try:
        data = json.loads((Path(settings.antivirus_dir) / "etat.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def available(settings: Settings) -> bool:
    """Le service est-il proposé aux organisations ? Piloté depuis la console : seulement en
    marche (signatures chargées). Sinon : déclaré par la configuration."""
    if not (settings.clamav_host or "").strip():
        return False
    if settings.antivirus_dir:
        return server_state(settings).get("state") == "marche"
    return True


def active(tenant, settings: Settings) -> bool:
    """Analyse au dépôt pour cette organisation : réglage activé ET service déclaré."""
    return bool(getattr(tenant, "file_scan", False)) and available(settings)


def guard(
    session,
    tenant,
    settings: Settings,
    data: bytes,
    name: str,
    author: str,
    user_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
) -> bool:
    """Analyse avant conservation. Rend vrai si le fichier a été analysé (et est sain), faux si
    l'analyse est désactivée ; lève une erreur claire sinon. Un fichier infecté est consigné au
    journal de l'organisation (entrée enregistrée même si le dépôt échoue)."""
    if not active(tenant, settings):
        return False
    try:
        verdict = scan(
            data, settings.clamav_host.strip(), settings.clamav_port, settings.clamav_timeout
        )
    except ScanError as e:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Analyse antivirus indisponible : le fichier n'a pas été déposé. Réessayez dans "
            "quelques minutes ; si cela persiste, prévenez l'administration.",
        ) from e
    if verdict.clean:
        return True
    session.add(
        ActivityLog(
            tenant_id=tenant.id,
            project_id=project_id,
            action="antivirus",
            summary=f"Fichier refusé par l'antivirus : {name} ({verdict.signature})"[:300],
            before={},
            after={"filename": name, "signature": verdict.signature},
            author=author[:120],
            user_id=user_id,
        )
    )
    session.commit()
    raise Refusal(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "file.threat_detected",
        "Fichier refusé : l'antivirus y a détecté une menace ({signature}). Il n'a pas été "
        "conservé.",
        {"signature": verdict.signature},
    )


# --- Réglage de l'organisation ---


class AntivirusSetting(BaseModel):
    enabled: bool
    available: bool = False
    reachable: bool | None = None


class AntivirusIn(BaseModel):
    enabled: bool


def _setting(ctx, settings: Settings) -> AntivirusSetting:
    ok = available(settings)
    return AntivirusSetting(
        enabled=bool(ctx.tenant.file_scan),
        available=ok,
        reachable=ping(settings.clamav_host.strip(), settings.clamav_port) if ok else None,
    )


@router.get("/admin/antivirus", response_model=AntivirusSetting)
def read_setting(ctx: Ctx, settings: SettingsDep) -> AntivirusSetting:
    ctx.require_admin()
    return _setting(ctx, settings)


@router.put("/admin/antivirus", response_model=AntivirusSetting)
def write_setting(body: AntivirusIn, ctx: Ctx, settings: SettingsDep) -> AntivirusSetting:
    """Activer suppose le service déclaré sur ce serveur ; désactiver est toujours possible."""
    ctx.require_admin()
    if body.enabled and not available(settings):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "L'antivirus n'est pas disponible sur ce serveur"
        )
    before = bool(ctx.tenant.file_scan)
    ctx.tenant.file_scan = body.enabled
    ctx.log(
        "settings",
        "Antivirus des fichiers déposés " + ("activé" if body.enabled else "désactivé"),
        before={"file_scan": before},
        after={"file_scan": body.enabled},
    )
    ctx.session.commit()
    return _setting(ctx, settings)
