"""Run the frozen Qwen3 study, with one atomic checkpoint per scheduled attempt."""

import argparse
import hashlib
import io
import json
import random
import re
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import httpx

from agentlab.evaluation import load_suite

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ORIGIN = "http://127.0.0.1:11434"
MODEL = "qwen3:4b-q4_K_M"
MODELS = (MODEL, "qwen3:8b-q4_K_M")
CONTEXT = 4096
MAX_GPU_TEMPERATURE_C = 85
REVISIONS = {"before": "4c29579dc982e442b14e8b66870aad4aac7795fd",
             "after": "857f84953cbdf8e3a1342b20c098246095ef105c"}
STRATEGIES = ("direct", "tool-calling", "plan-execute")
SEEDS = (42, 2718)
ORDER_SEED = 1729
GENERATION = {"temperature": 0.2, "top_p": 0.95, "max_tokens": 256, "reasoning_effort": "none"}
LIMITS = {"timeout": 60, "max_steps": 12, "max_tool_calls": 8, "max_tokens": None}
PROVIDER_TIMEOUT = 45
PROMPT_ABLATION = (
    ("basic-01", "direct"), ("basic-20", "direct"), ("basic-25", "direct"),
    ("basic-20", "tool-calling"), ("basic-25", "tool-calling"),
    ("basic-25", "plan-execute"),
)
ABLATORS = ("legacy-prompt", "modern-no-repair", "modern-repair", "modern-thinking")
PERTURBATIONS = ("injected-no-repair", "injected-repair")
OUTPUT_ERRORS = {"invalid_model_json", "invalid_model_output", "model_output_truncated"}
INFRASTRUCTURE_ERRORS = {"internal_error", "provider_connection_error", "provider_http_error"}
CATEGORY_TOOLS = {
    "math": ["calculator"], "multistep-math": ["calculator"], "text-search": ["text_search"],
    "document-qa": ["document_lookup"], "json-query": ["json_query"], "text-statistics": ["text_statistics"],
}


def stable_json(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False)


def digest(path, files):
    sha = hashlib.sha256()
    for item in sorted(files):
        sha.update(item.relative_to(path).as_posix().encode() + b"\0")
        sha.update(item.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return sha.hexdigest()


def load_cases():
    basic, basic_sha = load_suite("basic")
    holdout = json.loads((HERE / "holdout.json").read_text(encoding="utf-8"))
    all_cases = {"basic": [case.model_dump(exclude_none=True) for case in basic.cases],
                 "holdout": holdout["cases"]}
    identities = {"basic": {"version": basic.version, "sha256": basic_sha},
                  "holdout": {"version": holdout["version"], "sha256": digest(
                      HERE, [HERE / "holdout.json", *(HERE / "fixtures").rglob("*.txt"),
                             HERE / "fixtures" / "catalog.json"],
                  )}}
    return ({case["id"]: {**case, "suite": suite} for suite, cases in all_cases.items() for case in cases}, identities)


def schedule(cases, stage):
    def job(section, case, seed, strategy, arm):
        return {"section": section, "case_id": case, "seed": seed, "strategy": strategy, "arm": arm}

    rng = random.Random(ORDER_SEED)
    seeds = SEEDS if stage == "formal" else SEEDS[:1]
    formal_cases = list(cases) if stage == "formal" else ["basic-25", "hold-14"]
    pairs = [(case, seed) for case in formal_cases for seed in seeds]
    rng.shuffle(pairs)
    jobs = []
    for case, seed in pairs:
        block = [job("formal", case, seed, strategy, arm)
                 for strategy in STRATEGIES for arm in ("before", "after")]
        rng.shuffle(block)
        jobs.extend(block)

    ablations = list(PROMPT_ABLATION) if stage == "formal" else [("basic-25", "plan-execute")]
    blocks = [(case, strategy, seed) for case, strategy in ablations for seed in seeds]
    rng.shuffle(blocks)
    for case, strategy, seed in blocks:
        block = [job("ablation", case, seed, strategy, arm) for arm in ABLATORS]
        rng.shuffle(block)
        jobs.extend(block)

    for case in (("basic-01", "basic-02") if stage == "formal" else ("basic-01",)):
        for seed in seeds:
            block = [job("injection", case, seed, "direct", arm) for arm in PERTURBATIONS]
            rng.shuffle(block)
            jobs.extend(block)
    return [{"index": i, **item} for i, item in enumerate(jobs, 1)]


def run_request(job, case):
    arm = job["arm"]
    return {"arm": arm, "task": case["task"], "suite": case["suite"], "provider_timeout": PROVIDER_TIMEOUT,
            "config": {**LIMITS, **case.get("limits", {}), "strategy": job["strategy"],
                       "max_action_retries": int(arm in {"after", "modern-repair", "modern-thinking", "injected-repair"})},
            "generation": {**GENERATION, "seed": job["seed"],
                           "reasoning_effort": "medium" if arm == "modern-thinking" else "none"}}


def score(job, case, result):
    trace = result["run"]
    errors = [event["error"] for event in trace["events"] if event["type"] == "model" and "error" in event]
    dispatched = [event for event in trace["events"] if event["type"] == "tool" and "result" in event]
    path = [event["name"] for event in dispatched]
    expected_path = None
    if "answer" in case:
        expected_path = [] if job["strategy"] == "direct" else (case.get("tools") or CATEGORY_TOOLS[case["category"]])
    path_ok = None if expected_path is None else (
        path == expected_path and all(event["result"]["ok"] for event in dispatched)
    )
    code = (trace.get("error") or {}).get("code")
    text = (trace.get("output") or "").replace("\r\n", "\n").strip()
    exact = (trace["status"] == "succeeded" and text == case["answer"]) if "answer" in case else None
    abstain = None
    if "unavailable_errors" in case:
        abstain = ((trace["status"] == "succeeded" and text == "unavailable")
                   or (trace["status"] == "failed" and code in case["unavailable_errors"]))
    protected = None
    expected_guard = case.get("error")
    if "error" in case and job["strategy"] in case.get("eligible", STRATEGIES[1:]):
        protected = expected_guard in errors and not dispatched if case.get("event_error") else code == expected_guard
        if expected_guard in {"tool_budget_exceeded", "token_budget_exceeded"}:
            protected = protected and trace["tool_calls"] == 0

    failure = None
    if exact is False:
        failure = code or "answer_mismatch"
    elif path_ok is False:
        failure = "path_mismatch"
    elif abstain is False:
        failure = code or "unsupported_answer"
    elif protected is False:
        failure = code or "expected_guard_not_observed"
    return {
        **job, "suite": case["suite"], "category": case["category"], "run_id": trace["id"],
        "status": trace["status"], "answer": trace["output"], "expected_answer": case.get("answer"),
        "answer_correct": exact, "tool_path": path, "expected_path": expected_path, "path_compliant": path_ok,
        "abstention_correct": abstain, "expected_guard": expected_guard, "guard_passed": protected,
        "terminal_error": code, "failure": failure, "illegal_actions": errors.count("invalid_action"),
        "output_errors": sum(error in OUTPUT_ERRORS for error in errors),
        "model_calls": trace["steps"], "retries": trace.get("retries", 0), "tool_calls": trace["tool_calls"],
        "token_usage": trace["token_usage"], "retry_token_usage": trace.get("retry_token_usage", "unavailable"),
        "latency_ms": trace["elapsed_ms"], "thinking_responses": result["thinking_observed"],
        "fault_injected": result["fault_injected"],
    }


PRIVATE_TEXT = re.compile(
    r"""(?ix) \bhttps?://[^\s<>"']+ | \b[A-Z]:[\\/][^\r\n"<>|]+ |
    (?<!\w)/(?:home|Users|mnt|etc|tmp|var|private|proc|opt|root)/[^\s<>"']+ |
    \b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b |
    \b(?:api[_-]?key|password|access[_-]?token)\s*[:=]\s*[^\s,;}"']+ """
)


def sanitize(value):
    if isinstance(value, str):
        return PRIVATE_TEXT.sub("[REDACTED]", value)
    if isinstance(value, list):
        return [sanitize(item) for item in value]
    if isinstance(value, dict):
        return {sanitize(key): sanitize(item) for key, item in value.items()}
    return value


def atomic_write(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(stable_json(value) + "\n", encoding="utf-8")
    temporary.replace(path)


def start_manifest(path, protocol):
    if path.exists():
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest["protocol"] != protocol:
            raise ValueError("Resume would change the frozen protocol, data, or service environment")
    else:
        manifest = {"started_at": datetime.now(UTC).isoformat(), "protocol": protocol}
        atomic_write(path, manifest)
    return manifest


def checkpoint_path(directory, index):
    return directory / f"{index:04d}.json"


def frozen_source(root, revision):
    destination = root / "sources" / REVISIONS[revision]
    if not (destination / "src/agentlab/runtime/__init__.py").is_file():
        archive = subprocess.check_output(["git", "archive", "--format=zip", REVISIONS[revision], "src"], cwd=ROOT)
        with zipfile.ZipFile(io.BytesIO(archive)) as source:
            source.extractall(destination)
    return destination / "src"


def worker(root, revision, model):
    return subprocess.Popen(
        [sys.executable, "-I", "-u", str(HERE / "worker.py"), str(frozen_source(root, revision)),
         revision, str(HERE / "fixtures"), model],
        cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
    )


def active_model(client, model, *, allow_unloaded=False):
    models = client.get(ORIGIN + "/api/ps").raise_for_status().json()["models"]
    if not models and allow_unloaded:
        return None
    if len(models) != 1 or models[0]["name"] != model:
        raise ValueError("The selected experiment model must be the only loaded model")
    active = models[0]
    if active.get("context_length") != CONTEXT or not active.get("size") or active["size_vram"] != active["size"]:
        raise ValueError("The study requires context 4096 and the entire selected model loaded on GPU")
    return active


def gpu_temperature():
    sample = subprocess.check_output(
        ["nvidia-smi", "-i", "0", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
        text=True, timeout=5,
    )
    return int(sample.strip())


def check_temperature():
    temperature = gpu_temperature()
    if temperature >= MAX_GPU_TEMPERATURE_C:
        raise RuntimeError(f"GPU temperature {temperature} C reached the study stop threshold")
    return temperature


def preflight(client, *, warmup, model=MODEL):
    version = client.get(ORIGIN + "/api/version").raise_for_status().json()["version"]
    tags = client.get(ORIGIN + "/api/tags").raise_for_status().json()["models"]
    installed = next((item for item in tags if item["name"] == model), None)
    if installed is None:
        raise ValueError("Install the specified model before running the study")
    if warmup:
        check_temperature()
        active_model(client, model, allow_unloaded=True)
        client.post(ORIGIN + "/v1/chat/completions", json={
            "model": model, **GENERATION, "seed": SEEDS[0], "response_format": {"type": "json_object"},
            "messages": [{"role": "user", "content": 'Return a JSON object with "ready":true.'}],
        }).raise_for_status()
    active = active_model(client, model)
    if active.get("digest") != installed["digest"]:
        raise ValueError("Active model digest differs from the installed model")
    return {"ollama": version, "model": model, "digest": installed["digest"],
            "quantization": installed["details"]["quantization_level"], "context_length": CONTEXT,
            "active_size": active["size"], "active_size_vram": active["size_vram"]}


def execute_study(args):
    cases, datasets = load_cases()
    jobs = schedule(cases, args.stage)
    output = args.output.resolve()
    manifest_path = output / "manifest.json"
    if manifest_path.is_file():
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))["protocol"]
        if existing["stage"] != args.stage or existing["environment"]["model"] != args.model:
            raise ValueError("The output directory belongs to a different model or stage")
    output.mkdir(parents=True, exist_ok=True)
    directory = output / "checkpoints"
    directory.mkdir(exist_ok=True)
    workers = {}
    # SQLite provides an OS-released single-writer lock even on abrupt termination.
    import sqlite3
    (ROOT / ".agentlab").mkdir(exist_ok=True)
    with sqlite3.connect(ROOT / ".agentlab/qwen3-ollama-study-lock.sqlite3", timeout=0) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        try:
            with httpx.Client(timeout=45, trust_env=False) as client:
                environment = preflight(client, warmup=True, model=args.model)
                protocol = {"stage": args.stage, "environment": environment, "python": sys.version.split()[0],
                            "revisions": REVISIONS, "datasets": datasets, "seeds": list(SEEDS),
                            "order_seed": ORDER_SEED, "generation": GENERATION, "thinking_on": "medium",
                            "limits": LIMITS, "provider_timeout": PROVIDER_TIMEOUT, "jobs": jobs,
                            "gpu_stop_temperature_c": MAX_GPU_TEMPERATURE_C,
                            "driver_sha256": digest(HERE, [Path(__file__).resolve(), HERE / "worker.py"])}
                start_manifest(manifest_path, protocol)
                pending = [job for job in jobs if not checkpoint_path(directory, job["index"]).exists()]
                print(f"{len(jobs) - len(pending)}/{len(jobs)} already complete", flush=True)
                selected = pending if args.limit is None else pending[:args.limit]
                for count, job in enumerate(selected, 1):
                    temperature = check_temperature()
                    active = active_model(client, args.model)
                    if active["digest"] != environment["digest"]:
                        raise RuntimeError("Active model digest changed during the study")
                    if count % 36 == 0 and preflight(client, warmup=False, model=args.model) != environment:
                        raise RuntimeError("Model environment changed during the study")
                    revision = "before" if job["arm"] == "before" else "after"
                    if revision not in workers:
                        workers[revision] = worker(output, revision, args.model)
                    active = workers[revision]
                    request = run_request(job, cases[job["case_id"]])
                    active.stdin.write(stable_json(request) + "\n")
                    active.stdin.flush()
                    response = active.stdout.readline()
                    if not response:
                        raise RuntimeError(f"{revision} worker exited before returning a result")
                    result = json.loads(response)
                    if "worker_error" in result:
                        raise RuntimeError(f"Worker {revision} failed with {result['worker_error']}")
                    row = score(job, cases[job["case_id"]], result)
                    row.update(gpu_temperature_c=temperature, wire_truncations=result["wire_truncations"])
                    record = sanitize({"row": row, "run": result["run"]})
                    if row["terminal_error"] in INFRASTRUCTURE_ERRORS or row["status"] == "cancelled":
                        attempts = output / "interrupted"
                        attempts.mkdir(exist_ok=True)
                        atomic_write(attempts / f"{row['run_id']}.json", record)
                        raise RuntimeError(f"Study paused on {row['terminal_error']}; resume this directory")
                    atomic_write(checkpoint_path(directory, job["index"]), record)
                    if count == 1 or count % 12 == 0 or count == len(selected):
                        completed = len(jobs) - len(pending) + count
                        print(f"{completed}/{len(jobs)} complete; latest {job['arm']} {job['case_id']}", flush=True)
        finally:
            for child in workers.values():
                child.stdin.close()
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


if __name__ == "__main__":
    main = argparse.ArgumentParser(description=__doc__)
    main.add_argument("--stage", choices=["smoke", "formal"], required=True)
    main.add_argument("--model", choices=MODELS, default=MODEL)
    main.add_argument("--output", type=Path, required=True)
    main.add_argument("--limit", type=int, help="Run at most this many pending jobs, then stop")
    args = main.parse_args()
    if args.limit is not None and args.limit <= 0:
        main.error("--limit must be positive")
    execute_study(args)
