"""Textes envoyés par le serveur et traduits par l'interface (lot PE, rc.20)."""

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))

from textes_affiches import textes  # noqa: E402

#: Lit un fichier de l'interface : joué aussi quand seul frontend/ change (avant-pr, CI rapide)
pytestmark = pytest.mark.lit_le_front


def dictionnaire(name: str) -> dict[str, str]:
    text = (ROOT / "frontend" / "src" / "lib" / "locales" / name).read_text(encoding="utf-8")
    return {
        json.loads(k): json.loads(v) for k, v in re.findall(r'^  (".*?"): (".*"),$', text, re.M)
    }


def test_every_displayed_server_text_has_its_english():
    en = dictionnaire("en-server.ts") | dictionnaire("en.ts")
    missing = sorted(t for t in textes() if t not in en)
    assert missing == [], "lancer backend/scripts/textes_affiches.py et traduire : " + repr(
        missing[:5]
    )
