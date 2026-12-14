"""Registre des codes stables des refus de l'API (0.8.1) : `app/core/error_codes.py`.

    python3 scripts/codes_erreur.py

Chaque texte fixe d'un refus (`HTTPException(code, "texte")`, `invalid("texte")`…) reçoit un
code stable, tiré de sa traduction anglaise (`frontend/src/lib/locales/en-server.ts`) :
« Projet introuvable » → `project.not_found`, « Type de projet inconnu » →
`project_type.unknown`, sinon `<domaine>.<trois mots clés>`, **à relire et renommer à la main**
sur le modèle `<objet>.<situation>` avant de commiter (panel de la 0.8.1 : 310 codes tronqués
renommés avant la première publication). Le registre est **gelé** : une entrée
existante ne change jamais ; un texte reformulé se réécrit à la main dans le registre en gardant
son code, un texte nouveau s'ajoute au bout. `tests/test_codes_erreur.py` vérifie qu'aucun
texte fixe n'y manque.
"""

from __future__ import annotations

import ast
import json
import re
import sys
import unicodedata
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
APP = BACKEND / "app"
REGISTRY = APP / "core" / "error_codes.py"
LOCALES = BACKEND.parent / "frontend" / "src" / "lib" / "locales"

sys.path.append(str(Path(__file__).resolve().parent))

from textes_affiches import refusal_texts  # noqa: E402

STOP = {
    "a", "an", "the", "this", "that", "these", "those", "of", "to", "for", "in", "on", "is",
    "are", "be", "been", "it", "its", "your", "you", "by", "with", "and", "or", "at", "as",
    "from", "has", "have", "already", "can", "only", "there", "their", "his", "her", "who",
    "which", "than", "into", "any", "one", "s",
}  # fmt: skip
#: Familles reconnues sur le texte anglais : (motif, suffixe)
FAMILIES = [
    (re.compile(r"^(?P<what>.+?) not found$", re.I), "not_found"),
    (re.compile(r"^unknown (?P<what>.+)$", re.I), "unknown"),
]


def dictionary() -> dict[str, str]:
    out: dict[str, str] = {}
    for name in ("en.ts", "en-server.ts"):
        text = (LOCALES / name).read_text(encoding="utf-8")
        for k, v in re.findall(r'^  (".*?"): (".*"),$', text, re.M):
            out[json.loads(k)] = json.loads(v)
    return out


def words(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    plain = re.sub(r"[’']", "", plain)
    return re.findall(r"[a-z0-9]+", plain)


def slug(text: str, limit: int = 3) -> str:
    kept = [w for w in words(text) if w not in STOP]
    return "_".join(kept[:limit]) or "error"


def propose(text: str, english: str | None, domain: str) -> str:
    """Code proposé pour un texte : famille reconnue, sinon domaine et mots clés."""
    source = (english or text).strip().rstrip(".")
    for pattern, suffix in FAMILIES:
        match = pattern.match(source)
        if match and len(words(match["what"])) <= 4:
            return f"{slug(match['what'], 4)}.{suffix}"
    return f"{domain}.{slug(source)}"


def fixed_texts() -> dict[str, str]:
    """Texte fixe → domaine (dossier de `app/`) du premier fichier qui l'emploie."""
    out: dict[str, str] = {}
    trees = {f: ast.parse(f.read_text(encoding="utf-8")) for f in sorted(APP.rglob("*.py"))}
    # Constantes de tous les modules : une constante importée (`VENDOR_REFUSAL`) se résout
    # aussi ; un nom porté par deux textes différents ne se résout que dans son module
    everywhere: dict[str, str | None] = {}
    for tree in trees.values():
        for name, text in module_constants(tree).items():
            everywhere[name] = text if everywhere.get(name, text) == text else None
    shared = {k: v for k, v in everywhere.items() if v is not None}
    for f, tree in trees.items():
        domain = f.relative_to(APP).parts[0]
        constants = shared | module_constants(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "Refusal":
                continue  # un `Refusal` porte son propre code
            for text in refusal_texts(node) + constant_texts(node, constants):
                out.setdefault(text, domain)
    return out


def module_constants(tree: ast.Module) -> dict[str, str]:
    """Les chaînes nommées au niveau du module : `REFUSED = "Passkey refusée"`."""
    out: dict[str, str] = {}
    for node in tree.body:
        if (
            isinstance(node, ast.Assign | ast.AnnAssign)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    out[target.id] = node.value.value
    return out


def constant_texts(node: ast.AST, constants: dict[str, str]) -> list[str]:
    """Le texte d'un refus donné par une constante du module : `HTTPException(400, REFUSED)`."""
    if not isinstance(node, ast.Call):
        return []
    name = getattr(node.func, "id", getattr(node.func, "attr", ""))
    if name == "HTTPException":
        args = list(node.args[1:2]) + [k.value for k in node.keywords if k.arg == "detail"]
    elif name in ("forbidden", "conflict", "invalid"):
        args = list(node.args[:1]) + [k.value for k in node.keywords if k.arg == "message"]
    else:
        return []
    return [constants[a.id] for a in args if isinstance(a, ast.Name) and a.id in constants]


def load() -> dict[str, str]:
    if not REGISTRY.exists():
        return {}
    namespace: dict = {}
    exec(compile(REGISTRY.read_text(encoding="utf-8"), str(REGISTRY), "exec"), namespace)
    return dict(namespace["CODES"])


HEADER = '''# ruff: noqa: E501
"""Codes stables des refus de l'API (0.8.1) : texte fixe → code. Registre gelé.

Produit par `scripts/codes_erreur.py`, qui n'ajoute qu'au bout : un code publié ne change plus.
Un texte reformulé se corrige ici à la main, en gardant son code.
"""

CODES: dict[str, str] = {
'''


def write(codes: dict[str, str]) -> None:
    lines = [HEADER]
    for text, code in codes.items():
        lines.append(f"    {json.dumps(text, ensure_ascii=False)}: {json.dumps(code)},\n")
    lines.append("}\n")
    REGISTRY.write_text("".join(lines), encoding="utf-8", newline="\n")


DOC = BACKEND.parent / "docs" / "codes-erreur.md"


def write_doc(codes: dict[str, str]) -> None:
    """La liste publique des codes, rangée par code : `docs/codes-erreur.md`."""
    english = dictionary()
    out = [
        "# Codes d'erreur stables de l'API\n\n",
        "Produit par `backend/scripts/codes_erreur.py` depuis le registre gelé "
        "`backend/app/core/error_codes.py` (0.8.1). Tout refus de l'API répond "
        '`{"detail": "texte", "code": "…", "field": "…"}` : un client teste le `code`, '
        "qui ne change plus, plutôt que le texte, qui peut être reformulé. Un refus sans code "
        "propre porte celui de son statut (`not_found`, `forbidden`, `conflict`, `invalid`…) ; "
        "une saisie invalide, `validation.failed` ; une erreur du serveur, `server_error`.\n\n",
        "| Code | Texte (français) | Texte (anglais) |\n| --- | --- | --- |\n",
    ]
    for text, code in sorted(codes.items(), key=lambda kv: kv[1]):
        cells = [c.replace("|", "\\|") for c in (text, english.get(text, ""))]
        out.append(f"| `{code}` | {cells[0]} | {cells[1]} |\n")
    DOC.write_text("".join(out), encoding="utf-8", newline="\n")


def main() -> None:
    codes = load()
    english = dictionary()
    taken = set(codes.values())
    added = 0
    for text, domain in fixed_texts().items():
        if text in codes:
            continue
        code = base = propose(text, english.get(text), domain)
        n = 2
        while code in taken:
            code = f"{base}_{n}"
            n += 1
        codes[text] = code
        taken.add(code)
        added += 1
    write(codes)
    write_doc(codes)
    print(f"{len(codes)} textes, {len(set(codes.values()))} codes, {added} ajoutés")


if __name__ == "__main__":
    main()
