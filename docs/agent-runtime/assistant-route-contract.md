# DMS 助手路由契约

## 目标

助手不直接扫描所有 Django URL，也不直接执行模型返回的任意 URL、函数或 SQL。新增能力需要进入受控注册面，再由 Agent Runtime 将它汇总为用户范围内的助手路由。

当前路由目录接口：

```text
GET /api/agent-runtime/routes/
```

接口返回的 `routes` 同时用于能力中心展示、规划器上下文和只读 MCP 动态路由校验；它不返回 MCP endpoint、Token 或 OAuth 密钥。

## 新增功能应选择的注册方式

| 场景 | 注册方式 | 助手行为 |
| --- | --- | --- |
| 打开一个已有门户页面 | 新增启用菜单并绑定内部 `web_path` | 自动进入导航路由，按用户菜单权限过滤 |
| 查询 DMS 内部数据 | 注册只读 `ProcessAction` 或内置领域服务 | 进入统一查询能力，执行前仍校验用户授权 |
| 连接外部系统的只读能力 | 登记 MCP 服务和工具，工具为 enabled、readonly、allow_agent | 自动生成 `mcp.readonly.*` 路由，模型可提出查询参数 |
| 发起或提交业务流程 | 注册 `ProcessAction`、Schema、执行适配器和授权 | 模型只提出动作，Runtime 负责确认、幂等、审计和执行 |
| 写入型外部能力 | MCP 工具绑定 `ProcessAction`，不得直接作为动态只读路由 | 必须经过动作授权和确认策略 |

## ProcessAction 最小契约

建议每个流程动作至少填写：

- `action_code`：稳定、全局唯一，例如 `vehicle.request.create`；
- `system_code`、`flow_code`、`action_kind`：用于任务中心、审计和规划上下文；
- `executor_type` 与 `executor_ref`：绑定 DMS 领域服务、受控 REST、MCP 或 Agent 路由；
- `input_schema`：JSON Schema 子集，明确 required、properties、类型、枚举和长度约束；
- `output_schema`：约束执行结果，防止上游返回不可记录数据；
- `risk_level`、`confirmation_policy`、`idempotent`；
- `allow_agent=true` 并配置至少一条有效授权规则。

模型提出的参数只作为建议。Runtime 会再次执行输入 Schema 校验；缺少必填字段时会进入待补充状态，不会直接调用业务适配器。

## MCP 动态路由边界

动态 MCP 路由只收录同时满足以下条件的工具：

1. MCP 服务 `active`；
2. 工具 `enabled`；
3. 工具 `risk_level=readonly`；
4. 工具 `allow_agent=true`；
5. 已登记输入 Schema。

每次真实调用仍会重新检查服务状态、工具状态、Agent 开关和输入 Schema，并写入 `McpInvocation` 审计。确认级和写入级 MCP 不会因为出现在远端 `tools/list` 中就获得模型执行权限。

动态路由解析必须以目录中的完整 `source` 和 `tool_code` 为准；`server_code` 可以包含点号（例如 `ragflow.knowledge.readonly`），不能通过固定层级的字符串 `split` 推断服务归属。

## 推荐扩展流程

1. 在智能能力中心登记 Agent/MCP/流程动作；
2. 为菜单、动作和工具补充稳定标识与 Schema；
3. 使用 `/api/agent-runtime/routes/` 检查当前用户是否能发现目标路由；
4. 使用能力中心的只读 MCP 验证或动作 Dry-run 检查适配器；
5. 通过助手对话验证规划、确认、执行和审计链路；
6. 再发布到更大用户范围，并保留路由版本和授权变更记录。

## 不应做的事情

- 不要把任意外部 URL 直接交给模型；
- 不要把数据库连接、Token 或密钥写入路由目录；
- 不要仅通过修改提示词开放写入权限；
- 不要让模型自行决定角色、部门或数据范围；
- 不要为每个新流程复制一套对话分支，优先登记为 `ProcessAction`。
