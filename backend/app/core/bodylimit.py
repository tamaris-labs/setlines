"""Plafond du corps des requêtes (1.0.0 ; test d'intrusion 0.8.1, M2).

FastAPI lit et décode tout le corps d'une route avant de résoudre ses dépendances : sans plafond,
une personne sans compte pouvait envoyer des corps de 200 Mo à `POST /api/auth/login` et saturer
la mémoire de l'API. Le frontal (`frontend/nginx.conf`) garde 210 Mo pour tout `/api/`, à cause
des dépôts de fichiers ; l'API, elle, refuse (413) tout corps qui n'est pas un envoi de fichiers
(`multipart/form-data`) au-delà de `BODY_MAX_MB`, annoncé ou lu. Les dépôts gardent leurs propres
plafonds, contrôlés par chaque route.
"""

from __future__ import annotations

import json

from app.core import refusals

#: Corps JSON ou formulaire simple : largement au-delà du plus gros planning enregistré d'un coup
BODY_MAX_MB = 8
#: Envois de fichiers : le plafond du frontal (enregistrements de séance de 200 Mo)
UPLOAD_MAX_MB = 210


class _TooLarge(Exception):
    pass


class BodyLimit:
    """Intergiciel : 413 avant toute lecture si `Content-Length` dépasse, sinon au premier
    morceau qui fait dépasser (corps envoyé par morceaux)."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.inner(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        kind = headers.get(b"content-type", b"").decode("latin-1").lower()
        limit_mb = UPLOAD_MAX_MB if kind.startswith("multipart/form-data") else BODY_MAX_MB
        limit = limit_mb * 1024 * 1024
        declared = headers.get(b"content-length", b"").strip()
        if declared.isdigit() and int(declared) > limit:
            return await _refuse(send, limit_mb)
        received = 0
        started = False

        async def counted():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _TooLarge
            return message

        async def watched(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.inner(scope, counted, watched)
        except _TooLarge:
            if started:
                raise
            await _refuse(send, limit_mb)


async def _refuse(send, limit_mb: int) -> None:
    body = json.dumps(refusals.body_of(refusals.too_large(limit_mb)), ensure_ascii=False).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (b"connection", b"close"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
