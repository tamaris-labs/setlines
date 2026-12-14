"""Garde du marqueur `lit_le_front` (0.7.4).

Un test du serveur qui lit un fichier de l'interface casse quand seul `frontend/` change ; or la
CI lourde saute le serveur dans ce cas. Ces tests portent donc le marqueur `lit_le_front`, joué
par `avant-pr.sh` et la CI rapide dès que l'interface change (publication de la 0.7.4 : un export
retiré au front avait cassé `test_ai_tool_labels`, vu seulement par la CI complète de `main`).
"""

import ast
from pathlib import Path

TESTS = Path(__file__).resolve().parent


def docstrings(tree: ast.AST) -> set[int]:
    """Les docstrings citent le front sans le lire : elles ne comptent pas."""
    out: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                out.add(id(first.value))
    return out


def reads_frontend(path: Path) -> bool:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    skip = docstrings(tree)
    return any(
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in skip
        and (node.value == "frontend" or node.value.startswith(("frontend/", "../frontend")))
        for node in ast.walk(tree)
    )


def test_every_test_reading_the_frontend_carries_the_marker():
    unmarked = sorted(
        str(path.relative_to(TESTS))
        for path in TESTS.rglob("test_*.py")
        if path != Path(__file__).resolve()
        and reads_frontend(path)
        and "mark.lit_le_front" not in path.read_text(encoding="utf-8")
    )
    assert not unmarked, f"chemin sous frontend/ sans le marqueur lit_le_front : {unmarked}"
