# IAM 登录改造为「顶层跳转」— 可行性与工作量评估

| 项目 | 内容 |
| --- | --- |
| 编制 | 王柏景 |
| 日期 | 2026-09-18 |
| 目的 | 评估把 DMS 登录改为「浏览器顶层跳转 IAM」的可行性与工作量 |
| 前置 | 先完成 [IAM出站SSO-浏览器Cookie验证.md](./IAM出站SSO-浏览器Cookie验证.md) |
| 结论 | **后端零件已基本齐备，真正的缺口是「IAM 侧的协议支持未知」** |

---

## 一、结论先行

1. **我原先的工作量评估前提是错的。** 我原以为要从零建「回调接口」，实际上后端**已经存在一整套跳转/CAS 机制**（含 CAS 票据校验、tokenId 换会话），只是**前端一个都没接**。
2. **真正的缺口只有两个，且都在 IAM 侧**：
   - 潍柴 IAM **是否支持 CAS 协议**？（现有代码是**猜的**，注释里明写「若校验路径不同可覆盖」）
   - **浏览器该跳到哪个 URL 去拿票据**？（代码里**完全没有**这个配置）
3. **所以先别写代码。** 正确的下一步是拿本文档去问信息化，而不是直接开工。

---

## 二、现状盘点

### 2.1 后端已存在、但前端零引用的端点

在 `backend/iam_integration/urls.py` 中已注册，且**已在生产服务器验证可访问**（2026-09-18 实测）：

| 端点 | 作用 | 服务器实测 |
| --- | --- | --- |
| `login_exchange/` | POST `tokenId` → 换 IAM 属性 → 匹配本地用户 → 签发 DMS JWT | ✅ 存在，收 POST |
| `cas-ticket-login/` | POST `ticket` + `service` → IAM 做 CAS `serviceValidate` → 签发 JWT | ✅ 存在，收 POST |
| `sso-browser-context/` | 返回 `iam_base_url` / `app_id` / `remote_ip`，供浏览器 JSONP 直连 IAM | ✅ 返回正常 |
| `restful-login/` | 服务端 `IDPAuthenticate` + RSA 密文密码 + 可选验证码 | ✅ 存在，收 POST |
| `restful-login-public-key/` | 下发 RSA 公钥（`enabled: true`） | ✅ 返回真实公钥 |

> 全部由提交 `b49b39e`「feat: IAM集成全链路打通」引入。
> **但 `web/` 目录下对这些端点零引用** —— 前端目前只调 `auth/login/` / `auth/config/` / `auth/sso/` / `auth/token-login/`。

### 2.2 前端实际在用的

只有一个简单路径（[iam.vue](web/src/views/system/login/component/iam.vue)）：

```
账号密码表单 → POST /api/iam/auth/login/ → 后端服务端调 IDPAuthenticate → 返回 JWT + tokenId + setCookieUrl
                                        → 前端 JSONP 调 setCookieUrl 尝试种 IAM Cookie
```

**这就是问题所在**：浏览器从未以顶层导航访问过 `iam.weichai.com`，只能靠跨站 JSONP 补写 Cookie。

### 2.3 顺带确认：客户端 IP 传递正常 ✅

`sso-browser-context/` 从外部机器访问返回 `remote_ip: "172.16.164.196"`（该机器的真实 IP，非服务器自身 IP）。

**结论：nginx 的 `X-Forwarded-For` 传递链路是通的，票据 IP 绑定不会因代理而不一致。** 此前 [IAM对接确认清单.md](./IAM对接确认清单.md) §3.5 中标为待验证的这一项，可以关闭。

---

## 三、缺口分析

对照「顶层跳转」需要的能力：

| # | 需要的能力 | 现状 | 缺口性质 |
| --- | --- | --- | --- |
| 1 | 后端「票据 → DMS 会话」 | ✅ 已有 `login_exchange/`、`cas-ticket-login/` | 无 |
| 2 | 后端「发起跳转」——生成 IAM 授权 URL 并 302 | ❌ **缺失** | **不是代码问题是信息问题**：不知道 IAM 的跳转端点 |
| 3 | 前端登录按钮改为触发跳转 | ❌ 缺失 | 小，纯前端 |
| 4 | 前端回调落地页（收票据 → 换 JWT） | ❌ 缺失 | 中，纯前端 |
| 5 | 与现有账号密码登录共存 | ✅ 天然共存 | `auth/login/` 不动即可 |

### 为什么第 2 项是「信息问题」而不是「代码问题」

看 [iam_client.py:130](backend/iam_integration/iam_client.py#L130) 的 CAS 实现：

```python
path = str(getattr(settings, "IAM_CAS_SERVICE_VALIDATE_PATH", "/cas/p3/serviceValidate") ...)
...
raise ValueError("CAS 返回格式异常（未见 authenticationSuccess），请核对 IAM_CAS_SERVICE_VALIDATE_PATH 与 IAM 环境")
```

注释原文：

> 「潍柴 IAM **若校验路径不同**，可通过 settings.IAM_CAS_SERVICE_VALIDATE_PATH 覆盖（默认 `/cas/p3/serviceValidate`）」

**这说明 CAS 路径是推测的默认值，从未与潍柴 IAM 核对过。** 而且：
- `IAM_CAS_SERVICE_VALIDATE_PATH` **未出现在** [config.py](backend/iam_integration/config.py) 中 —— 只能靠 `conf/env.py` 或环境变量设置，大概率未设置
- **代码里完全没有「CAS 登录入口 URL」这个配置** —— 即整个「把浏览器送出去拿票据」的那一半是空的

---

## 四、必须先向 IAM 确认的问题（分叉点）

**这三个问题的答案决定后面走哪条路，在拿到答案前动手都是浪费。**

| # | 问题 | 为什么关键 |
| --- | --- | --- |
| **Q1** | 潍柴 IAM 是否支持 **CAS 协议**？若支持，`serviceValidate` 的完整路径是什么（含协议版本，是否就是 `/cas/p3/serviceValidate`）？ | 决定「路线 A」是否可行 |
| **Q2** | **浏览器应该跳到哪个 URL 登录**？参数名是什么（`service`？`entityId`？`redirectToUrl`？） | 这是整个改造的入口，目前完全空白 |
| **Q3** | 回调地址（DMS 的接收地址）是否需要**预先在 IAM 侧登记白名单**？ | 标准做法需要登记，否则会被拒 |

**补充观察（供提问时参考）**：现有代码里唯一带「跳转登录」语义的是 GLO 端点
`/idp/profile/OAUTH2/Redirect/GLO?redirctToUrl=...&redirectToLogin=true&entityId=...`
（见 6-2 §3.8）。**但它是为登出设计的**，能否用作登录入口、跳回时是否携带票据，**需向 IAM 确认**，不能想当然。

---

## 五、两条候选路线

### 路线 A：CAS 跳转（若 Q1 答「支持」）

```
DMS 登录页「统一认证登录」按钮
  → 302 到 IAM CAS 登录页（带 service=DMS回调地址）
  → 用户在 IAM 登录（浏览器真正到达 iam.weichai.com，建立第一方会话）
  → 302 回 DMS 回调页，URL 带 ticket
  → 前端取 ticket 调 cas-ticket-login/ → 后端 serviceValidate → 签发 JWT
```

| 工作项 | 量级 | 说明 |
| --- | --- | --- |
| 后端新增「发起跳转」view + 路由 | **小** | 一个 302 |
| 前端登录按钮改造 | **小** | `window.location.href = ...` |
| 前端回调落地页 | **中** | 新页面 + 路由 + 换取 JWT + 存 Session |
| 联调 | **取决于 IAM** | 核对 `IAM_CAS_SERVICE_VALIDATE_PATH` |

**优势**：浏览器真实访问 IAM，第一方会话天然建立，出站 SSO 顺带打通。

---

### 路线 B：借用跳转端点做「顶层往返」（若 Q1 答「不支持」，但 Q2 有答案）

即使 IAM 不支持 CAS，只要能找到一个「跳过去、登录、再跳回来」的端点（候选：GLO 带 `redirectToLogin=true`），就能达到同一目的 —— **关键是让浏览器顶层访问一次 `iam.weichai.com`**。

| 工作项 | 量级 |
| --- | --- |
| 后端新增跳转 view | 小 |
| 前端回调落地页 | 中 |
| 联调 | 取决于 IAM |

**跳回时携带什么**（tokenId？ticket？还是什么都不带、只能靠 Cookie？）需 Q2/Q3 一并问清。

---

### 路线 C：维持现状（不改造）

如果第一步验证结果是 **A1（Cookie 已成功种下）**，那么：
- **改造不紧急** —— 功能是通的
- 但要记录一个风险：**靠跨站 JSONP 写 Cookie 是脆弱方案**，浏览器第三方 Cookie 策略收紧时随时会失效
- 建议：**现在不改造，但把这个方案备好**，等 Cookie 真失效时能立刻切

---

## 六、风险与回退

| 风险 | 应对 |
| --- | --- |
| **IAM 侧协议不确定性**（最大风险） | 先拿 Q1–Q3 去问，拿到答案再动手 |
| 改造后登录不可用 | **保留 `auth/login/` 密码登录路径完全不动** → 出问题可秒切回 |
| 用户体验改变（多一次跳转） | 属标准 SSO 形态，需提前告知用户 |
| 回调地址暴露 / 票据进 URL | 落地页收到票据后**立即**换取 JWT，随后 `history.replaceState` 清掉 URL |
| 与 dvadmin 原生登录冲突 | 不动 `api/login/`、`apiLogin/`、`api/token/` 三条现有路由 |

**回退开关建议**：加一个配置项（如 `IAM_LOGIN_MODE = password | redirect`），默认保持 `password`，改造完成后灰度切换。这样回退是改配置而不是改代码。

---

## 七、建议推进顺序

| 步 | 动作 | 前置 |
| --- | --- | --- |
| 1 | 完成 [浏览器 Cookie 验证](./IAM出站SSO-浏览器Cookie验证.md) | — |
| 2 | **拿本文档 Q1–Q3 去问信息化** | — |
| 3 | 若验证结果是 A1 且 Q1 不支持 CAS → **暂不改造**，记录风险（路线 C） | 1、2 |
| 4 | 若需改造 → 先加 `IAM_LOGIN_MODE` 开关（默认 `password`） | 1、2 |
| 5 | 后端「发起跳转」view + 路由 | 4 |
| 6 | 前端回调落地页 | 5 |
| 7 | 灰度切换 → 观察 → 全量 | 6 |

> **第 2 步可以和第 1 步并行** —— 问信息化不依赖浏览器验证结果。

---

## 八、附：本次核查发现的其他事项

1. **`iam_integration_old_version/` 是重复副本** —— 包含同名函数（`match_local_user_for_iam_emp_mail_attrs`、`validate_cas_p3_service_ticket` 等），且其中 `views.py:1117` 存在语法错误（`def post(self, request):0` 多余的 `0`，`IndentationError`）。该目录未被任何 `INSTALLED_APPS`/`urls` 引用，属死代码，建议清理。
2. **`iam_target_system_id` 字段的 `help_text` 已失效** —— [models.py:25](backend/sso_apps/models.py#L25) 仍写着「填写后点击将自动从IAM获取SSO安全码并免密跳转」，但该机制已于 2026-09-18 移除。修改需生成 migration，本次未动，留待与后续改造一并处理。
