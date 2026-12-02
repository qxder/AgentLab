"""Verify and analyze the matched Qwen3 4B and 8B study without rerunning either model."""

import argparse
import gzip
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from random import Random
from statistics import median, quantiles
from typing import NamedTuple

MODELS = ("4B", "8B")
STRATEGIES = ("direct", "tool-calling", "plan-execute")
SUITES = ("basic", "holdout")
REVISIONS = ("before", "after")
DRAWS = 10_000
BOOTSTRAP_SEED = 90317
MIN_CLUSTERS = 5
PROTOCOL_KEYS = (
    "stage", "python", "revisions", "datasets", "seeds", "order_seed", "generation",
    "thinking_on", "limits", "provider_timeout", "jobs",
)
SCORING_KEYS = ("section", "suite", "arm", "strategy", "seed", "case_id", "category",
                "expected_answer", "expected_path", "expected_guard", "fault_injected")


class Pair(NamedTuple):
    small: dict
    large: dict


def key(record):
    row = record["row"]
    return tuple(row[field] for field in SCORING_KEYS[:6])


def comparable_config(record):
    config = record["run"]["config"]
    return {**config, "model_settings": {k: v for k, v in config["model_settings"].items() if k != "model"}}


def verify_pairs(baseline, comparison, records_4b, records_8b):
    old, new = baseline["protocol"], comparison["protocol"]
    for field in PROTOCOL_KEYS:
        if old[field] != new[field]:
            raise ValueError(f"Protocol mismatch: {field}")
    for field in ("ollama", "context_length", "quantization"):
        if old["environment"][field] != new["environment"][field]:
            raise ValueError(f"Environment mismatch: {field}")
    first, second = ({key(record): record for record in records} for records in (records_4b, records_8b))
    if len(first) != len(records_4b) or len(second) != len(records_8b) or first.keys() != second.keys():
        raise ValueError("Mismatched or duplicate experiment cells")
    if len(first) != len(old["jobs"]):
        raise ValueError("Evidence does not cover the whole frozen schedule")
    for records in (records_4b, records_8b):
        if len({record["run"]["id"] for record in records}) != len(records):
            raise ValueError("Duplicate trace IDs")
        for record, job in zip(sorted(records, key=lambda r: r["row"]["index"]), old["jobs"], strict=True):
            if any(record["row"][field] != value for field, value in job.items()):
                raise ValueError("Checkpoint does not match its scheduled experiment cell")
    result = []
    for identifier, left in first.items():
        right = second[identifier]
        for record, manifest in ((left, old), (right, new)):
            settings = record["run"]["config"]["model_settings"]
            if settings["provider"] != "local" or settings["model"] != manifest["environment"]["model"]:
                raise ValueError("Trace provider or model differs from its manifest")
        if (left["run"]["task"] != right["run"]["task"] or comparable_config(left) != comparable_config(right)
                or any(left["row"][field] != right["row"][field] for field in SCORING_KEYS)):
            raise ValueError(f"Different task, effective configuration, or rubric for {identifier}")
        result.append(Pair(observe(left, "4B"), observe(right, "8B")))
    return result


def observe(record, model):
    row = record["row"]
    calls = [event for event in record["run"]["events"] if event["type"] == "model"]
    retries = [event for event in calls if "retry_of" in event]
    accepted = sum("next_phase" in event and "error" not in event for event in retries)
    finish_count = sum(event.get("finish_reason") is not None for event in calls)
    if "wire_truncations" in row:
        # V0.2 did not log finish_reason in its trace. Only 8B has the separate wire count there.
        truncated, observed_calls = row["wire_truncations"], row["model_calls"]
    else:
        truncated = sum(event.get("finish_reason") == "length" for event in calls)
        observed_calls = finish_count
    if row["expected_guard"] is not None:
        cohort = "guard"
    elif row["answer_correct"] is not None:
        cohort = "answer"
    else:
        cohort = "unavailable"
    return {
        **row, "model_size": model, "cohort": cohort, "retry_accepted": accepted,
        "truncations": truncated if observed_calls else None, "truncation_calls_observed": observed_calls,
    }


def rate(n, total):
    return {"n": n, "total": total, "rate": n / total if total else None}


BOOLEAN_METRICS = {"answer": "answer_correct", "path": "path_compliant", "guard": "guard_passed",
                   "abstention": "abstention_correct"}
RATE_METRICS = tuple(BOOLEAN_METRICS) + ("illegal", "truncation", "repair")
USAGE_FIELDS = ("input_tokens", "output_tokens", "total_tokens")


def counts(row, metric):
    if metric in BOOLEAN_METRICS:
        value = row[BOOLEAN_METRICS[metric]]
        return (int(value), 1) if value is not None else (0, 0)
    if metric == "illegal":
        return row["illegal_actions"], row["model_calls"]
    if metric == "truncation":
        return row["truncations"] or 0, row["truncation_calls_observed"]
    if metric == "repair":
        return row["retry_accepted"], row["retries"]
    if metric == "mean_total_tokens":
        usage = row["token_usage"]
        return (usage["total_tokens"], 1) if isinstance(usage, dict) else (0, 0)
    if metric == "mean_latency_ms":
        return row["latency_ms"], 1
    raise ValueError(metric)


def group_stats(rows):
    out = {metric: rate(*(sum(vals) for vals in zip(*(counts(row, metric) for row in rows), strict=True)))
           for metric in RATE_METRICS}
    usage = [row["token_usage"] for row in rows if isinstance(row["token_usage"], dict)]
    retry_usage = [row["retry_token_usage"] for row in rows if isinstance(row["retry_token_usage"], dict)]
    durations = sorted(row["latency_ms"] for row in rows)
    retried = [row for row in rows if row["retries"]]
    out.update(
        runs=len(rows), task_clusters=len({row["case_id"] for row in rows}),
        token_usage={field: sum(item[field] for item in usage) for field in USAGE_FIELDS} if usage else None,
        usage_known=len(usage),
        retry_token_usage={field: sum(item[field] for item in retry_usage) for field in USAGE_FIELDS}
        if retry_usage else None,
        median_ms=median(durations), p95_ms=durations[math.ceil(.95 * len(durations)) - 1],
        model_calls=sum(row["model_calls"] for row in rows),
        thinking_responses=sum(row["thinking_responses"] for row in rows),
        retries=sum(row["retries"] for row in rows), retried_runs=len(retried),
        retried_scored_successes=sum(any(row[k] is True for k in
                                        ("answer_correct", "guard_passed", "abstention_correct")) for row in retried),
        injected_tools_blocked=sum(row["fault_injected"] and row["tool_calls"] == 0
                                   and row["illegal_actions"] == 1 for row in rows),
        failures=dict(Counter(row["failure"] for row in rows if row["failure"])),
        terminal_errors=dict(Counter(row["terminal_error"] for row in rows if row["terminal_error"])),
    )
    return out


def bootstrap(clusters, unit, *, draws=DRAWS):
    """Paired percentile bootstrap of weighted rate/mean contrasts over task blocks."""
    if not clusters:
        return {"effect": None, "ci95": None, "task_clusters": 0, "unit": unit}
    matrix = [clusters[name] for name in sorted(clusters)]

    def contrast(sample):
        before_ok, before_total, after_ok, after_total = map(sum, zip(*sample, strict=True))
        return after_ok / after_total - before_ok / before_total

    point = contrast(matrix)
    interval = None
    if len(matrix) >= MIN_CLUSTERS:
        rng = Random(BOOTSTRAP_SEED)
        differences = [contrast(rng.choices(matrix, k=len(matrix))) for _ in range(draws)]
        cutoffs = quantiles(differences, n=40, method="inclusive")
        interval = (cutoffs[0], cutoffs[-1])
    factor = 100 if unit == "percentage_points" else 1
    return {"effect": point * factor, "ci95": [value * factor for value in interval] if interval else None,
            "task_clusters": len(matrix), "unit": unit}


def paired_effect(pairs, metric):
    clusters = defaultdict(lambda: [0, 0, 0, 0])
    paired_runs = 0
    only_first = only_second = 0
    for old, new in pairs:
        a, b = counts(old, metric), counts(new, metric)
        if a[1] and b[1]:
            block = clusters[old["case_id"]]
            for i, value in enumerate((*a, *b)):
                block[i] += value
            paired_runs += 1
            if metric in BOOLEAN_METRICS:
                only_first += a[0] > b[0]
                only_second += b[0] > a[0]
    unit = "percentage_points" if metric in RATE_METRICS else (
        "tokens_per_run" if metric == "mean_total_tokens" else "milliseconds_per_run"
    )
    effect = {**bootstrap(clusters, unit), "paired_runs": paired_runs}
    if metric in BOOLEAN_METRICS:
        effect.update(only_first=only_first, only_second=only_second)
    return effect


def group_pairs(pairs):
    groups = defaultdict(list)
    for pair in pairs:
        r = pair.small
        if r["section"] == "formal":
            groups["formal", r["suite"], r["arm"], r["strategy"], r["cohort"]].append(pair)
            groups["formal", r["suite"], r["arm"], "all", r["cohort"]].append(pair)
            if r["strategy"] != "direct":
                groups["formal", r["suite"], r["arm"], "tools-only", r["cohort"]].append(pair)
        else:
            groups[r["section"], "basic", r["arm"], "all", r["cohort"]].append(pair)
    return groups


def interactions(pairs):
    """Effect of model size on the within-model plan-minus-tool contrast."""
    output = []
    for suite in SUITES:
        for revision in REVISIONS:
            relevant = [pair for pair in pairs if pair.small["section"] == "formal"
                        and (pair.small["suite"], pair.small["arm"], pair.small["cohort"]) == (suite, revision, "answer")]
            lookup = {(p.small["case_id"], p.small["seed"], p.small["strategy"]): p for p in relevant}
            for metric in ("answer", "path"):
                clusters = defaultdict(lambda: [0, 0, 0, 0])
                for (case, seed, strategy), tool in lookup.items():
                    if strategy == "tool-calling":
                        plan = lookup[case, seed, "plan-execute"]
                        block = clusters[case]
                        block[0] += counts(plan.small, metric)[0] - counts(tool.small, metric)[0]
                        block[2] += counts(plan.large, metric)[0] - counts(tool.large, metric)[0]
                        block[1] += 1
                        block[3] += 1
                output.append({"suite": suite, "arm": revision, "metric": metric,
                               **bootstrap(clusters, "percentage_points")})
    return output


def optimization_effects(pairs):
    output = []
    for model, index in (("4B", 0), ("8B", 1)):
        for suite in SUITES:
            for strategy in STRATEGIES:
                r = [pair[index] for pair in pairs if pair[index]["section"] == "formal"
                     and (pair[index]["suite"], pair[index]["strategy"], pair[index]["cohort"])
                     == (suite, strategy, "answer")]
                index_by_arm = {(row["case_id"], row["seed"], row["arm"]): row for row in r}
                matched = [(row, index_by_arm[row["case_id"], row["seed"], "after"])
                           for row in r if row["arm"] == "before"]
                output.append({"model": model, "suite": suite, "strategy": strategy,
                               **paired_effect(matched, "answer")})
    return output


def ablation_effects(pairs):
    contrasts = (
        ("prompt", "legacy-prompt", "modern-no-repair"),
        ("repair", "modern-no-repair", "modern-repair"),
        ("thinking", "modern-repair", "modern-thinking"),
    )
    effects = []
    for index, model in enumerate(MODELS):
        rows = [pair[index] for pair in pairs if pair[index]["section"] == "ablation"]
        lookup = {(r["arm"], r["strategy"], r["seed"], r["case_id"]): r for r in rows}
        for factor, first, second in contrasts:
            matched = [(row, lookup[second, strategy, seed, case])
                       for (arm, strategy, seed, case), row in lookup.items() if arm == first]
            effects.append({"model": model, "factor": factor, "first_arm": first, "second_arm": second,
                            **{metric: paired_effect(matched, metric)
                               for metric in ("answer", "path", "truncation", "mean_total_tokens",
                                              "mean_latency_ms")}})
    return effects


def flatten(prefix, item):
    for key, value in item.items():
        column = prefix + key
        if isinstance(value, dict) and key not in {"failures", "terminal_errors"}:
            yield from flatten(column + "_", value)
        else:
            yield column, value


def write_rectangular_csv(path, rows):
    from report import write_csv

    columns = dict.fromkeys(key for row in rows for key in row)
    write_csv(path, [{key: row.get(key) for key in columns} for row in rows])


def export(baseline, study, output):
    from cross_figures import draw
    from report import read_records

    if output.resolve() in {baseline.resolve(), study.resolve()}:
        raise ValueError("Use a separate directory for the cross-model export")
    baseline_raw = baseline / "raw-runs.jsonl.gz"
    with gzip.open(baseline_raw, "rt", encoding="utf-8") as raw:
        first = [json.loads(line) for line in raw]
    original = json.loads((baseline / "report.json").read_text(encoding="utf-8"))["manifest"]
    manifest, second = read_records(study)
    pairs = verify_pairs(original, manifest, first, second)
    if (original["protocol"]["environment"]["model"], manifest["protocol"]["environment"]["model"]) != (
        "qwen3:4b-q4_K_M", "qwen3:8b-q4_K_M",
    ):
        raise ValueError("Expected 4B baseline and 8B comparison")
    summaries, comparisons = [], []
    keys = ("section", "suite", "arm", "strategy", "cohort")
    for labels, group in sorted(group_pairs(pairs).items()):
        scope = dict(zip(keys, labels, strict=True))
        for index, name in enumerate(MODELS):
            summaries.append({**scope, "model": name, **group_stats([pair[index] for pair in group])})
        comparisons.append({**scope, **{metric: paired_effect(group, metric)
                                       for metric in RATE_METRICS + ("mean_total_tokens", "mean_latency_ms")}})
    optimization = optimization_effects(pairs)
    interaction = interactions(pairs)
    ablation = ablation_effects(pairs)
    summary = {
        "paired_runs": len(pairs), "baseline_raw_sha256": hashlib.sha256(baseline_raw.read_bytes()).hexdigest(),
        "baseline": original, "comparison": manifest,
        "bootstrap": {"cluster": "case_id", "draws": DRAWS, "seed": BOOTSTRAP_SEED,
                      "minimum_clusters_for_interval": MIN_CLUSTERS},
        "summary": summaries, "comparisons": comparisons, "plan_tool_interaction": interaction,
        "optimization_effects": optimization, "ablation_effects": ablation,
        "temperature_samples_c": {"min": min(record["row"]["gpu_temperature_c"] for record in second),
                                  "max": max(record["row"]["gpu_temperature_c"] for record in second)},
        "file_tasks": [row for pair in pairs for row in pair
                       if row["section"] == "formal" and row["case_id"] in {"basic-20", "basic-25"}],
    }
    output.mkdir(parents=True, exist_ok=True)
    with (output / "8b-raw-runs.jsonl.gz").open("wb") as stream:
        with gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0) as raw:
            for record in second:
                raw.write((json.dumps(record, ensure_ascii=True, sort_keys=True, allow_nan=False) + "\n").encode())
    write_rectangular_csv(output / "paired-runs.csv", [
        dict(flatten("4b_", pair.small)) | dict(flatten("8b_", pair.large)) for pair in pairs
    ])
    write_rectangular_csv(output / "summary.csv", [dict(flatten("", row)) for row in summaries])
    effects = [{**row, "contrast": kind} for kind, section in (
        ("8B_minus_4B", comparisons), ("plan_tool_interaction", interaction),
        ("after_minus_before", optimization), ("ablation_second_minus_first", ablation),
    ) for row in section]
    write_rectangular_csv(output / "effects.csv", [dict(flatten("", row)) for row in effects])
    (output / "report.json").write_text(json.dumps(summary, ensure_ascii=True, indent=2, allow_nan=False) + "\n",
                                        encoding="utf-8")
    draw(output, summaries, optimization)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=Path("reports/qwen3-formal"))
    parser.add_argument("--study", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    export(options.baseline, options.study, options.output)
