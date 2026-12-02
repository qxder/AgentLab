# AgentLab V0.3.0 Research 验收

2026 年 12 月 2 日在 Windows 上验证，浏览器使用本机 Microsoft Edge。页面由 Vite 的 `/AgentLab/` 生产构建提供。研究归档的统计、追踪及评分沿用 [4B 与 8B 配对报告](qwen3-cross-model.zh-CN.md)。

## 功能与数据

| 验收项 | 实测结果 |
| --- | --- |
| 研究概览 | 从两份归档核对 1,264 条运行、632 对实验、2 个模型和 3 种策略；按唯一任务 ID 得到 Basic 34 题、Holdout 14 题 |
| 模型对照与分母 | 对 48 种模型、任务集、版本和策略筛选组合逐项校验。默认 Basic 优化后答案为 4B 101/156、8B 75/156；两种工具策略的路径为 71/104、85/104。直接回答显示无工具路径 |
| 统计、消融和开销 | 配对效应与 95% 区间逐项读取源报告；从原始追踪重算消融和正式资源图使用的准确率、Token、耗时中位数、P95、截断与重试。记录缺少分母时显示不可用 |
| 重点失败追踪 | 可切换两条 `basic-25` 的 8B 脱敏追踪。验证种子 2718 的计算器结果为 66、最终回复结构校验失败、一次纠正也失败，可逐事件播放和查看 JSON |
| 下载与部署 | `/AgentLab/#research` 直接进入页面；浏览器检查 10 个归档链接并实际下载配对 CSV。单测逐字节与源文件比较，并检查报告中的相对链接 |
| 双语、主题、移动端 | 1440px 深色英文布局、390px 浅色中文布局均通过浏览器验收；移动端没有页面横向溢出 |
| 静态隔离 | Browser Demo 的 Mock、Local Full Mode 及归档研究均明确标识。页面初次打开时没有本地模型或 API 请求，保存本地模式偏好时也可独立读取归档 |

## 回归测试

| 命令 | 结果 |
| --- | --- |
| `uv run --locked --no-sync pytest -q -rs` | 86 通过、1 跳过；当前 Windows 禁止创建符号链接；另有一条 Starlette TestClient 弃用警告 |
| `npm.cmd test` | 21 项通过，其中 5 项验证研究归档、图表数据与报告一致性 |
| `npm.cmd run test:parity` | 1 项通过，覆盖 102 个 Python / TypeScript Mock 组合 |
| `npm.cmd run build:pages` | TypeScript 检查通过，生产构建成功 |
| `npm.cmd run test:e2e` | 8 项通过，包含 3 项 Research 测试 |
| `$env:AGENTLAB_E2E_LOCAL='1'; npm.cmd run test:e2e` | 2 项通过，覆盖本地运行与 Research 静态隔离 |

首次运行新增浏览器测试时，筛选器标签未独立标识，计算器选择器也同时命中模型动作和工具结果。最终运行使用明确的无障碍标签与工具事件选择器，两项均通过。

## 本地预览与实际截图

在 `web/` 下执行。研究页可直接从哈希入口打开，本地预览地址为 `http://127.0.0.1:4173/AgentLab/#research`。

```powershell
npm.cmd run build:pages
npm.cmd run preview -- --base=/AgentLab/
```

- [桌面深色英文，概览、筛选和配对分析](images/v0.3/research-desktop.png)
- [真实失败追踪，计算结果与结构校验错误](images/v0.3/research-trace.png)
- [390px 浅色中文](images/v0.3/research-mobile-zh.png)

Pages 远程部署保持手动触发，本轮使用本地生产预览验收。研究静态文件按允许清单读取，运行记录和报告通过构建脱敏检查。扫描了 31 个生产文件，27 份静态归档与源文件逐字节一致。产物中未发现构建时注入的合成凭据标记或数据库、模型权重、运行目录。
