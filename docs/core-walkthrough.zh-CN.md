# 从一次运行读懂 AgentLab

网页中的 [`platform.ts`](../web/src/experiment/platform.ts)把运行请求分发给 [TypeScript Mock](../web/src/experiment/mock.ts) 或本地 FastAPI。两边都返回一条包含任务、配置、状态和事件的 Run。[`Trace.tsx`](../web/src/components/Trace.tsx)用事件数组和当前播放位置渲染时间线。回放只移动这个位置，点击重新运行才会重新调度模型和工具。

网页 [`data.ts`](../web/src/experiment/data.ts)直接导入 Python 包里的套件和素材。评测分别在各语言实现中计算，跨语言测试逐案比较结果与事件。所以改动工具或规则时，能在浏览器和 Python 结果发生偏差的地方定位。

先执行一条同时需要查数据和计算的任务。

```powershell
uv run agentlab run --provider mock --strategy plan-execute --task "Query catalog.json at stations.2.capacity and multiply by 2"
uv run agentlab trace --run-id RUN_ID
```

这次任务先从 `catalog.json` 读取第 3 个站点的容量 `33`，然后计算 `(33) * (2)`，得到 `66`。索引从零开始。可以边读源码边打开[这条实测追踪](../examples/mock-trace.jsonl)。

## 1. 谁决定下一步

从 [CLI 的 `_run()`](../src/agentlab/cli.py) 进入 [`execute_run()`](../src/agentlab/storage/__init__.py)。它先保存初始记录，再调用 [`Runtime.run()`](../src/agentlab/runtime/__init__.py)，最后保存完成后的同一条记录。运行有唯一 ID，所以可以从历史回到原始动作。

`_Execution.loop()` 是核心。它检查步数和预算，构造 `ModelRequest` 并交给 Provider。Provider 回一条结构化动作，Runtime 检查其字段和当前阶段是否允许该动作。收到 `final` 时返回答案。收到 `tool` 时由注册表执行，再把返回值写入 `history`。下一次模型调用能看到工具结果。

## 2. 工具错误为何能进入下一轮

在 [`Registry.execute()`](../src/agentlab/tools/__init__.py) 中，注册表按名称找到工具，使用参数模型校验输入，再在工具时限内执行。例如有人请求 `1 / 0`，计算器返回 `ok: false` 和 `invalid_expression`。这个结构会作为观察值交给模型。模型可改用另一个表达式，也可以回 `fail` 结束任务。自动化测试覆盖了从一次错误恢复并交付正确结果的路径。

## 3. 三种策略在哪里分开

[`Strategy.accept()`](../src/agentlab/strategies/__init__.py) 定义每个阶段可以接受的动作。 `direct` 没有可调用工具，模型以一次回答结束。 `tool-calling` 在同一阶段循环接收工具观察值，模型可以随时提交答案。 `plan-execute` 必须先提交 `plan`，Runtime 每收到一个 `step_done` 才推进一步，完成所有步骤后才允许汇总答案。

示例中的模型调用依次是计划、选择 JSON 查询、确认第 1 步、选择计算器、确认第 2 步和汇总。两个工具调用穿插在这 6 次模型调用之间。追踪记录可观察的动作和输出。

## 4. 最终有答案就算通过吗

[`score()`](../src/agentlab/evaluation/__init__.py) 在运行结束后读取验收条件。对示例用例，它同时检查最终答案 `66` 和工具顺序 `json_query → calculator`。即使答案对，工具过程不符仍会导致该用例失败。异常用例的预期结果正好相反，比如要求重复调用被拒绝。于是一个运行可以是 `failed`，对应的 Benchmark 用例却是通过的。

可将同一个任务换成 `--strategy tool-calling`，比较它产生的动作数。也可以增加 `--max-tool-calls 1`，再查看第二次工具请求是在何处被拦截的。Mock 的回答来自固定规则，适合用来学习系统行为，真实模型实验需要配置对应 Provider。
