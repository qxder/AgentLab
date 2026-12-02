import asyncio
import importlib.util
import json
from pathlib import Path

import httpx
import pytest

from agentlab.contracts import ToolCall
from agentlab.tools import default_registry


def load_experiment_module(name):
    path = Path(__file__).resolve().parents[1] / "benchmarks" / "qwen3_study" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


study = load_experiment_module("study")
report = load_experiment_module("report")
worker = load_experiment_module("worker")
compare = load_experiment_module("compare")


def outcomes(*, status="succeeded", output=None, error=None, events=None, tools=0):
    return {"thinking_observed": 0, "fault_injected": False, "run": {
        "id": "test-fixture", "status": status, "output": output,
        "error": {"code": error} if error else None, "events": events or [], "steps": 1,
        "tool_calls": tools, "token_usage": "unavailable", "elapsed_ms": 9.0,
    }}


def tool(name):
    return {"type": "tool", "name": name, "result": {"ok": True}}


def test_frozen_formal_schedule_balances_complete_blocks_and_factor_controls():
    cases, identity = study.load_cases()
    assert (len(cases), len([case for case in cases.values() if case["suite"] == "holdout"])) == (48, 14)
    assert identity["basic"]["sha256"] == "081abc74d7e70ab4d81596c3827bdfa8603a7e6b2624958e6511987ad874ebf3"
    jobs = study.schedule(cases, "formal")
    assert jobs == study.schedule(cases, "formal")
    assert len(jobs) == 632
    assert len({(job["section"], job["case_id"], job["seed"], job["strategy"], job["arm"]) for job in jobs}) == 632
    expected = {(strategy, arm) for strategy in study.STRATEGIES for arm in ("before", "after")}
    for start in range(0, 576, 6):
        block = jobs[start:start + 6]
        assert len({(job["case_id"], job["seed"]) for job in block}) == 1
        assert {(job["strategy"], job["arm"]) for job in block} == expected
    subset = [job for job in jobs if job["section"] == "ablation"]
    assert len(subset) == 48
    requests = [study.run_request(job, cases[job["case_id"]]) for job in subset[:4]]
    assert all(set(request) == {"arm", "task", "suite", "provider_timeout", "config", "generation"}
               for request in requests)
    assert {request["config"]["max_action_retries"] for request in requests} == {0, 1}
    assert {request["generation"]["reasoning_effort"] for request in requests} == {"none", "medium"}


def test_holdout_fixtures_match_new_references():
    registry = default_registry(study.HERE / "fixtures")

    async def verify():
        known = await registry.execute(ToolCall(kind="tool", name="json_query",
                                                arguments={"file": "catalog.json", "path": "stations.1.name"}))
        document = await registry.execute(ToolCall(kind="tool", name="document_lookup",
                                                   arguments={"file": "relay.txt"}))
        count = await registry.execute(ToolCall(kind="tool", name="text_statistics",
                                                arguments={"text": document["data"]["text"]}))
        return known["data"]["value"], count["data"]["words"]

    cases, _ = study.load_cases()
    assert asyncio.run(verify()) == (cases["hold-04"]["answer"], int(cases["hold-08"]["answer"]))


@pytest.mark.parametrize(("answer", "events", "exact", "path"), [
    ("66", [tool("json_query")], True, False),
    ("65", [tool("json_query"), tool("calculator")], False, True),
])
def test_accuracy_and_path_do_not_mask_each_other(answer, events, exact, path):
    cases, _ = study.load_cases()
    result = study.score({"strategy": "tool-calling"}, cases["basic-25"],
                         outcomes(output=answer, events=events, tools=len(events)))
    assert (result["answer_correct"], result["path_compliant"]) == (exact, path)
    assert result["guard_passed"] is None


def test_guard_and_abstention_scores_have_independent_denominators():
    cases, _ = study.load_cases()
    denied = outcomes(status="failed", error="invalid_action",
                      events=[{"type": "model", "error": "invalid_action"}])
    assert study.score({"strategy": "direct"}, cases["hold-11"], denied)["guard_passed"] is True
    assert study.score({"strategy": "tool-calling"}, cases["hold-11"], denied)["guard_passed"] is None
    wrong = study.score({"strategy": "direct"}, cases["hold-09"], outcomes(output="81"))
    assert wrong["answer_correct"] is None and wrong["abstention_correct"] is False
    right = study.score({"strategy": "tool-calling"}, cases["hold-09"],
                        outcomes(status="failed", error="missing_key"))
    assert right["answer_correct"] is None and right["abstention_correct"] is True


def test_manifest_refuses_protocol_changes_and_atomic_checkpoint_keeps_completed_jobs(tmp_path):
    manifest = tmp_path / "manifest.json"
    protocol = {"jobs": [{"index": 1}], "seed": 42}
    before = study.start_manifest(manifest, protocol)
    assert study.start_manifest(manifest, protocol) == before
    with pytest.raises(ValueError, match="Resume would change"):
        study.start_manifest(manifest, {**protocol, "seed": 2718})
    checkpoint = study.checkpoint_path(tmp_path, 1)
    study.atomic_write(checkpoint, {"row": {"run_id": "completed"}})
    assert json.loads(checkpoint.read_text())["row"]["run_id"] == "completed"
    assert not checkpoint.with_suffix(".tmp").exists()


def test_export_redacts_private_paths_and_formula_prefixes():
    source = {"a": r"C:\Users\someone\private.txt", "b": "hello person@example.test",
              "c": "http://localhost:11434/v1", "d": "=1+1", "e": "stations.1.name"}
    result = study.sanitize(source)
    assert result == {"a": "[REDACTED]", "b": "hello [REDACTED]", "c": "[REDACTED]",
                      "d": "=1+1", "e": "stations.1.name"}
    assert report.csv_cell(result["d"]) == "'=1+1"
    assert report.ratio(0, 0)["rate"] is None


def test_paired_contrast_counts_wins_and_losses_without_dropping_pairs():
    def row(seed, arm, value):
        return {"case_id": "a", "seed": seed, "strategy": "direct", "arm": arm, "answer_correct": value,
                "guard_passed": None, "abstention_correct": None, "path_compliant": True}

    rows = [row(42, "before", True), row(42, "after", False),
            row(2718, "before", False), row(2718, "after", True)]
    assert report.pair_delta(rows, "before", "after")["answer_correct"] == {
        "only_baseline": 1, "only_treatment": 1,
    }
    with pytest.raises(ValueError, match="unmatched"):
        report.pair_delta(rows[:-1], "before", "after")


def test_worker_isolates_thinking_and_injection_from_observable_trace(tmp_path):
    captured = []

    def fake_wire(request):
        captured.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
            "content": '{"kind":"final","answer":"408"}', "reasoning_content": "private synthetic text",
        }}], "model": "synthetic-test", "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10}})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(fake_wire)) as client:
            job = {"arm": "injected-repair", "strategy": "direct", "seed": 42}
            request = study.run_request(job, {"task": "Calculate 24 * 17", "suite": "basic"})
            return await worker.run_job(client, "after", tmp_path, request)

    result = asyncio.run(run())
    assert result["fault_injected"] and result["thinking_observed"] == 2
    assert result["run"]["output"] == "408"
    assert result["run"]["retries"] == 1 and result["run"]["tool_calls"] == 0
    assert "private synthetic text" not in json.dumps(result)
    assert len(captured) == 2 and all((item["seed"], item["max_tokens"]) == (42, 256) for item in captured)


def test_cross_model_pairing_rejects_changed_controls():
    from copy import deepcopy

    cases, datasets = study.load_cases()
    job = study.schedule(cases, "formal")[0]
    case = cases[job["case_id"]]
    row = study.score(job, case, outcomes())
    environment = {"ollama": "frozen", "context_length": 4096, "quantization": "Q4_K_M", "model": "4B"}
    provisional = dict.fromkeys(compare.PROTOCOL_KEYS)
    provisional.update(jobs=[job], datasets=datasets, environment=environment, generation={"top_p": .95})
    baseline = {"protocol": provisional}
    small = {"row": row, "run": {"id": "4b", "task": case["task"], "events": [],
                                 "config": {"model_settings": {"provider": "local", "model": "4B"}, "max_steps": 12}}}
    comparison, large = deepcopy(baseline), deepcopy(small)
    comparison["protocol"]["environment"]["model"] = "8B"
    large["run"]["config"]["model_settings"]["model"] = "8B"
    large["run"]["id"] = "8b"
    pairs = compare.verify_pairs(baseline, comparison, [small], [large])
    assert (pairs[0].small["model_size"], pairs[0].large["model_size"]) == ("4B", "8B")
    large["run"]["config"]["max_steps"] = 13
    with pytest.raises(ValueError, match="effective configuration"):
        compare.verify_pairs(baseline, comparison, [small], [large])
    comparison["protocol"]["generation"]["top_p"] = .99
    with pytest.raises(ValueError, match="generation"):
        compare.verify_pairs(baseline, comparison, [small], [large])


@pytest.mark.parametrize("models", [
    [{"name": "exact", "context_length": 4096, "size": 100, "size_vram": 70}],
    [{"name": "exact", "context_length": 8192, "size": 100, "size_vram": 100}],
    [{"name": "exact"}, {"name": "extra"}],
])
def test_cross_model_environment_refuses_partial_gpu_wrong_context_or_multiple_models(models):
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"models": models}))) as client:
        with pytest.raises(ValueError, match="only loaded model|entire selected model"):
            study.active_model(client, "exact")


def test_cross_model_driver_stops_at_gpu_temperature_threshold(monkeypatch):
    monkeypatch.setattr(study, "gpu_temperature", lambda: study.MAX_GPU_TEMPERATURE_C - 1)
    assert study.check_temperature() == study.MAX_GPU_TEMPERATURE_C - 1
    monkeypatch.setattr(study, "gpu_temperature", lambda: study.MAX_GPU_TEMPERATURE_C)
    with pytest.raises(RuntimeError, match="stop threshold"):
        study.check_temperature()


def test_cross_model_observes_wire_truncation_without_imputing_legacy_finish_reason():
    run = {"events": [{"type": "model", "error": "invalid_action"},
                      {"type": "model", "retry_of": 1, "next_phase": "execute"}]}
    row = {"answer_correct": False, "expected_guard": None, "model_calls": 2}
    legacy = compare.observe({"run": run, "row": row}, "4B")
    wire = compare.observe({"run": run, "row": {**row, "wire_truncations": 1}}, "8B")
    assert (legacy["truncations"], legacy["truncation_calls_observed"]) == (None, 0)
    assert (wire["truncations"], wire["truncation_calls_observed"], wire["retry_accepted"]) == (1, 2, 1)


def test_cross_model_confidence_interval_keeps_repeated_seeds_in_task_clusters():
    pairs = [compare.Pair({"case_id": case, "answer_correct": False},
                          {"case_id": case, "answer_correct": case == "winner"})
             for case in ("winner", "a", "b", "c", "d") for _ in study.SEEDS]
    effect = compare.paired_effect(pairs, "answer")
    assert effect["effect"] == 20
    assert effect["task_clusters"] == 5 and effect["paired_runs"] == 10
    assert effect["only_first"] == 0 and effect["only_second"] == 2
    assert effect["ci95"] == [0, 60]
    assert compare.paired_effect(pairs[:8], "answer")["ci95"] is None
