# SSO 管理中心建设蓝图

## 一、定位

SSO 管理中心不是一个新的登录页面，而是统一管理“身份来源、应用接入、票据协议、验证发布和认证审计”的控制平面。

```text
身份来源平面       IAM / 泛微 OA / 本地账号 / 未来 OIDC
                         ↓
认证控制平面       SSO 管理中心
                 Provider / Client / Secret / Audit
                         ↓
应用接入平面       DMS / 自研子系统 / OA 异构系统
                         ↓
业务权限平面       各系统自己的角色、菜单、数据权限和本地会话
```

核心原则：SSO 中心统一“认证”和“接入治理”，不统一接管所有业务权限。

## 二、管理中心功能分层

### 当前首版：接入治理中心

已落地在现有“单点登录应用”菜单下：

- SSO 总览：应用总数、可免密发布数、待治理项、24 小时认证审计。
- 应用登记：系统编码、负责人、责任部门、认证通道、发布状态和可见范围；支持按系统标识、接入方式、发布状态、验证状态和健康状态筛选。
- 验证治理：未验证、联调中、已验证、已失效。
- 健康治理：登记地址、显式检查、最近检查时间、低敏检查摘要。
- 接入验证：L0 配置检查、L1 协议检查、L2 真实用户验收、L3 运行治理记录；支持检查项详情、证据链接和验证历史。
- 接入契约：按登记项生成低敏“新系统接入契约包”，提供 target、路由、端点、接入步骤和 L0/L1 摘要，便于新系统独立开发和自测；契约包不回显 secret、ticket、token 或完整异常。
- 审计概览：IAM、OA、内部 SSO、本地账号的最近认证结果。
- 组织与角色治理摘要：展示 IAM 角色/部门映射、自动同步和近 24 小时同步结果；只读统计，不在打开管理中心时访问 IAM。

当前实现复用 `sso_apps`、`AuthAuditLog`、`internal_sso` 和无框架依赖的 `integration_core`，不新增权限体系。`integration_core` 只承载应用上下文、只读摘要结果和适配器注册，不连接数据库或外部网络。

认证适配层底座已在 `backend/unified_auth/` 落地：Provider 契约、注册表、统一结果、认证编排器、`LocalProvider`、`IamRestProvider` 和 `OaBrokerProvider` 已具备单元测试，但暂不替换现有登录 URL。这样在真实子系统未准备好 ticket 时，仍可以先完成 IAM/OA/Local 的契约收敛和错误码治理，同时保持现网登录行为不变。

### 新系统作为子系统接入的边界

后续新开发系统可以在本中心登记为一个独立子系统，并复用 DMS 的身份来源，但“挂载”只表示统一接入治理，不表示把所有业务权限和会话合并到 DMS：

- 新系统作为 `SsoAppLink` 登记项，使用稳定的 `system_code/target`、负责人、责任部门、入口、健康地址、验证状态和发布状态。
- 新系统可以复用 DMS 登录后得到的 IAM/OA 身份结果，优先走内部 SSO v1：DMS 签发目标绑定的一次性 ticket，子系统后端验签换取最小身份，再建立自己的本地会话。
- 对于同服务器部署、主要由 DMS 团队持续开发的子系统，默认优先使用 DMS 内部票据中心，避免每个系统重复向 IAM 申请和维护一套浏览器免密链路。
- DMS 内部入口由应用目录和后端签票接口共同控制：target 必须对应已登记、已启用且当前用户可见的内部应用；可免密状态还必须完成生产 L2，不能只靠前端路由参数放行。
- 新系统也可以独立接入 IAM 或未来 OIDC；此时 DMS 只负责入口、登记和审计，子系统仍保留自己的用户映射、角色、数据权限和本地登录兜底。
- 当前内部 SSO 的 landing/introspect 白名单和独立 secret 仍放在服务端配置/密钥管理系统中，登记页面不回显 secret；后续 Provider/Client 模块负责把“登记元数据”和“密钥引用”纳入统一治理，而不是把明文密钥放进业务表。

因此，一个新系统的标准挂载结果是“门户统一入口 + 独立子系统会话 + 统一认证来源 + 独立业务权限”，不会因为 DMS 或某个兄弟系统临时不可用而失去本地登录能力。

### 第二阶段：认证接入中心（先落地验证闭环）

后续增加以下模块：

| 模块 | 管理内容 | 主要对象 |
| --- | --- | --- |
| Provider 管理 | IAM/OA/Internal/Local/OIDC 身份来源、启停、优先级 | `SsoProvider` |
| Client 管理 | 新系统 client、回调地址、授权类型、环境、owner | `SsoClient` |
| Secret 管理 | 目标独立 secret、密钥版本、启用/过期时间、轮换窗口 | `SsoSecretVersion` |
| 验证记录 | L0/L1/L2/L3 结果、验证人、时间、证据链接、失效原因 | `SsoVerificationRecord` |
| 审计中心 | 登录、签发、换票、注销、失败原因、来源/目标系统 | 现有 `AuthAuditLog` |
| 策略中心 | 允许的 redirect URI、scope、渠道、灰度和回滚 | `SsoClientPolicy` |

当前已先落地 `SsoVerificationRecord` 和接入验证工作区：L0/L1 只做低敏静态检查，不发起外部登录、不读取或回显 secret；L2/L3 由管理员登记真实用户验收和运行治理结果。测试环境 L2 通过只把应用推进为“联调中”，只有生产环境 L2 通过才会推进为“已验证”，避免把测试配置正确误判为生产免密成功。Provider、Client、Secret 和策略模块仍只在真实接入需求出现后增加，不提前建设空壳字段；Provider 的代码级契约已先落地，待真实协议和客户端出现后再接入管理界面。

### 第三阶段：标准 SSO Provider

当系统数量、跨域场景或独立审计需求达到条件后，增加：

- OIDC Discovery：`/.well-known/openid-configuration`。
- Authorization Code + PKCE。
- RS256/ES256 非对称签名和 JWKS 公钥发布。
- Access Token、Refresh Token、撤销、强制下线和会话管理。
- 多节点、Redis/数据库票据存储、密钥轮换和告警。

内部 ticket 继续作为遗留系统和内网快速接入通道，不强制一次性迁移。

## 三、管理中心与新系统的关系

新系统接入流程固定为：

```text
选择认证路线
  → 注册系统和负责人
  → 分配 target/client
  → 配置独立 secret 或 OIDC 公钥
  → 实现本地会话和登录兜底
  → L0/L1 协议验证
  → L2 真实用户验证
  → 管理中心标记已验证
  → 发布为可免密
```

新系统不得直接依赖门户页面内部实现。它只依赖以下稳定契约：

- 内部 SSO v1：ticket + target + HMAC introspect。
- 集成内核 v1：`ApplicationContext` + `AdapterResult` + `AdapterRegistry`，只读摘要适配器按服务端注册。
- OIDC：标准 discovery、授权码、token、userinfo、JWKS。
- 统一审计字段：provider、action、result、source、target、correlation_id。
- 统一状态机：建设中 → 仅链接 → 联调中 → 已验证 → 可免密。

## 四、角色与权限

| 角色 | 能力 |
| --- | --- |
| SSO 管理员 | 管理 Provider、Client、验证发布、密钥轮换和回滚 |
| 系统负责人 | 查看和维护自己负责的系统信息，提交联调结果 |
| 安全审计人员 | 查看认证审计、失败趋势、密钥和验证证据，不读取 secret |
| 普通管理员 | 查看应用登记和健康状态，不执行密钥操作 |
| 普通用户 | 只使用已发布且有可见权限的应用入口 |

密钥查看、导出和轮换必须是独立高风险权限，并且不能通过前端回显明文 secret。

## 五、当前版本的 API 边界

当前首版使用：

```text
GET  /api/sso_app_links/management-summary/
GET  /api/sso_app_links/
POST /api/sso_app_links/{id}/check-health/
POST /api/sso_app_links/{id}/mark-verified/
POST /api/sso_app_links/{id}/invalidate-verification/
GET  /api/sso_app_links/verification-records/
POST /api/sso_app_links/{id}/validate-registration/
POST /api/sso_app_links/{id}/record-verification/
GET  /api/sso_app_links/{id}/onboarding-pack/
POST /api/internal-sso/issue-ticket/
POST /api/internal-sso/introspect/
GET  /api/auth/config/
POST /api/auth/authenticate/
POST /api/auth/logout/
POST /api/auth/session/
```

`management-summary` 只返回汇总数据和脱敏审计摘要，不返回 IP、detail、ticket、token、secret 或完整异常对象。健康检查只使用登记册已有地址，不接受前端临时 URL。
`/api/auth/config/` 是匿名可读的低敏能力清单，只返回 Provider 名称、能力、方向和配置状态；它不执行网络探测、不返回凭据，不应被当作 IAM/OA 健康检查或真实端到端接通证明。
`/api/auth/authenticate/` 是统一认证编排入口首版，只接受 `provider + credentials` 对象并返回低敏身份/错误结果；当前不创建用户、不签发 JWT，且拒绝从通用入口提交 OA ticket，OA 仍使用专用入站协议。
`/api/auth/logout/` 是统一注销编排入口，只接受已登记的 `local`、`iam`、`oa` Provider；IAM 返回由上游生成的注销跳转地址，本地和 OA 返回 `local_only=true`，DMS JWT/前端存储仍由现有退出流程清理。它不共享 Cookie、不吊销兄弟系统会话，也不把局部注销结果当成全局注销证明。
`/api/auth/session/` 是默认关闭的统一会话门面；显式开启后只接受 Local/IAM 认证结果，按 `subject/username/email/mobile/工号` 匹配唯一 DMS 用户，再签发现有 SimpleJWT 格式。未知身份不自动建号，OA ticket 和内部 ticket 仍走各自专用入站流程。

## 六、演进门槛

| 触发信号 | 建议动作 |
| --- | --- |
| 1 个首个自研系统 | 继续使用内部 ticket，完成真实 L0/L1/L2 |
| 2~3 个内部系统 | 增加 Provider/Client 登记和统一验证记录 |
| 超过 3 个系统或开始跨域 | 评估独立 SSO Center 部署和 OIDC |
| 需要移动端/第三方接入 | 直接采用 OIDC + PKCE，不扩展自定义 ticket |
| DMS 不应成为运行依赖 | 新系统申请独立 IAM appId 或迁移 OIDC |
| 出现集中踢人/全局注销需求 | 增加会话中心、撤销和 logout 机制；当前统一会话门面不等于会话撤销中心 |

## 七、当前开发顺序

1. 完成当前 SSO 总览、应用登记、接入验证和集成中心管理首版。
2. 固化 DMS 内部票据为同服务器自研子系统的默认路线：DMS 统一签发短时一次性 ticket，各 target 独立登记、独立验签、独立会话。
3. 以 `integration_core` 固化应用上下文、适配器注册和摘要结果边界，先用本地模拟适配器完成超时、权限和降级验收。
4. 选择首个真实自研子系统，按内部 SSO 模板完成 L0/L1/L2，并把验收证据回填验证中心。
5. 根据真实接入数量和协议差异补 Provider/Client/Secret/Policy 模型，不把明文密钥放入业务表。
6. 抽取独立 `sso-center` 服务边界，DMS 门户改为应用目录和入口。
7. 最后建设 OIDC Provider、JWKS、密钥轮换和高可用，不提前把未验证能力发布为生产登录方式。

## 八、外部方案借鉴后的协议分层

CAS 的服务登记、服务绑定票据和单次校验适合作为 DMS 内部 ticket 的设计参照；Authelia 的会话 cookie、反向代理前置鉴权和基于规则的访问控制适合作为边缘访问层能力；泛微 OA 的统一工作台、应用目录、待办消息和异构系统 Adapter 适合作为门户运营层能力。三者不是同一层协议，DMS 按下面的边界组合：

| 层 | DMS 当前/后续实现 | 适合借鉴的系统能力 |
| --- | --- | --- |
| 身份来源 | IAM/OA/本地账号 Provider Adapter | 泛微身份和组织集成 |
| 票据接入 | target 绑定、短时、一次性内部 ticket | CAS service ticket |
| 边缘访问 | DMS 门户入口、后续可选 forward-auth | Authelia session/access control |
| 业务会话 | 每个子系统独立 session 和权限 | 不由 SSO 中心越权接管 |
| 标准协议 | 达到跨域/移动端/第三方门槛后建设 OIDC | CAS 多协议演进思路 |
| 运营治理 | 应用登记、健康、验证、回滚、待办/消息 | 泛微统一工作台 |

当前不直接复制完整 CAS 或 Authelia 服务，原因是现阶段主要是同服务器自研系统，内部 ticket 已能覆盖目标；提前引入完整协议栈会增加密钥、会话、注销、代理和运维面。接入契约包先把新系统开发需要的稳定边界固化，后续以真实子系统和跨域需求驱动 Provider、Session、Policy 和 OIDC 模块。
