# 模型接口配置

## Mock

`--provider mock` 使用 `mock-rules-v1`。它根据固定的任务语法和工具观察值生成 JSON 动作，报告用量为 `unavailable`。它是测试执行协议的确定性替身，无需密钥和模型服务。示例任务包括 `Calculate 24 * 17` 和 `Count words in document relay.txt`。

## OpenAI 兼容

从 [.env.example](../.env.example) 建立仓库根目录的本地 `.env`，或者设置同名环境变量。环境优先于文件。配置 `AGENTLAB_OPENAI_MODEL`、`AGENTLAB_OPENAI_API_KEY` 和 `AGENTLAB_OPENAI_BASE_URL`。Base URL 应包含服务提供的 API 前缀，例如 `/v1`，适配器追加 `/chat/completions`。远程连接要求 HTTPS。回环地址允许 HTTP。运行时向配置的模型服务发送任务、工具定义和必要的观察值。

```powershell
uv run agentlab run --provider openai-compatible --strategy tool-calling --task "Calculate 24 * 17"
```

服务需接受 Chat Completions 的 JSON Object 输出格式和模型温度。启用 Token 预算时请求包含 `max_completion_tokens`。若设置了种子，适配器提交 `seed`，实际可复现性取决于服务。报告保存所请求的模型名、种子以及响应中可用的模型版本和 fingerprint。[Chat Completions 接口规范](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)

## 本地模型

使用已运行的 Ollama 或兼容服务，并在 `AGENTLAB_LOCAL_MODEL` 中填写已安装的模型名。默认 Base URL 为 `http://127.0.0.1:11434/v1`。也可配置其他回环 IP 和端口。需要鉴权的本地网关可设置 `AGENTLAB_LOCAL_API_KEY`。适配器启用预算时使用 `max_tokens`，以匹配本地接口的参数。模型下载和服务启动由使用者管理。[Ollama API 兼容说明](https://docs.ollama.com/api/openai-compatibility)

```powershell
uv run agentlab run --provider local --strategy tool-calling --task "Calculate 24 * 17"
```

## 调优与计价

在相应的 `AGENTLAB_OPENAI_` 或 `AGENTLAB_LOCAL_` 前缀下，可设置 `TEMPERATURE`（默认 0）、`TIMEOUT`（默认 20 秒）、`SEED`，以及两项每百万 Token 的 USD 计价 `INPUT_USD_PER_MILLION` 和 `OUTPUT_USD_PER_MILLION`。用量齐全时才估算费用，公式是输入和输出 Token 分别乘以对应单价后求和，再除以一百万。该估算使用两档计价，缓存折扣、附加费和税费由服务账单决定。

`--timeout` 是整个任务的截止时间，提供商超时另设。网关的 JSON 格式、温度、种子或预算参数支持可能不同。响应缺失可靠用量时，Token 预算模式会中止；普通模式下仍可执行并报告 `unavailable`。本次验收覆盖模拟 HTTP 服务，真实 OpenAI 兼容端点和 Ollama 模型待实测。
