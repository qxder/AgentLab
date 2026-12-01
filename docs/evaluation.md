# Benchmark 与实验复现

网页基准评测中请选择 Basic、模型和策略，运行后可导出 JSON 或逐项 CSV。Browser Demo 的数据和评分逻辑来自同一套用例与素材。跨语言验收对照每个策略的状态、答案、工具观察、动作序列、错误和评分，排除运行 ID 与时间。两种运行模式的耗时各自测量，受到 Python 线程或浏览器定时器的不同调度影响。

```powershell
uv sync --locked --python 3.12
Set-Location web
npm.cmd ci
npm.cmd run test:parity
```

评测页面汇总答案任务与保护机制用例，并将预期的保护错误计入运行错误分布。在报告中可用套件 SHA-256、Provider 元数据、策略和用例限制进行复现。取消评测时不会生成完整报告，已经完成的单次运行仍可在历史中查看。参见[网页使用说明](web.md)。

[Basic v1.0.0](../src/agentlab/data/suites/basic.json) 包含 34 条原创任务。26 条答案任务覆盖算术、多步计算、文本搜索、文档问答、JSON 查询、文本统计和多工具组合。8 条保护机制任务覆盖工具异常、无效参数、步数限制、工具预算和重复调用。部分组合任务要求按顺序真实调度指定工具。

## 重现对照实验

```powershell
uv sync --locked --python 3.12
uv run agentlab benchmark --provider mock --suite basic --strategy tool-calling --output basic-report.json
uv run agentlab compare --providers mock --strategies direct,tool-calling,plan-execute --output comparison.json
uv run agentlab history --reports
uv run agentlab report --report-id REPORT_ID --format jsonl --output cases.jsonl
```

`compare` 对相同套件运行每个提供商和策略组合，输出摘要。详细报告及 Run ID 保存在 SQLite。每条任务开始前应用配置和用例声明的单项限制。报告包含完整基础配置、用例覆盖项、套件版本、数据与素材的 SHA-256、请求模型与种子以及响应中报告的模型和 fingerprint。真实模型重测时使用同一个锁文件、套件、模型版本、参数和预算。Mock 的可复现部分包括动作序列、答案、错误和评分，UUID、时间戳与耗时随执行变化。

## 指标

| 指标 | 计算方式 |
| --- | --- |
| Task Success Rate | 通过数除以任务数。答案任务要求规范化精确匹配，部分用例还要求符合工具序列。保护机制任务要求失败状态与预期错误码同时匹配。 |
| Exact Match | 仅对答案任务计算。去除首尾空白并统一换行后进行区分大小写的比较。 |
| Tool Call Count | 实际调度到注册表的请求总数，含返回错误的调用。预算或重复保护在调度前拦截的不计入。 |
| Average Latency | 单次 Runtime 耗时的算术平均值，以毫秒计。SQLite 写入和整个对照命令耗时不计入。 |
| Token Usage | 汇总模型报告的输入、输出和总用量。存在缺失值时整体为 `unavailable`，附可用运行数量。 |
| Failure Distribution | 未通过任务按失败原因计数。另列运行错误分布，其中可包含符合预期的保护机制错误。 |
| Budget Exceeded Rate | 步数、工具或 Token 预算耗尽的运行数除以任务数，含故意触发预算的任务。 |

答案和标准错误码只由评测器读取。Mock 的规则根据任务文本选择工具并读取观察值。真实模型收到任务、工具契约以及该次运行的历史，评测在运行结束后进行。

系统正确性由 pytest 验证。Mock 结果用于检查运行协议和评测，真实模型能力需单独运行并报告。公开的小型套件适合作为回归基线，结论以本套件和本实验配置为限。见[实测报告](validation-v0.1.0.md)。
