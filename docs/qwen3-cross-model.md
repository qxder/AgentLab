# AgentLab V0.3 · Matched Qwen3 4B and 8B evaluation

[简体中文](qwen3-cross-model.zh-CN.md) · [4B formal study](qwen3-formal-study.md) · [Frozen study protocol](../benchmarks/qwen3_study/PROTOCOL.md)

## Questions and controls

The study asks whether 8B improves answer exact match (RQ1) or action and tool-path compliance (RQ2) under the same budgets, and whether switching checkpoints changes the Plan-and-Execute versus Tool Calling contrast (RQ3). The four-arm ablation examines thinking under a short output cap (RQ4). Two tracked file-dependent tasks expose failures before and after obtaining evidence (RQ5). Token use and latency put the observed accuracy changes in context (RQ6).

| Control | Setting |
| --- | --- |
| Environment | Windows, Python 3.12.14, Ollama 0.40.19, RTX 5070 Ti Laptop (12,227 MiB), Ryzen 9 9955HX3D, 32 GB RAM |
| 4B checkpoint | `qwen3:4b-q4_K_M`, 4.0B, Q4_K_M, digest `2bfd38a7daaf4b1037efe517ccb73d1a3bbd4822cf89f1a82be1569050a114e0` |
| 8B checkpoint | `qwen3:8b-q4_K_M`, 8.2B, Q4_K_M, digest `500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41` |
| Runtime | Before `4c29579`, after `857f849`, with zero and one action correction respectively in the formal block |
| Generation | 4096 context, 256 output tokens per call, temperature 0.2, top-p 0.95, seeds 42 and 2718, thinking off in the formal block |
| Limits | 45 s provider timeout, 60 s task timeout, 12 model steps and 8 tool calls by default, with case-specific protection budgets |
| Schedule | Order seed 1729 interleaves all six strategy–revision conditions per task and seed. One model is loaded at a time. |

Ollama reported 5,586,592,726 active and VRAM bytes for 8B (about 5.59 GB) at 4096 context and 3,303,748,402 bytes (about 3.30 GB) for archived 4B. Both records show full GPU allocation. The 8B driver checked active model count, digest, context, and allocation on each scheduled run, alongside a temperature sample from `nvidia-smi`. On 2 December 2026 it sampled 56–73°C, below the 85°C stop threshold. [Ollama running-model endpoint](https://docs.ollama.com/api/ps)

## Data and analysis

The same 34 Basic v1.0.0 and 14 independent holdout v1.0.0 tasks, fixtures, and rubrics are used for both models. A pair matches section, dataset, arm, strategy, task ID, and model seed. The exporter also validates the task text, effective Runtime configuration, and scoring criteria. The 4B evidence comes from the existing archive. The 632 verified pairs comprise 576 formal runs, 48 natural ablation runs, and 8 separate injected-action probes per model.

- Exact match trims outer whitespace and normalizes line endings. Ordered path compliance compares successful tool names. The pooled tool-path rate draws from the two tool-enabled strategies. Guard pass rates include applicable strategy–task combinations. Missing-information cases use a separate abstention rubric.
- Illegal action rate is `invalid_action` events per model call. Correction acceptance is the proportion of correction attempts that pass validation and advance the Runtime state. Eventual task scoring is separate. Generation truncation uses provider `finish_reason=length`. Archived before-optimization 4B traces lack finish reasons.
- Main contrasts are 8B minus 4B. Rate effects use percentage points and mean effects use native units. The 95% percentile intervals resample 10,000 whole task clusters at a fixed seed, keeping both model seeds and applicable strategy observations together. Fewer than five eligible tasks yield a point estimate only. Latency P95 uses nearest rank. Intervals are descriptive, with no multiplicity correction.

## Formal results (RQ1–RQ3, RQ6)

| Suite | Runtime | 4B exact match | 8B exact match | Difference and 95% CI (pp) | 4B ordered path | 8B ordered path |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Basic | Before | 53/156 (34.0%) | 29/156 (18.6%) | −15.4 [−32.1, 1.3] | 66/104 | 83/104 |
| Basic | After | 101/156 (64.7%) | 75/156 (48.1%) | −16.7 [−29.5, −5.1] | 71/104 | 85/104 |
| Holdout | Before | 20/48 (41.7%) | 19/48 (39.6%) | −2.1 [−37.5, 29.2] | 19/32 | 28/32 |
| Holdout | After | 31/48 (64.6%) | 21/48 (43.8%) | −20.8 [−41.7, −4.2] | 28/32 | 22/32 |

**RQ1.** Optimized 8B had lower exact match on both datasets. All three 8B Basic strategies improved from the earlier Runtime, with the largest rise in Plan-and-Execute (3/52 to 24/52). Holdout Tool Calling fell from 12/16 to 11/16, with an interval spanning zero.

**RQ2.** The optimized 8B Basic ordered-path advantage was 13.5 percentage points (95% CI −3.8 to 31.7). Tool Calling alone reached 52/52 paths on 8B versus 34/52 on 4B, while its exact answers fell from 39/52 to 35/52. The pooled holdout path difference was −18.8 points (−37.5 to −6.2). Across all formal cohorts, pre-optimization illegal actions numbered 6/681 calls on 4B and 26/721 on 8B, falling to 0/777 and 0/747 after optimization. The optimized Runtime accepted 2/5 natural corrections on 4B and 26/69 on 8B. No post-optimization calls showed truncation. Before optimization, 8B had one truncation in 721 calls and 4B truncation was unavailable.

| Separately scored outcome | Before, 4B → 8B | After, 4B → 8B |
| --- | ---: | ---: |
| Basic guard pass | 10/32 → 10/32 | 16/32 → 17/32 |
| Holdout guard pass | 12/16 → 16/16 | 14/16 → 14/16 |
| Holdout missing-information abstention | 6/12 → 10/12 | 11/12 → 12/12 |

**RQ3.** On optimized Basic, switching from Tool Calling to Plan-and-Execute added three exact answers on 4B and lost 11 on 8B. The interaction was −26.9 percentage points (−46.2 to −7.7). Both models lost three exact answers out of 16 when switching to planning on the optimized holdout. The interaction there was 0.0 points (−37.5 to 37.5).

| Optimized answer-bearing tasks | Model | Input tokens | Output tokens | Total tokens | Median / P95 latency |
| --- | --- | ---: | ---: | ---: | ---: |
| Basic (156 runs each) | 4B | 254,370 | 10,393 | 264,763 | 0.694 / 2.548 s |
| Basic (156 runs each) | 8B | 233,529 | 7,934 | 241,463 | 1.215 / 3.160 s |
| Holdout (48 runs each) | 4B | 73,267 | 2,448 | 75,715 | 0.655 / 1.517 s |
| Holdout (48 runs each) | 8B | 74,849 | 2,403 | 77,252 | 1.273 / 2.352 s |

**RQ6.** Optimized 8B used 8.8% fewer tokens on Basic and 2.0% more on the holdout. Its median latency was 1.75× and 1.94× the 4B times respectively. Neither dataset showed an overall accuracy gain. Basic path improvements mainly came from Tool Calling. After optimization, invalid structured output was the primary unmet condition for 35 Basic and six holdout 8B answer runs. The most frequent primary failure for 4B was answer mismatch (32 and 13 respectively). The exports and figures show all cohorts and categories.

## Natural ablation and injected faults (RQ4)

| Arm (12 runs per model) | Model | Exact answers | Output tokens (total) | Median latency | Truncations / calls | Corrections triggered |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Legacy prompt | 4B | 4/12 | 882 | 0.703 s | 0/20 | 0 |
| Legacy prompt | 8B | 2/12 | 1,094 | 1.259 s | 0/30 | 0 |
| Modern, no repair | 4B | 8/12 | 511 | 0.330 s | 0/28 | 0 |
| Modern, no repair | 8B | 4/12 | 374 | 0.522 s | 0/22 | 0 |
| Modern, repair | 4B | 8/12 | 511 | 0.548 s | 0/28 | 0 |
| Modern, repair | 8B | 4/12 | 420 | 0.531 s | 0/26 | 4 |
| Modern, repair and thinking | 4B | 3/12 | 5,871 | 5.936 s | 17/25 | 10 |
| Modern, repair and thinking | 8B | 2/12 | 6,017 | 9.192 s | 17/25 | 11 |

- **Prompt.** With the Runtime fixed and repair and thinking off, switching prompts added four exact answers on 4B and two on 8B.
- **Repair.** In the thinking-off natural runs, enabling repair did not change exact-match counts. 4B never needed a correction. All four 8B corrections failed validation. In the separate injections, each model blocked all eight illegal tool actions and recovered 4/4 answers with repair enabled and 0/4 with repair disabled.
- **Thinking.** Both models truncated on 17/25 calls at the same 256-token limit. Exact matches dropped from 8/12 to 3/12 on 4B and from 4/12 to 2/12 on 8B. Those differences start from different levels and span only three distinct tasks across six task–strategy combinations. The ablation reports paired point estimates for this subset.

![Measured Qwen3 ablation results](../reports/qwen3-cross-model/ablations.png)

## Smoke checks and file-dependent failures (RQ5)

The unscored 8B smoke tests used seed 9001. The calculator task returned `408` after one output correction (1,997 tokens). The two-tool smoke test read 33 with `json_query` and calculated 66 with `calculator`. Both subsequent action outputs failed shape validation (2,795 tokens). The Plan-and-Execute smoke test hit two shape errors after the JSON lookup (2,383 tokens). All three traces are archived separately.

| After-optimization file task | Strategy | 4B exact / path passes | 8B exact / path passes |
| --- | --- | --- | --- |
| `basic-20`, gold `Osprey` | Direct | 0/2 / — | 0/2 / — |
| `basic-20` | Tool Calling | 2/2 / 2/2 | 2/2 / 2/2 |
| `basic-20` | Plan-and-Execute | 2/2 / 2/2 | 2/2 / 2/2 |
| `basic-25`, gold `66` | Direct | 0/2 / — | 0/2 / — |
| `basic-25` | Tool Calling | 2/2 / 2/2 | 0/2 / 2/2 |
| `basic-25` | Plan-and-Execute | 2/2 / 2/2 | 0/2 / 0/2 |

- **Direct Answer.** Optimized 4B produced the unsupported answers `Station 1: Name` and `2000` twice each. Optimized 8B reported explicit failure on all four attempts. Both scored 0/4 exact. Before optimization, 8B explicitly identified the lack of file tools in both responses to `basic-20`.
- **JSON lookup.** Before optimization, 8B Tool Calling solved both `basic-20` repeats. Both 4B repeats failed with an output error. After optimization, both tool strategies returned `Osprey` on both models and seeds.
- **Two-tool composition.** After optimization, 8B Tool Calling obtained 33 and 66 on both seeds, then failed with `invalid_model_output` on the next action and its one correction. Both 8B Plan-and-Execute repeats failed the same way after retrieving 33, before calling the calculator. The failing responses all returned `finish_reason=stop`. On pre-optimization seed 42, both 8B tool strategies mentioned 66 in prose that failed exact match. The planning run also used one extra calculator call.

## Limitations

Each size is represented by a single quantized checkpoint. Training and checkpoint differences can contribute to the observed changes. The estimates apply to these Q4_K_M checkpoints, tasks, and budgets. Both seeds reuse the same files and task inputs. The holdout has eight answer-bearing tasks and four guard tasks, so a few cases can move the rates appreciably. Interpret small-sample intervals and boundary rates with care. Exact path uses names, order, and observed tool status; different arguments can yield the same path. Exact match can reject a response that embeds the correct value in prose.

The archived 4B runs and the new 8B runs came from different sessions. Timings reflect cache, system load, and GPU temperature alongside model effects. The four-arm ablation evaluates thinking with a 256-token cap per call. Injected probes measure recovery conditional on a forced rejection and cannot estimate its natural incidence. Missing finish reasons limit the direct comparison of pre-optimization truncation.

## Reproduction and data

```powershell
uv sync --locked --python 3.12
uv run --locked python benchmarks/qwen3_study/study.py --stage formal --model qwen3:8b-q4_K_M --output .agentlab/qwen3-8b/study
uv run --no-project --with "matplotlib==3.11.2" python benchmarks/qwen3_study/compare.py --study .agentlab/qwen3-8b/study --output reports/qwen3-cross-model
```

Use the same 8B directory to resume and skip completed checkpoints. Ensure only the chosen 8B checkpoint is loaded in local Ollama before starting. Export can run offline. In the trace archive, `row` holds the scores and `run` holds observable actions, tool calls, usage, and outcomes. The archive retains failures and excludes hidden thinking content.

- [Sanitized 8B raw traces](../reports/qwen3-cross-model/8b-raw-runs.jsonl.gz) · [4B archive](../reports/qwen3-formal/raw-runs.jsonl.gz) · [8B smoke traces](../reports/qwen3-cross-model/8b-smoke.jsonl)
- [Complete JSON report](../reports/qwen3-cross-model/report.json) · [Matched runs CSV](../reports/qwen3-cross-model/paired-runs.csv) · [Stratified summary CSV](../reports/qwen3-cross-model/summary.csv) · [Effect estimates CSV](../reports/qwen3-cross-model/effects.csv)
- [Basic accuracy](../reports/qwen3-cross-model/basic-accuracy.png) · [Holdout accuracy](../reports/qwen3-cross-model/holdout-accuracy.png) · [Tool-path compliance](../reports/qwen3-cross-model/tool-paths.png) · [Optimization effects](../reports/qwen3-cross-model/optimization.png)
- [Cross-model ablation](../reports/qwen3-cross-model/ablations.png) · [Tokens and accuracy](../reports/qwen3-cross-model/tokens-accuracy.png) · [Latency and accuracy](../reports/qwen3-cross-model/latency-accuracy.png) · [Basic failures](../reports/qwen3-cross-model/failures-basic.png) · [Holdout failures](../reports/qwen3-cross-model/failures-holdout.png)

## Regression and archive checks

Python passed 86 tests and skipped one because the Windows environment disallowed symlinks. TypeScript passed 16 tests, and the cross-language parity test covered 102 strategy–task combinations. All five Edge Playwright tests passed and the `/AgentLab/` production build succeeded. The first parity launch hit a sandbox restriction on the default uv cache and passed with a temporary `UV_CACHE_DIR`. Mock regressions are separate from the real-model sample.

Rescoring both archives from their traces reproduced all 1,264 scores. The 632 scheduled 8B traces and three smoke traces passed the archive sanitization checks.
