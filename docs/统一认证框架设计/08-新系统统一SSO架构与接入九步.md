# 新系统统一 SSO 架构与接入九步

> 目标：后续每新增一个业务系统，都能单独验证、单独登录、统一从 DMS 门户进入，且不因为 DMS 或某个兄弟系统故障而失去本地登录能力。
>
> 当前默认路线：**DMS 作为内部票据中心，内部子系统统一从 DMS 获取 target 绑定的一次性票据；系统成熟后再申请独立 IAM appId 或接入 OIDC。** 同服务器部署的多个自研系统可以复用同一个 DMS 签发入口，仍然保留各自 target、验签边界、本地会话和权限。
>
> 管理中心产品化蓝图见：[09-SSO管理中心建设蓝图](09-SSO管理中心建设蓝图.md)。

## 一、先确定总体边界

```text
                         ┌─────────────────────┐
                         │  IAM / 泛微 OA       │
                         │  外部身份来源         │
                         └──────────┬──────────┘
                                    │ Provider 适配
                                    ▼
┌──────────────┐  统一身份/审计  ┌──────────────────────────┐
│ 用户登录入口  │ ─────────────▶ │ DMS 门户与统一认证枢纽     │
└──────────────┘                │ 应用登记 / Adapter / 审计  │
                                └──────┬───────────┬───────┘
                                       │           │
                     内部票据 + target │           │ OA/IAM 已验证入口
                                       ▼           ▼
                              ┌────────────┐  ┌──────────────┐
                              │ 自研系统 A │  │ OA 异构系统 B │
                              │ 本地会话   │  │ Ticket/Adapter│
                              └────────────┘  └──────────────┘
```

DMS 负责四件事：统一入口、身份来源适配、一次性票据签发、认证审计。每个子系统负责四件事：本地用户匹配、本地会话和权限、本地登录兜底、自己的业务数据。

以下边界不能打破：

- 不共享浏览器 Cookie、DMS JWT 或兄弟系统长期 token。
- DMS 不替目标系统保存业务权限；目标系统管理员仍只在目标系统生效。
- secret 只存在服务端或密钥管理系统；前端只接触一次性 ticket。
- 没有真实地址、密钥和账号时，只能完成 L0/L1，不宣称已经端到端接通。

## 二、新系统应该选哪条路线

| 新系统情况 | 默认路线 | 说明 |
| --- | --- | --- |
| 公司内部新开发系统，快速纳入 DMS 门户 | 内部票据 SSO | 复用 DMS 的 IAM/OA 身份结果；每个系统独立 target 和 secret |
| 与 DMS 同机或同出口部署，但需要自己调 IAM 特殊接口 | DMS IAM 代理 + 内部票据 | 只为特殊场景使用；代理日志必须记录真实来源系统 |
| 系统已经是独立产品，需要独立审计、独立出口或跨内网域 | 独立 IAM appId / OIDC | 本地身份匹配和业务会话逻辑保留，替换身份来源 Adapter |
| 泛微 OA 中的异构系统 | OA Ticket Adapter | 先做真实 Ticket 入口，再做 OA 待办、消息等数据适配 |
| 暂时没有免密条件 | 普通链接 | 先登记 owner、健康地址和回滚方式，不能伪装成 SSO |

判断原则不是“能不能共用一个 appId”，而是“这个系统现在是否需要独立审计和独立运行”。新系统数量少、都在 DMS 生态内时，内部票据路线成本最低；出现独立产品、对外开放或 DMS 不应成为运行依赖时，再升级为独立 IAM/OIDC。

## 三、内部 SSO v1 的固定契约

### 3.1 出站流程：DMS 进入新系统

```text
DMS 登录用户
  → 门户卡片 iam_target_system_id=internal:sys_x
  → DMS 校验 sys_x、secret 和 launch_context
  → 签发 60 秒一次性 ticket
  → 浏览器访问 sys_x 的 landing?ticket=...
  → sys_x 后端用 target|ticket|ts 的 HMAC 调 DMS introspect
  → sys_x 按工号匹配本地用户并建立自己的会话
  → sys_x 清理 URL 中的 ticket
```

换票请求固定为：

```json
{
  "ticket": "一次性票据",
  "target": "sys_x",
  "ts": 1700000000,
  "sig": "HMAC-SHA256(target|ticket|ts) 的小写 hex"
}
```

固定约束：

- ticket TTL 60 秒，只能消费一次，并发重复消费最多一个成功。
- `target` 由目标系统服务端固定配置，不信任浏览器提交的目标标识。
- DMS 签票接口还会二次校验应用登记册中的 target、启用状态、当前用户可见范围和发布状态，不能通过手改路由参数绕过应用目录。
- 时间戳偏差不超过 300 秒；错误目标、错误 secret、过期票据统一失败。
- 身份只返回 `work_no`、`username`、`name`、部门和必要联系方式，不返回密码、全量角色或业务正文。
- 统一契约与跨语言测试向量可通过 `python manage.py export_internal_sso_contract --pretty` 导出。

这里的“DMS 全局票据”是统一的签发中心和协议入口，不是跨系统长期通用 token。DMS 仍为每个 target 绑定票据，目标系统可按规模选择目标独立 secret；同服务器早期快速接入可以兼容 `INTERNAL_SSO_SHARED_SECRET`，但生产环境建议逐步切换 `INTERNAL_SSO_REQUIRE_TARGET_SECRET=True`，避免一个系统的密钥泄露扩大影响面。

### 3.2 入站流程：新系统回到 DMS

目标系统签发自己的短时一次性票据，跳转到 DMS 的 `sso-ticket` 页面；DMS 服务端根据来源 target 的 `introspect` 地址换取最小身份，再按工号匹配本地用户并建立 DMS 会话。入站和出站使用不同的消费方向，不能把出站 ticket 直接拿来登录 DMS。

### 3.3 统一启动上下文

门户允许携带的 `launch_context` 只有：

```json
{
  "source": "dms-portal",
  "target": "sys_x",
  "scene": "portal-app",
  "return_url": "/home?tab=todo",
  "correlation_id": "关联 ID"
}
```

它只描述来源、场景和关联关系，不承载 ticket、token、secret 或外部完整 URL。真实票据仍由服务端 Adapter 生成，审计只保存白名单字段。

## 四、新系统接入九步

### 1. 选择路线并登记责任边界

确定使用内部票据、IAM、OA 还是普通链接；补齐系统名称、`system_code`、负责人、责任部门、维护方、环境和本地登录兜底方式。没有 owner 的系统不进入可免密发布。

登记完成后，管理员可以从接入验证中心生成该系统的“接入契约包”。契约包只包含系统标识、路由、端点、L0/L1 检查结果和接入步骤，不包含 secret、ticket、DMS JWT 或其他敏感值，便于直接交给 Java/Node/Go 等目标系统开发人员使用。

### 2. 申请并生成独立 target

target 例如 `sys_x`，全局唯一且长期稳定。DMS 的 `INTERNAL_SSO_TARGETS`、应用登记册和目标系统配置必须使用同一个 target；不能用 URL、系统名称或可变版本号代替。

### 3. 分发目标独立 secret

通过密码管理系统或服务器环境变量注入，DMS 和目标系统各保留一份。禁止提交 Git、写入前端构建包、出现在日志、健康检查响应或工单截图中。轮换时先支持新旧双密钥，再切 DMS，验证后撤销旧密钥。

### 4. 实现目标系统落地页和后端换票

落地页只读取 URL 中的 ticket 并提交给目标系统后端；后端使用固定 target 和 secret 调 DMS introspect，成功后创建目标系统自己的 session/JWT，并立即清理 URL 参数。浏览器不能计算 HMAC。

### 5. 实现目标系统本地身份匹配

优先使用工号匹配已有账号；账号不存在时必须按目标系统规则选择“阻止登录”或“低权限建号”，不得因为 SSO 自动授予管理员权限。身份字段映射和建号策略要写入接入登记记录。

### 6. 实现目标系统本地登录和退出

DMS 不可用时，目标系统仍能本地登录；目标系统退出只清理自己的会话，不误删 DMS 会话。若未来需要全局注销，单独设计 logout 广播或 OIDC，不把清理一个系统 Cookie 当作全局退出。

### 7. 完成 L0/L1 协议验证

先执行：

```powershell
python manage.py check
python manage.py check_internal_sso_targets --strict
python manage.py export_internal_sso_contract --pretty
```

再用导出的 fixture 在目标系统语言栈中验证 HMAC。L1 至少覆盖：正确票据、重复票据、过期票据、错误 target、错误 secret、篡改 ts、篡改 sig、并发消费、DMS 不可达。

### 8. 登记 DMS 门户并完成 L2

登记 `landing`、`introspect`、健康检查地址、入口方式和回滚方式；先保持 `release_state=link` 或“建设中”，用普通员工和目标系统管理员完成无痕窗口端到端验证，再由管理员标记“已验证”。

### 9. 发布、观测与回滚

只有 `verification_status=verified` 且接入方式为 IAM/内部票据时，才允许发布为 `release_state=sso`。目标系统异常时切回普通链接或建设中，不删除登记记录；保留关联 ID、认证审计、验证人和最近健康检查结果。

## 五、接入状态机与发布门槛

```text
建设中 → 仅链接 → 联调中 → 已验证 → 可免密
   │       │         │         │
   └───────┴─────────┴─────────┴──→ 已失效/回滚
```

状态含义：

- `building`：代码或目标地址尚未准备好，门户可展示但不可点击。
- `link`：允许普通链接打开，适合 L0/L1 或等待外部系统配合。
- `testing`：真实联调窗口内，不能作为生产免密入口。
- `verified`：真实账号完成 L2，具备发布条件。
- `sso`：应用入口已点亮；异常时可以退回 `link`，不删除记录。

健康检查只能说明地址是否可达，不能替代 SSO 验收；“健康正常 + 未验证”仍然不能发布免密。

## 六、后续架构演进

### 当前：DMS Broker 模式

- IAM/OA 只在 DMS Provider 中处理。
- 新系统通过内部票据获得最小身份。
- 每个目标系统有独立 secret、独立会话、独立登录兜底。
- DMS 应用登记册统一管理 owner、验证状态、健康状态和回滚。

### 中期：Adapter Registry 模式

当系统数量增加时，把每个系统的 `auth_provider`、`auth_mode`、环境、渠道、超时、健康检查、版本和 SLA 纳入登记册；Adapter 统一输出 `Identity`、`AuthResult`、稳定错误码、关联 ID 和脱敏审计。业务系统不再直接判断 IAM/OA 返回码。

### 远期：独立身份 Provider 模式

满足以下任一条件时评估独立 IAM appId 或 OIDC/OAuth2：

- 系统需要独立审计、独立出口或跨网络域。
- DMS 不应成为该系统免密登录的运行依赖。
- 新系统超过 3 个，内部票据登记和密钥轮换已形成运营负担。
- 需要标准化移动端、第三方或外部合作方登录。

升级时保留目标系统的本地用户匹配、权限和会话逻辑，只替换身份来源 Adapter；内部票据可以继续作为回退通道，避免一次性切换。

## 七、当前仓库的复用资产

| 资产 | 新系统用途 |
| --- | --- |
| `backend/internal_sso/protocol.py` | target 规范化、HMAC、请求体、最小身份对象 |
| `backend/internal_sso/client.py` | 目标系统后端调用 DMS introspect |
| `backend/internal_sso/contract.py` | 固定协议版本、字段、生命周期和跨语言 fixture |
| `export_internal_sso_contract` | Java/Node/Go 等系统的协议自测输入 |
| `check_internal_sso_targets --strict` | 发布前检查 landing、introspect、独立 secret 和重复地址 |
| `07-首个自研子系统内部SSO接入模板.md` | Django 目标系统落地页、入站/出站示例与验收表 |
| `sso_apps` 应用登记册 | owner、健康检查、验证状态、发布状态和门户入口 |
| `GET /api/sso_app_links/{id}/onboarding-pack/` | 输出低敏接入契约包、路由说明、L0/L1 检查摘要和实施步骤 |

新系统只需要实现自己的本地会话和 Adapter，不需要复制 DMS 的用户权限、门户布局或 OA 业务代码。

## 八、当前不做的事

- 不为每个新系统复制一套 IAM 登录页。
- 不让前端直连 OA OpenAPI 或持有 OA Token。
- 不把 DMS JWT 作为跨系统通用 token。
- 不在没有真实账号和地址时伪造 L2/L3 验收结果。
- 不在当前阶段建设完整 ESB、完整低代码平台或大而全 OAuth Provider。

## 九、借鉴 CAS / Authelia / 泛微 OA 后的落地边界

这些系统适合借鉴的是成熟的边界和治理方式，不是把多个协议和产品代码直接拼进 DMS：

- CAS 的核心启发是“服务登记 + 服务绑定的一次性 service ticket + 服务端一次性校验”。DMS 当前的 `target`、应用登记册、60 秒一次性 ticket 和 introspect 已经对应这一层；后续若要兼容 CAS，只增加 CAS Adapter，不改变内部 ticket 的安全边界。
- Authelia 的核心启发是“集中会话 + 反向代理前置鉴权 + 按域名/路径/组配置访问策略”。这适合 DMS 部署在 Nginx/Traefik 前面的统一入口场景，后续可增加 `forward-auth` 适配和策略检查，但不让代理层替代各业务系统的本地权限。
- 泛微 OA 的核心启发是“统一工作台、应用目录、待办/消息和异构系统适配”。DMS 保留应用登记、负责人、健康状态、发布状态和审计，再逐步接入 OA Ticket、待办和消息 Adapter；OA OpenAPI Token 只在服务端使用，不进入浏览器。

因此，DMS 的完整路线固定为：内部 ticket 作为同服务器快速接入；CAS-like service registry 作为票据治理思路；Authelia-like session/policy 作为边缘访问控制能力；达到跨域、移动端或第三方接入门槛后，再建设标准 OIDC Provider。不同阶段共存，但不把 DMS JWT、OA Token 和内部 ticket 混用。
