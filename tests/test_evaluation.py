import asyncio
import json
import subprocess
import sys

import pytest

from agentlab.contracts import RunConfig
from agentlab.evaluation import benchmark, load_suite
from agentlab.providers.mock import MockProvider
from agentlab.runtime import Runtime
from agentlab.storage import Store, execute_run
from agentlab.tools import default_registry


def runtime():
    return Runtime(MockProvider(), default_registry())


def test_runs_persist_and_history_is_paginated(tmp_path):
    path = tmp_path / "runs.sqlite3"
    store = Store(path)
    config = RunConfig()
    first = asyncio.run(execute_run(runtime(), store, "Calculate 2 + 3", config))
    second = asyncio.run(execute_run(runtime(), store, "Calculate 4 * 5", config))
    reopened = Store(path)
    assert first.id != second.id
    assert reopened.get_run(first.id)["events"][1]["result"]["data"]["value"] == 5
    assert reopened.history(1)[0]["id"] == second.id
    assert reopened.history(1, 1)[0]["id"] == first.id
    assert reopened.get_run("unknown") is None


@pytest.mark.parametrize(("strategy", "expected", "exact", "tool_calls", "guard_passed"), [
    ("direct", 5, 5 / 26, 0, 0),
    ("tool-calling", 34, 1, 37, 8),
    ("plan-execute", 34, 1, 36, 8),
])
def test_basic_suite(strategy, expected, exact, tool_calls, guard_passed, tmp_path):
    suite, fingerprint = load_suite("basic")
    assert len(suite.cases) == 34
    store = Store(tmp_path / "runs.sqlite3")
    report = asyncio.run(benchmark(runtime(), store, RunConfig(strategy=strategy), "basic"))
    assert report["metrics"]["passed"] == expected
    assert report["metrics"]["task_success_rate"] == expected / 34
    assert report["metrics"]["exact_match"] == exact
    assert report["metrics"]["tool_call_count"] == tool_calls
    assert report["metrics"]["budget_exceeded_rate"] == (0 if strategy == "direct" else 2 / 34)
    assert report["metrics"]["token_usage"] == "unavailable"
    assert report["metrics"]["cost_usd"] == "unavailable"
    assert report["guard_metrics"]["passed"] == guard_passed
    assert report["suite"] == {"id": "basic", "version": "1.0.0", "sha256": fingerprint}
    assert report["experiment_type"] == "simulation"
    assert store.get_report(report["id"]) == report
    assert store.reports()[0]["id"] == report["id"]


def test_reproducibility_uses_case_outcomes(tmp_path):
    store = Store(tmp_path / "runs.sqlite3")
    config = RunConfig(strategy="plan-execute")
    first, second = [asyncio.run(benchmark(runtime(), store, config, "basic")) for _ in range(2)]
    assert first["id"] != second["id"]
    assert first["config"] == second["config"]
    assert first["suite"] == second["suite"]
    assert first["observed_models"] == second["observed_models"]
    fields = ["id", "status", "output", "observed_error", "passed", "tool_sequence", "model_steps"]
    assert [
        tuple(row[key] for key in fields) for row in first["cases"]
    ] == [
        tuple(row[key] for key in fields) for row in second["cases"]
    ]


def test_cli_run_trace_and_export(tmp_path):
    def cli(*arguments):
        return subprocess.run(
            [sys.executable, "-m", "agentlab.cli", "--db", str(tmp_path / "runs.sqlite3"), *arguments],
            check=True, capture_output=True, text=True, encoding="utf-8",
        ).stdout

    run = json.loads(cli("run", "--task", "Calculate 24 * 17"))
    assert run["output"] == "408"
    path = tmp_path / "trace.jsonl"
    cli("trace", "--run-id", run["id"], "--format", "jsonl", "--output", str(path))
    records = [json.loads(row) for row in path.read_text(encoding="utf-8").splitlines()]
    assert [record["type"] for record in records] == ["run", "event", "event", "event"]
    assert records[2]["data"]["result"] == {"ok": True, "data": {"value": 408}}
    assert json.loads(cli("history"))[0]["id"] == run["id"]
