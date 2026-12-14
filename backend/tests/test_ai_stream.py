"""Assistant en flux (1.0.6, E4 et E5 de l'audit 1.0.5) : un fournisseur muet est coupé au bout
de `ai_first_response` secondes, pas du délai total ; la réponse en flux est remise entière ; un
serveur qui refuse le flux est rappelé sans ; le refus du fournisseur a son propre code."""

import ipaddress
import json
import socket
import threading
import time

import httpx
import pytest

from app.ai import providers
from app.ai.providers import AnthropicProvider, OpenAICompatibleProvider, ProviderError
from app.core import outbound
from app.core.config import Settings


def _sse(events: list[dict], done: bool = False) -> bytes:
    lines = [f"event: {e.get('type', 'message')}\ndata: {json.dumps(e)}\n" for e in events]
    if done:
        lines.append("data: [DONE]\n")
    return "\n".join(lines).encode()


def _serve(monkeypatch, handler):
    sent = []

    def handle(request):
        sent.append(json.loads(request.content))
        return handler(sent[-1])

    monkeypatch.setattr(providers, "TRANSPORT", httpx.MockTransport(handle))
    public = ipaddress.ip_address("93.184.215.14")
    monkeypatch.setattr(outbound, "_addresses", lambda host: [public])
    return sent


ANTHROPIC_STREAM = [
    {
        "type": "message_start",
        "message": {"usage": {"input_tokens": 120, "cache_read_input_tokens": 20}},
    },
    {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
    {
        "type": "content_block_delta",
        "index": 0,
        "delta": {"type": "text_delta", "text": "Deux projets "},
    },
    {
        "type": "content_block_delta",
        "index": 0,
        "delta": {"type": "text_delta", "text": "en houle."},
    },
    {"type": "content_block_stop", "index": 0},
    {
        "type": "content_block_start",
        "index": 1,
        "content_block": {"type": "tool_use", "id": "t1", "name": "portfolio", "input": {}},
    },
    {
        "type": "content_block_delta",
        "index": 1,
        "delta": {"type": "input_json_delta", "partial_json": '{"weather"'},
    },
    {
        "type": "content_block_delta",
        "index": 1,
        "delta": {"type": "input_json_delta", "partial_json": ': "swell"}'},
    },
    {"type": "content_block_stop", "index": 1},
    {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 42}},
    {"type": "message_stop"},
]


def test_anthropic_stream_is_put_back_together(monkeypatch):
    sent = _serve(
        monkeypatch,
        lambda body: httpx.Response(
            200, content=_sse(ANTHROPIC_STREAM), headers={"content-type": "text/event-stream"}
        ),
    )
    reply = AnthropicProvider(api_key="k", settings=Settings()).complete(
        "consignes", [{"role": "user", "content": [{"type": "text", "text": "météo ?"}]}], []
    )
    assert sent[0]["stream"] is True
    assert reply.blocks == [
        {"type": "text", "text": "Deux projets en houle."},
        {"type": "tool_use", "id": "t1", "name": "portfolio", "input": {"weather": "swell"}},
    ]
    assert reply.stop == "tool_use"
    assert (reply.usage.input, reply.usage.output, reply.usage.cached) == (140, 42, 20)


def test_openai_stream_is_put_back_together(monkeypatch):
    chunks = [
        {"choices": [{"delta": {"role": "assistant", "content": "Bon"}}]},
        {"choices": [{"delta": {"content": "jour"}}]},
        {
            "choices": [
                {
                    "delta": {
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "c1",
                                "function": {"name": "portfolio", "arguments": '{"we'},
                            }
                        ]
                    }
                }
            ]
        },
        {
            "choices": [
                {
                    "delta": {
                        "tool_calls": [{"index": 0, "function": {"arguments": 'ather": "rough"}'}}]
                    },
                    "finish_reason": "tool_calls",
                }
            ]
        },
        {"choices": [], "usage": {"prompt_tokens": 50, "completion_tokens": 9}},
    ]
    sent = _serve(monkeypatch, lambda body: httpx.Response(200, content=_sse(chunks, done=True)))
    reply = OpenAICompatibleProvider(
        base_url="https://ia.exemple.fr/v1", model="m", settings=Settings()
    ).complete("s", [{"role": "user", "content": [{"type": "text", "text": "?"}]}], [])
    assert sent[0]["stream"] is True and sent[0]["stream_options"] == {"include_usage": True}
    assert reply.blocks == [
        {"type": "text", "text": "Bonjour"},
        {"type": "tool_use", "id": "c1", "name": "portfolio", "input": {"weather": "rough"}},
    ]
    assert reply.stop == "tool_use"
    assert (reply.usage.input, reply.usage.output) == (50, 9)


def test_a_server_that_ignores_the_stream_answers_as_before(monkeypatch):
    whole = {
        "choices": [{"message": {"content": "Réponse entière"}, "finish_reason": "stop"}],
        "usage": {},
    }
    _serve(monkeypatch, lambda body: httpx.Response(200, json=whole))
    reply = OpenAICompatibleProvider(
        base_url="https://ia.exemple.fr/v1", model="m", settings=Settings()
    ).complete("s", [{"role": "user", "content": [{"type": "text", "text": "?"}]}], [])
    assert reply.blocks == [{"type": "text", "text": "Réponse entière"}]


def test_a_server_that_refuses_the_stream_is_asked_again_without(monkeypatch):
    whole = {"choices": [{"message": {"content": "Sans flux"}, "finish_reason": "stop"}]}
    sent = _serve(
        monkeypatch,
        lambda body: (
            httpx.Response(400, json={"error": "stream_options"})
            if body.get("stream")
            else httpx.Response(200, json=whole)
        ),
    )
    reply = OpenAICompatibleProvider(
        base_url="https://ia.exemple.fr/v1", model="m", settings=Settings()
    ).complete("s", [{"role": "user", "content": [{"type": "text", "text": "?"}]}], [])
    assert [("stream" in b) for b in sent] == [True, False]
    assert reply.blocks == [{"type": "text", "text": "Sans flux"}]


def test_only_the_streamed_call_has_the_silence_delay(monkeypatch):
    """Sans flux, rien n'arrive avant la réponse entière : le repli garde le délai total seul."""
    whole = {"choices": [{"message": {"content": "Sans flux"}, "finish_reason": "stop"}]}
    _serve(
        monkeypatch,
        lambda body: (
            httpx.Response(422, json={"error": "stream"})
            if body.get("stream")
            else httpx.Response(200, json=whole)
        ),
    )
    idles = []
    post = outbound.post

    def spy(*args, **kwargs):
        idles.append(kwargs.get("idle"))
        return post(*args, **kwargs)

    monkeypatch.setattr(outbound, "post", spy)
    OpenAICompatibleProvider(
        base_url="https://ia.exemple.fr/v1", model="m", settings=Settings(ai_first_response=7)
    ).complete("s", [{"role": "user", "content": [{"type": "text", "text": "?"}]}], [])
    assert idles == [7, None]


def test_an_error_event_in_the_stream_is_reported(monkeypatch):
    events = [
        {"type": "message_start", "message": {}},
        {"type": "error", "error": {"message": "overloaded"}},
    ]
    _serve(monkeypatch, lambda body: httpx.Response(200, content=_sse(events)))
    with pytest.raises(ProviderError):
        AnthropicProvider(api_key="k", settings=Settings()).complete(
            "s", [{"role": "user", "content": [{"type": "text", "text": "?"}]}], []
        )


def test_tool_call_fragments_without_index_stay_one_call():
    chunks = [
        {"choices": [{"delta": {"tool_calls": [{"id": "c1", "function": {"name": "portfolio"}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"function": {"arguments": '{"we'}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"function": {"arguments": 'ather": 1}'}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"id": "c2", "function": {"name": "project"}}]}}]},
        {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]},
    ]
    calls = providers.openai_events(chunks)["choices"][0]["message"]["tool_calls"]
    assert [(c["id"], c["function"]["name"]) for c in calls] == [
        ("c1", "portfolio"),
        ("c2", "project"),
    ]
    assert calls[0]["function"]["arguments"] == '{"weather": 1}'


def test_an_anthropic_400_is_not_asked_again_without_stream(monkeypatch):
    sent = _serve(monkeypatch, lambda body: httpx.Response(400, json={"error": "trop long"}))
    with pytest.raises(ProviderError):
        AnthropicProvider(api_key="k", settings=Settings()).complete(
            "s", [{"role": "user", "content": [{"type": "text", "text": "?"}]}], []
        )
    assert len(sent) == 1


def test_a_stream_cut_before_its_end_is_not_taken_as_whole(monkeypatch):
    cut = [e for e in ANTHROPIC_STREAM if e["type"] != "message_stop"]
    _serve(monkeypatch, lambda body: httpx.Response(200, content=_sse(cut)))
    with pytest.raises(ProviderError):
        AnthropicProvider(api_key="k", settings=Settings()).complete(
            "s", [{"role": "user", "content": [{"type": "text", "text": "?"}]}], []
        )


def _mute_server() -> tuple[int, threading.Event]:
    """Fournisseur muet : accepte la connexion, lit la question, ne répond jamais."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    stop = threading.Event()

    def serve():
        conn, _ = listener.accept()
        conn.recv(65536)
        stop.wait(10)
        conn.close()
        listener.close()

    threading.Thread(target=serve, daemon=True).start()
    return listener.getsockname()[1], stop


def test_a_mute_provider_is_cut_at_the_first_response_delay():
    port, stop = _mute_server()
    settings = Settings(ai_timeout=10.0, ai_first_response=0.5)
    provider = OpenAICompatibleProvider(
        base_url=f"http://127.0.0.1:{port}/v1",
        model="m",
        settings=settings,
        timeout=settings.ai_timeout,
    )
    started = time.monotonic()
    try:
        with pytest.raises(ProviderError):
            provider.complete(
                "s", [{"role": "user", "content": [{"type": "text", "text": "?"}]}], []
            )
    finally:
        stop.set()
    assert time.monotonic() - started < 3  # pas les 10 s du délai total


def test_the_provider_refusal_has_its_own_code():
    from app.ai.routes import ProviderUnavailable
    from app.core.refusals import code_of

    refusal = ProviderUnavailable("Le fournisseur d'IA ne répond pas (ReadTimeout)")
    assert refusal.status_code == 502
    assert code_of(refusal) == "ai.provider_unavailable"
