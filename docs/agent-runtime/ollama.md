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

## 意图识别与规划 Provider

门户助手默认以 `qwen3.5:4b` 作为意图识别与规划模型，规划模式为 `hybrid`：普通查询优先使用模型提出结构化意图；发起流程、提交、审批、修改和删除等高风险意图由 DMS 规则路由兜底保护。模型不可执行工具，失败或超时时自动回退到确定性规则路由。

```powershell
# 当前本地 Ollama
$env:DMS_AGENT_PLANNER_ENABLED = "true"
$env:DMS_AGENT_PLANNER_MODE = "hybrid" # off / shadow / hybrid / llm
$env:DMS_AGENT_PLANNER_PROVIDER = "ollama"
$env:DMS_AGENT_PLANNER_MODEL = "qwen3.5:4b" # 留空时复用 OLLAMA_CHAT_MODEL
$env:DMS_AGENT_PLANNER_FALLBACK_MODEL = "qwen3:14b" # 主模型不可用时回退
$env:DMS_AGENT_RESPONSE_SYNTHESIS_ENABLED = "true" # 用模型整理已验证的只读结果
$env:DMS_AGENT_LOW_RISK_AUTO_EXECUTE = "true" # 仅自动进入低风险填报态，不自动写入/提交
$env:DMS_AGENT_EXECUTION_MODE = "strict" # 本地实验可改为 experimental；生产环境保持 strict
```

如果部署环境不能使用 Ollama，可切换到任意 OpenAI 兼容网关（例如 vLLM、LM Studio 或企业内部模型网关），不需要修改助手业务路由：

```powershell
$env:DMS_AGENT_PLANNER_PROVIDER = "openai_compatible"
$env:DMS_AGENT_PLANNER_BASE_URL = "http://model-gateway.example/v1"
$env:DMS_AGENT_PLANNER_MODEL = "your-model"
$env:DMS_AGENT_PLANNER_API_KEY = "由部署密钥注入"

## Streamable HTTP MCP

DMS 的智能能力中心可以登记 Streamable HTTP MCP 服务，并通过“探测并同步工具”执行：

1. JSON-RPC `initialize`
2. `notifications/initialized`
3. 分页 `tools/list`

登记页面只保存地址摘要，不保存或回显 Token。Token 由部署环境注入：

```powershell
$env:DMS_MCP_SERVER_TOKENS = '{"portal-tools":"<server-token>"}'
$env:DMS_MCP_CLIENT_ALLOWED_HOSTS = "mcp.example.com"
$env:DMS_MCP_CLIENT_REQUIRE_HTTPS = "true"
```

服务探测接口：`POST /api/agent-registry/mcp-servers/<id>/probe/`。探测成功后，会把远端工具的名称、描述和 `inputSchema` 同步到 DMS 工具目录。

只读工具验证接口：`POST /api/agent-registry/mcp-tools/<id>/invoke/`，请求体为 `{ "arguments": {} }`。这个入口只允许 `readonly` 工具；需确认或写入工具必须绑定 `ProcessAction`，由 Agent Runtime 做授权、确认、幂等和审计后再接入。

当前实现的 MCP Client 是 DMS 内部的受控连接器，不会让 Ollama 直接访问任意 URL。模型只能提出结构化工具意图，实际调用仍经过注册表、风险等级和本地策略。

### RAGFlow 只读桥接

仓库中的 `mcp_gateway` 现在提供独立的 `ragflow-mcp-gateway` 入口，把 RAGFlow HTTP API 的知识库目录、对话助手目录、文档目录、文档片段、检索和无历史问答统一为六个只读 MCP 工具。RAGFlow API Key 只存在于网关环境变量，DMS 只通过 `ragflow.knowledge.readonly` 的 MCP Token 连接它。

```powershell
$env:RAGFLOW_BASE_URL = "http://127.0.0.1:9380"
$env:RAGFLOW_API_KEY = "由部署环境注入"
$env:MCP_AUTH_TOKEN = "dms-ragflow-mcp-token"
$env:MCP_PORT = "8200"
uv run ragflow-mcp-gateway
```

DMS 侧建议显式执行 `python manage.py configure_ragflow_mcp --endpoint http://127.0.0.1:8200/mcp` 登记测试态服务，完成 Token 注入和“探测并同步工具”后，再用 `--activate` 或智能能力中心启用。外部连接不通过数据库迁移自动创建，避免不同环境的迁移结果不一致。RAGFlow 对话桥接显式使用 `store_history_messages=false`，因此本阶段不会把门户会话写入 RAGFlow 历史。网关对只读请求提供有限重试：429、5xx、网络错误和超时默认最多重试 1 次，并使用指数退避；可通过 `RAGFLOW_RETRY_ATTEMPTS`（0–3）和 `RAGFLOW_RETRY_BACKOFF_SECONDS`（0–5 秒）调整。认证失败、参数错误和业务错误不会重试。

如果 DMS 和网关一起用 Docker Compose 部署，可显式叠加 `docker-compose.ai.yml`。它会把网关暴露为 `dms-ragflow-mcp:8200`，然后在 DMS 容器内执行：

```powershell
docker compose exec dvadmin3-django python manage.py configure_ragflow_mcp --endpoint http://dms-ragflow-mcp:8200/mcp --activate
```

RAGFlow API Key 只进入网关容器，DMS 只接收 MCP Token；主 Compose 不会因为升级而自动开启这条外部调用链路。用户不提供知识库范围时，助手会先通过只读目录工具读取当前 Token 可见的知识库，再自动带范围检索；如果目录工具未授权，会明确提示需要先打开该只读能力。

## 业务动作权限

助手现在可以回答“我能发起哪些流程”“我的业务权限”等问题。结果来自已发布、允许 Agent 调用且当前用户命中授权的 `ProcessAction`，不会把未授权动作暴露给模型。

业务动作按风险分层：

- 只读：可直接查询并由模型整理结果；
- 需确认：可以进入填报或创建可撤回草稿，但需要明确确认；
- 业务写入：提交、审批、删除等必须绑定动作授权、确认策略、幂等键和审计记录。

当前已经打通耗材领用的“发起 → 填报 → 草稿预览 → 确认保存 → 确认提交”链路。后续新增车辆、采购、用印等流程时，只需要登记 `ProcessAction`、配置执行适配器和授权，不需要重新设计对话页面。
```

模式含义：`off` 完全使用 DMS 规则；`shadow` 调用模型但只记录提议；`hybrid` 由模型处理模糊意图、由规则保护明确和高风险意图；`llm` 让模型作为非高风险路由的主选择器，仍保留高风险规则保护。

当前首个自动执行的低风险动作是 `office_supply.requisition.start`：用户获得授权后直接进入耗材填报态。创建草稿、提交审批、审批、删除和修改仍需对应动作授权与确认。

切换后仍由同一个 `dms_plan_portal_request` 结构化工具契约输出意图，DMS 的权限、确认、幂等、审计和业务执行层保持不变。

模型可以在规划结果中提出 `dms_task_center_list`、`dms_portal_search`、`dms_office_supply_catalog_lookup`、`dms_process_action_start` 等工具请求。Runtime 会把它们与已验证的业务步骤和动作授权进行比对；不在白名单、参数不匹配或没有授权的请求只记录为拒绝，不会直接执行。外部 MCP 服务下一阶段通过登记的 Streamable HTTP 连接器接入，仍复用同一套工具风险与动作授权。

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
- `GET /api/agent-runtime/planner/`：查看当前意图规划 Provider、模式、模型和安全回退配置。
- `POST /api/agent-runtime/planner/`：提交一条测试文本，只返回结构化意图提议，不执行查询或业务动作。

模型输出即使包含写入工具，也必须重新经过 DMS 的 `ProcessActionGrant`、风险等级和显式确认流程。

## 通用流程执行器

现在所有可由 Agent 协助的业务动作都可以走统一执行器：

```text
action_code
  -> ProcessAction：解析发布状态、执行器、风险和输入/输出 Schema
  -> ProcessActionGrant：按用户、角色、部门和全局授权校验
  -> ConfirmationPolicy：只读直通，确认/写入要求明确确认语句
  -> Adapter：domain_service / rest_api / mcp_tool / agent_route
  -> AgentActionExecution：记录排队、执行、完成/失败、结果和幂等键
```

通用执行接口：

- `POST /api/agent-runtime/actions/execute/`：执行或试运行已授权动作；请求体包含 `action_code`、`input`、`confirmation_phrase`、`idempotency_key` 和可选 `dry_run`。
- `dry_run=true` 会重新校验当前用户授权、输入契约和适配器登记；它不会访问 REST/MCP 上游、调用领域服务，也不会创建业务执行记录。
- `GET /api/agent-runtime/action-executions/`：按当前用户查看执行记录；超级管理员可用于能力中心审计全部执行记录。
- `GET /api/agent-runtime/action-executions/<execution_id>/`：读取当前用户自己的动作执行记录，适合断线恢复和审计页面。

适配器配置原则：

- `domain_service` 只允许登记在服务端适配器注册表中的函数，不根据数据库文本任意导入 Python 代码；
- `rest_api` 只允许使用服务端登记的路由名和目标主机白名单，不接受模型直接提供 URL；
- REST 请求禁止自动跟随重定向，超时会被限制在部署级上限内；动作执行记录中的输入、输出和事件摘要会限制大小并脱敏常见凭证字段；
- `mcp_tool` 必须绑定已经启用的 MCP 工具，并复用 MCP 主机、Token、风险和动作授权检查；
- `agent_route` 只允许登记的内部路由处理器。

本地能力探测可以临时设置 `DMS_AGENT_EXECUTION_MODE=experimental`。该模式会自动通过已授权动作的确认步骤，便于观察模型的完整推进能力；但仍然要求动作已发布、当前用户有 `ProcessActionGrant`、参数符合 Schema、写入动作带幂等键，并保留执行记录。它不会开放未登记动作、任意 Python 导入、任意 URL、数据库直连或超级管理员权限，生产环境不要开启。

例如新增车辆申请时，只需要创建 `vehicle.request.submit`，绑定一个受控适配器、声明 `input_schema`、配置授权和确认短语；助手可以先展示动作预览，用户确认后由同一个执行器调用，不需要为每个子系统复制一套权限和审计逻辑。
