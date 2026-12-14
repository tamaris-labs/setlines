"""Sous une réponse de l'assistant, « Lu : » nomme les sources en français, jamais par le nom
interne d'un outil (`get_discussion`). L'interface traduit chaque outil de lecture par sa table
`toolLabels` (frontend/src/lib/assistant.ts) et masque un outil absent de la table : chaque outil
de lecture du serveur doit donc y figurer. Défaut vu au tournage de la vidéo DSI (#281)."""

import re
from pathlib import Path

import pytest

from app.ai.agent import REFERENTIEL_TOOL
from app.ai.tools import TOOLS

ROOT = Path(__file__).resolve().parents[2]
#: Lit un fichier de l'interface : joué aussi quand seul frontend/ change (avant-pr, CI rapide)
pytestmark = pytest.mark.lit_le_front


def frontend_labels() -> set[str]:
    text = (ROOT / "frontend" / "src" / "lib" / "assistant.ts").read_text(encoding="utf-8")
    # Exportée ou non (rangement des exports, 0.7.4) : la table est cherchée par son nom seul
    table = re.split(r"^(?:export )?const toolLabels\b", text, maxsplit=1, flags=re.M)[1]
    table = table.split("\n}\n", 1)[0]
    return set(re.findall(r"^  (\w+): tr\(", table, re.M))


def test_every_read_tool_has_a_label_on_screen():
    names = {n for n in TOOLS if not n.startswith("propose_")} | {REFERENTIEL_TOOL.name}
    missing = sorted(names - frontend_labels())
    assert missing == [], f"ajouter à toolLabels (assistant.ts) : {missing}"
