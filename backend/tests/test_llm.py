"""Tests for the provider-agnostic LLM layer (no network: httpx.post is faked)."""
import json

import httpx
import pytest

from app.core import llm, throttle


class FakeResp:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code = status
        self._body = body if body is not None else {}
        self.headers = headers or {}
        self.text = json.dumps(self._body)

    def json(self):
        return self._body


def groq_ok(text="hi"):
    return FakeResp(200, {"choices": [{"message": {"content": text}, "finish_reason": "stop"}]})


def gemini_ok(text="hi"):
    return FakeResp(200, {"candidates": [{"content": {"parts": [{"text": "ignored", "thought": True}, {"text": text}]}, "finishReason": "STOP"}]})


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    monkeypatch.setenv("GEMINI_API_KEY", "gem_test")
    monkeypatch.delenv("LLM_CHAT_MODELS", raising=False)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)


def route(monkeypatch, handler):
    calls = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append((url, json))
        return handler(url, json)

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    return calls


MSGS = [{"role": "system", "content": "be brief"}, {"role": "user", "content": "hello"}]


def test_first_model_wins(monkeypatch):
    calls = route(monkeypatch, lambda url, body: groq_ok("from groq"))
    r = llm.complete("chat", MSGS, models=["groq:openai/gpt-oss-20b", "gemini:gemini-3.5-flash-lite"])
    assert r.text == "from groq" and r.model_id == "groq:openai/gpt-oss-20b"
    assert len(calls) == 1


def test_rate_limit_falls_back_and_cools_down(monkeypatch):
    def handler(url, body):
        if "groq" in url:
            return FakeResp(429, {"error": {"message": "slow down"}}, {"retry-after": "30"})
        return gemini_ok("from gemini")

    calls = route(monkeypatch, handler)
    models = ["groq:qwen/qwen3.8-27b", "gemini:gemini-3.5-flash-lite"]
    r = llm.complete("chat", MSGS, models=models)
    assert r.text == "from gemini"
    assert r.attempts[0]["status"] == 429
    n = len(calls)
    # the rate limited model is skipped (cooldown) on the next call
    r2 = llm.complete("chat", MSGS, models=models)
    assert r2.model_id.startswith("gemini:")
    assert len(calls) == n + 1
    assert r2.attempts[0]["status"] == "cooldown"


def test_5xx_retries_once_then_falls_back(monkeypatch):
    seq = {"groq": 0}

    def handler(url, body):
        if "groq" in url:
            seq["groq"] += 1
            return FakeResp(503, {"error": {"message": "down"}})
        return gemini_ok("ok")

    route(monkeypatch, handler)
    r = llm.complete("chat", MSGS, models=["groq:openai/gpt-oss-20b", "gemini:gemini-3.5-flash-lite"])
    assert seq["groq"] == 2 and r.provider == "gemini"


def test_empty_completion_falls_back(monkeypatch):
    route(monkeypatch, lambda url, body: groq_ok("   ") if "groq" in url else gemini_ok("real"))
    r = llm.complete("chat", MSGS, models=["groq:openai/gpt-oss-20b", "gemini:gemini-3.5-flash-lite"])
    assert r.text == "real"


def test_timeout_falls_back(monkeypatch):
    def handler(url, body):
        if "groq" in url:
            raise httpx.ReadTimeout("slow")
        return gemini_ok("fast")

    route(monkeypatch, handler)
    r = llm.complete("chat", MSGS, models=["groq:openai/gpt-oss-20b", "gemini:gemini-3.5-flash-lite"])
    assert r.text == "fast"


def test_all_fail_raises_unavailable_without_secrets(monkeypatch):
    route(monkeypatch, lambda url, body: FakeResp(429, {"error": {"message": "limit"}}, {"retry-after": "12"}))
    with pytest.raises(llm.LLMUnavailable) as ei:
        llm.complete("chat", MSGS, models=["groq:openai/gpt-oss-20b", "gemini:gemini-3.5-flash-lite"])
    assert ei.value.retry_after and ei.value.retry_after >= 1
    assert "gsk_test" not in str(ei.value) and "gem_test" not in str(ei.value)
    exc = llm.to_http_exception(ei.value)
    assert exc.status_code == 503 and "Retry-After" in exc.headers


def test_no_keys_is_clear_error(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    monkeypatch.delenv("GEMINI_API_KEY")
    with pytest.raises(llm.LLMNotConfigured):
        llm.complete("chat", MSGS)
    assert llm.to_http_exception(llm.LLMNotConfigured("x")).status_code == 503


def test_skips_provider_without_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    calls = route(monkeypatch, lambda url, body: gemini_ok("g"))
    r = llm.complete("chat", MSGS, models=["groq:openai/gpt-oss-20b", "gemini:gemini-3.5-flash-lite"])
    assert r.provider == "gemini" and len(calls) == 1


def test_qwen_output_is_clamped_and_strict_output_skips_it(monkeypatch):
    calls = route(monkeypatch, lambda url, body: groq_ok("a"))
    llm.complete("chat", MSGS, models=["groq:qwen/qwen3.8-27b"], max_tokens=4000)
    assert calls[-1][1]["max_tokens"] == 800
    calls.clear()
    route2 = route(monkeypatch, lambda url, body: gemini_ok("long"))
    r = llm.complete("generation", MSGS, models=["groq:qwen/qwen3.8-27b", "gemini:gemini-3.5-flash"], max_tokens=4000, strict_output=True)
    assert r.provider == "gemini" and len(route2) == 1


def test_groq_prompt_is_trimmed_to_budget(monkeypatch):
    calls = route(monkeypatch, lambda url, body: groq_ok("ok"))
    huge = "HEAD " + ("lorem ipsum " * 12000) + " TAIL"
    llm.complete("generation", [{"role": "user", "content": huge}], models=["groq:openai/gpt-oss-120b"], max_tokens=2000)
    sent = calls[0][1]["messages"][0]["content"]
    assert len(sent) < len(huge) / 3
    assert sent.startswith("HEAD") and sent.endswith("TAIL") and "trimmed" in sent


def test_gemini_payload_maps_system_and_roles(monkeypatch):
    calls = route(monkeypatch, lambda url, body: gemini_ok("x"))
    msgs = [
        {"role": "system", "content": "SYS"},
        {"role": "user", "content": "u1"},
        {"role": "assistant", "content": "a1"},
        {"role": "user", "content": "u2"},
    ]
    llm.complete("chat", msgs, models=["gemini:gemini-3.5-flash-lite"], json_mode=True)
    payload = calls[0][1]
    assert payload["systemInstruction"]["parts"][0]["text"] == "SYS"
    assert [c["role"] for c in payload["contents"]] == ["user", "model", "user"]
    assert payload["generationConfig"]["responseMimeType"] == "application/json"


def test_extract_json_variants():
    assert llm.extract_json('{"a": 1}') == {"a": 1}
    assert llm.extract_json('```json\n{"a": 2}\n```') == {"a": 2}
    assert llm.extract_json('Sure! Here you go: [1, 2, 3] hope it helps') == [1, 2, 3]
    with pytest.raises(ValueError):
        llm.extract_json("no json here")


def test_complete_json_reasks_once(monkeypatch):
    answers = iter(["not json at all", '{"ok": true}'])
    route(monkeypatch, lambda url, body: groq_ok(next(answers)))
    assert llm.complete_json("fast", MSGS, models=["groq:openai/gpt-oss-20b"]) == {"ok": True}


def test_env_override_of_models(monkeypatch):
    monkeypatch.setenv("LLM_CHAT_MODELS", "gemini:gemini-3.1-flash-lite, bogus, nope:x")
    assert [m.id for m in llm.configured_models("chat")] == ["gemini:gemini-3.1-flash-lite"]


def test_throttle_blocks_then_resets(monkeypatch):
    monkeypatch.setenv("AI_CHAT_PER_MINUTE", "2")
    throttle.enforce_ai_limit(1, "chat")
    throttle.enforce_ai_limit(1, "chat")
    with pytest.raises(Exception) as ei:
        throttle.enforce_ai_limit(1, "chat")
    assert ei.value.status_code == 429 and "Retry-After" in ei.value.headers
    throttle.enforce_ai_limit(2, "chat")  # other users unaffected
