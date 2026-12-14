"""Champs décrits dans le contrat de l'API (A3.2) : le schéma se précise, la réponse reste."""

from typing import Annotated, TypedDict

from pydantic import BaseModel

from app.core.described import WeatherName, one_of, shaped


class Row(TypedDict):
    id: str
    count: int


class Sample(BaseModel):
    weather: WeatherName | None
    kind: Annotated[str, one_of("a", "b")]
    rows: Annotated[list[dict], shaped(list[Row])]


def test_schema_announces_values_and_shape():
    props = Sample.model_json_schema(mode="serialization")["properties"]
    assert props["weather"]["anyOf"][0]["enum"] == ["calm", "swell", "rough"]
    assert props["kind"]["enum"] == ["a", "b"]
    item = props["rows"]["items"]
    assert "$ref" not in str(props)
    assert item["required"] == ["id", "count"]


def test_response_is_unchanged():
    """Ni validation ni filtrage de plus : une valeur imprévue et une clé en plus passent."""
    out = Sample(weather="fog", kind="z", rows=[{"id": "x", "extra": 1}]).model_dump(mode="json")
    assert out == {"weather": "fog", "kind": "z", "rows": [{"id": "x", "extra": 1}]}
