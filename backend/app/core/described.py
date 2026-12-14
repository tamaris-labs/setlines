"""Réponses décrites précisément dans le contrat de l'API (A3.2), sans changer ce que le serveur
renvoie.

Un champ resté en `str` ou en `dict` côté Python est annoncé dans le schéma OpenAPI avec ses
valeurs possibles ou sa forme : l'interface vérifie ses types contre ce schéma
(`frontend/src/api/contrat.ts`). Rien n'est validé de plus à l'exécution : une valeur imprévue
passe comme avant. La forme décrite suit le code qui construit la réponse ; la changer avec lui.
"""

from __future__ import annotations

from enum import Enum
from typing import Annotated, Any, TypedDict

from pydantic import TypeAdapter, WithJsonSchema

from app.models import Weather


def one_of(*values: str | type[Enum]) -> WithJsonSchema:
    """Un texte parmi ces valeurs (ou celles d'une énumération)."""
    choix: list[str] = []
    for v in values:
        choix += [e.value for e in v] if isinstance(v, type) else [v]
    return WithJsonSchema({"type": "string", "enum": choix})


def shaped(tp: Any) -> WithJsonSchema:
    """La forme de `tp` (un TypedDict, une liste de TypedDict…) pour un champ resté en dict."""
    schema = TypeAdapter(tp).json_schema(mode="serialization")
    defs = schema.pop("$defs", {})

    def inline(x: Any) -> Any:
        if isinstance(x, dict):
            ref = x.get("$ref", "")
            if ref.startswith("#/$defs/"):
                return inline(defs[ref.removeprefix("#/$defs/")])
            return {k: inline(v) for k, v in x.items()}
        if isinstance(x, list):
            return [inline(v) for v in x]
        return x

    return WithJsonSchema(inline(schema))


#: Météo en état de la mer, en texte : calm, swell, rough
WeatherName = Annotated[str, one_of(Weather)]


class WeatherCount(TypedDict):
    """Un nombre par météo, les trois toujours présentes."""

    calm: int
    swell: int
    rough: int
