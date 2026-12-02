# AgentLab 0.3.0

[简体中文](README.zh-CN.md)

AgentLab is an MIT-licensed framework for running, inspecting, and comparing language-model agents. It serves AI engineers, students, and researchers who need to see why a run failed, compare strategies under the same constraints, and reproduce an experiment. The Python runtime implements the action loop directly.

## Interactive demo

**[GitHub Pages demo target](https://qxder.github.io/AgentLab/)** · [Research page target](https://qxder.github.io/AgentLab/#research) · [Web setup and screenshots](docs/web.md)

The public build runs a deterministic Mock in your browser. Open the Playground, run the two-tool example, and inspect the plan, JSON query, and calculation. Compare all three strategies or run the 34-case benchmark. The demo uses no credentials or backend. The Pages workflow is manual, with publication pending.

```powershell
Set-Location web
npm.cmd ci
npm.cmd run dev
```

Open `http://127.0.0.1:5173`. For the local Python backend, start `uv run agentlab --db .agentlab/web.sqlite3 serve` from the repository root. Run `npm.cmd run dev:local` from `web/` and switch to **Local Full Mode** in the toolbar. The local API uses Mock by default and can enable server-configured model providers.

## Python CLI

Use Python 3.12 and uv. The default Mock provider runs offline after dependencies are installed.

```powershell
uv sync --locked --python 3.12
uv run agentlab run --task "Calculate 24 * 17" --provider mock --strategy tool-calling
uv run agentlab history --limit 5
uv run agentlab trace --run-id RUN_ID --format jsonl --output trace.jsonl
uv run agentlab benchmark --provider mock --suite basic --output benchmark.json
uv run agentlab compare --providers mock --strategies direct,tool-calling,plan-execute
uv run agentlab history --reports
uv run agentlab report --report-id REPORT_ID
uv run pytest -q
```

Copy the run or report ID from the command output. Runs and reports are saved in `.agentlab/experiments.sqlite3`. Set a separate database with `agentlab --db PATH <command>`. Exports create new files.

## Runtime, models, and tools

| Strategy | Execution path |
| --- | --- |
| `direct` | The provider returns an answer in one turn. |
| `tool-calling` | The provider chooses a tool, observes its response, and continues. |
| `plan-execute` | The provider proposes a plan, completes each step, and synthesizes the answer. |

All three share action validation, budgets, timing, and tracing. Five read-only tools cover arithmetic, literal text search, fixture document lookup, JSON queries, and text statistics. The Mock provider is a deterministic protocol simulator. An OpenAI-compatible adapter and a loopback adapter for Ollama-style services share the same action contract. See [model configuration](docs/providers.md).

## Local API

```powershell
uv sync --locked --extra api
uv run agentlab serve
Invoke-RestMethod http://127.0.0.1:8000/health
```

Open [Swagger UI](http://127.0.0.1:8000/docs) while the server is running. The API exposes run submission, status, trace, history, cancellation, and benchmark reports. Mock is enabled by default. See [API usage and security](docs/security.md).

## Evaluation and documentation

The original `basic` suite has 26 answer cases and 8 guard cases. Browser and Python Mock outputs agree across all 102 strategy–case pairs. The formal local Qwen3 study pairs v0.2 and v0.3 over Basic and an independent holdout, with separate ablations and published redacted traces. [Formal study](docs/qwen3-formal-study.md) · [Real-model pilot report](docs/real-model-evaluation-v0.3.0.md) · [V0.2 web validation](docs/validation-v0.2.0.md) · [Evaluation protocol](docs/evaluation.md)

The Research page explores 632 matched Qwen3 4B and 8B pairs with filters, resource plots, task-cluster confidence intervals, and replayable failure traces. Open `/#research` in the local dev server or `/AgentLab/#research` in the Pages build. The dashboard reads static real-model archives and runs without Ollama or FastAPI. [Cross-model study](docs/qwen3-cross-model.md) · [Dashboard acceptance report](docs/validation-v0.3.0-research.md)

| Topic | Document |
| --- | --- |
| Business needs, design decisions, and acceptance | [Requirements traceability](docs/requirements.md) |
| Architecture and execution flow | [Architecture](docs/architecture.md) |
| Provider settings | [Model configuration](docs/providers.md) |
| Reproducible experiments | [Benchmark guide](docs/evaluation.md) |
| Workbench, Pages build, and video guide | [Web guide](docs/web.md) · [录屏指南](docs/demo-video.zh-CN.md) |
| API commands and boundaries | [API and security](docs/security.md) |
| Beginner walkthrough in Chinese | [核心代码讲解](docs/core-walkthrough.zh-CN.md) |
| Milestones and dependencies | [Roadmap](docs/roadmap.md) · [Dependencies](docs/dependencies.md) |
| Version history and license | [Changelog](CHANGELOG.md) · [MIT License](LICENSE) |
