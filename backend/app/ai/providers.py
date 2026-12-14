"""Fournisseurs d'IA (lot L10) : un format de messages commun, trois branchements.

- « anthropic » : API Messages d'Anthropic (Claude), outils natifs ;
- « openai » : toute API compatible OpenAI (chat/completions avec outils) : OpenAI, Mistral,
  Albert, ou un modèle local servi par Ollama, vLLM… en auto-hébergement ;
- « none » : pas d'IA ; l'application reste complète (visite guidée, aide, calculs).

Format commun d'un message : {"role": "user" | "assistant", "content": [bloc, …]} où un bloc est
{"type": "text", "text"} | {"type": "tool_use", "id", "name", "input"} |
{"type": "tool_result", "tool_use_id", "content"}.

Appels (1.0.4) : par le client sortant commun (`core/outbound.post`) : une seule résolution, pas
de redirection, délai total (`ai_timeout`), coupe-circuit par hôte. Réponse en flux (1.0.6, E4 de
l'audit 1.0.5) : un fournisseur muet est coupé après `ai_first_response` secondes de silence, sans
couper une longue réponse qui arrive ; un serveur qui ignore le flux répond comme avant, et un
serveur qui le refuse (400, 422) est rappelé sans flux. L'adresse réglée par une
organisation suit la règle du réseau interne de l'installation ; celle de l'opérateur peut
viser le réseau interne (modèle local), jamais une adresse réservée.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field, is_dataclass, replace
from typing import Protocol

import httpx

from app.ai import limits
from app.core import outbound
from app.core.config import Settings, get_settings

#: Transport des appels ; remplacé par des réponses enregistrées dans les tests
TRANSPORT: httpx.BaseTransport | None = None
#: Réponse lue au plus (une réponse tient en quelques dizaines de Ko)
MAX_BYTES = 4_000_000

ANTHROPIC_URL = "https://api.anthropic.com"
ANTHROPIC_VERSION = "2023-06-01"
DEFAULT_MODELS = {"anthropic": "claude-sonnet-5-5", "openai": "gpt-4o-mini"}
#: Modèles suggérés dans le paramétrage d'un expert (rc.17) ; on peut en saisir un autre
MODEL_CHOICES = {
    "anthropic": ("claude-fable-5-1", "claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"),
    "openai": (),
}
#: Outil de recherche web exécuté chez Anthropic (rc.14) : aucune sortie réseau pour Setlines
WEB_SEARCH_TOOL = {"type": "web_search_20250305", "name": "web_search", "max_uses": 3}


class System(str):
    """Consignes système : une chaîne, plus son découpage en parties fixe et variable.

    La partie fixe (socle commun, consignes de l'expert) ne contient aucune donnée de la personne
    ni de son organisation hors de leurs consignes : Anthropic peut la garder en cache, ce qui
    réduit le coût des questions suivantes. Les autres fournisseurs reçoivent la chaîne entière.
    """

    parts: tuple[tuple[str, bool], ...]

    def __new__(cls, parts: list[tuple[str, bool]]):
        kept = tuple((text, cache) for text, cache in parts if text)
        obj = super().__new__(cls, "\n\n".join(text for text, _ in kept))
        obj.parts = kept
        return obj


def anthropic_system(system: str) -> str | list[dict]:
    """Blocs d'Anthropic : la dernière partie fixe porte la marque de mise en cache."""
    parts = getattr(system, "parts", None)
    if not parts or not any(cache for _, cache in parts):
        return str(system)
    last = max(i for i, (_, cache) in enumerate(parts) if cache)
    blocks = []
    for i, (text, _) in enumerate(parts):
        block: dict = {"type": "text", "text": text}
        if i == last:
            block["cache_control"] = {"type": "ephemeral"}
        blocks.append(block)
    return blocks


@dataclass
class Usage:
    """Jetons consommés par un appel (zéro si le fournisseur ne les donne pas)."""

    input: int = 0
    output: int = 0
    cached: int = 0
    web_searches: int = 0

    def add(self, other: Usage) -> None:
        self.input += other.input
        self.output += other.output
        self.cached += other.cached
        self.web_searches += other.web_searches

    @property
    def total(self) -> int:
        return self.input + self.output


class ProviderError(Exception):
    """Le fournisseur n'a pas répondu ou a refusé : message lisible pour l'utilisateur."""


@dataclass
class Reply:
    blocks: list[dict] = field(default_factory=list)
    #: "tool_use" quand le modèle attend le résultat d'outils, "truncated" quand la réponse
    #: s'arrête à la limite de longueur, "end" sinon
    stop: str = "end"
    usage: Usage = field(default_factory=Usage)
    #: Sources web citées par la réponse (titre, adresse), recherche web seulement
    citations: list[tuple[str, str]] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(b["text"] for b in self.blocks if b["type"] == "text").strip()

    @property
    def tool_calls(self) -> list[dict]:
        return [b for b in self.blocks if b["type"] == "tool_use"]


class Provider(Protocol):
    name: str

    def complete(self, system: str, messages: list[dict], tools: list[dict]) -> Reply: ...


def with_model(provider: Provider, model: str | None) -> Provider:
    """Le même fournisseur, sur le modèle choisi pour un expert (rc.17)."""
    if not model or not is_dataclass(provider) or not hasattr(provider, "model"):
        return provider
    return replace(provider, model=model)


@dataclass
class AnthropicProvider:
    api_key: str
    model: str = DEFAULT_MODELS["anthropic"]
    base_url: str = ANTHROPIC_URL
    timeout: float = 60.0
    max_tokens: int = 4096  # une synthèse ou un audit tient rarement en 2 048 jetons
    name: str = "anthropic"
    settings: Settings | None = None
    #: Adresse réglée par l'opérateur (True) ou par une organisation (False)
    operator: bool = True

    def complete(self, system: str, messages: list[dict], tools: list[dict]) -> Reply:
        body = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": anthropic_system(system),
            "messages": messages,
            "stream": True,
        }
        if tools:
            body["tools"] = tools
        data = _post(
            self,
            f"{self.base_url.rstrip('/')}/v1/messages",
            {
                "x-api-key": self.api_key,
                "anthropic-version": ANTHROPIC_VERSION,
                "content-type": "application/json",
            },
            body,
            anthropic_events,
        )
        blocks = []
        citations: list[tuple[str, str]] = []
        for b in data.get("content", []):
            if b.get("type") == "text":
                blocks.append({"type": "text", "text": b.get("text", "")})
                for c in b.get("citations") or []:
                    if c.get("url") and c["url"] not in {url for _, url in citations}:
                        citations.append((c.get("title") or c["url"], c["url"]))
            elif b.get("type") == "tool_use":
                blocks.append(
                    {"type": "tool_use", "id": b["id"], "name": b["name"], "input": b.get("input")}
                )
        raw = data.get("usage") or {}
        usage = Usage(
            input=int(raw.get("input_tokens") or 0)
            + int(raw.get("cache_creation_input_tokens") or 0)
            + int(raw.get("cache_read_input_tokens") or 0),
            output=int(raw.get("output_tokens") or 0),
            cached=int(raw.get("cache_read_input_tokens") or 0),
            web_searches=int((raw.get("server_tool_use") or {}).get("web_search_requests") or 0),
        )
        reason = str(data.get("stop_reason") or "")
        stop = {"tool_use": "tool_use", "max_tokens": "truncated"}.get(reason, "end")
        return Reply(blocks, stop, usage, citations)


@dataclass
class OpenAICompatibleProvider:
    """API compatible OpenAI : fournisseur en ligne ou modèle local (Ollama, vLLM…)."""

    base_url: str
    model: str
    api_key: str | None = None
    timeout: float = 60.0
    max_tokens: int = 4096  # une synthèse ou un audit tient rarement en 2 048 jetons
    name: str = "openai"
    settings: Settings | None = None
    operator: bool = True

    def complete(self, system: str, messages: list[dict], tools: list[dict]) -> Reply:
        body = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": to_openai(system, messages),
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t["description"],
                        "parameters": t["input_schema"],
                    },
                }
                for t in tools
            ]
        headers = {"content-type": "application/json"}
        if self.api_key:
            headers["authorization"] = f"Bearer {self.api_key}"
        url = f"{self.base_url.rstrip('/')}/chat/completions"
        data = _post(self, url, headers, body, openai_events)
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        blocks = []
        if message.get("content"):
            blocks.append({"type": "text", "text": message["content"]})
        for call in message.get("tool_calls") or []:
            fn = call.get("function") or {}
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            blocks.append(
                {"type": "tool_use", "id": call.get("id"), "name": fn.get("name"), "input": args}
            )
        stop = "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end"
        if stop == "end" and choice.get("finish_reason") == "length":
            stop = "truncated"
        raw = data.get("usage") or {}
        usage = Usage(
            input=int(raw.get("prompt_tokens") or 0),
            output=int(raw.get("completion_tokens") or 0),
            cached=int((raw.get("prompt_tokens_details") or {}).get("cached_tokens") or 0),
        )
        return Reply(blocks, stop, usage)


def to_openai(system: str, messages: list[dict]) -> list[dict]:
    """Format commun → messages OpenAI (outils en « tool_calls » et messages « tool »)."""
    out: list[dict] = [{"role": "system", "content": str(system)}]
    for m in messages:
        texts = [b["text"] for b in m["content"] if b["type"] == "text"]
        calls = [b for b in m["content"] if b["type"] == "tool_use"]
        results = [b for b in m["content"] if b["type"] == "tool_result"]
        if m["role"] == "assistant":
            entry: dict = {"role": "assistant", "content": "\n".join(texts) or None}
            if calls:
                entry["tool_calls"] = [
                    {
                        "id": c["id"],
                        "type": "function",
                        "function": {"name": c["name"], "arguments": json.dumps(c["input"])},
                    }
                    for c in calls
                ]
            out.append(entry)
        else:
            for r in results:
                out.append(
                    {"role": "tool", "tool_call_id": r["tool_use_id"], "content": r["content"]}
                )
            if texts:
                out.append({"role": "user", "content": "\n".join(texts)})
    return out


def _post(
    provider, url: str, headers: dict[str, str], body: dict, assemble: Callable[[list], dict]
) -> dict:
    """Envoi au fournisseur par le client sortant commun ; erreurs rendues lisibles. Réponse en
    flux (événements) remise en une réponse entière par `assemble` ; JSON entier lu tel quel."""
    settings = provider.settings or get_settings()

    def send(payload: dict, idle: float | None) -> outbound.Fetched:
        return outbound.post(
            settings,
            url,
            json.dumps(payload).encode(),
            headers=headers,
            allow_private=True,
            operator=provider.operator,
            timeout=provider.timeout,
            max_bytes=MAX_BYTES,
            transport=TRANSPORT,
            idle=idle,
        )

    try:
        with limits.call_slot(settings.ai_concurrency):
            fetched = send(body, settings.ai_first_response if body.get("stream") else None)
            if fetched.status in (400, 422) and "stream_options" in body:
                # Serveur compatible OpenAI qui refuse le flux (ou ses options) : même question
                # sans flux ; Anthropic accepte toujours le flux, son 400 est une vraie erreur
                # Sans flux, rien n'arrive avant la réponse entière : seul le délai total compte
                plain = {k: v for k, v in body.items() if k not in ("stream", "stream_options")}
                fetched = send(plain, None)
    except limits.Busy as error:
        raise ProviderError(
            "L'assistant est très sollicité en ce moment : réessayez dans un instant"
        ) from error
    except outbound.Forbidden as error:
        raise ProviderError(f"Adresse du fournisseur d'IA refusée : {error}") from error
    except outbound.Unavailable as error:
        raise ProviderError(
            f"Le fournisseur d'IA ne répond plus : nouvel essai possible dans {error.wait} s"
        ) from error
    except httpx.HTTPError as error:
        name = error.__class__.__name__
        raise ProviderError(f"Le fournisseur d'IA ne répond pas ({name})") from error
    if fetched.status >= 400:
        raise ProviderError(_explain(fetched.status))
    try:
        events = sse_events(fetched.body)
        return assemble(events) if events is not None else json.loads(fetched.body)
    except (ValueError, KeyError, TypeError, IndexError) as error:
        raise ProviderError("Réponse du fournisseur d'IA illisible") from error


def sse_events(raw: bytes) -> list[dict] | None:
    """Les événements d'une réponse en flux (`data: {…}` par ligne) ; None pour un JSON entier."""
    text = raw.decode("utf-8")
    if not text.lstrip().startswith(("event:", "data:", ":")):
        return None
    events = []
    for line in text.splitlines():
        if line.startswith("data:"):
            data = line[5:].strip()
            if data and data != "[DONE]":
                events.append(json.loads(data))
    return events


def anthropic_events(events: list[dict]) -> dict:
    """Flux de l'API Messages → la réponse entière (contenu, raison d'arrêt, consommation)."""
    message: dict = {"content": [], "usage": {}}
    partial: dict[int, str] = {}
    for event in events:
        kind = event.get("type")
        if kind == "error":
            raise ValueError((event.get("error") or {}).get("message") or "erreur du fournisseur")
        if kind == "message_start":
            start = event.get("message") or {}
            message["usage"].update(start.get("usage") or {})
        elif kind == "content_block_start":
            block = dict(event.get("content_block") or {})
            index = int(event.get("index", len(message["content"])))
            while len(message["content"]) <= index:
                message["content"].append({})
            message["content"][index] = block
        elif kind == "content_block_delta":
            index = int(event["index"])
            block, delta = message["content"][index], event.get("delta") or {}
            if delta.get("type") == "text_delta":
                block["text"] = block.get("text", "") + delta.get("text", "")
            elif delta.get("type") == "input_json_delta":
                partial[index] = partial.get(index, "") + delta.get("partial_json", "")
            elif delta.get("type") == "citations_delta":
                block.setdefault("citations", []).append(delta.get("citation") or {})
        elif kind == "content_block_stop":
            index = int(event["index"])
            if index in partial:
                text = partial.pop(index)
                message["content"][index]["input"] = json.loads(text) if text else {}
        elif kind == "message_delta":
            message["stop_reason"] = (event.get("delta") or {}).get("stop_reason")
            message["usage"].update(event.get("usage") or {})
        elif kind == "message_stop":
            message["complete"] = True
    if not message.pop("complete", False):
        # Flux coupé avant sa fin : une réponse tronquée ne passe pas pour entière
        raise ValueError("réponse interrompue")
    return message


def openai_events(events: list[dict]) -> dict:
    """Flux de chat/completions → la réponse entière (message, outils, consommation)."""
    content: list[str] = []
    calls: dict[int, dict] = {}
    finish = None
    usage: dict = {}
    for chunk in events:
        if chunk.get("error"):
            raise ValueError(str(chunk["error"]))
        usage = chunk.get("usage") or usage
        for choice in chunk.get("choices") or []:
            delta = choice.get("delta") or {}
            if delta.get("content"):
                content.append(delta["content"])
            for call in delta.get("tool_calls") or []:
                # Sans index, un morceau sans nouvel id continue le dernier appel ouvert
                fresh = call.get("id") and all(c["id"] != call["id"] for c in calls.values())
                last = max(calls) if calls else -1
                default = last + 1 if fresh or not calls else last
                slot = calls.setdefault(
                    int(call.get("index", default)),
                    {"id": None, "type": "function", "function": {"name": "", "arguments": ""}},
                )
                slot["id"] = call.get("id") or slot["id"]
                fn = call.get("function") or {}
                slot["function"]["name"] += fn.get("name") or ""
                slot["function"]["arguments"] += fn.get("arguments") or ""
            finish = choice.get("finish_reason") or finish
    if finish is None:
        raise ValueError("réponse interrompue")  # flux coupé avant sa fin
    message: dict = {"role": "assistant", "content": "".join(content) or None}
    if calls:
        message["tool_calls"] = [calls[k] for k in sorted(calls)]
    return {"choices": [{"message": message, "finish_reason": finish}], "usage": usage}


def _explain(status: int) -> str:
    if status in (401, 403):
        return "Le fournisseur d'IA refuse la clé : vérifiez-la dans les réglages de l'IA"
    if status == 404:
        return "Modèle ou adresse inconnus chez le fournisseur : vérifiez les réglages de l'IA"
    if status == 429:
        return "Le fournisseur d'IA limite les demandes : réessayez dans un instant"
    return f"Le fournisseur d'IA a répondu par une erreur ({status})"
