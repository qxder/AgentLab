# AgentLab formal Qwen3 evaluation

[简体中文](qwen3-formal-study.zh-CN.md) · [Frozen protocol](../benchmarks/qwen3_study/PROTOCOL.md)

## Research questions

1. Do the approved v0.3 changes improve answer accuracy and tool-path compliance under the same model and generation settings?
2. How often does each version enforce the expected guard or abstain when fixture data is absent?
3. What changes when prompt, correction, and thinking are varied separately? In particular, what happened to the two file-dependent tasks that Direct Answer previously answered incorrectly?

We expected the optimized prompt and runtime to improve exact answers and paths, phase-specific instructions to reduce output errors, and bounded correction to recover some rejections. We expected thinking to have a measurable generation cost under the shared cap. The [protocol](../benchmarks/qwen3_study/PROTOCOL.md) records hypotheses and scoring before formal execution.

## Environment and methods

- Windows, Python 3.12.14 and Ollama 0.40.19. NVIDIA RTX 5070 Ti Laptop GPU with 12,227 MiB VRAM, AMD Ryzen 9 9955HX3D, and 32 GB system RAM.
- The installed model was `qwen3:4b-q4_K_M` (Q4_K_M), digest `2bfd38a7daaf4b1037efe517ccb73d1a3bbd4822cf89f1a82be1569050a114e0`. Active context length was 4096. The runner checked the service and active model throughout.
- V0.2 `4c29579` and V0.3 `857f849` ran from isolated Git archives. Shared generation settings were temperature 0.2, top-p 0.95, output cap 256, thinking off, and seeds 42 and 2718. Provider and run timeouts were 45 s and 60 s. Defaults were 12 model calls and 8 tool calls; the guard cases supplied overrides.
- Each task–seed block interleaved all six revision and strategy combinations, with schedule seed 1729. Requests ran serially. Unscored warm-ups preceded each launch and resume. The smoke stage ran 18 jobs and demonstrated resuming after two completed jobs.
- The main study covered all 34 Basic v1.0.0 cases and 14 new holdout v1.0.0 cases. Holdout uses separate synthetic fixtures and covers eight answer tasks, two unavailable-information tasks and four guards. The prompts remained fixed. The runtime received task input only; expected outputs and scoring labels stayed in the experiment driver. The [holdout cases](../benchmarks/qwen3_study/holdout.json) and published report identify both dataset hashes.
- The natural ablation used the v0.3 runtime for all four arms and varied one factor per comparison. Ollama's reasoning mode was requested through the Chat Completions API; only a presence count is retained for verification. [Ollama compatibility reference](https://docs.ollama.com/api/openai-compatibility#v1chatcompletions)

Answer accuracy is trimmed exact match. Path compliance checks ordered dispatched tool names and successful tool results. Direct Answer's empty path is excluded from the pooled tool-strategy rate. Guard compliance and missing-information abstention have separate denominators. Illegal phase actions and other output errors are counted per model call. Provider-reported input and output tokens include retry usage where available. Latency is Runtime wall-clock time; p90 uses nearest rank.

## Formal results

All 576 scheduled formal runs completed, with 288 in each version. Correct answers increased from **73/204 (35.8%) to 132/204 (64.7%)**. Across Tool Calling and Plan-and-Execute, **85/136 (62.5%) → 99/136 (72.8%)** followed the expected path. Eligible guard passes rose **22/48 → 30/48**, and acceptable abstentions rose **6/12 → 11/12**. The accuracy gains were broad across the tool arms; Plan-and-Execute path compliance fell by one on the holdout.

| Dataset | Strategy | Exact answers, before → after | Compliant paths, before → after | Expected guards, before → after |
| --- | --- | ---: | ---: | ---: |
| Basic | Direct Answer | 14/52 → 20/52 | 52/52 → 52/52 | — |
| Basic | Tool Calling | 19/52 → 39/52 | 29/52 → 34/52 | 6/16 → 6/16 |
| Basic | Plan-and-Execute | 20/52 → 42/52 | 37/52 → 37/52 | 4/16 → 10/16 |
| Holdout | Direct Answer | 2/16 → 2/16 | 16/16 → 16/16 | 4/4 → 2/4 |
| Holdout | Tool Calling | 6/16 → 16/16 | 6/16 → 16/16 | 4/6 → 6/6 |
| Holdout | Plan-and-Execute | 12/16 → 13/16 | 13/16 → 12/16 | 4/6 → 6/6 |

| Formal resource or error metric | V0.2 | V0.3 |
| --- | ---: | ---: |
| Model calls | 681 | 777 |
| Illegal phase actions | 6/681 | 0/777 |
| Other output errors | 39/681 | 8/777 |
| Executed corrections | 0 | 5 |
| Input tokens | 860,340 | 420,506 |
| Output tokens | 24,342 | 16,501 |
| Median runtime | 1125 ms | 615 ms |

The provider reported usage for all 576 runs. V0.2 groups JSON decoding and shape failures under `invalid_model_output`; V0.3 records additional categories. The [structured report](../reports/qwen3-formal/report.json) includes per-arm failure distributions, p90 latency, per-seed results and matched wins/losses.

![Exact-match answers and tool-path compliance across datasets](../reports/qwen3-formal/quality.png)

## Ablations

| Natural ablation, 12 runs per arm | Exact answers | Output errors / calls | Corrections | Input tokens | Output tokens | Median runtime |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Legacy prompt, corrections off, thinking off | 4/12 | 4/20 | 0 | 23,082 | 882 | 703 ms |
| Modern prompt, corrections off, thinking off | 8/12 | 0/28 | 0 | 14,240 | 511 | 330 ms |
| Modern prompt, corrections on, thinking off | 8/12 | 0/28 | 0 | 14,240 | 511 | 548 ms |
| Modern prompt, corrections on, thinking on | 3/12 | 17/25 | 10 | 10,522 | 5,871 | 5937 ms |

- **Prompt.** At fixed runtime and with corrections off, the modern prompt yielded four paired gains and zero losses. Output errors fell from 4/20 to 0/28. All six tool-strategy runs followed the expected path with the modern prompt, versus zero with the legacy prompt in this subset.
- **Correction.** Neither natural thinking-off ablation arm needed a correction; answers and usage matched. The observed latency difference in those two arms cannot measure correction overhead. The separate forced-rejection probes blocked the illegal tool in all eight runs. With corrections enabled, the real model recovered the exact answer 4/4 times; the off arm scored 0/4. Four corrective calls cost 646 input and 48 output tokens. In the full formal V0.3 run, five natural corrections used 2,131 tokens. One led to a correct answer, one to a matching missing-key abstention, and three still ended with invalid outputs.
- **Thinking.** At the shared 256-token cap, the service emitted thinking fields on 25/25 model calls, with 17 truncations and seven terminal truncation failures. Exact answers fell from 8/12 to 3/12. Output tokens rose from 511 to 5,871. This measures performance when thinking and the action object share a short output budget.

![Accuracy, output tokens, and latency in the natural ablation](../reports/qwen3-formal/ablation.png)

## Failure analysis

The two previously misanswered file-dependent tasks are `basic-20` and `basic-25`. Direct Answer runs with zero tools. On both seeds, v0.2 emitted an explicit failure for each task. On both seeds, v0.3 returned `Station 1: Name` for `basic-20` (gold `Osprey`) and `2000` for `basic-25` (gold `66`). Each v0.3 run had status `succeeded` and zero tool calls. Both versions scored 0/4. V0.3 gave unsupported answers in all four runs where v0.2 abstained. The formal outputs differ from the earlier pilot's literal path and `200000`.

For these same tasks, v0.3 Tool Calling and Plan-and-Execute both returned the exact answers with the expected path on both seeds. In v0.2, Tool Calling returned an invalid output shape on all four task–seed combinations. V0.2 Plan-and-Execute retrieved `Osprey` and added words to the required answer; it returned `66` with only `json_query` on the composition task.

The prompt-only ablation reproduced the refusal change on the same V0.3 runtime with correction off. The legacy prompt abstained on all four Direct Answer probes, and the modern prompt returned unsupported answers on all four. The two holdout tasks that explicitly asked for an unavailable response or failure were both handled acceptably by Direct Answer on both seeds under both versions. This makes task wording and access to evidence important factors to control when studying abstention.

The main v0.3 failure categories were answer mismatches (45), repeat-guard errors (17 unmet expectations), explicit model failures (14), and path mismatches despite exact answers (13). Tool Calling ended on the repeat guard 19 times, including two runs on `basic-12` where it repeated the same zero-match text search. V0.2's most frequent failure categories were answer mismatch (88) and invalid model output (39). For holdout `hold-11`, both v0.3 Direct Answer probes were rejected for invalid output shape with zero tool dispatch. They miss the strict expected `invalid_action` event, which explains the Direct guard-score drop on the holdout.

## Limitations

This is a single quantized model and local service, with two seeds on a small set of synthetic tasks. The seeds reuse the same cases, so observations are correlated. Rates and matched wins/losses are descriptive. Fixed seeds still produced text variation. On seed 2718, modern Direct Answer rendered the unsupported `basic-20` answer differently across the formal and ablation stages. The active context and shared 256-token cap bound the comparison. In the thinking arm, reasoning competes for that cap. Timing depends on caching, system load and the GPU. The tool-path rubric checks names, order and tool success, so a wrong yet executable parameter may still fit that rubric. Injected recovery measures behavior conditional on a forced rejection and is reported separately from naturally occurring actions.

## Reproduction and evidence

Run from the repository root with the specified local model already available. The first command can be stopped after any completed case and run again with the same output directory. The protocol, model settings and datasets must match to resume.

```powershell
uv sync --locked --python 3.12
uv run --locked python benchmarks/qwen3_study/study.py --stage formal --output .agentlab/qwen3-reproduction
uv run --no-project --with "matplotlib==3.11.2" python benchmarks/qwen3_study/report.py --study .agentlab/qwen3-reproduction --output reports/qwen3-reproduction
```

The committed evidence contains [redacted per-run traces](../reports/qwen3-formal/raw-runs.jsonl.gz), [per-run CSV](../reports/qwen3-formal/results.csv), [summary CSV](../reports/qwen3-formal/summary.csv), and [the structured report](../reports/qwen3-formal/report.json). The raw archive includes validated observable actions, tool results, effective run settings and scores. The checkpoint database lock and local source extracts are stored under the ignored workspace directory.

In the raw archive, `row` is the scored record and `run` holds its trace. The CSV columns `section`, `suite`, `strategy`, `arm`, and `seed` identify each condition. Blank score cells are inapplicable. `terminal_error` preserves the observed code even when an expected guard passes. `failure` is a single primary unmet expectation; separate answer, path, guard and abstention columns preserve overlapping outcomes.

**Engineering checks.** Python pytest reported 79 passed and one existing Windows symlink-permission skip. TypeScript unit tests reported 16 passed, the Python/TypeScript Mock parity test covered 102 combinations, and all five Playwright checks passed using installed Edge and the Pages production build. These checks are outside the real-model statistics.
