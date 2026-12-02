"""Static figures for the frozen cross-model study."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import PercentFormatter

from compare import MODELS, REVISIONS, STRATEGIES, SUITES

COLORS = {"4B": "#217C87", "8B": "#7549AE"}
LABELS = {"direct": "Direct", "tool-calling": "Tool Calling", "plan-execute": "Plan & Execute"}
MARKERS = dict(zip(STRATEGIES, ("o", "s", "^"), strict=True))
ABLATION = {"legacy-prompt": "Legacy", "modern-no-repair": "Modern\nno repair",
            "modern-repair": "Modern\nrepair", "modern-thinking": "Modern\nthinking"}
FAILURE_LABELS = {"invalid_model_output": "Invalid output", "model_output_truncated": "Output truncated",
                  "invalid_action": "Illegal action", "answer_mismatch": "Answer mismatch",
                  "path_mismatch": "Path mismatch", "expected_guard_not_observed": "Guard not observed",
                  "unsupported_answer": "Unsupported answer", "step_limit_exceeded": "Step limit",
                  "max_steps_exceeded": "Step limit", "tool_budget_exceeded": "Tool budget",
                  "token_budget_exceeded": "Token budget", "timeout": "Timeout"}


def figure(title, *, rows=1, cols=1, size=(10, 4.2)):
    fig, axes = plt.subplots(rows, cols, figsize=size, layout="constrained", squeeze=False)
    fig.suptitle(title, fontsize=15, fontweight="bold")
    for ax in axes.flat:
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
    return fig, list(axes.flat)


def save(fig, directory, name):
    fig.savefig(directory / (name + ".png"), dpi=180, facecolor="white")
    plt.close(fig)


def bars(ax, labels, values, annotation=None):
    positions = range(len(labels))
    for i, model in enumerate(MODELS):
        vals = values[model]
        locations = [p + (i - .5) * .37 for p in positions]
        patches = ax.bar(locations, [v if v is not None else 0 for v in vals], .34, color=COLORS[model], label=model)
        if annotation:
            ax.bar_label(patches, labels=annotation[model], padding=3, fontsize=8)
    ax.set_xticks(list(positions), labels)
    ax.grid(axis="y", alpha=.18)


def model_legend(fig, ax):
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", frameon=False, ncol=2)


def quality(lookup, directory):
    for suite in SUITES:
        fig, axes = figure(f"{suite.title()} · exact-match answers", cols=2)
        for ax, revision in zip(axes, REVISIONS, strict=True):
            rates = {m: [lookup["formal", suite, revision, s, "answer", m]["answer"] for s in STRATEGIES]
                     for m in MODELS}
            bars(ax, [LABELS[s] for s in STRATEGIES], {m: [r["rate"] for r in rates[m]] for m in MODELS},
                 {m: [f"{r['n']}/{r['total']}" for r in rates[m]] for m in MODELS})
            ax.set(title=revision.title(), ylim=(0, 1.16), ylabel="Exact match")
            ax.yaxis.set_major_formatter(PercentFormatter(1))
        model_legend(fig, axes[0])
        save(fig, directory, suite + "-accuracy")

    fig, axes = figure("Ordered tool-path compliance · answer-bearing tasks", rows=2, cols=2, size=(10, 7.2))
    for i, suite in enumerate(SUITES):
        for j, revision in enumerate(REVISIONS):
            ax = axes[2 * i + j]
            rates = {m: [lookup["formal", suite, revision, s, "answer", m]["path"] for s in STRATEGIES[1:]]
                     for m in MODELS}
            bars(ax, [LABELS[s] for s in STRATEGIES[1:]], {m: [r["rate"] for r in rates[m]] for m in MODELS},
                 {m: [f"{r['n']}/{r['total']}" for r in rates[m]] for m in MODELS})
            ax.set(title=f"{suite.title()} · {revision}", ylim=(0, 1.16), ylabel="Exact tool path")
            ax.yaxis.set_major_formatter(PercentFormatter(1))
    model_legend(fig, axes[0])
    save(fig, directory, "tool-paths")


def optimizations(directory, effects):
    fig, axes = figure("Optimization effect · after minus before exact match", cols=2, size=(10, 4.3))
    for ax, suite in zip(axes, SUITES, strict=True):
        ax.axvline(0, color="#717782", linestyle="--", linewidth=1)
        subset = {(r["strategy"], r["model"]): r for r in effects if r["suite"] == suite}
        for i, strategy in enumerate(STRATEGIES):
            for j, model in enumerate(MODELS):
                row = subset[strategy, model]
                y = i + (j - .5) * .24
                ax.plot(row["effect"], y, "o", color=COLORS[model], label=model if i == 0 else None)
                if row["ci95"]:
                    ax.hlines(y, *row["ci95"], color=COLORS[model], linewidth=1.7)
        n = subset["direct", "4B"]["paired_runs"]
        ax.set(title=f"{suite.title()} · n={n} pairs per strategy", xlabel="Percentage points (95% task-cluster CI)",
               xlim=(-105, 105), yticks=range(3), yticklabels=[LABELS[s] for s in STRATEGIES])
        ax.invert_yaxis()
    model_legend(fig, axes[0])
    save(fig, directory, "optimization")


def ablations(lookup, directory):
    table = {m: [lookup["ablation", "basic", arm, "all", "answer", m] for arm in ABLATION] for m in MODELS}
    n = table["4B"][0]["runs"]
    fig, axes = figure(f"Natural ablation · 256 output tokens per call · n={n} per model and arm",
                       rows=2, cols=2, size=(11, 7.4))
    panels = [
        ("Exact matches (runs)", lambda r: r["answer"]["n"], str),
        ("Output tokens (total)", lambda r: r["token_usage"]["output_tokens"], lambda x: f"{x:,}"),
        ("Median latency (s)", lambda r: r["median_ms"] / 1000, lambda x: f"{x:.2f}"),
        ("Truncated model calls (count)", lambda r: r["truncation"]["n"], str),
    ]
    for ax, (label, extract, fmt) in zip(axes, panels, strict=True):
        values = {m: [extract(r) for r in table[m]] for m in MODELS}
        bars(ax, list(ABLATION.values()), values, {m: [fmt(v) for v in values[m]] for m in MODELS})
        ax.set(ylabel=label, ylim=(0, max(max(v) for v in values.values()) * 1.22 or 1))
    axes[0].set(ylim=(0, n))
    model_legend(fig, axes[0])
    save(fig, directory, "ablations")


def resource_tradeoffs(lookup, directory):
    for filename, xlabel, metric in (
        ("tokens-accuracy", "Mean total tokens / run", lambda r: r["token_usage"]["total_tokens"] / r["usage_known"]),
        ("latency-accuracy", "Median latency (s)", lambda r: r["median_ms"] / 1000),
    ):
        fig, axes = figure("Resource use and exact match · answer-bearing tasks", rows=2, cols=2, size=(10, 7.4))
        for i, suite in enumerate(SUITES):
            for j, revision in enumerate(REVISIONS):
                ax = axes[2 * i + j]
                ax.grid(alpha=.18)
                subset = {(m, s): lookup["formal", suite, revision, s, "answer", m] for m in MODELS for s in STRATEGIES}
                for (m, s), row in subset.items():
                    # A larger outline keeps coincident 4B and 8B observations distinguishable.
                    ax.scatter(metric(row), row["answer"]["rate"], marker=MARKERS[s],
                               s=106 if m == "4B" else 43, edgecolors=COLORS[m],
                               facecolors="none" if m == "4B" else COLORS[m], linewidths=1.4)
                n = subset["4B", "direct"]["runs"]
                ax.set(title=f"{suite.title()} · {revision} · n={n} per point", xlabel=xlabel,
                       ylabel="Exact match", ylim=(-.03, 1.07))
                ax.yaxis.set_major_formatter(PercentFormatter(1))
        handles = [Line2D([], [], marker="o", linestyle="none", color=COLORS[m], label=m) for m in MODELS]
        handles += [Line2D([], [], marker=MARKERS[s], linestyle="none", color="#454954", label=LABELS[s])
                    for s in STRATEGIES]
        fig.legend(handles=handles, loc="outside lower center", frameon=False, ncol=5)
        save(fig, directory, filename)


def failures(lookup, directory):
    for suite in SUITES:
        cohorts = ("answer", "guard") if suite == "basic" else ("answer", "guard", "unavailable")
        fig, axes = figure(f"{suite.title()} · benchmark failure reasons (all strategies)", rows=len(cohorts), cols=2,
                           size=(12.6, 4 * len(cohorts)))
        for i, cohort in enumerate(cohorts):
            for j, revision in enumerate(REVISIONS):
                ax = axes[2 * i + j]
                rows = {m: lookup["formal", suite, revision, "all", cohort, m] for m in MODELS}
                reasons = sorted(set().union(*(r["failures"] for r in rows.values())),
                                 key=lambda k: (-sum(r["failures"].get(k, 0) for r in rows.values()), k))
                n = rows["4B"]["runs"]
                if cohort == "guard":
                    n = rows["4B"]["guard"]["total"]
                ax.set(title=f"{cohort.title()} · {revision} · n={n} scored per model", xlabel="Runs")
                ax.xaxis.set_major_locator(plt.MaxNLocator(integer=True))
                ax.grid(axis="x", alpha=.18)
                if not reasons:
                    ax.text(.5, .5, "No failures", ha="center", va="center", transform=ax.transAxes)
                for k, model in enumerate(MODELS):
                    values = [rows[model]["failures"].get(r, 0) for r in reasons]
                    patches = ax.barh([pos + (k - .5) * .37 for pos in range(len(reasons))],
                                      values, .34, color=COLORS[model], label=model)
                    ax.bar_label(patches, labels=[str(v) if v else "" for v in values], padding=3, fontsize=8)
                ax.set_yticks(range(len(reasons)), [FAILURE_LABELS.get(r, r.replace("_", " ").capitalize())
                                                  for r in reasons])
                ax.invert_yaxis()
                ax.margins(x=.16)
        model_legend(fig, axes[0])
        save(fig, directory, "failures-" + suite)


def draw(directory, summaries, optimization):
    lookup = {(r["section"], r["suite"], r["arm"], r["strategy"], r["cohort"], r["model"]): r for r in summaries}
    with plt.rc_context({"font.family": "DejaVu Sans", "axes.labelsize": 10, "axes.titlesize": 12}):
        quality(lookup, directory)
        optimizations(directory, optimization)
        ablations(lookup, directory)
        resource_tradeoffs(lookup, directory)
        failures(lookup, directory)
