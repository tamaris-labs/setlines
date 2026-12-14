"""Contrôle d'origine des écritures par cookie (1.0.0 ; test d'intrusion 0.8.1, F3).

Les écritures par cookie s'appuyaient sur `SameSite=Lax` et sur le type JSON exigé par FastAPI :
une page d'un autre site ne peut pas écrire. Reste le cas « même site » : démonstration, essai,
site et console partagent un domaine enregistrable, et une faille sur l'un permettrait d'écrire
sur l'autre. Défense en profondeur : une requête d'écriture (POST, PUT, PATCH, DELETE) qui porte
un cookie de Setlines et un en-tête `Origin` est refusée (403) si cette origine n'est ni l'hôte
appelé (`Host`, que le frontal transmet), ni `public_url`, ni une origine CORS permise. Sans
`Origin`, ou avec `Origin: null`, `Sec-Fetch-Site` « same-site » ou « cross-site » est refusé
de même. Un client sans cookie (jeton d'API, assistant, agent) n'est pas concerné.
"""

from __future__ import annotations

import json
from urllib.parse import urlsplit

from fastapi import status

from app.core import refusals
from app.core.config import get_settings

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def _host(url: str) -> str:
    parts = urlsplit(url.strip())
    return (parts.netloc or "").lower()


class OriginCheck:
    def __init__(self, inner):
        self.inner = inner
        settings = get_settings()
        self.allowed = {_host(settings.public_url), *(_host(o) for o in settings.cors_origins)}
        self.allowed.discard("")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") not in UNSAFE:
            return await self.inner(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        cookie = headers.get(b"cookie", b"").decode("latin-1")
        if "setline_" not in cookie:
            return await self.inner(scope, receive, send)
        origin = headers.get(b"origin", b"").decode("latin-1").strip()
        if origin and origin != "null":
            host = headers.get(b"host", b"").decode("latin-1").lower()
            if _host(origin) in self.allowed | {host}:
                return await self.inner(scope, receive, send)
            return await _refuse(send)
        # « null » : formulaire posté depuis une page en `Referrer-Policy: no-referrer`, comme la
        # page de connexion par lien (1.0.1) ; jugé, comme une origine absente, sur Sec-Fetch-Site
        site = headers.get(b"sec-fetch-site", b"").decode("latin-1").lower()
        if site in ("same-site", "cross-site"):
            return await _refuse(send)
        return await self.inner(scope, receive, send)


async def _refuse(send) -> None:
    error = refusals.Refusal(
        status.HTTP_403_FORBIDDEN, "core.origin", "Requête refusée : elle vient d'un autre site"
    )
    body = json.dumps(refusals.body_of(error), ensure_ascii=False).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 403,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
