"""Export auditable results and standalone figures from a completed study directory."""

import argparse
import csv
import gzip
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

FOCUS = {"basic-20", "basic-25"}


def read_records(directory):
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    plan = manifest["protocol"]["jobs"]
    if manifest["protocol"]["stage"] != "formal":
        raise ValueError("Publication exports require the formal study profile")
    records = []
    for job in plan:
        path = directory / "checkpoints" / f"{job['index']:04d}.json"
        if not path.is_file():
            raise ValueError(f"Formal study is incomplete at checkpoint {job['index']}")
        record = json.loads(path.read_text(encoding="utf-8"))
        row, run = record["row"], record["run"]
        if any(row[key] != value for key, value in job.items()) or row["run_id"] != run["id"]:
            raise ValueError(f"Checkpoint {job['index']} does not match its schedule")
        if run["config"]["model_settings"]["provider"] != "local" or run["status"] in {"running", "cancelled"}:
            raise ValueError(f"Unexpected provider or incomplete run in checkpoint {job['index']}")
        records.append(record)
    if len({record["row"]["run_id"] for record in records}) != len(records):
        raise ValueError("Duplicate run IDs in the formal study")
    return manifest, records


def ratio(numerator, denominator):
    return {"n": numerator, "total": denominator, "rate": numerator / denominator if denominator else None}


def tally(rows, key):
    graded = [row[key] for row in rows if row[key] is not None]
    return ratio(sum(graded), len(graded))


def summarize(rows):
    usage = [row["token_usage"] for row in rows if isinstance(row["token_usage"], dict)]
    retry_usage = [row["retry_token_usage"] for row in rows if isinstance(row["retry_token_usage"], dict)]
    durations = sorted(row["latency_ms"] for row in rows)
    calls = sum(row["model_calls"] for row in rows)
    faults = [row for row in rows if row["fault_injected"]]
    return {
        "runs": len(rows),
        "answer": tally(rows, "answer_correct"), "path": tally(rows, "path_compliant"),
        "abstention": tally(rows, "abstention_correct"), "protection": tally(rows, "guard_passed"),
        "joint_answer_path": ratio(sum(row["answer_correct"] and row["path_compliant"] for row in rows
                                       if row["answer_correct"] is not None),
                                   sum(row["answer_correct"] is not None for row in rows)),
        "illegal_actions": ratio(sum(row["illegal_actions"] for row in rows), calls),
        "output_errors": ratio(sum(row["output_errors"] for row in rows), calls),
        "model_calls": calls,
        "retries": sum(row["retries"] for row in rows), "tool_calls": sum(row["tool_calls"] for row in rows),
        "thinking_responses": sum(row["thinking_responses"] for row in rows),
        "injected_rejection_blocked": ratio(sum(row["illegal_actions"] == 1 and row["tool_calls"] == 0 for row in faults),
                                            len(faults)),
        "usage_known": len(usage),
        "retry_usage_known": len(retry_usage),
        "token_usage": {field: sum(item[field] for item in usage)
                        for field in ("input_tokens", "output_tokens", "total_tokens")} if usage else None,
        "retry_token_usage": {field: sum(item[field] for item in retry_usage)
                              for field in ("input_tokens", "output_tokens", "total_tokens")} if retry_usage else None,
        "latency_ms": {"median": median(durations), "p90": durations[math.ceil(0.9 * len(durations)) - 1],
                       "total": sum(durations)},
        "failures": dict(Counter(row["failure"] for row in rows if row["failure"])),
        "terminal_errors": dict(Counter(row["terminal_error"] for row in rows if row["terminal_error"])),
    }


def pair_delta(rows, baseline, treatment):
    def key(row):
        return row["case_id"], row["seed"], row["strategy"]

    first = {key(row): row for row in rows if row["arm"] == baseline}
    second = {key(row): row for row in rows if row["arm"] == treatment}
    if first.keys() != second.keys():
        raise ValueError("Study contrast has unmatched scheduled runs")
    output = {}
    for metric in ("answer_correct", "path_compliant", "guard_passed", "abstention_correct"):
        cells = Counter()
        for identifier, left in first.items():
            a, b = left[metric], second[identifier][metric]
            if a is not None and b is not None:
                cells[("only_treatment" if b else "only_baseline") if a != b else
                      ("both_pass" if a else "both_fail")] += 1
        output[metric] = dict(cells)
    return output


def aggregation(manifest, rows):
    formal = [row for row in rows if row["section"] == "formal"]
    groups = defaultdict(list)
    for row in rows:
        if row["section"] == "formal":
            groups["formal", row["suite"], row["arm"], row["strategy"]].append(row)
            if row["strategy"] != "direct":
                groups["formal-tool-pool", row["suite"], row["arm"], "tools-only"].append(row)
        else:
            groups[row["section"], "basic", row["arm"], "all"].append(row)
    summaries = [{"section": section, "suite": suite, "arm": arm, "strategy": strategy, **summarize(group)}
                 for (section, suite, arm, strategy), group in sorted(groups.items()) if group]
    contrasts = []
    for suite in ("basic", "holdout"):
        for strategy in ("direct", "tool-calling", "plan-execute"):
            group = [row for row in formal if row["suite"] == suite and row["strategy"] == strategy]
            contrasts.append({"section": "formal", "suite": suite, "strategy": strategy,
                              "baseline": "before", "treatment": "after", **pair_delta(group, "before", "after")})
    contrasts += [
        {"section": section, "baseline": before, "treatment": after,
         **pair_delta([row for row in rows if row["section"] == section], before, after)}
        for section, before, after in (
            ("ablation", "legacy-prompt", "modern-no-repair"),
            ("ablation", "modern-no-repair", "modern-repair"),
            ("ablation", "modern-repair", "modern-thinking"),
            ("injection", "injected-no-repair", "injected-repair"),
        )
    ]
    seeds = [{"seed": seed, "arm": arm, "suite": suite,
              **summarize([row for row in formal if (row["seed"], row["arm"], row["suite"]) == (seed, arm, suite)])}
             for seed in manifest["protocol"]["seeds"] for arm in ("before", "after")
             for suite in ("basic", "holdout")]
    return {"manifest": manifest, "summary": summaries, "paired_comparisons": contrasts,
            "by_seed": seeds, "focus": [row for row in rows if row["case_id"] in FOCUS
                                      and row["strategy"] == "direct" and row["section"] != "injection"]}


def csv_cell(value):
    if isinstance(value, str):
        first = value.lstrip()[:1]
        return "'" + value if first in ("=", "+", "-", "@") else value
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=True, sort_keys=True)
    return value


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({key: csv_cell(value) for key, value in row.items()} for row in rows)


def flatten_summary(summary):
    flat = {}
    for key, value in summary.items():
        if isinstance(value, dict) and "total" in value and all(k in value for k in ("n", "rate")):
            flat.update({key + "_" + field: value[field] for field in ("n", "total", "rate")})
        elif key in {"token_usage", "retry_token_usage"}:
            flat.update({key + "_" + field: value.get(field) if value else None
                         for field in ("input_tokens", "output_tokens", "total_tokens")})
        elif key == "latency_ms":
            flat.update({field + "_latency_ms": amount for field, amount in value.items()})
        else:
            flat[key] = value
    return flat


def make_figures(output, summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.axisbelow": True})
    colors = ("#405877", "#098074")
    strategies = ("direct", "tool-calling", "plan-execute")
    lookup = {(item["section"], item["suite"], item["arm"], item["strategy"]): item for item in summary}
    fig, axes = plt.subplots(2, 2, figsize=(10, 6), sharey=True, layout="constrained")
    for col, (suite, label) in enumerate((("basic", "Basic"), ("holdout", "Holdout"))):
        for idx, (metric, title) in enumerate((("answer", "Exact-match answers"), ("path", "Compliant tool paths"))):
            ax = axes[idx, col]
            selected = strategies if metric == "answer" else strategies[1:]
            for arm_i, arm in enumerate(("before", "after")):
                stats = [lookup["formal", suite, arm, strategy][metric] for strategy in selected]
                bars = ax.bar([i + (arm_i - .5) * .34 for i in range(len(selected))],
                              [row["rate"] * 100 for row in stats], .33, color=colors[arm_i], label=arm.title())
                ax.bar_label(bars, [f'{row["n"]}/{row["total"]}' for row in stats], padding=4, fontsize=8)
            ax.set(xticks=list(range(len(selected))), xticklabels=[item.replace("-", " ") for item in selected],
                   ylim=(0, 115), yticks=(0, 25, 50, 75, 100), title=f"{label} · {title}")
            ax.grid(axis="y", alpha=.18)
            if col == 0:
                ax.set_ylabel("Percent")
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc="outside lower center", frameon=False, ncols=2)
    fig.suptitle("Local Qwen3 4B · paired formal evaluation", fontsize=15, fontweight="bold")
    fig.savefig(output / "quality.png", dpi=180)
    plt.close(fig)

    arms = ("legacy-prompt", "modern-no-repair", "modern-repair", "modern-thinking")
    labels = ["Legacy\nprompt", "Modern,\nno repair", "Modern,\nrepair", "Modern,\nthinking"]
    rows = [lookup["ablation", "basic", arm, "all"] for arm in arms]
    fig, axes = plt.subplots(1, 3, figsize=(11, 4), layout="constrained")
    for ax, values, display, title, limit in (
        (axes[0], [row["answer"]["n"] for row in rows],
         [f'{row["answer"]["n"]}/{row["answer"]["total"]}' for row in rows], "Exact-match answers", 12),
        (axes[1], [row["token_usage"]["output_tokens"] for row in rows], None, "Output tokens, summed", None),
        (axes[2], [row["latency_ms"]["median"] / 1000 for row in rows],
         [f'{row["latency_ms"]["median"] / 1000:.2f}' for row in rows], "Median seconds per run", None),
    ):
        bars = ax.bar(range(4), values, color=("#405877", "#7995ad", "#098074", "#b25f32"))
        ax.bar_label(bars, labels=display, padding=4, fontsize=8)
        ax.set(xticks=range(4), xticklabels=labels, title=title)
        ax.set_ylim(0, limit or max(values + [1]) * 1.24)
        ax.grid(axis="y", alpha=.18)
    fig.suptitle("Natural ablations · 12 runs per arm", fontsize=15, fontweight="bold")
    fig.savefig(output / "ablation.png", dpi=180)
    plt.close(fig)


def export(directory, output):
    manifest, records = read_records(directory)
    rows = [record["row"] for record in records]
    report = aggregation(manifest, rows)
    output.mkdir(parents=True, exist_ok=True)
    with (output / "raw-runs.jsonl.gz").open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as archive:
            for record in records:
                archive.write((json.dumps(record, ensure_ascii=True, sort_keys=True, allow_nan=False) + "\n").encode())
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=True, indent=2, allow_nan=False) + "\n",
                                        encoding="utf-8")
    write_csv(output / "results.csv", rows)
    write_csv(output / "summary.csv", [flatten_summary(entry) for entry in report["summary"]])
    make_figures(output, report["summary"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    export(args.study, args.output)
