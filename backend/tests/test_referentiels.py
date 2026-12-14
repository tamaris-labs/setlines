"""Référentiels des experts (rc.14) : format vérifié, pour que la recherche trouve des passages
autonomes et que chaque fiche reste sourcée (app/ai/referentiels/README.md)."""

import re

import pytest

from app.ai import knowledge
from app.ai.experts import PUBLISHER

WITH_REFERENTIEL = [k for k, e in PUBLISHER.items() if e.referentiel]

FICHE = re.compile(r"^\d{2}-[a-z0-9-]+\.md$")


def fiches(key):
    return [p for p in sorted((knowledge.ROOT / key).glob("*.md")) if p.name != "sources.md"]


@pytest.mark.parametrize("key", WITH_REFERENTIEL)
def test_each_publisher_expert_has_a_sourced_referentiel(key):
    folder = knowledge.ROOT / key
    sources = (folder / "sources.md").read_text(encoding="utf-8")
    assert sources.startswith("# Sources")
    assert re.search(r"Fraîcheur : \d{4}-\d{2}", sources)
    assert re.search(r"^Relu : ", sources, re.M)
    numbers = set(re.findall(r"^\[(\d+)\]", sources, re.M))
    assert numbers, "sources.md sans source numérotée"

    minimum = 15 if PUBLISHER[key].first else 6
    assert len(fiches(key)) >= minimum
    for path in fiches(key):
        assert FICHE.match(path.name), path.name
        body = path.read_text(encoding="utf-8")
        assert body.startswith("# "), path.name
        assert "\n## " in body, f"{path.name} : pas de section"
        words = len(body.split())
        assert 80 <= words <= 600, f"{path.name} : {words} mots"
        last = body.strip().splitlines()[-1]
        assert last.startswith("Sources : "), f"{path.name} : dernière ligne"
        cited = set(re.findall(r"\[(\d+)\]", last))
        assert cited and cited <= numbers, f"{path.name} : source absente de sources.md"


@pytest.mark.parametrize("key", WITH_REFERENTIEL)
def test_referentiel_is_searchable(key):
    passages = knowledge.publisher_passages(key)
    assert passages and all(len(p.text) <= knowledge.MAX_PASSAGE + 2 for p in passages)
    first = fiches(key)[0].read_text(encoding="utf-8").splitlines()[0].lstrip("# ")
    assert knowledge.rank(first, list(passages), limit=3)


def test_referentiel_never_names_the_ai_vendor_nor_copies_long_quotes():
    for key in WITH_REFERENTIEL:
        for path in (knowledge.ROOT / key).glob("*.md"):
            body = path.read_text(encoding="utf-8")
            assert "Claude" not in body and "Anthropic" not in body, path
            for quote in re.findall(r"[«\"]([^»\"]+)[»\"]", body):
                assert len(quote.split()) < 15, f"{path} : citation trop longue"
