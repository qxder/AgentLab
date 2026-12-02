# 网页实验台与部署

AgentLab 的网页工作台面向需要诊断工具调用、比较执行策略和复现实验的开发者、学生与研究者。界面提供实验台、三策略对照、基准评测和实验历史。首次打开默认使用深色主题，依据浏览器语言在英文和简体中文中选择，切换后的偏好保存在本地。

## 浏览器演示

需要 Node.js 22.12 或更高版本。Windows PowerShell 下可使用 `npm.cmd`。其他平台使用 `npm`。

```powershell
Set-Location web
npm.cmd ci
npm.cmd run dev
```

打开 `http://127.0.0.1:5173`，在实验台点击“双工具查询”再运行。演示在浏览器中执行算术、文本搜索、文档检索、JSON 查询和文本统计。可编辑示例中的参数。Mock 仅接受约定格式，超出范围会显示具体失败原因或提示使用示例。评测报告和界面明确标注 Mock 模拟。

## 本地完整模式

在仓库根目录的第一个终端启动 FastAPI。

```powershell
uv sync --locked --extra api --python 3.12
uv run agentlab --db .agentlab/web.sqlite3 serve
```

在另一个终端启动 Vite，访问 `http://127.0.0.1:5173`，点击页首运行模式按钮。

```powershell
Set-Location web
npm.cmd ci
npm.cmd run dev:local
```

前端通过同源 `/api` 代理到 `127.0.0.1:8000`。如已在本地配置 OpenAI 兼容或本地模型，可在启动后端时加 `--allow-model-providers`。可选列表只显示服务端允许且配置有效的 Provider。[服务端模型配置](providers.md)

## 使用工作台

| 视图 | 可执行操作 |
| --- | --- |
| 实验台 | 编辑任务，选择模型和策略，设置允许工具、最大步数、工具调用预算与超时。可取消、重新运行、保存或加载一份配置。 |
| 执行追踪 | 查看实际任务、计划、动作、工具参数与观察值、失败或输出。展开事件，再展开 JSON 详情。使用播放、暂停、单步和进度拖动查看记录。 |
| 策略对照 | 在相同任务、模型和限制下运行三种策略。柱状图展示步骤、工具调用与耗时，对照表列出输出、原因、可用 Token 与成本，追踪可并排查看。 |
| 基准评测 | 选择 Basic、Provider 和策略，观察完成任务数。按答案或保护机制筛选，展开标准值与实测值。JSON 含报告元数据和逐项记录，CSV 含逐项结果。 |
| 研究成果 | 在 `#research` 筛选已归档的真实 Qwen3 对照结果，查看答案与路径分母、配对区间、资源图、消融和失败追踪，并下载报告。两种部署都直接读取静态归档。 |
| 实验历史 | 重开运行追踪或报告，并在确认后清除当前模式的记录。浏览器保存最近最多 100 次运行和 12 份报告，受浏览器配额限制。完整模式使用启动时指定的 SQLite。 |

回放使用已保存事件。重新运行会再次执行，生成新的 ID。浏览器实验台在模型步骤间加入短暂停顿，便于查看和取消，实验台耗时包含这些停顿。对照与评测使用无展示延时的浏览器运行，耗时仍受浏览器计时和调度影响。

Browser Demo 的计算器使用 JavaScript 安全整数范围和有界浮点运算，部分 Python 数字写法及 Unicode 折叠规则超出当前覆盖。已验证的一致性范围是公开用例及其配置。完整模式的后台作业进度在服务进程内，已完成报告写入 SQLite。刷新浏览器可能丢失当前页的进行中进度。可通过历史重新查看保存的结果。

清除本地完整模式历史会删除当前 SQLite 库中的运行和报告，包含同库中的 CLI 数据。示例命令为网页使用单独的数据库路径。浏览器数据按站点与端口隔离，历史清理保留界面偏好和已保存配置。

## 静态构建

```powershell
# 在 web/ 下执行
npm.cmd run build:pages
npm.cmd run preview -- --base=/AgentLab/
```

预览地址为 `http://127.0.0.1:4173/AgentLab/`。Pages 目标为 [qxder.github.io/AgentLab](https://qxder.github.io/AgentLab/)，使用手动触发的 [Pages 工作流](../.github/workflows/pages.yml)。将仓库 Settings → Pages 的来源选为 GitHub Actions 后，可从 Actions 手动运行。静态产物为 `web/dist`。[GitHub Pages 自定义工作流](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)

根目录静态部署（例如 EdgeOne Pages）使用 `npm run build -- --base=/`，项目目录为 `web/`，发布目录为 `dist/`。两个构建均使用哈希导航，刷新时仍从静态入口加载。[Vite 静态部署路径](https://vite.dev/guide/static-deploy)

## 实际截图

- [V0.3 研究成果页、真实失败追踪与中文移动端](validation-v0.3.0-research.md)

- [实验台和双工具追踪](images/v0.2/playground.png)
- [三个策略的并排对照](images/v0.2/comparison.png)
- [Benchmark 通过率和保护机制明细](images/v0.2/benchmark.png)
- [工具预算耗尽](images/v0.2/budget-guard.png)
- [简体中文移动端浅色界面](images/v0.2/mobile-zh.png)

另见 [实测与测试记录](validation-v0.2.0.md)和 [中文录屏分镜](demo-video.zh-CN.md)。
