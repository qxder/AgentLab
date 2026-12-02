import asyncio

import httpx
import pytest

from agentlab.contracts import ModelReply, ModelRequest, RunConfig, Usage
from agentlab.providers import make_provider
from agentlab.providers.openai import ChatProvider
from agentlab.runtime import Runtime
from agentlab.tools import default_registry

USAGE = Usage(input_tokens=10, output_tokens=2, total_tokens=12)


class ScriptedProvider:
    timeout = 1.0
    secrets = ()
    metadata = {"provider": "test", "input_per_million": 1.0, "output_per_million": 2.0}

    def __init__(self, *replies):
        self.replies = iter(replies)
        self.requests = []

    async def respond(self, request):
        self.requests.append(request)
        item = next(self.replies)
        return item if isinstance(item, ModelReply) else ModelReply(item, USAGE)


def run(provider, **options):
    return asyncio.run(Runtime(provider, default_registry()).run("Compute", RunConfig(**options)))


def test_premature_final_is_rejected_and_correction_preserves_step_and_observation():
    premature = {"kind": "final", "answer": "66"}
    provider = ScriptedProvider(
        {"kind": "plan", "steps": ["Get capacity", "Double capacity"]},
        {"kind": "tool", "name": "json_query",
         "arguments": {"file": "catalog.json", "path": "stations.2.capacity"}},
        premature,
        {"kind": "step_done", "summary": "33"},
        {"kind": "tool", "name": "calculator", "arguments": {"expression": "33 * 2"}},
        {"kind": "step_done", "summary": "66"},
        {"kind": "final", "answer": "66"},
    )
    result = run(provider, strategy="plan-execute")
    assert (result.status, result.output, result.steps, result.tool_calls, result.retries) == (
        "succeeded", "66", 7, 2, 1,
    )
    rejected = result.events[3]
    retry = result.events[4]
    assert (rejected["phase"], rejected["output"], rejected["error"]) == ("execute", premature, "invalid_action")
    assert retry["phase"] == "execute" and retry["plan_step"] == 0 and retry["retry_of"] == 3
    correction = provider.requests[3]
    assert correction.correction == "invalid_action"
    assert correction.step == provider.requests[2].step == 0
    assert correction.history == provider.requests[2].history
    assert correction.history[-1]["result"]["data"] == {"value": 33}
    assert provider.requests[-1].phase == "synthesize"
    assert result.token_usage["total_tokens"] == 84
    assert result.retry_token_usage["total_tokens"] == 12
    assert result.retry_cost_usd == pytest.approx(0.000014)
    assert result.cost_usd == pytest.approx(0.000098)


@pytest.mark.parametrize(("bad", "expected"), [
    ('```json\n{"kind":"final","answer":"4"}\n```', "invalid_model_json"),
    ('{"kind":"tool","kind":"final","answer":"4"}', "invalid_model_json"),
    ('{"kind":"final","answer":4}', "invalid_model_output"),
    (ModelReply("", USAGE, finish_reason="length"), "model_output_truncated"),
])
def test_output_correction_categories_do_not_record_raw_text(bad, expected):
    provider = ScriptedProvider(bad, {"kind": "final", "answer": "4"})
    result = run(provider, strategy="direct")
    assert (result.status, result.output, result.retries) == ("succeeded", "4", 1)
    assert result.events[0]["error"] == expected
    assert "output" not in result.events[0]
    assert provider.requests[1].correction == expected


def test_repeated_invalid_action_exhausts_corrections_without_executing_tool():
    action = {"kind": "tool", "name": "calculator", "arguments": {"expression": "24 * 17"}}
    provider = ScriptedProvider(action, action, action)
    result = run(provider, strategy="direct", max_action_retries=1)
    assert (result.steps, result.retries, result.tool_calls) == (2, 1, 0)
    assert result.error["code"] == "invalid_action"
    assert [event["error"] for event in result.events] == ["invalid_action", "invalid_action"]


@pytest.mark.parametrize(("limits", "error"), [
    ({"max_steps": 1}, "step_limit_exceeded"),
    ({"max_tokens": 12}, "token_budget_exceeded"),
])
def test_budget_prevents_scheduling_retry(limits, error):
    provider = ScriptedProvider("invalid", {"kind": "final", "answer": "4"})
    result = run(provider, **limits)
    assert (len(provider.requests), result.steps, result.retries) == (1, 1, 0)
    assert result.error["code"] == error
    assert result.token_usage["total_tokens"] == 12
    assert result.retry_token_usage == "unavailable"


@pytest.mark.parametrize(("limits", "error"), [
    ({"max_tokens": 20}, "token_budget_exceeded"),
    ({"max_tool_calls": 0}, "tool_budget_exceeded"),
])
def test_corrected_tool_cannot_bypass_budgets(limits, error):
    provider = ScriptedProvider("invalid", {"kind": "tool", "name": "calculator",
                                            "arguments": {"expression": "2 + 2"}})
    result = run(provider, **limits)
    assert result.error["code"] == error
    assert (result.steps, result.retries, result.tool_calls) == (2, 1, 0)
    assert result.token_usage["total_tokens"] == 24
    assert result.retry_token_usage["total_tokens"] == 12
    if "max_tokens" in limits:
        assert provider.requests[1].remaining_tokens == 8


def test_ollama_wire_uses_phase_shapes_generation_controls_and_safe_finish_reason(monkeypatch, tmp_path):
    import json

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("AGENTLAB_LOCAL_MODEL", "local-model")
    monkeypatch.setenv("AGENTLAB_LOCAL_TOP_P", "0.9")
    monkeypatch.setenv("AGENTLAB_LOCAL_MAX_OUTPUT_TOKENS", "256")
    monkeypatch.setenv("AGENTLAB_LOCAL_REASONING_EFFORT", "none")
    adapter = make_provider("local")
    assert isinstance(adapter, ChatProvider)

    def handler(wire):
        payload = json.loads(wire.content)
        assert payload["max_tokens"] == 100 and payload["top_p"] == 0.9
        assert payload["reasoning_effort"] == "none"
        instruction = payload["messages"][0]["content"]
        assert '{"kind":"step_done"' in instruction and '{"kind":"tool"' in instruction
        assert '{"kind":"final"' not in instruction
        assert "previous action kind is illegal here" in instruction
        context = json.loads(payload["messages"][1]["content"])
        assert context["current_plan_step"] == {"number": 1, "instruction": "Get capacity"}
        return httpx.Response(200, json={
            "choices": [{"message": {"content": None, "reasoning_content": "private"}, "finish_reason": "length"}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
        })

    adapter.transport = httpx.MockTransport(handler)
    response = asyncio.run(adapter.respond(ModelRequest(
        "Compute", "execute", [], [], ["Get capacity"], 0, 100, "invalid_action",
    )))
    assert (response.content, response.finish_reason, response.usage.total_tokens) == ("", "length", 7)
    assert "private" not in repr(response)
