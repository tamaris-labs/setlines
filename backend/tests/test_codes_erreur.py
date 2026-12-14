"""Codes stables des refus de l'API (0.8.1) : registre complet, gelé, rendu dans chaque refus."""

import re
import sys
import uuid
from pathlib import Path

from fastapi import HTTPException

from app.core import refusals
from app.core.error_codes import CODES
from app.core.refusals import Refusal, body_of, code_of, invalid, not_found, too_large

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
#: `<objet>.<situation>`, trois mots au plus après le point, sans pièce numérotée (panel de la
#: 0.8.1 : un code publié ne change plus, il doit se lire)
CODE = re.compile(r"^[a-z][a-z0-9_]*\.[a-z0-9]+(_[a-z0-9]+){0,2}$")


def _fixed_texts() -> dict[str, str]:
    sys.path.append(str(SCRIPTS))
    from codes_erreur import fixed_texts

    return fixed_texts()


def test_every_fixed_refusal_text_has_a_stable_code():
    missing = sorted(t for t in _fixed_texts() if t not in CODES)
    assert missing == [], "lancer backend/scripts/codes_erreur.py : " + repr(missing[:5])


def _refusal_codes() -> list[str]:
    """Les codes posés à la main dans les `Refusal(statut, "code", …)` de `app/`."""
    import ast

    out = []
    for f in (Path(__file__).resolve().parents[1] / "app").rglob("*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and getattr(node.func, "id", "") == "Refusal"
                and len(node.args) > 1
                and isinstance(node.args[1], ast.Constant)
            ):
                out.append(node.args[1].value)
    return out


def test_codes_are_unique_and_well_formed():
    codes = list(CODES.values())
    assert len(codes) == len(set(codes))
    wrong = [c for c in codes + _refusal_codes() if not CODE.match(c) or re.search(r"_\d+$", c)]
    assert wrong == []
    # Les codes des `Refusal` ne reprennent pas un code du registre : une situation, un code
    assert set(_refusal_codes()) & set(codes) == set()


def test_families_read_from_the_suffix():
    """« Introuvable » finit en `.not_found`, « inconnu » en `.unknown` (panel de la 0.8.1)."""
    wrong = [
        (text, code)
        for text, code in CODES.items()
        if ("introuvable" in text.lower() and not code.endswith("not_found"))
        or (re.search(r"\binconnue?s?\b", text.lower()) and not code.endswith("unknown"))
    ]
    assert wrong == []


def test_code_comes_from_the_refusal_then_the_registry_then_the_status():
    assert code_of(not_found("Projet")) == "project.not_found"
    assert code_of(not_found("Projet", code="own.code")) == "own.code"
    assert code_of(HTTPException(404, f"Objet {uuid.uuid4()}")) == "not_found"
    assert code_of(HTTPException(409, "")) == "conflict"
    assert code_of(HTTPException(500, "x")) == "server_error"
    assert code_of(HTTPException(404, "Not Found")) == "route.not_found"


def test_body_keeps_detail_and_adds_code_field_template():
    assert body_of(invalid("Personne inconnue", field="user_id")) == {
        "detail": "Personne inconnue",
        "code": "person.unknown",
        "field": "user_id",
    }
    big = body_of(too_large(25))
    assert big == {
        "detail": "Fichier trop lourd : 25 Mo au plus",
        "code": "file.too_large",
        "template": "Fichier trop lourd : {limit} Mo au plus",
        "params": {"limit": "25"},
    }
    named = Refusal(409, "project.attached", "« {name} » est déjà rattaché", {"name": "A"})
    assert named.detail == "« A » est déjà rattaché" and named.status_code == 409


def test_listeners_hear_each_refusal():
    heard: list[tuple[int, str]] = []
    refusals.on_refusal(lambda status, code: heard.append((status, code)))
    try:
        body_of(not_found("Projet"))
    finally:
        refusals._listeners.pop()
    assert heard == [(404, "project.not_found")]


def test_api_refusals_carry_their_code(client):
    gone = client.get(f"/api/projects/{uuid.uuid4()}")
    assert gone.status_code == 404
    assert gone.json() == {"detail": "Projet introuvable", "code": "project.not_found"}
    route = client.get("/api/nulle-part")
    assert route.status_code == 404 and route.json()["code"] == "route.not_found"
    # Validation de FastAPI : la liste reste, avec un code et le premier champ fautif
    out = client.post("/api/projects", json={"name": "Sans date"})
    assert out.status_code == 422
    body = out.json()
    assert isinstance(body["detail"], list) and body["code"] == "validation.failed"
    assert body["field"]


def test_public_api_describes_the_error_body():
    """L'OpenAPI de la v1 déclare le corps des refus, avec son code stable (panel de la 0.8.1)."""
    from app.publicapi.v1 import spec

    out = spec()
    assert out["components"]["schemas"]["ErrorBody"]["required"] == ["detail", "code"]
    operations = [op for path in out["paths"].values() for op in path.values()]
    assert operations and all("4XX" in op["responses"] for op in operations)


def test_error_code_list_is_published():
    """`docs/codes-erreur.md`, tirée du registre, liste chaque code (relancer codes_erreur.py)."""
    page = (Path(__file__).resolve().parents[2] / "docs" / "codes-erreur.md").read_text(
        encoding="utf-8"
    )
    assert [c for c in CODES.values() if f"`{c}`" not in page] == []
