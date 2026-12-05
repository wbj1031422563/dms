# Agent Runtime 运行时回收

## 统一回收命令

```powershell
python manage.py cleanup_agent_runtime --dry-run
python manage.py cleanup_agent_runtime
python manage.py cleanup_agent_runtime --stale-seconds 900
```

命令统一处理两类状态：

- `AgentRun` 处于 queued/running，但已经超过 `deadline_at`、`lease_expires_at` 或心跳阈值的运行，转为 `interrupted`，原因记录为 `timeout`；
- `McpInvocation` 处于 running 且超过 `DMS_MCP_INVOCATION_STALE_SECONDS` 的调用审计，转为 `timeout`，错误码为 `MCP_AUDIT_STALE`。

运行监控还会按 `DMS_AGENT_RUNTIME_STALE_SECONDS`（默认沿用 `DMS_MCP_INVOCATION_STALE_SECONDS`）判断最近心跳是否失效。心跳失效或租约已过期的活动运行会标记为“待回收”，但只读监控不会直接修改数据库；实际回收仍由统一任务执行。

默认只读检查可以直接作为计划任务运行。生产环境建议先观察 `--dry-run` 输出，再按分钟或更长周期调度正式回收。回收不会删除运行、事件或审计记录，只会补全终态和回收时间。

## 调度建议

Windows 计划任务、Celery Beat、容器 Cron 或 Kubernetes CronJob 都可以调用同一个管理命令。调度器本身不应直接更新 Agent 表；所有状态迁移仍通过 Agent Runtime service 完成，以保证事件链和终态规则一致。

## 助手后台运行与事件流

门户助手请求可以携带 `background=true`：接口会先创建并启动 `AgentRun`，随后把执行交给 Celery 任务 `agent_runtime.execute_assistant_run`，接口返回 `202` 和运行标识。前端再以 `after_seq` 读取 SSE 事件，直到收到 `run.completed`、`run.interrupted` 或 `run.failed`；连接中断时可以从最后一个序号继续，不会重复执行助手。事件接口同时支持标准 SSE `Last-Event-ID` 请求头，并返回 `X-Agent-Event-Schema: 1.0`。

```json
{
  "message": "查询我的待办",
  "background": true,
  "request_id": "portal-unique-request"
}
```

本地未配置独立 Redis/Worker 时，项目现有的 Celery eager 配置仍会在当前进程执行任务，保持开发环境可用；生产环境应运行 Celery Worker，并将 `CELERY_BROKER_URL` 配置为可持久化的 Redis 或 RabbitMQ。后台队列提交失败会把运行转为 `failed`，写入 `AGENT_QUEUE_UNAVAILABLE`，不会留下“运行中但无人处理”的悬挂记录。

## 放开模型执行权限

日常联调建议使用辅助执行档位：只读请求和已授权的低风险准备动作可自动继续，真实提交仍要求明确确认。

```text
DMS_AGENT_EXECUTION_MODE=assisted
```

本机需要观察已授权动作完整自动推进时，才临时使用：

```text
DMS_AGENT_EXECUTION_MODE=autonomous
```

重启 DMS 后，已发布且命中当前用户授权的 `ProcessAction` 可以自动继续，不再为每个确认级动作停留在预览；模型仍不能调用未登记 MCP、任意 SQL、任意 Python 或任意外部 URL。执行模式会在 Agent Runtime 诊断、助手路由目录和运行策略中返回，便于确认当前到底是哪种权限状态。

生产建议使用：

```text
DMS_AGENT_EXECUTION_MODE=strict
```

并通过 `ProcessActionGrant` 只为指定角色/部门打开具体动作；Git 版本只能回退代码，不能回滚已经发生的业务写入，因此数据库写入仍需领域服务、幂等和审计控制。

## 运行监控

智能能力中心的“运行监控”使用管理员接口：

```text
GET  /api/agent-runtime/runs/monitor/?status=running&scene=portal.assistant
POST /api/agent-runtime/runs/{run_id}/admin-cancel/
```

监控接口只允许智能能力管理员查看全量运行，返回运行人、路由、截止时间、是否超时、是否待回收和错误码；普通用户不会因为该接口获得其他用户的运行详情。管理员中断会复用 `AgentRun` 状态迁移，并写入 `run.interrupted` 事件，清理任务仍由统一回收命令兜底。

## 上游流式协议归一化

`agent_runtime.stream_protocol` 提供无副作用的协议适配基础：SSE 按 `event/id/data` 解析，NDJSON 按行解析，OpenAI 兼容的 `choices[].delta.content`、工具调用和 `finish_reason` 会被映射到 `output.delta`、`tool.call` 和 `run.completed`。适配器只返回统一事件对象，不直接写数据库；真正落库仍必须通过 `append_event`，因此不同上游不会产生多套会话状态机。

需要落库时使用 `append_normalized_provider_event(run, protocol, value, ...)`，它会把上游协议和事件 ID保存在事件负载的 `_upstream` 字段中，便于断点续读、问题定位和资源回收审计。

MCP 熔断状态使用 Django Cache 保存：默认连续 3 次上游超时、连接失败、HTTP/RPC 或响应解析错误后暂时打开 60 秒，可通过 `DMS_MCP_CIRCUIT_FAILURE_THRESHOLD` 和 `DMS_MCP_CIRCUIT_OPEN_SECONDS` 调整。健康探测成功或一次正常工具调用会关闭熔断；缓存不可用时熔断降级为关闭状态，但不会阻断已有的本地权限校验和审计。

智能能力中心的“批量健康探测”使用 `POST /api/agent-registry/mcp-servers/probe-all/`，只探测 `active/testing` 服务，最多处理 50 个连接。每个服务独立返回 `healthy/unhealthy`、耗时、远端工具数和同步工具数，单个上游失败不会中断其他服务；探测过程只执行 MCP `initialize` 与 `tools/list`，不会调用业务工具，也不会覆盖管理员已调整的工具风险策略。

MCP 调用默认对只读工具允许 1 次瞬时故障重试，采用 250ms 起步的指数退避，最多不超过 3 次重试；写入工具默认不重试，避免超时后重复提交，可通过 `DMS_MCP_RETRY_ATTEMPTS`、`DMS_MCP_RETRY_BACKOFF_SECONDS` 和 `DMS_MCP_RETRY_WRITE_ENABLED` 调整。每个用户对每个 MCP 服务默认每分钟最多调用 60 次，可通过 `DMS_MCP_RATE_LIMIT_PER_MINUTE` 和 `DMS_MCP_RATE_LIMIT_WINDOW_SECONDS` 调整；限流键使用用户与服务隔离，缓存不可用时限流降级放行但仍保留审计。

## 监控字段

重点关注：

- Agent Run 的 `status`、`termination_reason`、`error_code`；
- MCP 调用的 `status`、`error_code`、`duration_ms`；
- `MCP_AUDIT_STALE` 数量和连续增长情况；
- `deadline_at` 与 `lease_expires_at` 过期数量；
- Agent Runtime 心跳失效/待回收数量，以及 `DMS_AGENT_RUNTIME_STALE_SECONDS` 配置；
- 同一 `request_id`、`run_id` 的事件是否能按 `seq` 连续读取。
