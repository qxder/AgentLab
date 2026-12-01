"""Run a versioned suite and score results outside the model loop."""

import asyncio
import hashlib
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from statistics import mean
from typing import Literal
from uuid import uuid4

from pydantic import Field, model_validator

from agentlab.contracts import UNAVAILABLE, Run, RunConfig, StrictModel
from agentlab.runtime import Runtime
from agentlab.storage import Store, execute_run
from agentlab.tools import DATA_ROOT

BUDGET_CODES = {"step_limit_exceeded", "tool_budget_exceeded", "token_budget_exceeded"}


class Case(StrictModel):
    id: str
    category: str
    task: str
    answer: str | None = None
    error: str | None = None
    limits: dict = Field(default_factory=dict)
    tools: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_expectation(self):
        if (self.answer is None) == (self.error is None):
            raise ValueError("Each case requires exactly one answer or expected error")
        return self


class Suite(StrictModel):
    id: str
    version: str
    cases: list[Case] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_ids(self):
        if len({case.id for case in self.cases}) != len(self.cases):
            raise ValueError("Case IDs must be unique")
        return self


def load_suite(name: Literal["basic"]) -> tuple[Suite, str]:
    if name != "basic":
        raise ValueError("Unknown benchmark suite")
    suite_path = DATA_ROOT / "suites" / "basic.json"
    source = suite_path.read_bytes()
    suite = Suite.model_validate_json(source)
    digest = hashlib.sha256()
    paths = [suite_path, DATA_ROOT / "catalog.json",
             *sorted((DATA_ROOT / "documents").glob("*.txt"))]
    for path in paths:
        # Normalize line endings so a Git checkout on Windows has the same fingerprint.
        digest.update(path.relative_to(DATA_ROOT).as_posix().encode("utf-8") + b"\0")
        data = source if path == suite_path else path.read_bytes()
        digest.update(data.replace(b"\r\n", b"\n") + b"\0")
    return suite, digest.hexdigest()


def _normalize(text: str) -> str:
    return text.replace("\r\n", "\n").strip()


def score(case: Case, run: Run) -> dict:
    observed_error = run.error["code"] if run.error else None
    observed_tools = [event["name"] for event in run.events
                      if event["type"] == "tool" and "result" in event]
    exact = None
    if case.answer is not None:
        exact = (run.status == "succeeded" and run.output is not None
                 and _normalize(run.output) == _normalize(case.answer))
        passed = exact and (not case.tools or case.tools == observed_tools)
    else:
        passed = run.status == "failed" and observed_error == case.error
    failure = None
    if not passed:
        failure = observed_error
        if failure is None:
            if case.error:
                failure = "expected_failure_not_observed"
            else:
                failure = "tool_sequence_mismatch" if exact else "answer_mismatch"
    return {
        "id": case.id, "category": case.category, "run_id": run.id, "passed": passed,
        "exact_match": exact, "failure": failure, "observed_error": observed_error,
        "status": run.status, "output": run.output, "model_steps": run.steps,
        "tool_calls": run.tool_calls, "tool_sequence": observed_tools,
        "latency_ms": run.elapsed_ms, "token_usage": run.token_usage,
        "cost_usd": run.cost_usd, "limits": case.limits,
    }


def metrics(cases: list[dict]) -> dict:
    exact = [row["exact_match"] for row in cases if row["exact_match"] is not None]
    usage = [row["token_usage"] for row in cases if row["token_usage"] != UNAVAILABLE]
    cost = [row["cost_usd"] for row in cases if row["cost_usd"] != UNAVAILABLE]
    return {
        "tasks": len(cases),
        "passed": sum(row["passed"] for row in cases),
        "task_success_rate": mean(row["passed"] for row in cases),
        "exact_match": mean(exact) if exact else None,
        "exact_match_tasks": len(exact),
        "tool_call_count": sum(row["tool_calls"] for row in cases),
        "average_latency_ms": mean(row["latency_ms"] for row in cases),
        "token_usage": {
            key: sum(item[key] for item in usage) for key in ("input_tokens", "output_tokens", "total_tokens")
        } if len(usage) == len(cases) else UNAVAILABLE,
        "token_usage_available_runs": len(usage),
        "cost_usd": sum(cost) if len(cost) == len(cases) else UNAVAILABLE,
        "failure_distribution": dict(Counter(row["failure"] for row in cases if row["failure"])),
        "runtime_error_distribution": dict(Counter(
            row["observed_error"] for row in cases if row["observed_error"]
        )),
        "budget_exceeded_rate": mean(row["observed_error"] in BUDGET_CODES for row in cases),
    }


async def benchmark(
    runtime: Runtime, store: Store, config: RunConfig, name: Literal["basic"], *,
    progress: Callable[[int, int], None] | None = None,
) -> dict:
    suite, digest = load_suite(name)
    report = {
        "id": str(uuid4()), "created_at": datetime.now(UTC).isoformat(),
        "suite": {"id": suite.id, "version": suite.version, "sha256": digest},
        "experiment_type": "simulation" if runtime.provider.metadata["provider"] == "mock" else "model_evaluation",
        "config": runtime.redactor.clean({
            **config.model_dump(), "model_settings": runtime.provider.metadata,
        }),
    }
    rows = []
    model_versions = set()
    if progress:
        progress(0, len(suite.cases))
    for case in suite.cases:
        effective = RunConfig.model_validate({**config.model_dump(), **case.limits})
        run = await execute_run(runtime, store, case.task, effective)
        if run.status == "cancelled":
            raise asyncio.CancelledError
        rows.append(score(case, run))
        if progress:
            progress(len(rows), len(suite.cases))
        model_versions.update(
            (event["model"], event.get("fingerprint")) for event in run.events if event.get("model")
        )
    report.update(
        cases=rows, metrics=metrics(rows),
        answer_metrics=metrics([row for row in rows if row["exact_match"] is not None]),
        guard_metrics=metrics([row for row in rows if row["exact_match"] is None]),
        observed_models=[
            {"model": model, "fingerprint": fingerprint}
            for model, fingerprint in sorted(model_versions, key=lambda pair: (pair[0], pair[1] or ""))
        ],
    )
    store.save_report(report)
    return report
