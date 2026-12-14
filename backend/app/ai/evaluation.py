"""Questions de référence des experts (0.1.2) : mesurer leurs réponses au lieu de les supposer.

Chaque expert fourni a un fichier `evaluations/<clé>.json` : des questions de son métier, la fiche
de son référentiel qui doit être retrouvée, et les mots qu'une bonne réponse contient.

- Hors ligne, en CI (`tests/test_evaluations.py`) : la fiche attendue est bien jointe à la
  question (passages joints d'office), et les mots attendus figurent dans la fiche.
- Avec un fournisseur réel (`scripts/evaluer_experts.py`) : on pose les questions et on compte
  les mots attendus présents dans chaque réponse, pour comparer modèles et fournisseurs.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from app.ai import knowledge

ROOT = Path(__file__).parent / "evaluations"


@dataclass(frozen=True)
class Item:
    question: str
    fiche: str  # nom du fichier de la fiche, sans « .md »
    attendu: tuple[str, ...]


def items(key: str) -> list[Item]:
    path = ROOT / f"{key}.json"
    if not path.exists():
        return []
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [Item(r["question"], r["fiche"], tuple(r["attendu"])) for r in rows]


def fiche_path(key: str, item: Item) -> Path:
    return knowledge.ROOT / key / f"{item.fiche}.md"


def fiche_title(key: str, item: Item) -> str:
    path = fiche_path(key, item)
    return knowledge.title_of(path, path.read_text(encoding="utf-8"))


def retrieved(key: str, item: Item, limit: int) -> list[str]:
    """Fiches dont un passage est joint d'office à la question (même calcul que l'assistant)."""
    found = knowledge.rank(item.question, list(knowledge.publisher_passages(key)), limit)
    return [p.source for p in found]


def missing(answer: str, attendu: tuple[str, ...]) -> list[str]:
    """Mots attendus absents de la réponse, sans tenir compte des accents ni des majuscules."""
    text = _plain(answer)
    return [word for word in attendu if _plain(word) not in text]


def _plain(value: str) -> str:
    return knowledge.fold(value).replace("’", "'")
