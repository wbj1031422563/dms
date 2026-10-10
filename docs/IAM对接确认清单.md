# DMS × IAM 统一身份认证 对接确认清单

| 项目 | 内容 |
| --- | --- |
| 系统名称 | 数据管理系统（DMS） |
| 编制 | 王柏景 |
| 日期 | 2026-09-18 |
| 对接依据 | 《6-2 认证Restful接口文档 v1.1》（竹云统一认证平台） |
| 对接方 | 信息化（IAM 统一身份认证） |

---

## 一、背景与目标

DMS 已完成基于《6-2 认证Restful接口文档 v1.1》的**统一认证 + 单点登录**功能开发，服务端接口已部署并通过自测。本清单用于明确需 IAM 侧确认/提供的事项，以便完成联调。

**集成范围**：仅认证与单点登录（6-2 §3.2 / §3.3 / §3.4 / §3.5 / §3.6）。短信验证码认证（§3.7）与全局退出（§3.8）本次不接入。

---

## 二、DMS 侧当前实现状态

### 2.1 接口实现对照

| 6-2 章节 | 接口 | 调用方向 | DMS 实现 | 状态 |
| --- | --- | --- | --- | --- |
| §3.2 | `/idp/restful/IDPAuthenticate` | DMS → IAM | 已实现 | ✅ |
| §3.3 | `/idp/restful/isIDPTokenValid` | DMS → IAM | 已实现 | ✅ |
| §3.4 | `/idp/restful/getIDPUserAttributes` | DMS → IAM | 已实现 | ✅ |
| §3.5 | `/idp/restful/setIDPCookie` | 浏览器 → IAM（JSONP） | 已实现 | ✅ |
| §3.6 | `/idp/restful/getIDPToken` | 浏览器 → IAM | 已实现 | ✅ |
| §3.7 | `/idp/restful/sendSMCheckCode` | DMS → IAM | 未接入 | ➖ |
| §3.8 | `/idp/profile/OAUTH2/Redirect/GLO` | 浏览器 → IAM | 未接入 | ➖ |

### 2.2 服务器自测结果（2026-09-18）

在 DMS 生产服务器上对认证主链路做了端到端实测，**三个核心接口串联调用成功**：

| 检查项 | 结果 |
| --- | --- |
| IAM 地址 | `https://iam.weichai.com`（正式环境） |
| appId | `LovolDMS` |
| 认证 → 验票 → 取用户信息 三步串联 | ✅ 成功 |
| 返回 tokenId | ✅ 已返回 |
| 返回 setIDPCookie URL | ✅ 已返回，`jsonpCallback=Token` 与 §3.5.8 示例一致 |
| 用户属性解析 | ✅ 工号、姓名、部门、角色均正确获取 |

**结论**：DMS 侧认证链路已就绪，具备联调条件。

---

## 三、需 IAM 侧确认 / 提供的事项

### 3.1 应用注册信息确认

请确认以下注册信息，并确认对应的 `appId`：

| 项 | DMS 填报值 | 状态 |
| --- | --- | --- |
| 应用中文名称 | 数据管理系统 | 待确认 |
| 应用英文简称 | `LovolDMS` | 待确认 |
| 应用地址 | **待定**（当前为内网 IP `10.4.1.161`，正在申请正式域名） | **待 IAM 答复** |
| 应用会话注销地址 | 本次不接入全局退出，暂不提供 | ➖ |

> **说明**：6-2 §2.3 要求应用注册时提供"应用地址"。DMS 目前以 IP 形式访问，正在申请内网域名。请告知 IAM 侧对应用地址的具体要求（是否必须是域名、是否要求 HTTPS）。

### 3.2 接口放行确认（★ 请逐条确认）

IAM 侧的 `appId` 授权是**逐接口生效**的。请逐条确认以下接口均已对 `LovolDMS` 放行：

| # | 接口 | 是否已对 LovolDMS 放行 |
| --- | --- | --- |
| 1 | `IDPAuthenticate` | ☐ 是 ☐ 否 |
| 2 | `isIDPTokenValid` | ☐ 是 ☐ 否 |
| 3 | `getIDPUserAttributes` | ☐ 是 ☐ 否 |
| 4 | `setIDPCookie` | ☐ 是 ☐ 否 |
| 5 | `getIDPToken` | ☐ 是 ☐ 否 |

> **背景**：常见故障是 `IDPAuthenticate` 调用正常，但 `getIDPUserAttributes` 返回 `invalid_appId`（6-2 §3.9 错误码第 8 条）。故需逐条确认，而非只确认整体开通。

### 3.3 密码传输方式确认（★ 文档与实现存在差异）

6-2 §3.2.6 明确要求：

> 「密码不能用明文，需要用DES加密，密钥为：PassB01II71」

但 DMS 当前实际以**明文提交**，且在正式环境实测**认证成功**。

> **说明**：DMS 工程内存在两条认证代码路径，行为并不一致 ——
> `iam_integration/auth_service.py`（**当前登录实际走这条，硬编码明文**，不读取任何加密模式配置）
> 与 `iam_integration/iam_client.py`（支持 `plain` / `openssl_des_salted` / `sm4` 三种模式，
> 由 `IAM_IDP_PASSWORD_MODE` 控制）。
> 因此「改配置即可切换」的说法**仅对后者成立**；若要改为加密提交，前者需要改代码。

请明确答复：

1. `LovolDMS` 在**正式环境**是否允许明文提交密码？
2. 若必须加密，请确认采用哪种方式：OpenSSL Salted DES（密钥 `PassB01II71`）／SM4／其他？
3. 该要求后续是否会收紧？如会，请给出时间点，以便 DMS 提前调整。

### 3.4 账号属性名对照确认

DMS 目前从 IAM 返回的 `attributes` 中读取以下字段。请确认属性名是否准确、以及是否有遗漏：

| DMS 需要的字段 | 用途 | IAM 侧属性名 | 是否确认 |
| --- | --- | --- | --- |
| `loginName` | 登录名（用户唯一标识） | 待确认 | ☐ |
| `displayName` | 显示姓名 | 待确认 | ☐ |
| `mail` | 邮箱 | 待确认 | ☐ |
| `mobile` | 手机号 | 待确认 | ☐ |
| `spRoleList` | 角色列表 | 待确认 | ☐ |
| `bm` | 所在科室（部门归属，**优先**） | 待确认 | ☐ |
| `sectionBm` | 所在部门（部门归属，兜底） | 待确认 | ☐ |

> 6-2 §3.4.7 仅示例了 `spRoleList` 与 `displayName`，未覆盖 DMS 全部所需字段。请提供一份完整的属性名对照表。

### 3.5 客户端 IP（remoteIp）校验方式确认（★ 重要）

6-2 各接口均要求传入 `remoteIp`，并注明「后续接口的 remoteIp 参数需与此一致，用于校验」（错误码第 10 条 `wrong_remoteIp`）。

经实测确认：**IAM 返回的 `tokenId` 中已编码客户端 IP**，即票据与客户端 IP 强绑定。

DMS 的网络结构如下，请确认 IAM 侧可接受的 IP 取值方式：

```
用户浏览器 → [堡垒机] → [DMS 前置 Nginx] → DMS 后端 → IAM
```

DMS 侧的取值逻辑：从 HTTP 请求头 `X-Forwarded-For` 中取**第一段**作为客户端真实 IP。

> **✅ 已实测确认（2026-09-18）**：从外部机器（源 IP `172.16.164.196`）访问 DMS 的
> `/api/iam/sso-browser-context/`，返回的 `remote_ip` 为该机器的**真实 IP**，
> 而非 DMS 服务器自身 IP（`10.4.1.161`）。
> **结论：DMS 前置 Nginx 的 `X-Forwarded-For` 传递链路正常，DMS 侧取值方式正确。**

请确认：
1. IAM 侧校验 `remoteIp` 时，期望收到的是**用户浏览器出口 IP** 还是**DMS 服务器 IP**？
2. 若用户经过堡垒机/代理，IP 可能变化，IAM 侧是否有容错机制？

### 3.6 环境信息确认

| 项 | DMS 现状 | 请确认 |
| --- | --- | --- |
| 正式环境地址 | 使用 `https://iam.weichai.com` | ☐ |
| 测试环境地址 | 曾使用 `https://iamtest.weichai.com` | ☐ |
| 两套环境的 `appId` | 均使用 `LovolDMS` | 是否一致？ |
| 两套环境的密码加密方式 | 均为明文 | 是否一致？ |
| 两套环境的 DES / SM4 密钥 | — | 是否一致？ |

---

## 四、DMS 侧待办事项（我方自行完成）

| # | 事项 | 责任方 | 状态 |
| --- | --- | --- | --- |
| 1 | 申请 DMS 内网域名，替换当前 IP 访问方式 | DMS | 进行中 |
| 2 | 向 IAM 提供 DMS 服务器出口 IP（供白名单） | DMS | 待办 |
| 3 | 根据 §3.3 答复调整密码加密模式配置 | DMS | 待 IAM 答复 |
| 4 | 根据 §3.4 对照表核对属性解析代码 | DMS | 待 IAM 答复 |
| 5 | 完成联调并出具测试报告 | 双方 | 待办 |

---

## 五、附录

### 附录 A：错误码对照（摘自 6-2 §3.9）

| 错误码 | 说明 | DMS 侧表现 |
| --- | --- | --- |
| `001` | userName、password 错误，或被删除的用户 | 登录页提示账号密码错误 |
| `002` | 用户密码已过期 | 登录失败 |
| `003` | 用户被禁用 | 登录失败 |
| `004` | 用户被锁定 | 登录失败 |
| `005` | 管理员强制修改密码 | 登录失败 |
| `009` | 使用用户名密码认证，但未配置该认证方式 | 登录失败，需 IAM 侧开通 |
| `Parameters_missing` | 参数为空或缺失 | 接口调用失败 |
| `invalid_appId` | appId 错误 | **接口未放行**，见 §3.2 |
| `invalid_auth_method` | authnMethod 错误 | 认证方式配置不符 |
| `wrong_remoteIp` | tokenId、remoteIp 错误 | **IP 不一致**，见 §3.5 |

### 附录 B：DMS 侧自测命令（供联调复核）

在 DMS 服务器 `/opt/dms/backend` 目录下执行：

```bash
# 1) 确认 IAM 配置指向的环境
grep -nE 'IAM_BASE_URL|IAM_APP_ID|IAM_ENTITY_ID|IAM_IDP_PASSWORD_MODE' conf/env.py

# 2) 端到端实测：一次调用跑通「认证 → 验票 → 取用户信息」三个接口
curl -s -X POST http://127.0.0.1:8000/api/iam/auth/login/ \
  -H 'Content-Type: application/json' \
  -d '{"username":"<OA账号>","password":"<密码>"}'
```

**返回判读**：

| 返回 | 含义 |
| --- | --- |
| `code: 2000` + `tokenId` + `setCookieUrl` | ✅ 三个接口全部通过 |
| `code: 4001` | 认证失败（IDPAuthenticate 未通过） |
| `code: 4002` | 验票通过但**取用户信息失败**（常见于 `invalid_appId`） |

### 附录 C：DMS 侧实现位置（供技术核对）

| 6-2 接口 | DMS 实现位置 |
| --- | --- |
| `IDPAuthenticate` | `backend/iam_integration/auth_service.py` → `authenticate()` |
| `isIDPTokenValid` | `backend/iam_integration/auth_service.py` → `is_token_valid()` |
| `getIDPUserAttributes` | `backend/iam_integration/auth_service.py` → `get_user_attributes()` |
| `setIDPCookie` | `backend/iam_integration/auth_service.py` → `get_set_cookie_url()` |
| `getIDPToken` | `backend/iam_integration/auth_service.py` → `get_idp_token()` |
| 三步串联入口 | `backend/iam_integration/auth_service.py` → `full_authenticate()` |
