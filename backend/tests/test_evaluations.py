"""Questions de référence des experts (0.1.2) : contrôle hors ligne, sans fournisseur."""

import pytest

from app.ai import evaluation
from app.ai.agent import PREFETCH
from app.ai.experts import PUBLISHER

WITH_REFERENTIEL = [k for k, e in PUBLISHER.items() if getattr(e, "referentiel", True)]


@pytest.mark.parametrize("key", WITH_REFERENTIEL)
def test_each_expert_has_reference_questions_grounded_in_its_fiches(key):
    rows = evaluation.items(key)
    assert len(rows) >= (8 if PUBLISHER[key].first else 5), key
    for item in rows:
        path = evaluation.fiche_path(key, item)
        assert path.exists(), f"{key} : fiche {item.fiche} absente"
        assert len(item.attendu) >= 2, item.question
        # Ce qu'on attend d'une bonne réponse figure dans la fiche : jamais une attente inventée
        absent = evaluation.missing(path.read_text(encoding="utf-8"), item.attendu)
        assert not absent, f"{key} / {item.fiche} : {absent}"


@pytest.mark.parametrize("key", WITH_REFERENTIEL)
def test_the_expected_fiche_is_joined_to_the_question(key):
    misses = [
        item.question
        for item in evaluation.items(key)
        if evaluation.fiche_title(key, item) not in evaluation.retrieved(key, item, PREFETCH)
    ]
    assert not misses, f"{key} : fiche attendue non jointe pour {misses}"


def test_answer_check_ignores_accents_and_case():
    assert evaluation.missing("Le Comité d’arbitrage tranche", ("comite", "d'arbitrage")) == []
    assert evaluation.missing("Rien à voir", ("CAPEX", "OPEX")) == ["CAPEX", "OPEX"]


def test_script_reports_found_words_without_a_real_provider(monkeypatch, capsys):
    import importlib.util
    from pathlib import Path

    from app.ai.providers import Reply, Usage

    spec = importlib.util.spec_from_file_location(
        "evaluer_experts", Path(__file__).parents[1] / "scripts" / "evaluer_experts.py"
    )
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)

    class Fake:
        model = "modele-essai"

        def __init__(self):
            self.sent = []

        def complete(self, system, messages, tools):
            self.sent.append((system, messages))
            text = "Le SPI et le CPI mesurent les délais et les coûts : chemin critique, marge."
            return Reply([{"type": "text", "text": text}], "end", Usage(input=10, output=5))

    fake = Fake()
    monkeypatch.setattr(script, "provider_for", lambda key: fake)
    script.main(["chef-de-projet"])
    out = capsys.readouterr().out
    assert "| Chef de projet | modele-essai |" in out and "SPI" in out
    system, messages = fake.sent[0]
    assert "Expert : Chef de projet" in system
    assert 'source="referentiel"' in messages[0]["content"][0]["text"]
