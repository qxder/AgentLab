# V0.1.0 本地验收报告

2026 年 12 月 1 日，Windows、CPython 3.12.14、uv 0.12.5。依赖使用 `uv.lock`。以下模型结果来自 Mock 模拟。

## 对照实验

套件为 `basic` v1.0.0，共 34 条任务。SHA-256 为 `081abc74d7e70ab4d81596c3827bdfa8603a7e6b2624958e6511987ad874ebf3`。三组使用 `mock-rules-v1`，默认 12 个模型步骤、8 个工具调用和 30 秒总时限，用例声明的限制优先。Mock 不需要随机种子。

| 策略 | 通过率 | Exact Match | 工具调用 | 平均耗时 | 预算耗尽率 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct Answer | 5/34（14.71%） | 5/26（19.23%） | 0 | 0.122 ms | 0.00% |
| Tool Calling | 34/34（100%） | 26/26（100%） | 37 | 1.956 ms | 5.88% |
| Plan-and-Execute | 34/34（100%） | 26/26（100%） | 36 | 2.461 ms | 5.88% |

Direct 的其余 29 条由 Mock 以 `model_reported_failure` 结束。工具策略两组均通过 8 条保护机制用例。每组分别观察到一次算术错误、JSON 键缺失、素材缺失、参数无效、路径无效、步数耗尽、工具预算耗尽以及重复调用拦截。预算耗尽率包含用例触发的两次预期事件。各组 Token 和成本均为 `unavailable`。耗时是这次单机测量值。结果反映固定 Mock 规则与执行流程。查看[对照命令原始输出](../examples/mock-comparison.json)。

## 实际执行追踪

Run ID `92a0945e-35fd-48d5-84b5-d3812428b9f2` 使用 Plan-and-Execute。计划拆出 JSON 查询和计算两步。模型查询 `stations.2.capacity` 获得 `33`，再请求计算 `(33) * (2)` 得到 `66`。最终状态 `succeeded`，耗时约 10.864 ms，共 6 次模型调用、2 次工具调用。完整记录见[实际 JSONL 追踪](../examples/mock-trace.jsonl)。示例 ID 来自本次验收数据库，重新运行会生成各自的 ID。

## 系统验证

- 本地 pytest 为 **56 passed, 1 skipped**。Windows 当前进程无法创建真实符号链接，因此对应集成测试跳过。解析目标越界的单元测试和 Windows 路径输入测试通过。FastAPI TestClient 的 HTTPX 后端产生一条上游弃用提示。
- 实际启动 CLI 的 Uvicorn 进程，获取健康结果 `ok`，提交算术任务得到 `408` 和 3 条事件，提交 Benchmark 并重新查询报告得到 34 项通过。
- 本地构建 wheel，核验其中包含 Benchmark 套件、示例素材和 MIT 许可证。在单独环境中离线安装锁定依赖及该 wheel，再运行 Mock Benchmark，34 项全部通过。
- Windows 与 Ubuntu 的 CI 已配置。GitHub Actions 远程执行待验证。
- V0.1 验收时，OpenAI 兼容与本地模型接口使用 HTTP 传输模拟。V0.3 已完成 [本地 Qwen3 真实模型配对评测](qwen3-cross-model.zh-CN.md)。
