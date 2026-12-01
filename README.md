# AgentLab 0.1.0

[简体中文](README.zh-CN.md)

AgentLab is an MIT-licensed framework for running, inspecting, and comparing language-model agents. It serves AI engineers, students, and researchers who need to see why a run failed, compare strategies under the same constraints, and reproduce an experiment. The Python runtime implements the action loop directly.

## Quick start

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

The original `basic` suite has 26 answer cases and 8 guard cases. The published example is a Mock simulation. External and local LLM integrations have transport tests and await a live model run. See the [validation report](docs/validation-v0.1.0.md) and [evaluation protocol](docs/evaluation.md).

| Topic | Document |
| --- | --- |
| Business needs, design decisions, and acceptance | [Requirements traceability](docs/requirements.md) |
| Architecture and execution flow | [Architecture](docs/architecture.md) |
| Provider settings | [Model configuration](docs/providers.md) |
| Reproducible experiments | [Benchmark guide](docs/evaluation.md) |
| API commands and boundaries | [API and security](docs/security.md) |
| Beginner walkthrough in Chinese | [核心代码讲解](docs/core-walkthrough.zh-CN.md) |
| Milestones and dependencies | [Roadmap](docs/roadmap.md) · [Dependencies](docs/dependencies.md) |
| Version history and license | [Changelog](CHANGELOG.md) · [MIT License](LICENSE) |
