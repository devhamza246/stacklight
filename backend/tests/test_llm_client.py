import asyncio
import http.server
import json
import threading
from types import SimpleNamespace

import pytest

from app.config import get_settings
from app.llm import client


def _response(text="hello", prompt_tokens=100, completion_tokens=20):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        usage=SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens),
    )


@pytest.fixture(autouse=True)
def _settings(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("LLM_MODEL", "claude-sonnet-4-5")
    yield
    get_settings.cache_clear()


async def test_complete_reports_cost_and_latency(monkeypatch):
    async def stub(**kwargs):
        return _response("hi", 1000, 200)

    monkeypatch.setattr(client.litellm, "acompletion", stub)
    res = await client.complete([{"role": "user", "content": "x"}])
    assert res.text == "hi"
    assert (res.input_tokens, res.output_tokens) == (1000, 200)
    assert res.cost_usd > 0
    assert res.latency_ms >= 0


async def test_model_swapped_via_config(monkeypatch):
    seen = []

    async def stub(**kwargs):
        seen.append(kwargs["model"])
        return _response()

    monkeypatch.setattr(client.litellm, "acompletion", stub)
    await client.complete([{"role": "user", "content": "x"}])
    monkeypatch.setenv("LLM_MODEL", "gpt-4o-mini")
    get_settings.cache_clear()
    await client.complete([{"role": "user", "content": "x"}])
    await client.complete([{"role": "user", "content": "x"}], model="explicit-model")
    assert seen == ["claude-sonnet-4-5", "gpt-4o-mini", "explicit-model"]


async def test_timeout_raises_llm_unavailable(monkeypatch):
    async def stub(**kwargs):
        raise asyncio.TimeoutError()

    monkeypatch.setattr(client.litellm, "acompletion", stub)
    with pytest.raises(client.LLMUnavailable):
        await client.complete([{"role": "user", "content": "x"}])


async def test_provider_error_raises_llm_unavailable(monkeypatch):
    async def stub(**kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(client.litellm, "acompletion", stub)
    with pytest.raises(client.LLMUnavailable):
        await client.complete([{"role": "user", "content": "x"}])


async def test_timeout_setting_passed_and_json_schema(monkeypatch):
    monkeypatch.setenv("LLM_TIMEOUT_S", "7")
    get_settings.cache_clear()
    captured = {}

    async def stub(**kwargs):
        captured.update(kwargs)
        return _response()

    monkeypatch.setattr(client.litellm, "acompletion", stub)
    schema = {"type": "object", "properties": {"a": {"type": "string"}}}
    await client.complete([{"role": "user", "content": "x"}], json_schema=schema)
    assert captured["timeout"] == 7
    assert captured["response_format"]["type"] == "json_schema"
    assert captured["response_format"]["json_schema"]["schema"] == schema


async def test_stream_yields_chunks(monkeypatch):
    async def gen():
        for t in ["a", None, "b"]:
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=t))])

    async def stub(**kwargs):
        assert kwargs["stream"] is True
        return gen()

    monkeypatch.setattr(client.litellm, "acompletion", stub)
    out = [c async for c in client.stream([{"role": "user", "content": "x"}])]
    assert out == ["a", "b"]


async def test_stream_error_raises_llm_unavailable(monkeypatch):
    async def stub(**kwargs):
        raise RuntimeError("down")

    monkeypatch.setattr(client.litellm, "acompletion", stub)
    with pytest.raises(client.LLMUnavailable):
        async for _ in client.stream([{"role": "user", "content": "x"}]):
            pass


async def test_embed_litellm_provider(monkeypatch):
    monkeypatch.setenv("EMBEDDING_PROVIDER", "litellm")
    get_settings.cache_clear()

    async def stub(**kwargs):
        return SimpleNamespace(data=[{"embedding": [0.1, 0.2]}, {"embedding": [0.3, 0.4]}])

    monkeypatch.setattr(client.litellm, "aembedding", stub)
    assert await client.embed(["a", "b"]) == [[0.1, 0.2], [0.3, 0.4]]


async def test_embed_empty():
    assert await client.embed([]) == []


@pytest.mark.slow
async def test_embed_local_real_model():
    pytest.importorskip("sentence_transformers")
    vecs = await client.embed(["hello world"])
    assert len(vecs) == 1 and len(vecs[0]) == 384


async def test_unknown_model_pricing_is_flagged_and_warned_once(monkeypatch, caplog):
    async def stub(**kwargs):
        return _response()

    monkeypatch.setattr(client.litellm, "acompletion", stub)
    client._warned_models.discard("no-such-model-xyz")
    with caplog.at_level("WARNING", logger="app.llm.client"):
        r1 = await client.complete([{"role": "user", "content": "x"}], model="no-such-model-xyz")
        r2 = await client.complete([{"role": "user", "content": "x"}], model="no-such-model-xyz")
    assert r1.cost_known is False and r1.cost_usd == 0.0 and r1.text == "hello"
    assert r2.cost_known is False
    warnings = [r for r in caplog.records if "no-such-model-xyz" in r.getMessage()]
    assert len(warnings) == 1


async def test_known_model_cost_known(monkeypatch):
    async def stub(**kwargs):
        return _response()

    monkeypatch.setattr(client.litellm, "acompletion", stub)
    assert (await client.complete([{"role": "user", "content": "x"}])).cost_known is True


@pytest.mark.parametrize("model", ["claude-sonnet-99", "anthropic/claude-unlisted-1"])
async def test_unlisted_claude_model_is_not_reported_as_free(monkeypatch, model):
    """LiteLLM answers $0 (instead of raising) for Claude names it has no price for."""
    async def stub(**kwargs):
        return _response()

    monkeypatch.setattr(client.litellm, "acompletion", stub)
    r = await client.complete([{"role": "user", "content": "x"}], model=model)
    assert r.cost_usd == 0.0 and r.cost_known is False


async def test_explicitly_free_model_stays_known(monkeypatch):
    monkeypatch.setitem(client.litellm.model_cost, "ollama/free", {
        "input_cost_per_token": 0.0, "output_cost_per_token": 0.0, "litellm_provider": "ollama", "mode": "chat"})
    assert client._cost("ollama/free", 100, 20) == (0.0, True)


async def test_output_is_capped_and_never_above_the_models_own_limit(monkeypatch):
    captured = []

    async def stub(**kwargs):
        captured.append(kwargs["max_tokens"])
        return _response()

    monkeypatch.setattr(client.litellm, "acompletion", stub)
    monkeypatch.setitem(client.litellm.model_cost, "tiny", {
        "max_output_tokens": 1000, "litellm_provider": "openai", "mode": "chat"})
    await client.complete([{"role": "user", "content": "x"}])
    await client.complete([{"role": "user", "content": "x"}], model="tiny")
    assert captured == [get_settings().llm_max_output_tokens, 1000]


# --- the log line that homelab turns into a Slack alert (app/service_status.py) ---

MSG = [{"role": "user", "content": "private visitor text"}]


@pytest.fixture
def fake_claude(monkeypatch):
    """A local server that refuses like the Claude API, so LiteLLM's own error mapping is under test."""
    reply = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["content-length"]))
            body = json.dumps({"type": "error", "error": {
                "type": "some_error", "message": reply["message"]}}).encode()
            self.send_response(reply["status"])
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_API_BASE", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    yield lambda status, message: reply.update(status=status, message=message)
    server.shutdown()
    server.server_close()


def _alerts(capfd) -> list[str]:
    return [ln for ln in capfd.readouterr().err.splitlines() if "HOMELAB_ALERT" in ln]


def _line(state: str) -> str:
    return 'HOMELAB_ALERT {"service": "claude", "state": "%s"}' % state


async def _drain_stream(**kw):
    async for _ in client.stream(MSG, **kw):
        pass


@pytest.mark.parametrize("call", [lambda: client.complete(MSG), _drain_stream], ids=["complete", "stream"])
@pytest.mark.parametrize("status, message, expected", [
    (401, "invalid x-api-key", ["key"]),
    (400, "Your credit balance is too low to access the Anthropic API.", ["credit"]),
    (404, "model: claude-x", ["model"]),
    (429, "This request would exceed your rate limit", []),
    (529, "Overloaded", []),
])
async def test_refused_claude_call_is_reported(fake_claude, capfd, call, status, message, expected):
    fake_claude(status, message)
    with pytest.raises(client.LLMUnavailable):
        await call()
    assert _alerts(capfd) == [_line(s) for s in expected]


@pytest.mark.parametrize("model, expected", [
    ("claude-haiku-5-5", ["ok"]), ("anthropic/claude-haiku-5-5", ["ok"]), ("gpt-4o-mini", [])])
async def test_answers_are_reported_ok_for_claude_only(monkeypatch, capfd, model, expected):
    async def chunks():
        yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="a"))])

    async def stub(**kwargs):
        return chunks() if kwargs.get("stream") else _response()

    monkeypatch.setattr(client.litellm, "acompletion", stub)
    await client.complete(MSG, model=model)
    assert _alerts(capfd) == [_line(s) for s in expected]
    await _drain_stream(model=model)
    assert _alerts(capfd) == [_line(s) for s in expected]


async def test_refused_call_to_another_provider_is_not_reported(monkeypatch, capfd):
    async def stub(**kwargs):
        raise client.litellm.AuthenticationError("bad key", llm_provider="openai", model="gpt-4o-mini")

    monkeypatch.setattr(client.litellm, "acompletion", stub)
    with pytest.raises(client.LLMUnavailable):
        await client.complete(MSG, model="gpt-4o-mini")
    assert _alerts(capfd) == []
