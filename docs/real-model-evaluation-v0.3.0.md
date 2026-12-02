# AgentLab V0.3.0 Qwen3 本地诊断与小样本对照

2026 年 12 月 2 日在 Windows、Ollama 0.40.19 上完成。模型为 `qwen3:4b-q4_K_M`，digest 为 `2bfd38a7daaf4b1037efe517ccb73d1a3bbd4822cf89f1a82be1569050a114e0`。Ollama 报告有效上下文为 4096，已加载约 3.30 GB VRAM。设备为 RTX 5070 Ti Laptop，驱动报告 12,227 MiB 显存。实验仅使用已安装的本地模型。

## 历史三次运行

从 `.agentlab/experiments.sqlite3` 以只读模式导出原始 SQLite JSON 字节到 `.agentlab/qwen3-v0.3/historical/`。目录内 `manifest.json` 记录 SHA-256 和对应 Run ID。验收结束再次从源库读取并核对，三个记录的哈希一致。

| Run ID | 策略和输入 | 结果 | 模型步骤 | 已调度工具 | Token | 耗时 |
| --- | --- | --- | ---: | --- | ---: | ---: |
| `eb59543e-15cc-4563-83da-b5b3ebf38ed7` | Tool Calling，`24 * 17` | 408 | 2 | `calculator` | 3141 | 25.99 s |
| `9795aaf2-7383-4c3a-8354-ebd5fd331d30` | Tool Calling，查询容量并乘 2 | 66 | 2 | `json_query` | 3694 | 13.03 s |
| `ead4e9cf-2a4a-486b-b524-bbb8c1567746` | Plan-and-Execute，同一组合任务 | `invalid_action` | 4 | `json_query → calculator` | 7128 | 18.54 s |

第二次的 `json_query` 参数为 `{"file":"catalog.json","path":"stations.2.capacity"}`，观察值为 33。下一次模型输出为 `{"kind":"final","answer":"66"}`，中间没有计算器调用。这一回答通过答案匹配，未达组合任务的双工具路径标准。历史 Tool Calling 的提示允许模型自行决定工具是否有用，所以这条路径符合当时的 Runtime 规则。

第三次的计划将查询和计算列为两步。两次工具均在 `execute` 的计划索引 0 发生，并分别得到 33 与 66。第 4 次模型调用返回以下动作。

```json
{"kind":"final","answer":"66"}
```

动作结构合法。当前阶段只允许 `tool`、`step_done` 和 `fail`。`step_done` 才会推进计划，最后一步完成后才可进入 `synthesize`。Runtime 拒绝提前结束，符合状态机规则。它只验证动作与阶段，计划文本是自由文本，因此没有把计算器调用自动视为计划第 2 步。此次失败反映了模型阶段指令遵循不足。旧提示同时附带所有阶段的动作结构，也缺少纠正机会；这是可改进的协议和恢复设计。

历史记录的温度为 0，未指定种子、输出上限或推理模式。当前 Ollama 对此模型报告思考模式默认启用。历史记录未单列思考用量，因此无法从历史 Token 总数推断思考占比。历史数据单独保留，后续对照使用重新匹配的参数。

## 可靠性改动

- 提示只给出当前阶段可用的动作形状。执行阶段传递明确的 `current_plan_step`，提示在取得本步结果后用 `step_done` 推进。针对数据查询后再计算的任务，Tool Calling 明确要求依次使用查询和计算工具。
- 结构校验和阶段规则保持严格。非法阶段动作、无法解析或有重复键的 JSON、结构错误、长度截断均可触发有限纠正。默认每个逻辑动作允许一次，可用 `--max-action-retries` 选择 0–3 次。纠正沿用原阶段与历史，拒绝的动作不会执行。
- 模型调用次数包括纠正。步数、总时限、Token 和工具预算继续约束所有尝试。追踪链接被拒的模型步与纠正调用，并列出纠正 Token 和费用。无报价或实际用量时相应字段保持 `unavailable`。
- 适配器默认限制单次生成 512 Token，支持配置采样参数和 Ollama 的 `reasoning_effort`。Qwen3 可设 `none` 请求关闭思考。模型响应的思考字段与无法验证的原始文本均不进入追踪。[Ollama Chat Completions 参数](https://docs.ollama.com/api/openai-compatibility#v1chatcompletions)

## 对照设计

优化前使用公开 main 的 `4c29579`，优化后使用 `857f849`。每组顺序执行同一个算术、JSON 查询及多工具组合任务，各三种策略，每种组合一次。每组先做一次预热并排除在统计外。两组共同参数为温度 0、`top_p=1`、种子 42、单次输出上限 256、`reasoning_effort=none`、模型时限 120 秒、总时限 180 秒、最多 12 个模型步骤及 8 次工具调用。两组均未设置累计 Token 上限。原版缺少部分生成选项，实验驱动只在原版 HTTP 请求中补齐这些字段，保留原版提示和状态机。新版启用一次动作纠正。

通过条件预先写在 [Qwen3 实验驱动](../benchmarks/qwen3_pilot.py)。答案以去除首尾空白后的精确匹配评分。工具路径以成功调度的工具序列评分，Direct Answer 的期望路径为空，因此它的路径合规不代表能读取数据。非法动作率以 `invalid_action` 次数除以全部模型调用数。JSON、结构和截断错误还计入输出错误率。耗时为单次 Runtime 墙钟时间。

| 策略 | 版本 | 答案正确 | 路径合规 | 非法阶段动作 / 模型调用 | 输出错误 | 纠正次数 | 总 Token | 平均耗时 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Answer | 前 | 1/3 | 3/3 | 0/3 | 0 | 0 | 2315 | 324 ms |
| Direct Answer | 后 | 1/3 | 3/3 | 0/3 | 0 | 0 | 477 | 157 ms |
| Tool Calling | 前 | 1/3 | 1/3 | 0/4 | 2 | 0 | 5482 | 1037 ms |
| Tool Calling | 后 | 3/3 | 3/3 | 0/7 | 0 | 0 | 4679 | 674 ms |
| Plan-and-Execute | 前 | 2/3 | 2/3 | 0/14 | 0 | 0 | 18794 | 2435 ms |
| Plan-and-Execute | 后 | 3/3 | 3/3 | 0/16 | 0 | 0 | 8872 | 1528 ms |

整体答案正确率为 **4/9 → 7/9**，工具策略合规率为 **3/6 → 6/6**。原版两次 Tool Calling 以 `invalid_model_output` 结束。原版 Plan-and-Execute 的 JSON 查询答案包含额外说明而未精确匹配；多工具题虽然得到 66，却复用了前一步的总结且只调用 `json_query`。新版两种工具策略均实际执行 `json_query → calculator`，路径和答案同时符合预期。新版 Direct Answer 对两条缺少文件内容的任务返回了错误的最终答案。这两次运行的状态是 `succeeded`，评测计为不正确。

匹配对照中，两组 `invalid_action` 率均为零。包含解析与输出形状问题的失败率为 **2/21 → 0/26**。历史失败中，Plan-and-Execute 有 1/4 个模型动作在阶段中被拒。本轮真实对照未触发纠正，纠正与计费由回归测试验证。上述差异仅覆盖三项任务和一次固定配置，实验顺序与缓存可能影响耗时，费用均为 `unavailable`。

新版组合任务的代表性 Run ID 为 Tool Calling 的 `08397b73-fc2e-4a07-8a9a-563deb9e6f34`（2054 Token），以及 Plan-and-Execute 的 `08d8fce5-b176-4ced-81f5-576791c6a42a`（3529 Token）。另通过常规 CLI 使用服务端配置实测，Run ID `a4cd6e81-76fe-449c-b640-711f57c8cee6`，答案 66、6 次模型调用、2 次工具调用、3529 Token。

## 复验和后续正式实验

本地真实记录分别保存在 `.agentlab/qwen3-v0.3/{before,after}/`，每组包含配置、逐条指标、完整 Run JSON 和隔离的 SQLite。脚本要求新输出目录，避免覆盖既有结果。若从仓库根目录重新执行新版可使用以下命令。

```powershell
uv run --locked python benchmarks/qwen3_pilot.py --profile after --source (git rev-parse --short HEAD) --output .agentlab/qwen3-recheck/after
```

匹配前版时将 `4c29579` 的 `src/` 用 `git archive` 提取到独立目录，仅在运行 `--profile before` 的进程中设置 `PYTHONPATH` 指向该目录的 `src/`。模型和连接参数由脚本固定，不读取其他模型配置。普通 CLI 的参数设置见 [模型配置](providers.md)。

Python pytest **70 通过、1 跳过**。跳过的是 Windows 上需要创建真实符号链接的既有用例。新增回归覆盖非法阶段动作、JSON 和截断纠正、次数上限、模型和 Token 预算、工具调用预算以及纠正用量与费用归集。TypeScript 单元测试 **16 通过**，跨语言一致性覆盖了既有 102 个 Mock 组合，生产前端构建通过。本轮真实模型执行上述 18 次计分运行和 1 次 CLI 冒烟。

正式实验建议先加入未用于调提示的文件与多工具题，明确文件缺失时的拒答规则，并预先固定答案、工具序列和关键参数。对每个任务和策略使用多个种子，交错运行两个版本，记录预热、实际上下文、模型 digest、输出错误和真实纠正次数。将提示调整、纠正策略与思考设置拆成独立实验变量。
