import httpx
import pytest

from app.config import Settings
from app.container import build_llm
from app.providers import llm_openai
from app.providers.llm_base import LLMError, NullLLMProvider
from app.providers.llm_openai import OpenAICompatibleProvider


def _ok(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_no_api_key_gives_fallback_provider():
    llm = build_llm(Settings(llm_api_key="", _env_file=None))
    assert isinstance(llm, NullLLMProvider)
    assert llm.status()["state"] == "fallback"
    with pytest.raises(LLMError):
        llm.complete("s", "u")


def test_request_shape_and_auth(monkeypatch):
    seen = {}

    def fake_post(url, headers, json, timeout):
        seen.update(url=url, headers=headers, payload=json)
        return _ok('{"answer": "ok"}')

    monkeypatch.setattr(llm_openai.httpx, "post", fake_post)
    llm = OpenAICompatibleProvider("sk-test-123", "https://example.test/v1/", "test-model")
    assert llm.complete("SYSTEM", "USER") == '{"answer": "ok"}'
    assert seen["url"] == "https://example.test/v1/chat/completions"
    assert seen["headers"]["Authorization"] == "Bearer sk-test-123"
    assert seen["payload"]["model"] == "test-model"
    assert seen["payload"]["messages"][0] == {"role": "system", "content": "SYSTEM"}
    assert seen["payload"]["response_format"] == {"type": "json_object"}
    status = llm.status()
    assert status["state"] == "connected" and "sk-test" not in str(status)


def test_retries_without_json_mode_when_unsupported(monkeypatch):
    payloads = []

    def fake_post(url, headers, json, timeout):
        payloads.append(dict(json))
        return httpx.Response(400, text="response_format not supported") if "response_format" in json else _ok("plain")

    monkeypatch.setattr(llm_openai.httpx, "post", fake_post)
    llm = OpenAICompatibleProvider("k", "http://localhost:11434/v1", "llama3")
    assert llm.complete("s", "u") == "plain"
    assert "response_format" in payloads[0] and "response_format" not in payloads[1]


def test_http_errors_are_reported(monkeypatch):
    monkeypatch.setattr(llm_openai.httpx, "post", lambda *a, **k: httpx.Response(401, text="invalid key"))
    llm = OpenAICompatibleProvider("bad", "https://example.test/v1", "m")
    with pytest.raises(LLMError, match="HTTP 401"):
        llm.complete("s", "u")
    assert llm.status()["state"] == "error"


def test_network_errors_are_wrapped(monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(llm_openai.httpx, "post", boom)
    llm = OpenAICompatibleProvider("k", "https://example.test/v1", "m")
    with pytest.raises(LLMError, match="ConnectError"):
        llm.complete("s", "u")
