"""Outils du balayage des routes d'écriture (B-15, rc.26) : liste des routes lue dans le schéma
OpenAPI, corps de requête minimal construit à partir de ce schéma, chemins remplis."""

from __future__ import annotations

import re
import uuid
from datetime import date

from app.main import app

WRITE = ("post", "put", "patch", "delete")
PARAM = re.compile(r"\{(\w+)\}")


def session_route(path: str) -> bool:
    """Route de l'application, appelée avec la session : l'API publique /api/v1 n'accepte que
    les jetons et a ses propres tests par profil (test_rights_032.py)."""
    return path.startswith("/api/") and not path.startswith("/api/v1/")


def schema():
    return app.openapi()


def write_routes():
    """(méthode, chemin) de toutes les routes d'écriture de l'API."""
    for path, ops in schema()["paths"].items():
        if not session_route(path):
            continue
        for method in WRITE:
            if method in ops:
                yield method, path


def read_routes():
    """('get', chemin) des routes de lecture de l'API."""
    for path, ops in schema()["paths"].items():
        if session_route(path) and "get" in ops:
            yield "get", path


def fill(path: str, values: dict[str, str] | None = None) -> str:
    """Chemin concret : les paramètres connus, sinon une valeur valide pour le schéma de la route
    (identifiant inconnu, premier choix d'une liste fermée)."""
    values = dict(values or {})
    ops = schema()["paths"].get(path, {})
    components = schema().get("components", {}).get("schemas", {})
    for op in ops.values():
        for param in op.get("parameters", []) if isinstance(op, dict) else []:
            if param.get("in") == "path" and param["name"] not in values:
                value = example(param.get("schema", {}), components)
                if value not in (None, "x"):
                    values[param["name"]] = value

    def one(m: re.Match) -> str:
        name = m.group(1)
        if name in values:
            return str(values[name])
        return str(uuid.uuid4()) if name.endswith("_id") else "x"

    return PARAM.sub(one, path)


def _resolve(node: dict, components: dict) -> dict:
    while "$ref" in node:
        node = components[node["$ref"].rsplit("/", 1)[1]]
    return node


def example(node: dict, components: dict, depth: int = 0):
    """Valeur minimale et valide pour un schéma JSON (champs obligatoires seulement)."""
    node = _resolve(node, components)
    if depth > 6:
        return None
    if "default" in node and node["default"] is not None:
        return node["default"]
    if "const" in node:
        return node["const"]
    if "enum" in node:
        return node["enum"][0]
    for key in ("anyOf", "oneOf", "allOf"):
        if key in node:
            options = [o for o in node[key] if _resolve(o, components).get("type") != "null"]
            return example(options[0] if options else node[key][0], components, depth + 1)
    kind = node.get("type")
    fmt = node.get("format", "")
    if kind == "object" or "properties" in node:
        props = node.get("properties", {})
        return {
            k: example(v, components, depth + 1)
            for k, v in props.items()
            if k in node.get("required", [])
        }
    if kind == "array":
        n = node.get("minItems", 0)
        return [example(node.get("items", {}), components, depth + 1) for _ in range(n)]
    if kind == "string":
        if fmt == "uuid":
            return str(uuid.uuid4())
        if fmt == "date":
            return date.today().isoformat()
        if fmt == "date-time":
            return f"{date.today().isoformat()}T09:00:00Z"
        if fmt == "email":
            return "personne@exemple.fr"
        if fmt in ("uri", "url"):
            return "https://exemple.fr"
        return _matching(node)
    if kind == "integer":
        return max(1, node.get("minimum", 1))
    if kind == "number":
        return max(1, node.get("minimum", 1))
    if kind == "boolean":
        return False
    return None


def _matching(node: dict) -> str:
    """Chaîne qui respecte le motif et la longueur minimale du schéma."""
    size = max(1, node.get("minLength", 1))
    pattern = node.get("pattern")
    if not pattern:
        return "x" * size
    candidates = ["x" * size, "personne@exemple.fr", "https://exemple.fr", "#336699"]
    choice = re.fullmatch(r"\^\(?([\w|-]+)\)?\$", pattern)
    if choice:
        candidates.insert(0, choice.group(1).split("|")[0])
    for candidate in candidates:
        if re.search(pattern, candidate):
            return candidate
    return "x" * size


#: Corps que le schéma ne suffit pas à décrire (validation croisée de champs)
BODIES = {
    ("post", "/api/projects/{project_id}/crew"): lambda: {
        "role": "reader",
        "user_id": str(uuid.uuid4()),
    },
    # Notation d'un projet (0.5.2) : un dictionnaire critère → note, que le schéma ne décrit pas
    ("post", "/api/projects/{project_id}/scores"): lambda: {"scores": {str(uuid.uuid4()): 3}},
    # Tâche (1.2.0) : début et échéance facultatifs chacun, l'un des deux demandé ; le schéma
    # seul donnerait un corps sans date, refusé avant la lecture des droits
    ("post", "/api/projects/{project_id}/tasks"): lambda: {
        "name": "Balayage",
        "start_date": "2027-01-04",
    },
}

#: Dépôt de fichier (multipart) : un petit fichier texte
FILE = object()


def body_for(method: str, path: str):
    """Corps minimal de la route : JSON, FILE pour un dépôt, None sans corps."""
    if (method, path) in BODIES:
        return BODIES[(method, path)]()
    op = schema()["paths"][path][method]
    content = (op.get("requestBody") or {}).get("content", {})
    if "multipart/form-data" in content:
        return FILE
    if "application/json" not in content:
        return None
    components = schema().get("components", {}).get("schemas", {})
    return example(content["application/json"]["schema"], components)


def call(client, method: str, url: str, body):
    if body is None:
        return client.request(method.upper(), url)
    if body is FILE:
        files = {"file": ("note.txt", b"balayage", "text/plain")}
        return client.request(method.upper(), url, files=files)
    return client.request(method.upper(), url, json=body)
