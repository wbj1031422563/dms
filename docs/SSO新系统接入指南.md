# DMS 新系统 SSO 接入指南

本指南面向已经独立开发或独立部署的子系统。默认原则是：DMS 作为统一身份和门户入口，子系统保留自己的业务代码、数据库和业务权限。

## 1. 先选择接入路线

| 路线 | 适用情况 | DMS 配置 |
| --- | --- | --- |
| 普通链接 | 子系统暂时不能改造 | `access_mode=link`、`release_state=link` |
| DMS 内部票据 | 自研、内网、跨服务器但能互通 | `access_mode=internal`、`iam_target_system_id=internal:<target>` |
| IAM | 已经接入统一 IAM 的系统 | `access_mode=iam`，登记 IAM appId |
| OA | 通过 OA 完成登录的异构系统 | `access_mode=oa`，登记 OA 应用和 Ticket 信息 |

新开发的内部系统优先使用内部票据，不要把 DMS 用户密码同步到子系统。

## 2. DMS 应用登记

在 SSO 管理中心登记：

- 系统名称、唯一 `system_code`、入口 URL；
- 部署拓扑、业务 API 根地址、退出地址和当前版本；
- 用户主数据来源和接入契约版本；
- 接入方式、认证目标标识、负责人和责任部门；
- 健康检查 URL、可见部门或角色；
- 初始发布状态使用 `building` 或 `link`。

IAM、OA、内部票据应用必须填写稳定的 `system_code`。普通链接可以暂时不填写，但正式治理时也建议补齐。

其中入口 URL 和业务 API 地址要分开维护：入口 URL 用于浏览器跳转，业务 API 地址用于服务端数据适配器、Agent 或 MCP 调用。API 地址不代表已经具备调用权限，真实调用仍需目标系统的业务权限和服务端白名单。

## 3. 内部票据服务端配置

配置只放在 DMS 后端部署环境或密钥管理系统中，不提交到 Git：

```python
INTERNAL_SSO_REQUIRE_TARGET_SECRET = True
INTERNAL_SSO_TARGETS = {
    "material_system": {
        "landing": "https://<target-host>/sso-ticket",
        "introspect": "https://<target-host>/api/internal-sso/introspect/",
        "secret": os.environ["DMS_SSO_MATERIAL_SYSTEM_SECRET"],
        "standalone_enabled": False,
    },
}
```

密钥只以环境变量或 Secret 引用的方式注入。浏览器不保存密钥，也不负责计算 HMAC。

## 4. 子系统最小实现

子系统需要实现：

1. `/sso-ticket`：接收 DMS 的一次性票据和 state；
2. 后端调用 DMS `POST /api/internal-sso/introspect/`；
3. 校验成功后建立子系统本地会话；
4. 业务权限继续由子系统自己判断；
5. 保留本地登录、退出和故障回退能力；
6. 提供一个不返回业务数据的 `/health` 或 `/healthz`。

DMS 提供以下内部 SSO 接口：

```text
POST /api/internal-sso/issue-ticket/
POST /api/internal-sso/authorize/
POST /api/internal-sso/introspect/
POST /api/internal-sso/sso-ticket-exchange/
```

票据是目标绑定、短时有效、单次消费的凭证。子系统不得信任浏览器直接提交的用户姓名、部门或角色。

## 5. 数据和数据库边界

推荐：

```text
DMS 用户与组织 ──身份/API──> 子系统本地用户映射
DMS 门户入口   ──API──────> 子系统业务数据
子系统业务数据库独立维护
```

子系统可以保留最小的本地用户映射表，但不要共享 DMS 数据库账号，也不要直接修改 DMS 用户表。跨系统数据通过 API 或经过认证的适配器访问。

## 6. 验证和发布

按以下顺序推进：

```text
登记 → L0 配置检查 → L1 协议检查 → 测试环境 L2 → 生产环境 L2 → L3 运行治理 → 发布为 SSO
```

发布前执行：

```powershell
python manage.py check_internal_sso_targets --strict
```

管理中心的“配置一致性”会同时检查：

- 应用登记是否存在；
- `internal:<target>` 是否合法；
- 服务端是否登记相同 target；
- landing、introspect 和目标密钥是否齐全；
- 是否存在未被任何门户应用使用的服务端 target。

该检查只读取本地登记和服务端配置，不代表目标系统网络已经真实可达。网络和登录链路仍需健康检查及 L2 真实用户验收。

应用登记页的“检查 API”只会请求数据库中已登记的 `api_base_url`，不接受前端临时地址，不携带业务 Token，也不读取响应正文。结果分为“可访问、需要授权、不可用、未检查”四类；“需要授权”表示网络基本可达，但后续 Agent/MCP 还需要配置服务端授权和业务权限。

## 7. 配置文件和插件

每个独立子系统建议维护自己的：

```text
Dockerfile
docker-compose.yml
.env.example
数据库迁移
插件依赖
SSO 接入说明
健康检查
```

DMS 仓库中只保存低敏的接入清单、模板和 `.env.example`，不要保存生产 `.env`、数据库密码、SSO secret、API Key 或 Token。

## 7.1 组织与角色映射管理

SSO 管理中心的“组织映射”页提供 IAM 标识到 DMS 本地 RBAC 的管理入口：

- 角色映射：`IAM 角色编码 → DMS 本地角色`；
- 部门映射：`IAM 部门编码 → DMS 本地部门`，支持按本地部门树选择；
- 每条映射可单独控制启用状态和登录时自动同步；
- 映射管理接口仅允许管理员或超级管理员，不会在页面保存 IAM 凭据；
- 保存映射只修改 DMS 本地控制面，不会主动访问 IAM；登录同步仍由现有同步服务按配置执行。

对应接口为：

```text
GET/POST/PUT /api/iam/roles/mappings/role/
GET/POST/PUT /api/iam/roles/mappings/dept/
GET         /api/iam/roles/sync/stats/
```

`PUT` 使用完整映射对象，便于兼容当前后端的权限过滤器；停用映射优先于删除，保留回溯信息。

## 8. 登记可供 Agent/MCP 使用的 API 能力

当子系统已经具备稳定的业务 API 后，在 SSO 管理中心的“API 能力目录”登记能力。能力登记与系统入口复用同一条应用主数据，不再为 Agent 另建一套系统清单。

每条能力至少包含：

- 稳定且全局唯一的能力编码，例如 `material.inventory.search`；
- 所属系统、HTTP 方法和相对路径，例如 `GET /api/materials/inventory`；
- `read` 查询或 `action` 业务动作；
- 调用范围：继承系统入口、系统可见用户、指定角色或指定部门；指定范围只能收窄权限，不能扩大系统入口可见范围；
- 风险等级、是否需要用户确认、业务权限编码；
- 超时、幂等键、审计要求以及低敏输入/输出字段定义。

安全约束：

1. 路径只能是相对路径，不能登记完整域名、查询串、片段或路径穿越；
2. 查询能力只能是 GET、低风险、无需确认；
3. 业务动作必须是非 GET、需确认，并至少记录审计；
4. 输入/输出定义中不能保存密码、Token、Cookie、Authorization 或 API Key；
5. 新建或修改后的能力默认为草稿，必须“提交审核 → 管理员通过 → 管理员启用”；
6. 只有“已审核且启用”的能力会出现在 `GET /api/sso_capabilities/catalog/`；
7. 满足 `read + GET + 已审核 + 已启用 + 所属系统启用` 的能力，会自动投影为助手只读路由 `subsystem.api.<能力编码>`；助手只接受登记的路由，不接受模型生成的 URL、方法或请求头；
8. 运行时还会校验服务端主机白名单、HTTPS 策略、系统入口可见范围、能力角色/部门范围、输入字段和响应脱敏。目标系统的 Bearer Token 只能通过服务端环境变量 `DMS_SUBSYSTEM_API_TOKENS` 注入，不能填写在能力登记表或返回给前端；
9. 流程动作授权沿用同一套组织层级：授权给父部门时，子部门用户也会命中；拒绝规则优先于允许规则，且没有命中允许规则时默认拒绝。
9. `DMS_SUBSYSTEM_API_ALLOWED_HOSTS`、`DMS_SUBSYSTEM_API_REQUIRE_HTTPS` 和 `DMS_SUBSYSTEM_API_TIMEOUT_SECONDS` 控制统一调用边界。调用失败会返回安全摘要，并记录在本次 Agent Run 的执行元数据中；当前阶段不执行 POST/PUT/PATCH/DELETE，不自动提交业务动作。

调用状态会写入子系统 API 调用审计：`running → completed / failed / timeout`。管理员可以通过 `GET /api/sso_capabilities/invocations/` 查看脱敏的能力编码、调用人、HTTP 状态、耗时和错误摘要；回收任务会自动关闭超过 `DMS_MCP_INVOCATION_STALE_SECONDS` 仍处于 `running` 的记录。

管理员可以对已审核并启用的 GET 只读能力调用 `POST /api/sso_capabilities/{id}/probe/` 进行联调，请求体使用 `{ "arguments": { ... } }`。该入口不会接受写入型能力，并且复用服务端 API 主机白名单、参数 Schema、超时、凭证注入和脱敏审计策略。

部署环境示例（值按实际子系统替换，Token 不要提交到 Git）：

```env
DMS_SUBSYSTEM_API_ALLOWED_HOSTS=material.example,oa.example
DMS_SUBSYSTEM_API_REQUIRE_HTTPS=true
DMS_SUBSYSTEM_API_TIMEOUT_SECONDS=15
DMS_SUBSYSTEM_API_TOKENS={"material-system":"server-only-token"}
```

子系统接入建议按以下顺序：

```text
先登记入口和 api_base_url → 先登记只读查询能力 → 完成真实权限校验 → 配置服务端主机白名单和凭证 → 验证 Agent 只读调用 → 再登记需确认的业务动作
```
