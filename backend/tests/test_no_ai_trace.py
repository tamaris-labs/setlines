"""Aucune trace du développement par IA (retour du 30 octobre), élargi en 0.4.0 (leçon de la 0.3).

L'interface a son test (`frontend/src/lib/no-ai-trace.test.ts`, dictionnaire anglais compris) ;
celui-ci couvre ce que le serveur affiche (Aide, textes traduits du serveur) et le site public.
Seul le paramétrage de l'assistant nomme le fournisseur : il n'est ni dans l'Aide ni sur le site.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
#: Lit un fichier de l'interface : joué aussi quand seul frontend/ change (avant-pr, CI rapide)
pytestmark = pytest.mark.lit_le_front

TRACE = re.compile(
    r"claude|anthropic|co-authored"
    r"|d[ée]velopp[ée]e?s? (avec|par) (une |l['’])?(ia\b|intelligence artificielle)"
    r"|(built|developed|generated|written) (with|by) (an? )?(ai\b|artificial intelligence)",
    re.I,
)


def _hits(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    return [f"{path.relative_to(ROOT)}: {m.group(0)}" for m in TRACE.finditer(text)]


def test_help_and_server_texts_carry_no_trace():
    files = [
        ROOT / "backend" / "app" / "collaboration" / "help.py",
        ROOT / "frontend" / "src" / "lib" / "locales" / "en-server.ts",
    ]
    assert [h for f in files for h in _hits(f)] == []


def _public_site() -> list[Path]:
    site = ROOT / "site"
    pages = [p for p in site.rglob("*") if p.suffix in {".html", ".js", ".json", ".xml", ".txt"}]
    # La page cachée des outils (supports de travail, liens privés) n'est pas le site public
    return [p for p in pages if "outils-" not in p.name and "assets" not in p.parts]


@pytest.mark.skipif(not (ROOT / "site").exists(), reason="site absent de ce paquet")
def test_public_site_carries_no_trace():
    pages = _public_site()
    assert pages, "aucune page du site trouvée"
    assert [h for p in pages for h in _hits(p)] == []
