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
