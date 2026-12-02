# 模型接口配置

## Mock

`--provider mock` 使用 `mock-rules-v1`。它根据固定的任务语法和工具观察值生成 JSON 动作，报告用量为 `unavailable`。它是测试执行协议的确定性替身，无需密钥和模型服务。示例任务包括 `Calculate 24 * 17` 和 `Count words in document relay.txt`。

## OpenAI 兼容

从 [.env.example](../.env.example) 建立仓库根目录的本地 `.env`，或者设置同名环境变量。环境优先于文件。配置 `AGENTLAB_OPENAI_MODEL`、`AGENTLAB_OPENAI_API_KEY` 和 `AGENTLAB_OPENAI_BASE_URL`。Base URL 应包含服务提供的 API 前缀，例如 `/v1`，适配器追加 `/chat/completions`。远程连接要求 HTTPS。回环地址允许 HTTP。运行时向配置的模型服务发送任务、工具定义和必要的观察值。

```powershell
uv run agentlab run --provider openai-compatible --strategy tool-calling --task "Calculate 24 * 17"
```

服务需接受 Chat Completions 的 JSON Object 输出格式、模型温度及 `max_completion_tokens`。若设置了种子，适配器提交 `seed`，实际可复现性取决于服务。报告保存所请求的模型名、种子以及响应中可用的模型版本和 fingerprint。[Chat Completions 接口规范](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)

## 本地模型

使用已运行的 Ollama 或兼容服务，并在 `AGENTLAB_LOCAL_MODEL` 中填写已安装的模型名。默认 Base URL 为 `http://127.0.0.1:11434/v1`。也可配置其他回环 IP 和端口。需要鉴权的本地网关可设置 `AGENTLAB_LOCAL_API_KEY`。适配器发送 `max_tokens` 控制单次生成。可选的 `AGENTLAB_LOCAL_REASONING_EFFORT` 随请求发送，空值使用服务默认设置。对支持开关思考的 Qwen3，可设为 `none`。模型下载和服务启动由使用者管理。[Ollama API 兼容说明](https://docs.ollama.com/api/openai-compatibility)

```powershell
uv run agentlab run --provider local --strategy tool-calling --task "Calculate 24 * 17"
```

## 调优与计价

在相应的 `AGENTLAB_OPENAI_` 或 `AGENTLAB_LOCAL_` 前缀下，可设置 `TEMPERATURE`（默认 0）、`TIMEOUT`（默认 20 秒）、`SEED`，以及两项每百万 Token 的 USD 计价 `INPUT_USD_PER_MILLION` 和 `OUTPUT_USD_PER_MILLION`。用量齐全时才估算费用，公式是输入和输出 Token 分别乘以对应单价后求和，再除以一百万。该估算使用两档计价，缓存折扣、附加费和税费由服务账单决定。

`TOP_P` 可选，`MAX_OUTPUT_TOKENS` 默认为 512。使用 `--max-tokens` 时，单次生成上限取提供方上限与剩余 Token 预算中较小的值，输入 Token 仍需等提供方报告后检查。`--timeout` 是整个任务的截止时间，提供商超时另设。网关的 JSON、生成和种子参数支持可能不同。缺失用量时普通模式报告 `unavailable`，开启 Token 预算的运行停止。

默认只允许每个拒绝动作纠正一次。可以用 `--max-action-retries` 指定 0–3 次。每次纠正都消耗模型步骤和实际用量，只有通过校验的工具动作才会调度。费用使用输入、输出价格和已报告用量计算，纠正费用已包含在总费用中。

Ollama 本地 Qwen3 4B 与 8B 已完成 Basic、独立留出集和消融对照。其他 OpenAI 兼容端点的自动化测试使用离线 HTTP 模拟。[跨模型研究报告](qwen3-cross-model.zh-CN.md)
