import asyncio
import json

import httpx
import pytest

from agentlab.contracts import LabError, ModelRequest
from agentlab.providers import make_provider
from agentlab.providers.openai import ChatProvider

SETTINGS = {"model": "demo", "temperature": 0.0, "timeout": 1.0, "seed": 9}


def request(transport, *, name="openai-compatible", remaining=80):
    adapter = ChatProvider(name, "https://example.test/v1", "test-api-secret", SETTINGS,
                           httpx.MockTransport(transport))
    assert "test-api-secret" not in str(adapter.metadata)
    return asyncio.run(adapter.respond(ModelRequest("Compute", "direct", [], [], [], 0, remaining)))


def test_http_wire_contract_usage_and_model():
    def handler(wire):
        assert wire.url.path == "/v1/chat/completions"
        assert wire.headers["Authorization"] == "Bearer test-api-secret"
        payload = json.loads(wire.content)
        assert payload["model"] == "demo"
        assert payload["seed"] == 9
        assert payload["max_completion_tokens"] == 80
        assert payload["response_format"] == {"type": "json_object"}
        assert json.loads(payload["messages"][1]["content"])["task"] == "Compute"
        return httpx.Response(200, json={
            "choices": [{"message": {"content": '{"kind":"final","answer":"3"}', "reasoning": "ignored"}}],
            "usage": {"prompt_tokens": 7, "completion_tokens": 4, "total_tokens": 11},
            "model": "demo-revision-2", "system_fingerprint": "fp-demo",
        })

    reply = request(handler)
    assert reply.model == "demo-revision-2"
    assert reply.fingerprint == "fp-demo"
    assert reply.usage.total_tokens == 11
    assert "ignored" not in reply.content


def test_missing_usage_and_local_token_limit():
    def handler(wire):
        assert json.loads(wire.content)["max_tokens"] == 80
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    assert request(handler, name="local").usage is None


@pytest.mark.parametrize(("status", "expected"), [(403, "provider_http_error"),
                                                   (302, "provider_http_error"),
                                                   (200, "invalid_provider_response")])
def test_http_failures_hide_sensitive_body(status, expected):
    with pytest.raises(LabError) as caught:
        request(lambda wire: httpx.Response(status, text="secret body",
                                            headers={"Location": "https://other.test"}))
    assert caught.value.code == expected
    assert "secret body" not in str(caught.value)


def test_http_timeout_normalized():
    def handler(wire):
        raise httpx.ReadTimeout("private host detail")

    with pytest.raises(TimeoutError, match="Model endpoint timed out"):
        request(handler)


def test_provider_config_reads_env_without_exposing_url_paths(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("AGENTLAB_OPENAI_API_KEY", "synthetic-secret")
    monkeypatch.setenv("AGENTLAB_OPENAI_BASE_URL", "https://example.test/private-gateway/v1")
    monkeypatch.setenv("AGENTLAB_OPENAI_MODEL", "demo")
    monkeypatch.setenv("AGENTLAB_OPENAI_TEMPERATURE", "0.3")
    provider = make_provider("openai-compatible")
    assert provider.metadata["endpoint_origin"] == "https://example.test"
    assert provider.metadata["temperature"] == 0.3
    assert provider.secrets == ("synthetic-secret",)


def test_local_rejects_non_loopback(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("AGENTLAB_LOCAL_MODEL", "demo")
    monkeypatch.setenv("AGENTLAB_LOCAL_BASE_URL", "http://example.test:11434/v1")
    with pytest.raises(LabError, match="Check model and endpoint"):
        make_provider("local")
    monkeypatch.setenv("AGENTLAB_LOCAL_BASE_URL", "http://127.0.0.1:11434/v1")
    assert make_provider("local").metadata["model"] == "demo"
