import asyncio
from time import sleep

import pytest

from agentlab.contracts import ModelReply, RunConfig, Usage
from agentlab.providers.mock import MockProvider
from agentlab.runtime import Runtime
from agentlab.tools import Calculation, Registry, Tool, default_registry


def run(task, **kwargs):
    return asyncio.run(Runtime(MockProvider(), default_registry()).run(task, RunConfig(**kwargs)))


@pytest.mark.parametrize(
    ("strategy", "phases", "calls"),
    [
        ("direct", ["direct"], 0),
        ("tool-calling", ["tool_calling", "tool_calling"], 1),
        ("plan-execute", ["plan", "execute", "execute", "synthesize"], 1),
    ],
)
def test_strategies_have_distinct_control_flow(strategy, phases, calls):
    result = run("Calculate 24 * 17", strategy=strategy)
    assert (result.status, result.output, result.tool_calls) == ("succeeded", "408", calls)
    assert [event["phase"] for event in result.events if event["type"] == "model"] == phases
    assert result.token_usage == "unavailable"
    assert result.cost_usd == "unavailable"
    assert all(event["duration_ms"] >= 0 for event in result.events)


def test_plan_executes_two_steps_using_previous_observation():
    result = run("Query catalog.json at stations.2.capacity and multiply by 2", strategy="plan-execute")
    assert result.output == "66"
    calls = [event for event in result.events if event["type"] == "tool"]
    assert [event["plan_step"] for event in calls] == [0, 1]
    assert calls[1]["arguments"] == {"expression": "(33) * (2)"}


@pytest.mark.parametrize(
    ("task", "options", "code", "calls"),
    [
        ("Calculate 1 / 0", {}, "invalid_expression", 1),
        ("Find '' in document relay.txt", {}, "invalid_arguments", 1),
        ("Calculate 2 + 3", {"max_tool_calls": 0}, "tool_budget_exceeded", 0),
        ("Calculate 2 + 3", {"max_steps": 1}, "step_limit_exceeded", 1),
        ("Calculate 2 + 3", {"max_tokens": 30}, "token_usage_unavailable", 0),
        ("Repeat calculation 2 + 3", {}, "repeated_tool_call", 2),
    ],
)
def test_error_controls(task, options, code, calls):
    result = run(task, **options)
    assert result.status == "failed"
    assert result.error["code"] == code
    assert result.tool_calls == calls
    assert result.output is None


class Scripted(MockProvider):
    metadata = {"provider": "test", "model": "scripted", "input_per_million": 1.0,
                "output_per_million": 2.0}
    secrets = ("test-credential-value",)

    def __init__(self, *replies):
        self.replies = iter(replies)
        self.requests = []

    async def respond(self, request):
        self.requests.append(request)
        return next(self.replies)


def test_token_budget_counts_actual_usage_and_blocks_tool_before_dispatch():
    reply = ModelReply(
        {"kind": "tool", "name": "calculator", "arguments": {"expression": "2 + 3"}},
        Usage(input_tokens=10, output_tokens=3, total_tokens=13),
    )
    provider = Scripted(reply)
    result = asyncio.run(Runtime(provider, default_registry()).run("Compute", RunConfig(max_tokens=12)))
    assert result.error["code"] == "token_budget_exceeded"
    assert result.tool_calls == 0
    assert result.token_usage["total_tokens"] == 13
    assert result.cost_usd == pytest.approx(0.000016)
    assert provider.requests[0].remaining_tokens == 12


def test_budget_remaining_and_complete_usage_on_final():
    use = Usage(input_tokens=2, output_tokens=1, total_tokens=3)
    provider = Scripted(
        ModelReply({"kind": "tool", "name": "calculator", "arguments": {"expression": "2 + 3"}}, use),
        ModelReply({"kind": "final", "answer": "5"}, use),
    )
    result = asyncio.run(Runtime(provider, default_registry()).run("Compute", RunConfig(max_tokens=6)))
    assert result.status == "succeeded"
    assert [request.remaining_tokens for request in provider.requests] == [6, 3]
    assert result.token_usage == {"input_tokens": 4, "output_tokens": 2, "total_tokens": 6}


@pytest.mark.parametrize("output, code", [
    ('{"kind":"final","answer":4}', "invalid_model_output"),
    ('{"kind":"tool","name":"calculator","arguments":{}}', "invalid_action"),
    ('{"kind":"final","answer":"a","reasoning":"hidden"}', "invalid_model_output"),
])
def test_direct_rejects_invalid_actions(output, code):
    provider = Scripted(ModelReply(output))
    result = asyncio.run(Runtime(provider, default_registry()).run(
        "Compute", RunConfig(strategy="direct", max_action_retries=0)
    ))
    assert result.error["code"] == code
    assert result.events[0]["error"] == code
    assert result.tool_calls == 0
    assert provider.requests[0].tools == []
    assert "hidden" not in str(result.events)


def test_tool_error_can_be_recovered():
    provider = Scripted(
        ModelReply({"kind": "tool", "name": "calculator", "arguments": {"expression": "1 / 0"}}),
        ModelReply({"kind": "tool", "name": "calculator", "arguments": {"expression": "2 + 3"}}),
        ModelReply({"kind": "final", "answer": "5"}),
    )
    result = asyncio.run(Runtime(provider, default_registry()).run("Compute", RunConfig()))
    assert result.status == "succeeded"
    assert provider.requests[1].history[0]["result"]["code"] == "invalid_expression"
    assert provider.requests[2].history[-1]["result"]["data"] == {"value": 5}


class Waiting(MockProvider):
    def __init__(self, timeout=5):
        self.entered = asyncio.Event()
        self.timeout = timeout

    async def respond(self, request):
        self.entered.set()
        await asyncio.Future()


@pytest.mark.parametrize(("model_timeout", "run_timeout"), [(0.01, 1), (1, 0.01)])
def test_timeout(model_timeout, run_timeout):
    result = asyncio.run(Runtime(Waiting(model_timeout), default_registry()).run(
        "Compute", RunConfig(timeout=run_timeout),
    ))
    assert result.status == "timed_out"
    assert result.error["code"] == "timeout"
    assert result.events[0]["error"] in {"timeout", "interrupted"}


def test_cancel_during_provider_call():
    async def scenario():
        provider = Waiting()
        job = asyncio.create_task(Runtime(provider, default_registry()).run("Compute", RunConfig()))
        await provider.entered.wait()
        job.cancel()
        return await job

    result = asyncio.run(scenario())
    assert result.status == "cancelled"
    assert result.events[0]["error"] == "interrupted"


def test_tool_timeout_is_observable():
    registry = Registry([Tool("calculator", "Test tool", Calculation, lambda args: sleep(0.05), 0.005)])
    result = asyncio.run(Runtime(MockProvider(), registry).run("Calculate 1 + 2", RunConfig()))
    assert result.error["code"] == "tool_timeout"
    assert result.events[1]["result"]["code"] == "tool_timeout"


def test_credentials_redacted_in_task_action_observation_and_output(monkeypatch):
    from dataclasses import asdict

    monkeypatch.setenv("AGENTLAB_OPENAI_API_KEY", "example-private-credential")
    result = run("Search for 'api_key' in 'api_key=example-private-credential'")
    serialized = str(asdict(result))
    assert result.status == "succeeded"
    assert result.output == "api_key=[REDACTED]"
    assert "example-private-credential" not in serialized
    assert "[REDACTED]" in serialized
