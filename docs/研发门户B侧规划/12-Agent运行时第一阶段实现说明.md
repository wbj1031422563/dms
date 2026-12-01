# Agent 运行时第一阶段实现说明

## 本阶段目标

先建立与具体模型供应商、MCP 服务和消息队列无关的运行时骨架。一次对话上下文是 `session`，一次实际执行是 `run`，浏览器或下游业务的连接是独立订阅。后续上游 SSE、JSON 行流、WebSocket 都通过适配器转换成统一事件。

## 已实现能力

- `AgentSession` 保存用户、业务场景和会话上下文。
- `AgentRun` 保存路由、版本、提供方、请求 ID、截止时间、心跳和租约。
- `AgentEvent` 在单个运行内使用严格递增的 `seq`，支持断线续读。
- 运行状态统一为 `queued`、`running`、`completed`、`interrupted`、`failed`。
- 服务层限制非法状态迁移，终态运行不能继续写入输出事件。
- 支持创建、开始、取消、心跳、状态查询和事件查询。
- 事件接口支持 JSON 回放；请求 `Accept: text/event-stream` 时返回标准 SSE 事件帧。
- `reclaim_expired_runs()` 根据总截止时间或执行租约把失联运行标记为 `interrupted`，并记录 `timeout`。

## 当前边界

1. 还没有绑定具体上游模型、Agent 或 MCP 工具。
2. SSE 目前提供已持久化事件的回放，长连接实时推送和事件存储分层要在适配器接入后按负载决定。
3. 业务数据写入仍需由领域服务执行，运行时只保存结构化结果和事件。
4. `reclaim_expired_runs()` 后续应接入 Celery 定时任务或独立 worker，并补充资源清理回调。

## 下一步

- 为 Portal 搜索和本人任务查询注册只读工具。
- 增加 SSE、NDJSON、WebSocket 上游适配器并统一映射 `output.delta`、`tool.started`、`tool.completed`、`run.*` 事件。
- 建立业务路由策略：组织、角色、数据范围、操作白名单、超时和版本一起参与决策。
- 对需要写入的工具增加人工确认、幂等键和审计关联。
