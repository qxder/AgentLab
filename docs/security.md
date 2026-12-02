# 本地 API、安全设计与已知限制

## 网页模式

公开 demo 依赖随静态构建打包的公开素材和 Mock，JS 构建关闭 Vite 环境文件注入。完整模式通过绑定回环地址的 Vite 同源代理读写本地 FastAPI。凭据只由 Python Provider 读取。公开构建排除本地连接入口。

Research 构建只读取已脱敏、版本化的研究归档允许清单。构建校验配对计划、4B 摘要及常见凭据、个人路径和隐藏思考字段；打包的回放仅包含两条允许的可观察追踪。静态归档请求与本地 API、数据库、权重及运行缓存隔离。

网页只允许列出的工具。浏览器没有文件系统工具权限，文档查询来自打包的素材集合。浏览器脱敏按常见凭据格式进行。与本地完整模式一样，请只用适合保存和展示的实验输入。同源脚本可以读取浏览器保存的记录，导出的文件也需要自行保管。

完整模式仅用于受信任的本机环境。Vite 代理和 FastAPI 应均绑定回环地址。服务端校验 Host、写请求 Origin、结构化参数和允许的工具。历史清除操作在有本服务活动作业时拒绝。清理共享 SQLite 库同样会影响存放在该库中的 CLI 历史。

## API

默认绑定 `127.0.0.1`。CLI 允许更改端口，API 默认使用 Mock。只有在服务启动时显式指定 `--allow-model-providers`，客户端才能请求服务端已经配置的模型适配器。模型地址和密钥由服务端环境控制。接口没有多用户认证，只用于受信任的本机环境。

| 请求 | 用途 |
| --- | --- |
| `GET /health` | 健康检查。 |
| `GET /capabilities` | 返回允许并已配置的 Provider 名称。 |
| `POST /runs` | 提交任务，立即返回 Run ID。 |
| `GET /runs/{id}` | 查看状态和最终结果。 |
| `GET /runs/{id}/trace` | 查看追踪，运行中可读取已经完成的步骤。 |
| `GET /runs?limit=20&offset=0` | 分页读取历史。 |
| `DELETE /runs/{id}` | 请求取消活动任务。 |
| `POST /benchmarks` | 执行 Benchmark，请求在报告保存后返回。 |
| `GET /benchmarks/{id}` | 查询报告。 |
| `GET /benchmarks?limit=20&offset=0` | 分页读取报告摘要。 |
| `POST /benchmark-jobs` | 提交后台评测，返回作业 ID。 |
| `GET /benchmark-jobs/{id}` | 查看完成数量、状态及已保存的报告 ID。 |
| `DELETE /benchmark-jobs/{id}` | 请求取消活动评测作业。 |
| `DELETE /history` | 清除本库运行与报告。活动作业结束后可执行。 |

启动 `uv run agentlab serve` 后可用 PowerShell 发起本地实验。

```powershell
$base = "http://127.0.0.1:8000"
$task = @{ task = "Calculate 24 * 17"; config = @{ strategy = "tool-calling" } } | ConvertTo-Json
$run = Invoke-RestMethod -Uri "$base/runs" -Method Post -ContentType "application/json" -Body $task
Invoke-RestMethod -Uri "$base/runs/$($run.id)"
Invoke-RestMethod -Uri "$base/runs/$($run.id)/trace"
$report = Invoke-RestMethod -Uri "$base/benchmarks" -Method Post -ContentType "application/json" -Body '{"suite":"basic"}'
$report.metrics
```

## 执行边界

- 每个模型动作和工具参数都经校验。只有注册表中的工具可调度。内置工具只处理结构化数据、输入文本与打包的实验素材。
- 计算器逐节点解释允许的算术 AST，并限制表达式长度、节点数和数值范围。文件工具拒绝目录分隔符、绝对路径和不合规文件名，解析链接后检查归属。JSON 查询只接受 `catalog.json`。
- 提供商连接只由显式选用的模型适配器发起。工具无 Shell、任意 Python、任意文件、网络和写入操作。
- 用于 SQLite、API 和导出的记录会掩盖配置的 API 密钥、常见敏感字段和凭据模式。端点只记录源站，错误不回显 HTTP 响应体。原始任务仍会交给配置的模型服务。脱敏以已知凭据和模式为限，避免把私人数据或未知凭据放进实验输入。
- 本地 API 检查 Host 和写操作的 Origin，POST 要求 JSON，校验错误不回显请求数据。AgentLab 启动命令关闭访问日志和代理头解析。

## 已知限制

- 工具目录应保持为受信任的实验数据。内置工具不会改写它。模型任务的文件路径检查截至打开文件前，实验期间应避免外部进程并发替换文件或链接。
- 超时和取消会停止 Runtime 等待，已提交的同步工具线程或远程服务可能继续完成正在执行的操作。进程崩溃或强制结束时，SQLite 中的最后一条状态可能仍为 `running`。API 在正常关闭时取消并保存活动任务。
- Token 限制根据提供商报告执行。一次调用的输入 Token 可能在返回前超出余额，Runtime 会在随后调度工具或发出最终答案之前拒绝该动作。它无法承诺服务端账单上限。
- 模型上下文随执行步骤增长。长任务可能遇到模型服务的上下文或格式限制。工具观察值仍可能包含影响模型的文本，能执行的动作由注册表和状态机约束。
- 保护机制按同名工具和规范化参数识别重复调用，第三次相同调用被拒绝。改写参数的循环由总步数、工具预算和截止时间限制。
