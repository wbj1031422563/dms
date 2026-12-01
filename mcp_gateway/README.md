# DMS MCP Gateway

第一阶段把 DMS 门户的三个只读能力以 MCP 工具形式提供给 Agent 或支持 MCP 的客户端：

- `dms_portal_search`：按当前网关服务身份搜索门户应用和公告；返回结果不包含应用跳转 URL。
- `dms_task_center_list`：查询 `pending`、`initiated`、`completed` 三类任务，保留分页和汇总数量。
- `dms_source_registry_list`：查看统一来源目录及已登记的能力状态。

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

这只是本地联调方案。生产接入时应替换为统一身份中心签发的 JWT/OAuth 令牌校验，并做 MCP 客户端主体到 DMS 用户/组织权限的映射；写操作要单独设计审批、幂等键和人工确认，不会直接复用这三个只读工具。

## 测试

```powershell
uv run --extra dev pytest
```

测试使用 HTTP mock，不依赖本地数据库、DMS 登录态或真实业务数据。
