"""The OpenAI-compatible (Groq) adapter, against a mocked HTTP layer."""

import httpx
import pytest

from app.ai import provider as prov
from app.ai.provider import KeyFailure, KeyInvalid, KeyRateLimited, OpenAICompatibleProvider


class FakeHTTP:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, url, json=None, headers=None, timeout=None):
        self.requests.append({"url": url, "json": json, "headers": headers})
        item = self.responses.pop(0)
        status, body = item[0], item[1]
        hdrs = item[2] if len(item) > 2 else None
        return httpx.Response(status, json=body if isinstance(body, dict) else None,
                              text=body if isinstance(body, str) else None, headers=hdrs)


def ok(message):
    return 200, {"choices": [{"message": message}]}


@pytest.fixture
def p(monkeypatch):
    monkeypatch.setattr(prov.time, "sleep", lambda s: None)
    return OpenAICompatibleProvider("https://api.groq.com/openai/v1", "key-123", "some-model", 5)


def test_request_shape_and_tool_call_parsing(p, monkeypatch):
    http = FakeHTTP(ok({"content": None, "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "search_documents", "arguments": '{"query":"flood"}'}}
    ]}))
    monkeypatch.setattr(prov.httpx, "post", http)
    turn = p.complete([{"role": "user", "content": "hi"}], [{"type": "function", "function": {"name": "x"}}])
    req = http.requests[0]
    assert req["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert req["headers"]["Authorization"] == "Bearer key-123"
    assert req["json"]["model"] == "some-model" and req["json"]["tool_choice"] == "auto"
    assert turn.tool_calls[0].name == "search_documents"
    assert turn.tool_calls[0].arguments == {"query": "flood"}


def test_bad_json_arguments_become_empty_dict(p, monkeypatch):
    http = FakeHTTP(ok({"content": "", "tool_calls": [
        {"id": "c1", "function": {"name": "search_documents", "arguments": "{not json"}}
    ]}))
    monkeypatch.setattr(prov.httpx, "post", http)
    assert p.complete([], []).tool_calls[0].arguments == {}


def test_brief_rate_limit_retried_on_same_key(p, monkeypatch):
    http = FakeHTTP((429, {"error": "rate"}, {"retry-after": "1"}), ok({"content": "hello"}))
    monkeypatch.setattr(prov.httpx, "post", http)
    assert p.complete([], []).text == "hello"
    assert len(http.requests) == 2


def test_retries_groq_tool_use_failed(p, monkeypatch):
    http = FakeHTTP((400, '{"error":{"code":"tool_use_failed"}}'), ok({"content": "fine"}))
    monkeypatch.setattr(prov.httpx, "post", http)
    assert p.complete([], []).text == "fine"


def test_long_rate_limit_raises_for_failover(p, monkeypatch):
    http = FakeHTTP((429, {"error": "quota"}, {"retry-after": "120"}))
    monkeypatch.setattr(prov.httpx, "post", http)
    with pytest.raises(KeyRateLimited) as e:
        p.complete([], [])
    assert e.value.cooldown == 120 and len(http.requests) == 1


def test_auth_error_not_retried(p, monkeypatch):
    http = FakeHTTP((401, {"error": "bad key"}))
    monkeypatch.setattr(prov.httpx, "post", http)
    with pytest.raises(KeyInvalid):
        p.complete([], [])
    assert len(http.requests) == 1


def test_network_error_raises_ai_unavailable(p, monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectTimeout("timeout")

    monkeypatch.setattr(prov.httpx, "post", boom)
    with pytest.raises(KeyFailure):
        p.complete([], [])


def test_history_sent_back_in_openai_tool_format(monkeypatch):
    """Second round must carry the assistant tool_calls message and a matching tool message."""
    from fastapi.testclient import TestClient

    from app.main import app

    http = FakeHTTP(
        ok({"content": None, "tool_calls": [
            {"id": "call_9", "type": "function", "function": {"name": "search_documents", "arguments": '{"query":"flood"}'}}
        ]}),
        ok({"content": "Motor policy, section 2(g) covers flood."}),
    )
    monkeypatch.setattr(prov.httpx, "post", http)
    monkeypatch.setattr(prov.time, "sleep", lambda s: None)
    real = OpenAICompatibleProvider("https://x/v1", "k", "m", 5)
    prov.set_provider_override(real)
    try:
        with TestClient(app) as c:
            c.post("/chat/conversations", json={})
            r = c.post("/chat/messages", json={"content": "flood?"})
        assert r.json()["messages"][-1]["content"].startswith("Motor policy")
        msgs = http.requests[1]["json"]["messages"]
        assert msgs[0]["role"] == "system"
        a = next(m for m in msgs if m["role"] == "assistant" and m.get("tool_calls"))
        t = next(m for m in msgs if m["role"] == "tool")
        assert a["tool_calls"][0]["id"] == "call_9" == t["tool_call_id"]
        assert msgs.index(a) + 1 == msgs.index(t)
    finally:
        prov.set_provider_override(None)
