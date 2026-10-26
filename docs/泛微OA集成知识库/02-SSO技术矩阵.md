# 02 · 泛微 SSO 技术矩阵

> 泛微单点登录集成模块提供多种 SSO 机制（据泛微专利 CN111694495A）：**CAS 标准、OAuth2.0 标准、单点票据、用户签名、自定义扩展接口**。本文按"三个方向"整理全部接口明细。

## 一、方向 1：第三方 → OA（免密进 OA）

| # | 机制 | 接口与流程 | 适用 | 备注 |
|---|---|---|---|---|
| 1a | **单点票据（Token 认证）** | `POST {OA}/ssologin/getToken?appid=&loginid=` → 返回一次性 ssoToken → 浏览器跳 `{OA}/wui/index.html?ssoToken=XXX#/main` | E9 主流；**DMS 在用的入站方式** | token 生成规则 `AES(loginid+"|"+ts+"|"+appid)`，记录 `sso_login_oa` 表；**仅一次有效**；`checkToken` 验有效性（true/false）；appid 与调用方 IP 白名单在 `WeaverLoginClient.properties`；web.xml 配 `WeaverLoginFilter` + `GetToken`/`CheckToken` 两个 Servlet |
| 1b | **表单代登（旧式）** | `POST {OA}/login/VerifyLogin.jsp`，参数 loginid、userpassword（与第三方账号密码参数匹配）、logintype=1；`gopage` 参数可指定落地页 | 老系统兼容 | 仅登录 OA 首页场景；密码参数走"第三方账号密码参数匹配"配置 |
| 1c | **E10 开放平台单点** | 开放平台注册通用型应用（app_key/app_secret）→ token 获取 `{openapi}/oauth2/get_logintoken` → 单点地址 `GET /papi/open/singleSignon` | **E10 新体系** | `authType` 指定账号类型：JOB_NUM（工号）/EMAIL/MOBILE/用户名 |
| 1d | **标准协议接入** | OA 接入第三方认证平台：CAS 集成 / OAuth2 集成（统一认证中心-认证接入管理）；CAS 另可部署 `weaversso`，提供 `{OA}/sso/login?appid=xxx` | 第三方已有 IdP（如 IAM 竹云）时 | **竹云官方有 e-cology9 OAuth2 预集成**（参数与接口见 [01 §二](01-官方集成体系.md)）；账号规则支持手机号/工号/邮箱匹配；OAuth2 集成开关需点「部署」生效；SAML 依赖 AD 域 |

## 二、方向 2：OA → 第三方（免密出站，DMS ⑤ 场景）

| # | 机制 | 接口与流程 | 备注 |
|---|---|---|---|
| 2a | **ssoapp.jsp 出站票据** | 浏览器访问 `{OA}/weaverjn/sso/ssoapp.jsp?appid=应用ID&url=<URL编码的目标收票地址>` → OA 依会话生成 ticket → **JS 跳转**到目标系统 → 目标系统调 `getAccessToken`+`getTicketInfo` 换身份 | PC 端；移动端路径 `/mobile/weaverjn/sso/ssoapp.jsp`；需配置到 OA 菜单/图标。**DMS 在用的出站方式** |
| 2b | **OAuth2 授权服务（E10）** | OA 作为 OAuth2 服务方：`/papi/sso/oauth2.0/authorize` → `accessToken` → `profile` + 统一退出 | E10 标准方式，2a 的接班方案 |
| 2c | 自定义扩展接口 | 按泛微定制开发规范自建 SSO 接口 | 有厂商配合时的兜底 |

⚠️ 公开资料未检索到 `getAccessToken`/`getTicketInfo` 的正式文档——它们属于 E9 特定补丁/定制接口，**DMS 侧的用法以实测为准**（判定口径 body `code=="200"`、错误码 -4/-5/-6/-7、ssoapp.jsp 不校验 appid 仅透传、OA 会话是硬前提、JS 跳转非 HTTP 302，详见 iam-restful-integration 技能 §14）。

## 三、方向 3：移动端旁路（云桥 e-Bridge）

- 企微/钉钉/飞书/云之家/微信小程序等 IM 入口 ↔ OA 移动 H5：由云桥完成**认证 + SSO + 消息推送**。
- 第三方 APP 走**云桥通用 APP 集成接口**（云桥接口规范）。
- PC 端 getToken/ssoapp 与移动端云桥**互不通用**，方案设计时先定端。

## 四、官方 SSO 机制选型速查（DMS 视角）

| 场景 | 选型 | 理由 |
|---|---|---|
| DMS → OA 免密（用户在 DMS 点 OA 入口） | 1a getToken + ssoToken（E9）| IP 白名单是唯一防线，需后端调用 |
| OA → DMS 免密（用户在 OA 点 DMS 图标） | 2a ssoapp.jsp 出票 + DMS `/getticket` 收票（80~120 行，待开发） | 零 OA 侧改动（凭据已在册 82/82） |
| OA 升 E10 后 | 1c/2b 迁移到开放平台/OAuth2 标准 | 与 DMS 适配层 OidcProvider 对齐 |
| 移动端互跳 | 云桥（方向 3） | 与 PC 端机制隔离 |
| 第三方已有 IdP（IAM） | 1d CAS/OAuth2 接入 | OA 作为消费方，IAM 为身份源 |

## 五、与 IAM（竹云）SSO 体系的对应关系

| 维度 | IAM 竹云 | 泛微 OA |
|---|---|---|
| 票据获取 | getIDPToken（JSONP，前端） | getToken（IP 白名单，**必须后端**） |
| 票据验证 | isIDPTokenValid（后端） | checkToken（后端） |
| 身份交换 | getIDPUserAttributes（spRoleList[0]） | getTicketInfo（userName/realName/workNo） |
| 出站 | setIDPCookie 种 Cookie | ssoapp.jsp 出 ticket |
| 全局注销 | GLO（前端跳转） | 统一退出接口（E10 OAuth2） |
| 共同点 | tokenId/ssoToken 均**一次性、不落库、urlEncode 后传递** | 同左 |
| **官方互通** | 竹云 IDaaS 预集成「泛微 e-cology9.0+」（OAuth2 授权码流 + 数据同步） | 统一认证中心-认证接入管理-OAuth2 集成，账号规则=电子邮箱 |

## 六、E9 管理端配置要点（异构系统集成时找 OA 管理员核对）

1. 路径：后端引擎 → 应用中心 → 集成中心 → 统一认证中心（认证服务管理 / 认证应用管理 / 认证接入管理）。
2. **开启 Token 认证会重启 OA 服务**——生产环境必须排变更窗口；开启后才能注册 Token 应用（appid + 密钥 + IP 白名单 + 账号映射规则）。
3. 注册应用时认证方式只能选"已开启"的；IP 白名单是 Token 认证**唯一防线**（getToken 不校验密钥）。
4. 账号映射规则决定 loginid 传什么（用户名/邮箱/手机号）——与 DMS 侧 `resolve_oa_loginid()` 必须对齐（实测：workNo 是否为空取决于账号档案）。
5. OAuth2 集成开关需点「部署」生效（仅第一次）；修改参数只需保存。
6. 移动端 SSO 需在移动管理平台单独配置，PC 端配置不自动生效。
