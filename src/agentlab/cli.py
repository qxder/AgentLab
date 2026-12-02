"""Command-line experiments, history, and exports."""

import argparse
import asyncio
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import get_args

from pydantic import ValidationError

from agentlab.contracts import LabError, ProviderName, RunConfig, StrategyName
from agentlab.evaluation import benchmark
from agentlab.providers import make_provider
from agentlab.runtime import Runtime
from agentlab.storage import DEFAULT_DB, Store, encode, execute_run
from agentlab.tools import default_registry

PROVIDERS = get_args(ProviderName)
STRATEGIES = get_args(StrategyName)


def _options(parser: argparse.ArgumentParser, *, compare: bool = False):
    if not compare:
        parser.add_argument("--provider", choices=PROVIDERS, default="mock")
        parser.add_argument("--strategy", choices=STRATEGIES, default="tool-calling")
    parser.add_argument("--max-steps", type=int, default=12)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--max-tool-calls", type=int, default=8)
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--max-action-retries", type=int, default=1,
                        help="Corrections per rejected model action (0–3), counted as model steps")


def _export(parser: argparse.ArgumentParser):
    parser.add_argument("--format", choices=("json", "jsonl"), default="json")
    parser.add_argument("--output", type=Path, help="Create a new export file")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agentlab", description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="Path to local experiment database")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Run a single task")
    run.add_argument("--task", required=True)
    _options(run)
    bench = commands.add_parser("benchmark", help="Evaluate a versioned task suite")
    bench.add_argument("--suite", choices=["basic"], default="basic")
    _options(bench)
    _export(bench)
    compare = commands.add_parser("compare", help="Compare provider and strategy combinations")
    compare.add_argument("--suite", choices=["basic"], default="basic")
    compare.add_argument("--providers", default="mock")
    compare.add_argument("--strategies", default=",".join(STRATEGIES))
    _options(compare, compare=True)
    _export(compare)
    trace = commands.add_parser("trace", help="Read or export a run trace")
    trace.add_argument("--run-id", required=True)
    _export(trace)
    history = commands.add_parser("history", help="List recent runs or reports")
    history.add_argument("--limit", type=int, choices=range(1, 101), metavar="1-100", default=20)
    history.add_argument("--offset", type=int, default=0)
    history.add_argument("--reports", action="store_true")
    report = commands.add_parser("report", help="Read or export a benchmark report")
    report.add_argument("--report-id", required=True)
    _export(report)
    server = commands.add_parser("serve", help="Start the local API on 127.0.0.1")
    server.add_argument("--port", type=int, default=8000)
    server.add_argument("--allow-model-providers", action="store_true",
                        help="Enable server-configured model endpoints for API requests")
    return parser


def _config(args, strategy: StrategyName) -> RunConfig:
    return RunConfig(strategy=strategy, max_steps=args.max_steps, timeout=args.timeout,
                     max_tool_calls=args.max_tool_calls, max_tokens=args.max_tokens,
                     max_action_retries=args.max_action_retries)


def _select(value: str, allowed: tuple) -> list:
    selections = list(dict.fromkeys(item.strip() for item in value.split(",")))
    if any(item not in allowed for item in selections):
        raise LabError("invalid_selection", "Use a comma-separated list from: " + ", ".join(allowed))
    return selections


def _runtime(provider: ProviderName) -> Runtime:
    return Runtime(make_provider(provider), default_registry())


def _emit(args, data, rows=None):
    if getattr(args, "format", "json") == "jsonl":
        content = "\n".join(map(encode, rows))
    else:
        content = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)
    if getattr(args, "output", None):
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            output.write(content + "\n")
    else:
        print(content)


def _lines(data: dict, field: str) -> list:
    kind = "run" if field == "events" else "report"
    row_kind = "event" if field == "events" else "case"
    return [
        {"type": kind, "data": {key: value for key, value in data.items() if key != field}},
        *({"type": row_kind, f"{kind}_id": data["id"], "data": item} for item in data[field]),
    ]


async def _run(args, store: Store) -> int:
    if args.command == "run":
        run = await execute_run(_runtime(args.provider), store, args.task, _config(args, args.strategy))
        _emit(args, {key: value for key, value in asdict(run).items() if key != "events"})
        return {"succeeded": 0, "failed": 1, "timed_out": 124, "cancelled": 130}[run.status]
    if args.command == "benchmark":
        report = await benchmark(_runtime(args.provider), store, _config(args, args.strategy), args.suite)
        _emit(args, report, _lines(report, "cases"))
    if args.command == "compare":
        providers = _select(args.providers, PROVIDERS)
        strategies = _select(args.strategies, STRATEGIES)
        runtimes = [_runtime(provider) for provider in providers]
        configs = [_config(args, strategy) for strategy in strategies]
        reports = [await benchmark(runtime, store, config, args.suite)
                   for runtime in runtimes for config in configs]
        summaries = [{key: value for key, value in report.items() if key != "cases"}
                     for report in reports]
        _emit(args, summaries, summaries)
    return 0


def main() -> int:
    parser = _parser()
    args = parser.parse_args()
    try:
        if args.command == "serve":
            try:
                import uvicorn
                from agentlab.api import create_app
            except ImportError:
                parser.error("Install the API extra with uv sync --extra api")
            if not 1 <= args.port <= 65535:
                parser.error("Port must be between 1 and 65535")
            app = create_app(args.db, allow_model_providers=args.allow_model_providers)
            uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False, proxy_headers=False)
            return 0
        store = Store(args.db)
        if args.command in {"trace", "report"}:
            if args.command == "trace":
                data, field = store.get_run(args.run_id), "events"
            else:
                data, field = store.get_report(args.report_id), "cases"
            if data is None:
                raise LabError("not_found", "No record found for that ID")
            _emit(args, data, _lines(data, field))
            return 0
        if args.command == "history":
            if not 0 <= args.offset <= 2**63 - 1:
                parser.error("Offset must be a nonnegative 64-bit integer")
            query = store.reports if args.reports else store.history
            _emit(args, query(args.limit, args.offset))
            return 0
        return asyncio.run(_run(args, store))
    except (KeyboardInterrupt, asyncio.CancelledError):
        return 130
    except (LabError, OSError, ValidationError) as exc:
        if isinstance(exc, ValidationError):
            fields = ", ".join(".".join(map(str, error["loc"])) for error in exc.errors())
            parser.error("Invalid settings for " + fields)
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
