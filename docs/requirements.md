# 业务需求与产品验收

AgentLab 面向构建 Agent 的工程师、学习 Agent 原理的学生，以及比较策略的研究者。需求来自项目陈述的工作场景。第一版的验收范围是本地实验、可观察的执行和可重复的基线。

| 业务需求 | 功能需求 | 设计决策 | 具体验收 |
| --- | --- | --- | --- |
| BR-01 工程师需要知道 Agent 每一步做了什么 | FR-01 记录模型、计划、工具参数、返回值、状态和耗时 | DD-01 为每次运行生成 UUID，按序记录动作，在进入 SQLite 或导出前脱敏 | `test_plan_executes_two_steps_using_previous_observation` 验证计划步和参数流，`test_cli_run_trace_and_export` 验证实际导出。 |
| BR-02 工具失败时需要定位原因并尝试恢复 | FR-02 严格参数校验、结构化错误、超时、取消与保护机制 | DD-02 工具注册表返回观察值，由状态机推进、恢复或结束。预算和同参数重复拦截在调度前执行 | `test_error_controls`、`test_tool_error_can_be_recovered`、`test_timeout`、`test_cancel_during_provider_call` 和 `test_tool_timeout_is_observable`。 |
| BR-03 比较不同模型和策略需要共同入口 | FR-03 三种策略及可交换模型接口 | DD-03 策略只定义阶段和合法动作；模型由统一 `respond()` 适配；通过相同 Benchmark 调度 | `test_strategies_have_distinct_control_flow`、`test_http_wire_contract_usage_and_model`、`test_basic_suite`。已完成 [Qwen3 4B 与 8B 真实模型配对评测](qwen3-cross-model.zh-CN.md)。 |
| BR-04 重新查看和复现实验需要固定配置与数据版本 | FR-04 持久化历史、报告和实验配置，提供命令行导出 | DD-04 SQLite 快照、uv 锁文件、数据套件版本与 SHA-256，记录模型和已配置的种子 | `test_runs_persist_and_history_is_paginated`、`test_reproducibility_uses_case_outcomes`。 |
| BR-05 了解资源开销需要真实计量 | FR-05 记录 Token、耗时、工具调用和可选费用 | DD-05 汇总提供方用量，缺失时标记 `unavailable`；仅在用量齐全且输入和输出均有计价时估算 USD | `test_token_budget_counts_actual_usage_and_blocks_tool_before_dispatch`、`test_budget_remaining_and_complete_usage_on_final`。 |
| BR-06 初学者需要低成本的上手环境 | FR-06 提供 Mock、内置工具、中文讲解与可重放的 CLI | DD-06 Mock 根据任务文本和观察值运行固定规则，使用包内只读数据。真实模型显式配置 | `test_basic_suite` 验证 34 条任务，使用 README 的快速启动命令复现。 |
| BR-07 正确答案之外还需要检查过程可靠性 | FR-07 答案、工具序列、异常、预算分别可验收；本地 API 可查看结果 | DD-07 独立的评分器验证预期结果；报告分别给出答案和保护机制指标；本地 API 统一读取追踪 | `test_basic_suite`、`test_benchmark_results_are_persisted`、`test_create_run_history_and_trace`。工具范围和脱敏由 `test_document_paths`、`test_document_resolved_target_must_stay_under_root` 与 `test_credentials_redacted_in_task_action_observation_and_output` 验证。 |

FR-01 至 FR-07 的核心验收已在本地执行。实验结果、测试环境和实测限制见[验收报告](validation-v0.1.0.md)。

## V0.2 网页验收

| 业务需求 | 功能需求 | 设计决策 | 具体验收 |
| --- | --- | --- | --- |
| BR-08 初学者希望直接体验执行过程 | FR-08 网页实验台、示例、工具与预算设置、取消 | DD-08 Browser Demo 默认启用，示例可编辑，Mock 标签始终可见 | Playwright 在 `/AgentLab/` 路径完成双工具任务，验证无 API 请求。另测无效输入、取消、禁用工具与预算保护。 |
| BR-09 调试时需要逐事件检查和复现 | FR-09 展开事件、回放、配置保存和历史 | DD-09 共用 Python 追踪协议，浏览器与 SQLite 分别保存数据，回放读取记录 | Playwright 检查工具观察 JSON、播放与单步、运行重试、配置保存和报告重开。 |
| BR-10 研究者需要公平且可信的对照与评测 | FR-10 柱状图、并排追踪、进度、保护机制区分、导出 | DD-10 三策略用同一输入运行，TypeScript 与 Python 共用 34 条用例和素材，评测后计算指标 | 跨语言测试对照 102 个组合的动作、工具结果与评分。浏览器验证图表、逐项结果及 JSON/CSV。 |
| BR-11 本地实验需要安全地使用个人模型配置 | FR-11 本地 Provider、SQLite 和回环网络 | DD-11 本地 Vite 同源代理，服务端控制模型、工具和凭据。Pages 只交付静态浏览器应用 | Playwright 经真实 FastAPI 运行和查询报告，pytest 验证工具名单、取消、跨域拒绝、历史清理。 |
| BR-12 不同阅读与设备习惯仍能完成操作 | FR-12 中英文、主题和响应式布局 | DD-12 依据浏览器首选语言初始化，浏览器保存偏好，窄屏使用单列 | Playwright 测试中文自动检测、切换语言、浅色主题、刷新保留与 390px 布局。 |

FR-08 至 FR-12 的环境、命令和实测结果见 [V0.2 验收报告](validation-v0.2.0.md)。

## V0.3 研究成果验收

| 业务需求 | 功能需求 | 设计决策 | 具体验收 |
| --- | --- | --- | --- |
| BR-13 研究者需要浏览可复现的真实模型证据 | FR-13 对照筛选、分母、消融、配对区间、资源关系与研究限制 | DD-13 以归档汇总生成静态数据。合并工具路径只取两种工具策略，配对效应保留两个模型 | TypeScript 将所有筛选和指标与原始记录及报告比较，Playwright 验证筛选和交互点 |
| BR-14 读者需要安全地检查失败过程和复现 | FR-14 归档追踪重放、下载、协议和复现命令 | DD-14 构建允许清单、校验和敏感内容检查，复用追踪组件，禁止页面调用本地实验服务 | Playwright 在 `/AgentLab/` 确认计算器结果和结构校验错误，实际下载 CSV，检查链接、中文、浅色和 390px 布局 |

详见 [V0.3 Research 验收报告](validation-v0.3.0-research.md)。
