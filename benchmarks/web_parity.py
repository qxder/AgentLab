"""Emit deterministic Python Mock fields for the browser parity test."""
import asyncio
import json
from typing import get_args

from agentlab.contracts import RunConfig, StrategyName
from agentlab.evaluation import load_suite, score
from agentlab.providers.mock import MockProvider
from agentlab.runtime import Runtime
from agentlab.tools import default_registry


async def main():
    suite, digest = load_suite("basic")
    runtime = Runtime(MockProvider(), default_registry())
    results = {}
    for strategy in get_args(StrategyName):
        rows = []
        for case in suite.cases:
            config = RunConfig.model_validate({"strategy": strategy, **case.limits})
            run = await runtime.run(case.task, config)
            result = score(case, run)
            for field in ("run_id", "latency_ms"):
                del result[field]
            result["events"] = [
                {key: value for key, value in event.items() if key != "duration_ms"}
                for event in run.events
            ]
            rows.append(result)
        results[strategy] = rows
    print(json.dumps({"sha256": digest, "results": results}, ensure_ascii=True))


if __name__ == "__main__":
    asyncio.run(main())
