# DMS MCP Gateway

第一阶段把 DMS 门户的三个只读能力以 MCP 工具形式提供给 Agent 或支持 MCP 的客户端：

- `dms_portal_search`：按当前网关服务身份搜索门户应用和公告；返回结果不包含应用跳转 URL。
- `dms_task_center_list`：查询 `pending`、`initiated`、`completed` 三类任务，保留分页和汇总数量。
- `dms_source_registry_list`：查看统一来源目录及已登记的能力状态。
- `dms_capability_probe`：以 Dry-run 盘点四层 Agent 能力、已登记 Agent/MCP 和规划项，不调用外部工具、不写业务数据。
- `dms_office_supply_catalog_lookup`：按名称、品牌或规格查询有限条数的在用耗材目录和库存字段。
- `dms_office_supply_requisition_list`：分页读取当前 DMS 身份可见的耗材领用申请，不提供提交、审批、编辑或删除操作；启用 `dms_jwt`/`iam_token` 时就是调用方用户范围。

## 本地启动

服务独立使用 Python 3.11+，不改变现有 Django Python 3.10 运行时：

```powershell
cd mcp_gateway
uv sync --extra dev
$env:MCP_AUTH_TOKEN = "local-dev-token"
$env:DMS_BASE_URL = "http://127.0.0.1:8000"
$env:DMS_API_TOKEN = "<DMS 登录接口返回的 access token>"
uv run dms-mcp-gateway
```

默认 MCP 地址为 `http://127.0.0.1:8100/mcp`。本地 HTTP 服务绑定 `127.0.0.1`，避免直接暴露到局域网。

## 认证边界

当前版本用 `MCP_AUTH_TOKEN` 保护网关，用 `DMS_API_TOKEN` 以 Bearer 方式调用 DMS。工具参数不接受 `user_id`、角色或部门，避免调用方伪造数据权限；DMS API 仍是最终权限判定方。

### 用户级令牌桥接

本阶段增加 `MCP_AUTH_MODE=dms_jwt`：MCP 客户端直接携带 DMS 的 access token，网关先调用 `/api/system/user/user_info/` 验证当前用户，再把同一个短期 token 转发给门户 API。此模式禁止同时配置 `DMS_API_TOKEN`，避免误退化成管理员服务身份：

```powershell
$env:MCP_AUTH_MODE = "dms_jwt"
$env:DMS_BASE_URL = "http://127.0.0.1:8000"
Remove-Item Env:DMS_API_TOKEN -ErrorAction SilentlyContinue
uv run dms-mcp-gateway
```

现有 DMS 的 IAM 不是 OIDC JWT，而是带 `tokenId` 的统一身份票据，因此增加了 `MCP_AUTH_MODE=iam_token`：网关把 MCP 的 Bearer 内容作为 IAM `tokenId`，调用 DMS 已有的 `/api/iam/auth/token-login/` 完成票据校验和 JWT 换取，再用换取的 DMS access token 调用门户 API：

```powershell
$env:MCP_AUTH_MODE = "iam_token"
$env:DMS_BASE_URL = "http://127.0.0.1:8000"
$env:DMS_IAM_EXCHANGE_PATH = "/api/iam/auth/token-login/"
Remove-Item Env:DMS_API_TOKEN -ErrorAction SilentlyContinue
uv run dms-mcp-gateway
```

这条路径不会把 IAM `tokenId` 写入审计日志，也不会把它作为 DMS API 的 Bearer token 直接透传。

网关会为每次工具调用写结构化审计事件；默认输出到 `dms_mcp.audit` 日志，可用 `MCP_AUDIT_LOG_PATH=C:\path\dms-mcp-audit.jsonl` 追加到 JSONL 文件。审计记录不保存原始令牌和上游响应正文。

生产接入时仍应把 DMS JWT 校验逐步替换为统一身份中心的 JWT/OAuth 令牌校验或令牌交换，并加入 issuer、audience、scope、过期和撤销策略；写操作要单独设计审批、幂等键和人工确认，不会直接复用这些只读工具。耗材查询仍以 DMS API 的用户令牌为最终权限边界，网关只做字段白名单和数量上限控制。

## 测试

```powershell
uv run --extra dev pytest
```

测试使用 HTTP mock，不依赖本地数据库、DMS 登录态或真实业务数据。
