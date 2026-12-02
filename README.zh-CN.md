# AgentLab 0.3.0

[English](README.md)

AgentLab 是一个采用 MIT 许可证的 Agent 实验框架。面向 AI 工程师、学生和研究者，帮助查看任务为何失败、在相同条件下比较不同策略，以及复现以前的实验。核心执行循环由项目用 Python 实现。

## 交互演示

**[GitHub Pages 演示目标地址](https://qxder.github.io/AgentLab/)** · [网页启动与实测截图](docs/web.md)

在实验台运行“双工具查询”即可查看计划、JSON 查询和计算，再切换到策略对照或运行 34 条基准用例。公开构建在浏览器内运行确定性 Mock，无需凭据和后端。Pages 工作流为手动触发，本次交付待发布。

```powershell
Set-Location web
npm.cmd ci
npm.cmd run dev
```

打开 `http://127.0.0.1:5173`。完整模式在仓库根目录启动 `uv run agentlab --db .agentlab/web.sqlite3 serve`，另开终端在 `web/` 运行 `npm.cmd run dev:local`，然后点击顶部模式按钮进入 **本地完整模式**。默认可用 Mock，也可在服务端显式启用已配置的模型。

## Python CLI

使用 Python 3.12 和 uv。依赖安装完成后，默认的 Mock 实验可离线运行。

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

从命令输出复制 Run ID 或 Report ID。运行和报告保存在 `.agentlab/experiments.sqlite3`。可用 `agentlab --db PATH <command>` 指定另一份数据库。导出选项会创建新文件。

## 执行策略

| 策略 | 执行过程 |
| --- | --- |
| `direct` | 一次模型调用，直接产出答案。 |
| `tool-calling` | 模型选择工具并读取返回值，再决定下一步。 |
| `plan-execute` | 模型先生成计划，逐步工具执行或确认结果，最后汇总。 |

三种策略共用动作校验、预算、计时和追踪。内置工具覆盖算术、字面文本搜索、示例文档检索、JSON 查询和文本统计。Mock 是确定性的协议模拟器。真实接入提供 OpenAI 兼容接口和面向 Ollama 等本地服务的回环适配器。连接方式见[模型配置](docs/providers.md)。

## 本地 API

```powershell
uv sync --locked --extra api
uv run agentlab serve
Invoke-RestMethod http://127.0.0.1:8000/health
```

服务启动后可打开 [Swagger UI](http://127.0.0.1:8000/docs)。API 提供创建任务、状态查询、追踪、历史、取消和评测报告。默认启用 Mock。具体请求和运行边界见 [API 与安全设计](docs/security.md)。

## 验证状态和文档

原创的 `basic` 套件有 26 条答案任务和 8 条保护机制任务。浏览器与 Python Mock 在 102 个策略和用例组合中的行为已逐项校验。本地 Qwen3 正式评测在 Basic 和独立留出集上对照 V0.2 与 V0.3，另行报告消融，并提供脱敏追踪。[正式评测](docs/qwen3-formal-study.zh-CN.md) · [真实模型试验报告](docs/real-model-evaluation-v0.3.0.md) · [V0.2 网页验收](docs/validation-v0.2.0.md) · [实验复现说明](docs/evaluation.md)

研究成果页支持筛选 Qwen3 4B 与 8B 的 632 对真实归档实验、查看配对区间和资源用量，以及回放脱敏失败追踪。开发环境访问 `/#research`，Pages 构建访问 `/AgentLab/#research`。页面直接读取静态真实模型归档，无需 Ollama 或 FastAPI。[研究成果页目标地址](https://qxder.github.io/AgentLab/#research) · [跨模型评测](docs/qwen3-cross-model.zh-CN.md) · [看板验收](docs/validation-v0.3.0-research.md)

| 内容 | 文档 |
| --- | --- |
| 业务背景、需求编号和验收依据 | [需求追踪矩阵](docs/requirements.md) |
| 模块架构与 Mermaid 流程图 | [系统架构](docs/architecture.md) |
| 环境变量、模型与计价 | [模型配置](docs/providers.md) |
| 数据集、指标与对照实验 | [Benchmark 指南](docs/evaluation.md) |
| Web 使用、静态发布与录屏 | [网页与部署指南](docs/web.md) · [中文推广分镜](docs/demo-video.zh-CN.md) |
| API 命令、安全设计与限制 | [API 与安全设计](docs/security.md) |
| Agent 循环、工具、策略与评测的入门阅读 | [核心代码讲解](docs/core-walkthrough.zh-CN.md) |
| V0.3 真实模型路线、依赖用途与许可证 | [路线图](docs/roadmap.md) · [依赖说明](docs/dependencies.md) |
| 更新记录与开源许可 | [CHANGELOG](CHANGELOG.md) · [MIT 许可证](LICENSE) |
