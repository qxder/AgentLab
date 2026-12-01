# 业务需求与产品验收

AgentLab 面向构建 Agent 的工程师、学习 Agent 原理的学生，以及比较策略的研究者。需求来自项目陈述的工作场景。第一版的验收范围是本地实验、可观察的执行和可重复的基线。

| 业务需求 | 功能需求 | 设计决策 | 具体验收 |
| --- | --- | --- | --- |
| BR-01 工程师需要知道 Agent 每一步做了什么 | FR-01 记录模型、计划、工具参数、返回值、状态和耗时 | DD-01 为每次运行生成 UUID，按序记录动作，在进入 SQLite 或导出前脱敏 | `test_plan_executes_two_steps_using_previous_observation` 验证计划步和参数流，`test_cli_run_trace_and_export` 验证实际导出。 |
| BR-02 工具失败时需要定位原因并尝试恢复 | FR-02 严格参数校验、结构化错误、超时、取消与保护机制 | DD-02 工具注册表返回观察值，由状态机推进、恢复或结束。预算和同参数重复拦截在调度前执行 | `test_error_controls`、`test_tool_error_can_be_recovered`、`test_timeout`、`test_cancel_during_provider_call` 和 `test_tool_timeout_is_observable`。 |
| BR-03 比较不同模型和策略需要共同入口 | FR-03 三种策略及可交换模型接口 | DD-03 策略只定义阶段和合法动作；模型由统一 `respond()` 适配；通过相同 Benchmark 调度 | `test_strategies_have_distinct_control_flow`、`test_http_wire_contract_usage_and_model`、`test_basic_suite`。真实模型运行待验证。 |
| BR-04 重新查看和复现实验需要固定配置与数据版本 | FR-04 持久化历史、报告和实验配置，提供命令行导出 | DD-04 SQLite 快照、uv 锁文件、数据套件版本与 SHA-256，记录模型和已配置的种子 | `test_runs_persist_and_history_is_paginated`、`test_reproducibility_uses_case_outcomes`。 |
| BR-05 了解资源开销需要真实计量 | FR-05 记录 Token、耗时、工具调用和可选费用 | DD-05 汇总提供方用量，缺失时标记 `unavailable`；仅在用量齐全且输入和输出均有计价时估算 USD | `test_token_budget_counts_actual_usage_and_blocks_tool_before_dispatch`、`test_budget_remaining_and_complete_usage_on_final`。 |
| BR-06 初学者需要低成本的上手环境 | FR-06 提供 Mock、内置工具、中文讲解与可重放的 CLI | DD-06 Mock 根据任务文本和观察值运行固定规则，使用包内只读数据。真实模型显式配置 | `test_basic_suite` 验证 34 条任务，使用 README 的快速启动命令复现。 |
| BR-07 正确答案之外还需要检查过程可靠性 | FR-07 答案、工具序列、异常、预算分别可验收；本地 API 可查看结果 | DD-07 独立的评分器验证预期结果；报告分别给出答案和保护机制指标；本地 API 统一读取追踪 | `test_basic_suite`、`test_benchmark_results_are_persisted`、`test_create_run_history_and_trace`。工具范围和脱敏由 `test_document_paths`、`test_document_resolved_target_must_stay_under_root` 与 `test_credentials_redacted_in_task_action_observation_and_output` 验证。 |

FR-01 至 FR-07 的核心验收已在本地执行。实验结果、测试环境和实测限制见[验收报告](validation-v0.1.0.md)。
