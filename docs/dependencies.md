# 依赖与许可证

| 组件 | 作用 | 许可证 |
| --- | --- | --- |
| Pydantic | 验证运行配置、模型动作和工具输入，导出 JSON Schema | MIT |
| HTTPX | Chat Completions 的异步 HTTP 客户端与传输测试 | BSD-3-Clause |
| python-dotenv | 读取本地 `.env` 中的模型配置 | [BSD-3-Clause](https://github.com/theskumar/python-dotenv/blob/main/LICENSE) |
| FastAPI | 可选本地 HTTP API | [MIT](https://github.com/fastapi/fastapi/blob/master/LICENSE) |
| Uvicorn | 启动本地 ASGI 服务 | BSD-3-Clause |
| pytest | 本地和 CI 自动化测试 | MIT |
| setuptools | 构建可安装的 Python wheel | [MIT](https://github.com/pypa/setuptools/blob/main/LICENSE) |
| uv | 环境和锁文件管理 | [MIT 或 Apache-2.0](https://github.com/astral-sh/uv/blob/main/docs/reference/policies/license.md) |
| Python 标准库 | asyncio 执行、AST 解析、JSON 和 sqlite3 | PSF License；SQLite 引擎为公有领域 |

直接依赖声明见 [pyproject.toml](../pyproject.toml)。解析后的完整依赖版本见 [uv.lock](../uv.lock)。项目采用原有 [MIT License](../LICENSE)。

Web 使用 React 和 Vite（MIT）、TypeScript（Apache-2.0）及 Lucide 图标（ISC）。测试由 Vitest（MIT）和 Playwright（Apache-2.0）执行。精确版本和依赖完整性记录在 [web/package-lock.json](../web/package-lock.json)。
