"""Refus communs de l'API (0.7.1, lot 4 ; cahier des composants, § 5).

Un refus garde la forme de toujours, `{"detail": "texte"}`. Ce qui change : un code par
situation, et le champ fautif désigné par l'en-tête `X-Setline-Field` (nom du champ dans le
corps de la requête), sur le modèle de `X-Setline-Stale` et `X-Setline-Reason`. L'écran range
alors l'erreur sous le bon champ.

| Situation | Fonction | Code |
| --- | --- | --- |
| Objet de l'adresse inconnu, ou invisible pour la personne | `not_found` | 404 |
| Objet visible, droit insuffisant | `forbidden` | 403 |
| Identifiant inconnu dans le corps, règle de saisie | `invalid` (avec `field`) | 422 |
| État figé ou déjà tranché, doublon, écriture concurrente | `conflict` | 409 |
| Fichier trop lourd | `too_large` | 413 |

Le code neuf passe par ces fonctions ; `tests/test_messages_erreur.py` gèle les refus écrits
à la main, qui ne font que baisser. Le texte d'un refus est une chaîne littérale qui a son
entrée anglaise (`frontend/src/lib/locales/en-server.ts`).

**Codes stables (0.8.1)** : chaque refus porte aussi, dans son corps, un `code` stable
(« project.not_found ») et le `field` fautif s'il est connu :
`{"detail": "texte", "code": "…", "field": "…"}`. `detail` reste le texte, rien n'est retiré.
Le code d'un texte fixe vient du registre `app/core/error_codes.py` (gelé : un texte reformulé
garde son code, `scripts/codes_erreur.py`) ; un refus à valeur insérée passe par `Refusal`, qui
porte son code, son gabarit traduisible et ses valeurs (`template`, `params`). À défaut, le code
générique de son statut (`not_found`, `forbidden`…).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from fastapi import HTTPException, status
from starlette.exceptions import HTTPException as BaseHTTPException

#: En-tête qui nomme le champ fautif d'un refus 422 (lu par `frontend/src/api/client.ts`)
FIELD_HEADER = "X-Setline-Field"

#: Code générique d'un refus sans code propre, selon son statut
GENERIC = {
    400: "bad_request",
    401: "not_authenticated",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    410: "gone",
    412: "precondition_failed",
    413: "too_large",
    415: "unsupported_media_type",
    422: "invalid",
    423: "locked",
    428: "precondition_required",
    429: "rate_limited",
    501: "not_implemented",
    503: "unavailable",
}
#: Textes anglais de Starlette (route ou méthode inexistante) : un code à eux
ROUTING = {"Not Found": "route.not_found", "Method Not Allowed": "route.method_not_allowed"}


class Refusal(HTTPException):
    """Refus à code stable et gabarit traduisible : `detail` est le gabarit rempli ; l'interface
    traduit le gabarit, puis y remet les valeurs (`tr(template, params)`)."""

    def __init__(
        self,
        status_code: int,
        code: str,
        template: str,
        params: Mapping[str, Any] | None = None,
        *,
        field: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        values = {k: "" if v is None else str(v) for k, v in (params or {}).items()}
        if field:
            headers = {**(headers or {}), FIELD_HEADER: field}
        super().__init__(status_code, template.format(**values), headers=headers)
        self.code = code
        self.template = template
        self.params = values
        self.field = field


#: Écouteurs de chaque refus rendu (statut, code) : compteurs de l'observabilité (lot 4d)
_listeners: list[Callable[[int, str], None]] = []


def on_refusal(listener: Callable[[int, str], None]) -> None:
    """Inscrit un écouteur appelé à chaque refus rendu par l'API, avec son statut et son code."""
    _listeners.append(listener)


def notify(status_code: int, code: str) -> None:
    """Prévient les écouteurs d'un refus rendu."""
    for listener in _listeners:
        listener(status_code, code)


def code_of(exc: BaseHTTPException) -> str:
    """Le code stable d'un refus : le sien, celui de son texte au registre, ou celui du statut."""
    own = getattr(exc, "code", None)
    if own:
        return own
    if isinstance(exc.detail, str):
        from app.core.error_codes import CODES

        if exc.detail in CODES:
            return CODES[exc.detail]
        if exc.detail in ROUTING:
            return ROUTING[exc.detail]
    return GENERIC.get(exc.status_code, "server_error" if exc.status_code >= 500 else "error")


def body_of(exc: BaseHTTPException) -> dict[str, Any]:
    """Corps JSON d'un refus : `detail` inchangé, plus `code`, et `field`, `template`, `params`
    quand ils sont connus. Prévient les écouteurs."""
    code = code_of(exc)
    body: dict[str, Any] = {"detail": exc.detail, "code": code}
    field = getattr(exc, "field", None) or (exc.headers or {}).get(FIELD_HEADER)
    if field:
        body["field"] = field
    if isinstance(exc, Refusal) and exc.params:
        body["template"] = exc.template
        body["params"] = exc.params
    notify(exc.status_code, code)
    return body


def not_found(what: str, code: str | None = None) -> HTTPException:
    """404 : « {what} introuvable ». Aussi pour ce que la personne ne peut pas voir."""
    return _coded(HTTPException(status.HTTP_404_NOT_FOUND, f"{what} introuvable"), code)


def _coded(exc: HTTPException, code: str | None) -> HTTPException:
    """Pose un code explicite sur un refus (sinon, le registre des textes le donne)."""
    if code:
        exc.code = code  # type: ignore[attr-defined]
    return exc


def forbidden(message: str, code: str | None = None) -> HTTPException:
    """403 : l'objet est visible, mais le rôle de la personne ne permet pas le geste."""
    return _coded(HTTPException(status.HTTP_403_FORBIDDEN, message), code)


def too_many(message: str, retry_after: int, code: str | None = None) -> HTTPException:
    """429 : trop d'essais ou de demandes ; `Retry-After` dit en secondes quand réessayer."""
    exc = HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS, message, headers={"Retry-After": str(retry_after)}
    )
    return _coded(exc, code)


def conflict(message: str, code: str | None = None) -> HTTPException:
    """409 : état métier figé ou déjà tranché, doublon, écriture concurrente."""
    return _coded(HTTPException(status.HTTP_409_CONFLICT, message), code)


def refuse_masked(ctx, project_id) -> None:
    """Projet masqué (ligne d'un projet confidentiel, tri du 16/12) : la personne voit déjà qu'il
    existe et son budget ; on dit pourquoi il ne s'ouvre pas, sans rien en dire de plus. Même
    statut qu'« introuvable »."""
    if ctx.access(project_id).masked:
        raise Refusal(
            status.HTTP_404_NOT_FOUND,
            "project.confidential",
            "Projet confidentiel, réservé à son équipe",
        )


def invalid(message: str, field: str | None = None, code: str | None = None) -> HTTPException:
    """422 : saisie refusée ; `field`, nom du champ dans le corps, part en en-tête et au corps."""
    headers = {FIELD_HEADER: field} if field else None
    exc = HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message, headers=headers)
    return _coded(exc, code)


def too_large(limit_mb: int) -> HTTPException:
    """413, un seul gabarit : « Fichier trop lourd : {limit_mb} Mo au plus »."""
    return Refusal(
        status.HTTP_413_CONTENT_TOO_LARGE,
        "file.too_large",
        "Fichier trop lourd : {limit} Mo au plus",
        {"limit": limit_mb},
    )


#: Corps d'un refus, décrit dans l'OpenAPI de l'API publique (panel de la 0.8.1)
ERROR_BODY = {
    "type": "object",
    "title": "ErrorBody",
    "description": (
        "Corps de tout refus (4xx, 5xx). `detail` : le texte, en français ; une liste pour une "
        "saisie invalide (422, code `validation.failed`). `code` : stable, `<objet>.<situation>` "
        "(`project.not_found`), ou le code générique du statut (`not_found`, `forbidden`…). "
        "`field` : le champ fautif, s'il est connu. `template` et `params` : le gabarit du texte "
        "et ses valeurs, pour le traduire."
    ),
    "required": ["detail", "code"],
    "properties": {
        "detail": {"anyOf": [{"type": "string"}, {"type": "array", "items": {"type": "object"}}]},
        "code": {"type": "string", "examples": ["project.not_found"]},
        "field": {"type": "string"},
        "template": {"type": "string"},
        "params": {"type": "object", "additionalProperties": {"type": "string"}},
    },
}


def document_errors(spec: dict[str, Any]) -> dict[str, Any]:
    """Déclare `ErrorBody` comme réponse de refus (« 4XX ») de chaque opération d'un OpenAPI."""
    spec.setdefault("components", {}).setdefault("schemas", {})["ErrorBody"] = ERROR_BODY
    ref = {"$ref": "#/components/schemas/ErrorBody"}
    for path in spec.get("paths", {}).values():
        for operation in path.values():
            if isinstance(operation, dict) and "responses" in operation:
                body = {"application/json": {"schema": ref}}
                operation["responses"].setdefault("4XX", {"description": "Refus", "content": body})
    return spec
