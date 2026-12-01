# AgentLab V0.2.0 本地验收

环境为 Windows、Node.js 26.13.0、CPython 3.12.14、uv 0.12.5 和 Microsoft Edge。浏览器与 Python 分别按 npm 与 uv 锁文件安装依赖。测试使用 Mock。

| 验收项 | 通过 | 失败 | 跳过 | 说明 |
| --- | ---: | ---: | ---: | --- |
| Python pytest | 59 | 0 | 1 | 既有 Python 测试继续通过。新增 API 作业进度、取消、工具名单与清理检查。Windows 缺少创建真实符号链接的权限，路径解析的单元测试通过。FastAPI TestClient 出现一条上游弃用提示。 |
| TypeScript 单元测试 | 16 | 0 | 0 | 验证策略、算术与路径限制、脱敏、取消、超时、进度、评分和 CSV 转义。 |
| Python 与 TypeScript 一致性 | 1 | 0 | 0 | 单项测试逐一比较 102 个策略–用例组合的动作、结果、错误、评分和套件 SHA-256。 |
| Playwright 公开构建 | 5 | 0 | 0 | 从 `/AgentLab/` 加载，无 API 请求。验证双工具追踪、回放、取消、预算、配置保存、语言主题、并排对照、评测、导出和历史。 |
| Playwright 本地模式 | 1 | 0 | 0 | 经 Vite 同源代理和实际 Uvicorn 进程获取运行、追踪和基准报告。 |

生产构建的 `/AgentLab/` 和根路径 `/` 均完成本地 HTTP 验证，静态入口可加载相应资源。使用合成凭据标记构建 Pages 产物后，检查入口和 JS/CSS 均未包含标记或相关环境变量名。GitHub Actions 工作流已配置，其远程执行和 Pages 发布待验证。

## 浏览器执行结果

- 双工具任务读取 `stations.2.capacity` 得到 33，计算后得到 66。追踪包含 6 次模型调用、2 次工具调用。[运行截图](images/v0.2/playground.png)
- `Calculate 24 * 17` 在三种策略下均得到 408。模型步骤为 1、2、4，工具调用为 0、1、1。[对照截图](images/v0.2/comparison.png)
- 工具预算为 0 时，调度前返回 `tool_budget_exceeded`，实际工具调用为 0。Browser 和 Python 对此行为一致。[保护机制截图](images/v0.2/budget-guard.png)
- 浏览器运行 Basic v1.0.0，Tool Calling 通过 **34/34**，Exact Match 为 **26/26**，保护机制通过 **8/8**，共有 **37** 次工具调用。本次平均运行耗时 **9.44 ms**，包括浏览器事件循环调度；两项预期预算触发占 5.88%。Token 和成本为 `unavailable`。[实时报告导出](../examples/web-browser-benchmark.json) · [评测截图](images/v0.2/benchmark.png)
- 本地完整模式使用 Python Mock 完成双工具任务并得到 66，随后通过后台评测接口生成 34/34 报告。工作台从 SQLite 历史重新读取了报告。

## 复验命令

先在仓库根目录运行 Python 配置和测试。

```powershell
uv sync --locked --extra api --python 3.12
uv run --locked pytest -q -rs
```

然后在 `web/` 运行前端和浏览器测试。有 Edge 的 Windows 可以设置 `$env:PLAYWRIGHT_CHANNEL='msedge'` 并使用本机浏览器；其他环境可由 Playwright 安装 Chromium。

```powershell
npm.cmd ci
npm.cmd test
npm.cmd run test:parity
npx.cmd playwright install chromium
npm.cmd run test:e2e
$env:AGENTLAB_E2E_LOCAL='1'
npm.cmd run test:e2e
Remove-Item Env:AGENTLAB_E2E_LOCAL
npm.cmd run build:pages
npm.cmd run build -- --base=/
```

浏览器测试使用独立的浏览器上下文，本地完整模式另用独立 SQLite 测试库。`AGENTLAB_CAPTURE=1` 可生成实测截图和报告副本。完整模式测试使用项目默认 `.venv`，也可通过 `AGENTLAB_E2E_PYTHON` 指定 Python 解释器。

真实模型本轮未运行。以上数据用于确认执行行为、网页交互与评测可靠性，耗时只代表本机这次实验。
