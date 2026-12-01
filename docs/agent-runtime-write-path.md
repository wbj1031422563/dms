# Agent Runtime 真实数据与流程写入路径

## 结论

DMS 的 Agent 不应直接连接业务数据库，也不应把 SSE 当成业务写入协议。推荐分成三条链路：

1. **数据读取**：Agent Runtime 调用 DMS 的权限范围 API 或只读查询服务；数据库只作为后端实现细节，不能把数据库账号、SQL 和未过滤字段交给模型。
2. **业务写入**：Agent Runtime 经过意图识别、规划、动作注册表授权和确认后，调用 DMS 领域 API/领域服务。业务 API 负责事务、状态校验、库存校验、幂等和审计。
3. **状态输出**：DMS 将一次调用包装成 `AgentRun`，通过统一事件模型向前端输出 SSE；长任务由 Worker 执行，前端用 `run_id` 续读事件。

## 传输协议分工

| 场景 | 推荐协议 | 作用 | 是否直接改业务数据 |
| --- | --- | --- | --- |
| Agent 调用 DMS 能力 | MCP Streamable HTTP | 将工具、输入 schema、风险注解和用户令牌传给 Agent | 由工具内部调用 DMS API；不绕过 DMS 权限 |
| 业务新增/提交 | DMS REST/HTTP API 或内部领域服务 | 接收结构化命令，执行事务和状态机 | 是，必须经过确认和幂等 |
| 助手向浏览器输出 | Agent Runtime SSE | 输出 `plan.created`、`tool.call`、`tool.result`、`output.delta`、`run.completed` | 否，只传状态 |
| 上游模型流式响应 | Provider adapter → 内部事件 | 统一 OpenAI/RAGFlow/NDJSON/SSE 等上游差异 | 否 |
| 历史兼容 | MCP SSE | 兼容旧 MCP 客户端 | 由工具内部决定，不建议作为新默认 |

因此，典型链路是：

```text
用户意图
  -> plan_assistant_request
  -> policy / process_action_grant / confirmation
  -> AgentRun(command_id, idempotency_key)
  -> DMS REST API 或领域服务
  -> transaction + business state machine
  -> AgentEvent
  -> SSE /api/agent-runtime/runs/{run_id}/events/
```

## 以耗材领用为例

当前已经可以真实读取：

- `GET /api/office-supplies/catalog/options/`：在用耗材、库存、单位、规格；
- `GET /api/office-supplies/requisitions/`：按当前用户可见范围读取申请；
- 助手会把查询结果裁剪成白名单字段后展示。

当前已开放的最低风险写入是：

- 用户明确输入“确认保存草稿”；
- 后端读取当前会话中的草稿预览；
- 通过现有领域 serializer 创建 `待提交` 申请草稿；
- 不提交审批、不扣减库存、不改变审批流程状态。

当前已针对耗材领用开放第一条“确认后提交审批”链路，但仍不让模型直接调用任意 `POST`。`agent_registry.ProcessAction` 负责登记子系统、子流程、动作阶段（发起、草稿、提交、审批、撤销、查询）、执行适配器、风险和确认策略，并可绑定一个负责编排的 Agent 或具体 MCP 工具；`ProcessActionGrant` 负责按所有用户、用户、角色或部门授权。Agent Runtime 使用专用领域适配器，复用现有提交审批逻辑；只有动作已发布、用户命中允许授权、当前会话创建的草稿仍为 `待提交`，且用户明确输入“确认提交耗材申请”时才会执行。

流程动作按阶段独立控制：

- `office_supply.requisition.start`：控制是否可以从安全计划进入表单准备阶段；
- `office_supply.requisition.draft.create`：控制是否可以创建可逆的待提交草稿；
- `office_supply.requisition.submit`：控制是否可以在二次确认后提交审批。

动作登记页只保存 Agent/MCP 的元数据引用，不从数据库动态导入任意函数或 URL。真正执行仍由后端 allowlist 适配器负责，MCP 工具必须先登记、启用并通过风险策略，Agent 必须已发布且启用。

后续统一命令接口仍应至少包含：

```json
{
  "run_id": "...",
  "command_id": "...",
  "idempotency_key": "portal-user-1-...",
  "action_code": "office_supply.requisition.submit",
  "resource_id": 123,
  "confirmation": {
    "confirmed_by": 1,
    "confirmed_at": "2026-12-01T14:40:00+08:00",
    "summary_hash": "..."
  }
}
```

服务端会重新读取申请单、校验申请人和组织权限、确认状态仍为 `待提交`、校验明细与库存，并复用现有流程配置和事务逻辑。当前提交结果会回写申请单状态并通过 `tool.call`、`tool.result` 和 `output.delta` 事件返回；数据库连接中断时不会自动重复提交。确认内容失效、申请单被修改、超过有效期或幂等键重复时，必须拒绝执行，统一命令接口将在下一阶段补齐。

## Agent 工具风险约定

只读工具使用：

```json
{
  "readOnlyHint": true,
  "destructiveHint": false,
  "idempotentHint": true,
  "openWorldHint": false
}
```

写工具必须使用专用动作名，例如 `dms_office_supply_requisition_submit`，并标记 `readOnlyHint: false`、`destructiveHint: true`。工具输入只能是结构化业务参数和确认凭证，不接受 SQL、任意 URL、用户 ID 覆盖、角色覆盖或部门覆盖。

## 数据库接入边界

- **允许**：后端 ORM/领域服务读取真实业务表；只读 Agent 查询服务；报表/统计使用只读数据库账号或只读副本。
- **不允许**：Agent 直接拼接 SQL；模型持有数据库连接串；MCP 参数携带 `user_id` 伪造权限；用检索结果触发隐式写入。
- **必须保留**：用户身份、组织范围、数据权限、字段脱敏、来源时间、审计事件、超时回收和幂等记录。

## 后续实施顺序

1. 为已开放的只读数据工具增加分页、更新时间和字段来源。
2. 将现有流程能力登记为 `FlowCapability`，包含 action code、输入 schema、风险等级、确认策略和回滚/补偿策略。
3. 为 `ProcessAction` 增加版本发布、灰度范围和授权变更审计。
4. 增加统一 `command_id / idempotency_key / confirmation` 命令接口，把当前耗材提交适配器迁移到标准命令处理器。
5. 让写工具只调用命令接口；Agent Runtime 负责流式状态，不负责事务细节。
5. 接入 RAGFlow、其他模型或上游流协议时，统一转换为内部事件，不改变下游 DMS API 和前端 SSE 合约。
