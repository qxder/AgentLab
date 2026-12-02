"""Run a three-task Ollama pilot and preserve each attempt outside tracked files."""

import argparse
import asyncio
import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import httpx

from agentlab.contracts import RunConfig
from agentlab.providers.openai import ChatProvider
from agentlab.runtime import Runtime
from agentlab.storage import Store, execute_run
from agentlab.tools import default_registry

ORIGIN = "http://127.0.0.1:11434"
ENDPOINT = ORIGIN + "/v1/chat/completions"
MODEL = "qwen3:4b-q4_K_M"
GENERATION = {
    "temperature": 0.0, "seed": 42, "top_p": 1.0,
    "max_tokens": 256, "reasoning_effort": "none",
}
STRATEGIES = ("direct", "tool-calling", "plan-execute")
CASES = (
    ("arithmetic", "Calculate 24 * 17", "408", ["calculator"]),
    ("catalog", "Query catalog.json at stations.1.name", "Osprey", ["json_query"]),
    ("composition", "Query catalog.json at stations.2.capacity and multiply by 2", "66",
     ["json_query", "calculator"]),
)
OUTPUT_ERRORS = {"invalid_action", "invalid_model_json", "invalid_model_output", "model_output_truncated"}


def evaluate(run, case):
    name, _, answer, expected = case
    model_events = [event for event in run.events if event["type"] == "model"]
    tool_events = [event for event in run.events if "result" in event and event["type"] == "tool"]
    path = [event["name"] for event in tool_events]
    required = [] if run.config["strategy"] == "direct" else expected
    return {
        "case": name, "strategy": run.config["strategy"], "run_id": run.id,
        "status": run.status, "answer": run.output, "expected_answer": answer,
        "answer_correct": run.status == "succeeded" and (run.output or "").strip() == answer,
        "tool_path": path, "expected_tool_path": required,
        "tool_path_compliant": path == required and all(event["result"]["ok"] for event in tool_events),
        "invalid_actions": sum(event.get("error") == "invalid_action" for event in model_events),
        "output_errors": sum(event.get("error") in OUTPUT_ERRORS for event in model_events),
        "model_calls": run.steps, "tool_calls": run.tool_calls,
        "retries": getattr(run, "retries", 0),
        "token_usage": run.token_usage, "retry_token_usage": getattr(run, "retry_token_usage", None),
        "elapsed_ms": run.elapsed_ms, "error": run.error,
    }


async def pilot(args):
    async with httpx.AsyncClient(timeout=120, trust_env=False) as client:
        version = (await client.get(ORIGIN + "/api/version")).raise_for_status().json()["version"]
        models = (await client.get(ORIGIN + "/api/tags")).raise_for_status().json()["models"]
        model = next((item for item in models if item["name"] == MODEL), None)
        if model is None:
            raise ValueError(f"Required local model is absent: {MODEL}")
        args.output.mkdir(parents=True, exist_ok=False)
        store = Store(args.output / "runs.sqlite3")

        async def send(request):
            # The historical adapter did not expose these controls. Keep its prompt and
            # runtime intact while matching the newer arm's generation settings on the wire.
            body = json.loads(request.content)
            if args.profile == "before":
                body.update(GENERATION)
            if str(request.url) != ENDPOINT or any(body.get(key) != value for key, value in GENERATION.items()):
                raise ValueError("Pilot endpoint or generation configuration has changed")
            return await client.post(ENDPOINT, json=body)

        settings = {
            "model": MODEL, "temperature": GENERATION["temperature"], "timeout": 120.0,
            "seed": GENERATION["seed"], "input_per_million": None, "output_per_million": None,
            "top_p": GENERATION["top_p"], "max_output_tokens": GENERATION["max_tokens"],
            "reasoning_effort": GENERATION["reasoning_effort"],
        }
        provider = ChatProvider("local", ORIGIN + "/v1", "", settings, httpx.MockTransport(send))
        expected_protocol = "chat-completions-json-v1" if args.profile == "before" else "chat-completions-json-v2"
        if provider.metadata["protocol"] != expected_protocol:
            raise ValueError(f"The {args.profile!r} profile requires {expected_protocol}")
        runtime = Runtime(provider, default_registry())

        warmup = await client.post(ENDPOINT, json={
            "model": MODEL, **GENERATION, "response_format": {"type": "json_object"},
            "messages": [{"role": "user", "content": 'Return a JSON object with just the field "ready": true.'}],
        })
        warmup.raise_for_status()
        loaded = (await client.get(ORIGIN + "/api/ps")).raise_for_status().json()["models"]
        active = next((item for item in loaded if item["name"] == MODEL), {})
        header = {
            "profile": args.profile, "source": args.source, "ollama": version,
            "model": MODEL, "digest": model["digest"], "active_context_length": active.get("context_length"),
            "active_size_vram": active.get("size_vram"), "generation": GENERATION,
            "started_at": datetime.now(UTC).isoformat(),
            "limits": {"max_steps": 12, "max_tool_calls": 8, "timeout": 180, "max_tokens": None,
                       "max_action_retries": 0 if args.profile == "before" else 1},
        }
        (args.output / "metadata.json").write_text(json.dumps(header, indent=2), encoding="utf-8")
        for strategy in STRATEGIES:
            options = {"max_action_retries": 1} if args.profile == "after" else {}
            config = RunConfig(strategy=strategy, max_steps=12, max_tool_calls=8, timeout=180, **options)
            for case in CASES:
                run = await execute_run(runtime, store, case[1], config)
                row = evaluate(run, case)
                with (args.output / "results.jsonl").open("a", encoding="utf-8") as results:
                    results.write(json.dumps(row, ensure_ascii=False) + "\n")
                (args.output / (run.id + ".json")).write_text(
                    json.dumps(asdict(run), ensure_ascii=False, indent=2), encoding="utf-8",
                )
                print(json.dumps(row, ensure_ascii=True), flush=True)
                if run.status == "cancelled":
                    return


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["before", "after"], required=True)
    parser.add_argument("--source", required=True, help="Git revision used for the run")
    parser.add_argument("--output", type=Path, required=True, help="New directory for raw traces and metrics")
    asyncio.run(pilot(parser.parse_args()))
