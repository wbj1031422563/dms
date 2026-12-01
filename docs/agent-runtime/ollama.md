# DMS Agent Runtime：本地 Ollama 模型策略

## 当前本机结果

本机 Ollama `0.40.19` 已可用。当前模型按职责分层：

| 职责 | 默认模型 | 说明 |
| --- | --- | --- |
| 对话/轻量路由 | `qwen3.5:4b` | 本机已验证能返回原生 `tool_calls`，并固定 40960 上下文以控制内存 |
| 复杂规划 | `qwen3:14b` | 适合较长的意图分解和参数补全 |
| 向量 Embedding | `bge-m3:latest` | 保留，不替换为聊天模型 |
| 语音识别 | `ZimaBlueAI/whisper-large-v3:latest` | 保留，不替换为聊天模型 |
| 旧聊天模型 | `qwen:14b` | 不再作为聊天/规划默认模型 |

模型配置在 `conf/env.py`（本地）和 `conf/env.example.py`（模板）中维护，也可通过环境变量覆盖：

```powershell
$env:DMS_OLLAMA_CHAT_MODEL = "qwen3.5:4b"
$env:DMS_OLLAMA_PLANNER_MODEL = "qwen3:14b"
$env:DMS_OLLAMA_NUM_CTX = "40960"
```

## 与 MCP、Hook、Skill 的边界

```text
用户请求
  -> Ollama：识别意图，提出结构化 tool call
  -> Agent Runtime：校验 schema、会话状态、权限、ProcessAction、确认策略
  -> MCP/内部领域服务：执行已授权的读操作或确认后的业务动作
  -> Agent Runtime：记录 tool.call/tool.result、流式状态和审计
```

- Ollama 不直接执行 MCP；它只生成工具调用提议。
- MCP 是工具连接与传输层，当前 DMS 网关默认暴露权限范围内的只读工具。
- Hook 是 Runtime 生命周期拦截点，适合做敏感字段脱敏、超时、幂等、确认和审计。
- Skill 是服务端维护的场景知识、工具白名单和输出约束，不能由模型自行提升权限。

## 验证入口

- `GET /api/agent-runtime/ollama/`：查看 Ollama 版本、模型列表、默认选择和 tools 能力。
- `POST /api/agent-runtime/ollama/`：只请求模型提出一个只读任务工具调用，不执行该工具。

模型输出即使包含写入工具，也必须重新经过 DMS 的 `ProcessActionGrant`、风险等级和显式确认流程。
