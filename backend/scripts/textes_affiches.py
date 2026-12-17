"""Textes français que le serveur envoie à l'interface et qu'elle traduit (lot PE, rc.20).

    python3 scripts/textes_affiches.py [sortie.json]

Articles d'aide, premiers pas, et messages fixes des erreurs (`HTTPException(..., "texte")`, et
les refus communs de `app/core/refusals.py` : `invalid("texte")`, `not_found("Projet")`…,
et les erreurs de lecture d'un fichier d'import, `ReadError("texte")`).
L'interface les traduit par son dictionnaire `frontend/src/lib/locales/en-server.ts` ;
`tests/test_textes_affiches.py` vérifie qu'aucun n'y manque.
"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"


def textes() -> dict[str, str]:
    from app.collaboration.help import ARTICLES, STEPS

    out: dict[str, str] = {}
    for a in ARTICLES:
        out[a.title] = "help.py"
        out[a.body] = "help.py"
    for s in STEPS.values():
        out[s.title] = "help.py"
        out[s.body] = "help.py"
    from demo.seed import RECOMMENDED

    for text in RECOMMENDED.values():
        out[text] = "seed.py"
    # Registre des durées de conservation (Réglages › Données et RGPD) et modèles de conformité
    # proposés (Réglages › Conformité) : affichés tels quels (vérification de la 1.0.8, 1.0.9)
    from app.compliance.standards import STANDARDS
    from app.core.privacy_register import RETENTION

    for r in RETENTION:
        for text in (r.data, r.duration, r.basis):
            out[text] = "privacy_register.py"
    for st in STANDARDS:
        out[st.name] = "standards.py"
        out[st.summary] = "standards.py"
    for f in sorted(APP.rglob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            for text in refusal_texts(n):
                out.setdefault(text, f.name)
    return out


#: Refus communs (0.7.1, lot 4) : fonction → texte envoyé, à partir du premier argument
REFUSALS = {
    "forbidden": "{}",
    "conflict": "{}",
    "invalid": "{}",
    "not_found": "{} introuvable",
    # Fichier d'import illisible, montré tel quel (`app/budget/import_read.py`, 1.2.1)
    "ReadError": "{}",
}


def refusal_texts(n: ast.AST) -> list[str]:
    """Les textes fixes d'un refus : `HTTPException(code, "texte")` ou une fonction commune."""
    if not isinstance(n, ast.Call):
        return []
    name = getattr(n.func, "id", getattr(n.func, "attr", ""))
    if name == "Refusal":
        # Gabarit traduisible (0.8.1) : l'interface le traduit, puis y remet les valeurs
        args = list(n.args[2:3]) + [k.value for k in n.keywords if k.arg == "template"]
        template = "{}"
    elif name == "HTTPException":
        args = list(n.args[1:2]) + [k.value for k in n.keywords if k.arg == "detail"]
        template = "{}"
    elif name in REFUSALS:
        args = list(n.args[:1]) + [k.value for k in n.keywords if k.arg in ("message", "what")]
        template = REFUSALS[name]
    else:
        return []
    return [
        template.format(a.value)
        for a in args
        if isinstance(a, ast.Constant) and isinstance(a.value, str | int) and str(a.value).strip()
    ]


if __name__ == "__main__":
    sys.path.insert(0, str(APP.parent))
    data = textes()
    print(f"{len(data)} textes")
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(
            json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8"
        )
