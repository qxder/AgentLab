# 系统架构

## 网页数据流

```mermaid
flowchart LR
    UI["React 工作台"] --> Mode{"运行模式"}
    Mode -->|Browser Demo| TS["TypeScript Mock Runtime"]
    Fixtures["同一 Basic 套件与实验素材"] --> TS
    Fixtures --> Python["Python Runtime 与 Benchmark"]
    TS --> Local["浏览器历史"]
    Mode -->|Local Full| Proxy["同源 Vite 代理 /api"]
    Proxy --> FastAPI["回环 FastAPI"]
    FastAPI --> Python
    Config["服务端模型配置"] --> Python
    Python --> DB[("SQLite")]
    TS --> Results["状态、事件、进度与报告"]
    FastAPI --> Results
    Results --> UI
    Archives["4B 与 8B 脱敏研究归档"] --> Build["Vite 构建时校验与整理"]
    Build --> Static["静态 Research 指标、追踪和下载"]
    Static --> UI
```

浏览器模式和本地完整模式使用同一套事件和报告字段。公开构建提供 Browser Demo 和 Research。FastAPI 延续旧的运行与同步评测接口，并增加可轮询的评测作业。本地模式的三策略对照由前端按顺序提交三个实际运行。

Research 使用两份 Git 归档的报告及原始追踪。Vite 插件核对 4B 摘要、逐条配对计划和模型身份，并做敏感内容检查。页面按需请求 `research/data.json`，使用原报告按数据集、版本及策略分层的分子、分母和配对区间。汇总路径只使用两种工具策略。下载保留归档文件原有字节和目录相对关系，静态 URL 按 Vite base path 生成。失败案例复用时间线组件；Research 页面打开时不请求本地 Provider。

## Python 核心

```mermaid
flowchart LR
    CLI[CLI] --> Run[Agent Runtime]
    API[Loopback FastAPI] --> Run
    CLI --> Eval[Benchmark evaluator]
    API --> Eval
    Eval --> Run
    Suite[Versioned suite and fixtures] --> Eval
    Run --> Strategy[Strategy phase rules]
    Run <--> Provider[Provider contract]
    Provider --> Mock[Deterministic Mock]
    Provider --> Chat[Chat Completions adapter]
    Run <--> Tools[Read-only tool registry]
    Tools --> Fixtures[Named experiment fixtures]
    Run --> Trace[Redacted run and trace]
    Trace --> SQLite[(SQLite)]
    Eval --> SQLite
    SQLite --> Export[History and JSON or JSONL]
```

`contracts.py` 定义配置、模型协议和结构化动作。 `runtime/` 控制循环、状态、预算和耗时。 `strategies/` 约束各阶段接受的动作。`providers/` 只有模型适配逻辑。`tools/` 注册工具并校验参数。`tracing/` 脱敏日志，`storage/` 保存运行和报告，`evaluation/` 使用独立的答案或错误验收规则。

## 执行流程

```mermaid
flowchart TD
    Input[创建 Run ID 和初始记录] --> Check{剩余步数与预算}
    Check -->|允许| Reply[请求模型并记录用量]
    Check -->|已耗尽| Fail[保存失败原因]
    Reply --> Guard{动作结构与阶段是否合法}
    Guard -->|合法| Action{动作种类}
    Guard -->|非法| Fail
    Action -->|plan 或 step_done| Phase[更新计划或阶段]
    Phase --> Check
    Action -->|tool| ToolGuard{工具预算与重复调用}
    ToolGuard -->|允许| Tool[验证参数并执行工具]
    ToolGuard -->|拦截| Fail
    Tool --> Observation[将成功结果或错误作为观察值]
    Observation --> Check
    Action -->|final| Success[保存最终答案]
    Action -->|fail| Fail
    Reply -. 超时或取消 .-> Interrupted[保存中断状态]
    Tool -. 整体超时或取消 .-> Interrupted
```

运行中的内存追踪可通过本地 API 查询。SQLite 在运行开始和结束时写入完整快照。Benchmark 为每个任务创建独立 Run ID，并以报告串起这些运行。

## 模块位置

| 目录 | 作用 |
| --- | --- |
| `src/agentlab/{runtime,providers,strategies,tools}/` | 执行循环、接口适配、阶段转换、工具 |
| `src/agentlab/{tracing,storage,evaluation,api}/` | 脱敏、持久化、评分、本地 HTTP |
| `src/agentlab/data/` | 随 wheel 分发的只读实验数据与 Benchmark 套件 |
| `web/src/research/`、`web/scripts/research-archive.mjs` | 静态归档打包、筛选、指标和案例回放 |
| `benchmarks/`、`examples/`、`tests/` | 套件入口、真实命令导出示例、自动化验收 |
| `.github/workflows/` | Windows 与 Ubuntu 的 Python 3.12 CI |
