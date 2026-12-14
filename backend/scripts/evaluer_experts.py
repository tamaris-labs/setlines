"""Pose les questions de référence des experts à un vrai fournisseur et mesure les réponses.

Chaque question part comme dans l'application : consignes de l'expert, passages du référentiel
joints d'office, question. On compte les mots attendus présents dans la réponse. Le rapport sert
à comparer les modèles et les fournisseurs (un modèle moins cher suffit-il pour tel expert ?) et
à repérer les fiches à enrichir. Aucune donnée d'organisation n'est envoyée : seulement les
questions et les fiches de l'éditeur.

Variables d'environnement (la clé n'est jamais affichée) :
  SETLINE_EVAL_PROVIDER  anthropic (par défaut) ou openai (toute API compatible : Mistral, Albert…)
  SETLINE_EVAL_KEY       clé du fournisseur
  SETLINE_EVAL_MODEL     modèle ; par défaut, le modèle conseillé de chaque expert (Anthropic)
  SETLINE_EVAL_URL       adresse de l'API compatible OpenAI

Usage : python scripts/evaluer_experts.py [expert …] > rapport.md
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai import evaluation, knowledge  # noqa: E402
from app.ai.agent import PREFETCH, wrap  # noqa: E402
from app.ai.experts import PUBLISHER, ResolvedExpert, fixed_prompt  # noqa: E402
from app.ai.providers import (  # noqa: E402
    DEFAULT_MODELS,
    AnthropicProvider,
    OpenAICompatibleProvider,
    ProviderError,
)


def provider_for(key: str):
    kind = os.environ.get("SETLINE_EVAL_PROVIDER", "anthropic")
    secret = os.environ.get("SETLINE_EVAL_KEY")
    model = os.environ.get("SETLINE_EVAL_MODEL")
    if kind == "openai":
        url = os.environ["SETLINE_EVAL_URL"]
        return OpenAICompatibleProvider(url, model or DEFAULT_MODELS["openai"], secret)
    if not secret:
        sys.exit("SETLINE_EVAL_KEY manque")
    return AnthropicProvider(
        secret, model or PUBLISHER[key].advised_model or DEFAULT_MODELS["anthropic"]
    )


def system_for(key: str) -> str:
    e = PUBLISHER[key]
    expert = ResolvedExpert(
        ref=e.key,
        name=e.name,
        publisher_key=e.key,
        lines=e.lines,
        org_instructions="",
        tools=None,
        token_cap=e.token_cap,
    )
    return fixed_prompt(expert)


def ask(provider, system: str, key: str, item: evaluation.Item):
    passages = knowledge.rank(item.question, list(knowledge.publisher_passages(key)), PREFETCH)
    content = item.question
    if passages:
        content += "\n\n" + wrap("referentiel", "\n\n".join(p.render() for p in passages))
    messages = [{"role": "user", "content": [{"type": "text", "text": content}]}]
    return provider.complete(system, messages, [])


def main(keys: list[str]) -> None:
    keys = keys or [k for k in PUBLISHER if evaluation.items(k)]
    print("# Questions de référence des experts\n")
    print("| Expert | Modèle | Mots attendus trouvés | Jetons (entrée / sortie) |")
    print("| --- | --- | --- | --- |")
    details: list[str] = []
    for key in keys:
        provider = provider_for(key)
        system = system_for(key)
        found = total = tokens_in = tokens_out = 0
        details.append(f"\n## {PUBLISHER[key].name}\n")
        for item in evaluation.items(key):
            try:
                reply = ask(provider, system, key, item)
            except ProviderError as error:
                details.append(f"- {item.question} : échec ({error})")
                total += len(item.attendu)
                continue
            absent = evaluation.missing(reply.text, item.attendu)
            found += len(item.attendu) - len(absent)
            total += len(item.attendu)
            tokens_in += reply.usage.input
            tokens_out += reply.usage.output
            mark = "ok" if not absent else "manque : " + ", ".join(absent)
            details.append(f"- {item.question} : {mark}")
        rate = f"{found}/{total} ({100 * found // max(total, 1)} %)"
        print(f"| {PUBLISHER[key].name} | {provider.model} | {rate} | {tokens_in} / {tokens_out} |")
    print("\n".join(details))


if __name__ == "__main__":
    main(sys.argv[1:])
