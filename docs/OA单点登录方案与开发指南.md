# OA（泛微 e-cology9）单点登录方案与开发指南

> 维护人：王柏景。创建：2026-10-09，最后更新：2026-10-09
> 相关文档：[IAM-SSO全景记录.md](./IAM-SSO全景记录.md)（§11 为决策边界）、[OA跳转异构功能.md](./OA跳转异构功能.md)、[泛微OA_Token认证功能介绍(异构跳转OA).md](./统一身份认证restful集成文档/泛微OA_Token认证功能介绍(异构跳转OA).md)
> 测试工具：[OA接口测试.postman_collection.json](./统一身份认证restful集成文档/OA接口测试.postman_collection.json)

> ## 📌 当前进度（2026-10-09）
>
> | 阶段 | 状态 |
> | --- | --- |
> | OA 侧链路 ①→④（取票 → 建会话 → 签 ticket → 换出身份） | ✅ **测试环境实测通过**（见第四部分） |
> | ⑤ **真正免密进入目标系统 X** | ❌ **尚未试过** |
> | 浏览器端跳转（隐藏 iframe / relay） | ❌ 尚未开发 |
> | 生产环境 | ❌ 完全未测试，Token 认证未开启 |
>
> **卡点只有两个：目标系统 X 的 appid + getticket 地址**（向 OA 管理员索取）。
> 详细实测记录与未验证项清单见 **第四部分**。

## 定位

**目标**：用户在 DMS 点一个卡片，**无感地**免密进入其他系统。

**适用对象**：**已经接入 OA** 的存量系统（这类系统已实现 OA 的验票接口，**零改动**）。

**不适用**：未接入 OA 的系统 → 只能走 IAM（见全景记录 §九）。

**本题不是 IAM 的替代品**：新系统仍应走 IAM（身份源统一为工号）。本方案是**存量系统的加速通道**。

---

# 第一部分：基础 —— OA 的两套机制

## 1.1 两套机制互不相通（这是所有结论的根）

OA 对外提供**两个完全独立**的单点通道：

| | **Token 认证** | **票据认证** |
| --- | --- | --- |
| 入口 | `/ssologin/getToken` | `/weaverjn/sso/ssoapp.jsp` |
| 产出 | `ssoToken` | `ticket` |
| 谁能取 | **后端**（IP 白名单） | **只能 OA 依据浏览器会话生成** |
| 换来什么 | 只是「进 OA 的门票」 | 可换出**用户身份** |
| 校验 | `/ssologin/checkToken` → 只回 `true/false` | `/getTicketInfo` → 返回身份 |
| 方向 | 别人 **进** OA | OA **送人出去** |

**两句话记住**：
- `ssoToken` **换不出身份**（`checkToken` 只说有效/无效，不说你是谁）
- `ticket` **后端造不出来**（必须由 OA 针对某个浏览器会话签发）

## 1.2 方向一：DMS → OA（我的系统跳转 OA）

**目的**：用户点卡片，免密进入 OA。

```
① DMS 后端 GET {OA}/ssologin/getToken?appid=<DMS在OA的应用>&loginid=<用户OA账号>
     → 返回 ssoToken                                  【必须后端，IP白名单】

② 浏览器导航 {OA}/wui/index.html?ssoToken=XXX#/main
     → OA 验证 token → 以登录态进入 OA
```

**硬约束三条**：
1. `ssoToken` 必须拼在 `#` **之前** —— `index.html?ssoToken=XXX#/main` ✅ / `index.html#/main?ssoToken=XXX` ❌
2. 必须**后端**取 token（OA 有 IP 白名单；有 nginx 则登记 **nginx 出口 IP**）
3. 默认「**仅一次有效**」——每次跳转现取，不可缓存（可配 1~1800 秒内有效，最大 30 分钟）

**拿到什么**：一张进 OA 的门票。**不含任何身份信息。**

## 1.3 方向二：OA → DMS（OA 跳转我的系统）

**目的**：用户在 OA 里点链接，免密进入 DMS。

```
① OA 后台配置单点地址（OA 管理员配一次）：
     {OA}/weaverjn/sso/ssoapp.jsp?appid=<DMS在OA的应用>&url=https://dms域名/getticket

② 用户点击该地址
     → OA 依据「当前登录的 OA 用户」签发 ticket
     → 302 跳转到 https://dms域名/getticket?ticket=xxxxx

③ DMS 收到 ticket，两步换身份：
     POST {OA}/getAccessToken  {"appId":"...","appSecret":"..."}  → accessToken
     POST {OA}/getTicketInfo   {"accessToken":"...","ticket":"..."}
     → 返回 userName(OA账号) / realName(姓名) / workNo(工号) / avatar

④ DMS 按 workNo 匹配本地用户 → 建 DMS 会话 → 登录完成
```

**拿到什么**：**用户的 OA 身份**——工号、姓名、OA 账号。这是**唯一**能拿到身份的路径。

**DMS 侧要新增**：一个 `/getticket` 端点（约 80~120 行）。本地用户匹配可复用 `match_local_user_for_iam_emp_mail_attrs`。

> ✅ **2026-10-27 已实现**：`backend/oa_integration/`（`/api/oa/getticket/` + `/api/oa/sso-exchange/`）。
> - 匹配策略：`workNo` → (username, first_name)；`userName` → (username, email, mobile, first_name, last_name)
> - 匹配不到按 **B 方案自动建号**（与 IAM 登录的自动初始化对齐：默认角色 public、用户名撞车自动加 `_n` 后缀）
> - 登录日志 `login_type=4`；JWT 不进 URL —— 后端 302 只带一次性 code（120 秒、仅一次），前端调 `sso-exchange/` 换会话
> - 配置：服务器 `conf/env.py` 加 `OA_BASE_URL` / `OA_APP_ID` / `OA_APP_SECRET` 三个键；前端登录页（iam.vue）已接 `oaCode`/`oaError` 处理
> - ⚠️ `workNo` 为空时只按 `userName` 匹配；两个都匹配不到且 `userName` 为空 → 拒绝并提示

## 1.4 核心规律：凭证绑定浏览器会话，后端代替不了

这条规律你在 IAM 那边已经撞过一次，OA 这边**一模一样**：

| | IAM | OA |
| --- | --- | --- |
| 症状 | 服务端代调 `getIDPToken` → `hasSSO=false` | 后端想造 `ticket` → 造不出 |
| 根因 | 凭证只认**浏览器请求带的 Cookie** | ticket 只认**浏览器会话** |
| 结论 | ✅ 必须浏览器直连 | ✅ 必须浏览器参与 |

**推论**：DMS 后端在这套流程里**只做一件事**——调 `getToken`（因为要 IP 白名单）。**其余全部由浏览器完成。**
浏览器做的事用户**看不见**（隐藏 iframe / 立即 302），所以效果上等同于「后端登录」。

## 1.5 四件事要分开，别绑在一起

| 想做的事 | 正确做法 | 需要「拿到 OA 身份」吗 |
| --- | --- | --- |
| 进 **OA** | 方向一：`getToken` → 拼 URL | ❌ |
| 从 OA **拿身份** | 方向二：`url` 指向 DMS 的 `/getticket` | — 这就是拿身份本身 |
| 进**已接 OA** 的 X | **浏览器经 OA 中转**（本文档三方案） | ❌ **不需要** |
| 进**没接 OA** 的 X | 只能走 IAM | ❌ |

> ⚠️ 「去 X 系统」和「拿到 OA 身份」是**两件独立的事**。去 X 靠的是让浏览器带着 OA 会话走到 X，跟 DMS 知不知道用户身份无关。

---

# 第二部分：三种跳转方案

三方案**共享同一个后端动作**（取 `ssoToken`），差别只在**前端怎么走浏览器**。按复杂度递增：

> ⚠️ **2026-10-09 更新**：上句仅适用于**模式 A**。走**模式 B** 时后端动作消失，三方案随之坍缩为两个：
>
> | 模式 B 下的方案 | 做法 | 用户可见 |
> | --- | --- | --- |
> | **方案一（可见跳转）** | 顶层直接导航 `ssoapp.jsp` → X | 地址栏闪一下 |
> | **方案二 / 三 合并（relay 截票）** | 隐藏 iframe 触发 `ssoapp.jsp`，`url` 指向 DMS relay 页截票 → 顶层跳 X | **完全无感** |
>
> **原因**：原「方案二 隐藏 iframe」的唯一职责是**建立 OA 会话**；模式 B 复用用户已有会话，该职责消失，iframe 就只剩「截票」一个用途——那正是方案三。
>
> 下面三节的完整描述**保留给模式 A**（日后 OA 若开启 Token 认证可直接复用）。

## 方案一：可见跳转（保底方案）

用户看到 OA 页面一闪，然后落到 X。

```
① 后端取 ssoToken
② 顶层导航 {OA}/wui/index.html?ssoToken=XXX      ← 用户看到 OA 一闪
③ 顶层导航 {OA}/ssoapp.jsp?appid=X&url=X/getticket
     → OA 签发 ticket → 302 → X
④ 用户在 X 完成登录 ✅
```

- **优点**：零 iframe 风险、零跨域问题、最稳，**几乎不用写前端代码**
- **缺点**：用户会看到 OA 一闪（地址栏 + 页面）
- **适用**：先跑通链路用；或 OA 拒绝被 iframe 嵌入时的回退

## 方案二：隐藏 iframe + 顶层直达

> ⚠️ **2026-10-21 实测被拦**：测试 OA 响应头带 `X-Frame-Options: sameorigin`，
> 外域 iframe 直接被浏览器拒绝（Chrome 报「Refused to display … in a frame」），
> 建会话/出票链路在 iframe 里跑不起来（ticket_sink.py 实测 /sink 零命中）。
> **方案二/三都依赖 iframe，默认不可用**，除非 OA 管理员放开 X-Frame-Options
> （或 CSP `frame-ancestors` 加白 DMS 域名）。默认方案改为方案一。

OA 会话在隐藏 iframe 里建立，顶层只走最后一步。

```
① 后端取 ssoToken
② 隐藏 iframe 加载 {OA}/wui/index.html?ssoToken=XXX
     → 种下 OA 会话 Cookie                        【用户看不见 👁️】
③ 顶层导航 {OA}/ssoapp.jsp?appid=X&url=X/getticket
     → OA 依会话签发 ticket → 302 → X
④ 用户在 X 完成登录 ✅
```

**为什么用户看不到 OA**：
- 第 ② 步在隐藏 iframe 里
- 第 ③ 步 `ssoapp.jsp` **不渲染页面**，收到请求立刻 302 跳走。用户顶多看到地址栏闪一下

- **优点**：效果上已接近无感；代码少
- **缺点**：依赖 OA 允许被 iframe 嵌入 + 第三方 Cookie 可用
- **适用**：**默认选它**

## 方案三：完全隐藏（DMS relay 截票）

> （同方案二，受 `X-Frame-Options` 拦截限制，默认不可用）

连地址栏那一闪都去掉。让 `url` 指向 DMS 自己的中转页，把 ticket 截下来再转发。

```
① 后端取 ssoToken
② 隐藏 iframe 加载 {OA}/wui/index.html?ssoToken=XXX     → OA 会话
③ 隐藏 iframe 加载 {OA}/ssoapp.jsp?appid=X&url={DMS}/oa-relay.html
     → OA 302 → {DMS}/oa-relay.html?ticket=xxx
     → iframe 落在 DMS 自己的域上 ✅ 同源可读
     → relay 页读出 ticket → postMessage 给父窗口
④ 父窗口顶层跳转 → https://X/getticket?ticket=xxx        → 用户直达 X ✅
```

- **优点**：用户完全看不到 OA，体验最顺
- **缺点**：DMS 要多写一个 relay 页；多一次同源通信；依赖 ticket 可被转发
- **适用**：方案二仍有闪烁、且对体验要求高时

**ticket 能否转发？** 应该可以——X 拿 ticket 去问 OA（`getTicketInfo`），ticket 只是字符串，不绑浏览器。且转发用的还是**同一个浏览器、同一个 IP**，风险很低。**需实测。**

## 三方案对照

| | **方案一 可见跳转 ★** | 方案二 隐藏 iframe | 方案三 完全隐藏 |
| --- | --- | --- | --- |
| 用户可见 OA | 一闪（含页面） | 仅地址栏闪一下 | **完全不可见** |
| 前端代码量 | 极少 | 约 60 行 | 约 60 行 + relay 页 |
| 后端代码量 | 取票 + 拼 URL | 同左 | 同左 |
| iframe 风险 | ✅ 无 | ❌ **实测被拦**（X-Frame-Options） | ❌ 同左 |
| 第三方 Cookie 风险 | ✅ 无 | ⚠️ 有 | ⚠️ 有 |
| ticket 转发风险 | ✅ 无 | ✅ 无 | ⚠️ 需实测 |
| 推荐度 | **★ 默认** | 需 OA 放开 framing 后可用 | 同左 |

**选型建议（2026-10-21 修订）**：**默认方案一（可见跳转）** —— 测试 OA 实测
`X-Frame-Options: sameorigin`，iframe 系方案（二/三）被拦。若要无感体验，
把「放开 X-Frame-Options / CSP `frame-ancestors` 加白 DMS 域名」列入给
OA 管理员的申请单，放开后再升级方案二/三。

---

# 第三部分：开发指南

> **2026-10-09 更新（第二次修订）**：测试环境已开启 Token 认证，**模式 A 全链路实测通过**（见第四部分 V1~V9）。
> 同时实测证明 **OA 会话是 `ssoapp.jsp` 的硬前提**（无会话 → `获取OA用户信息失败`）。
>
> **据此推翻上一版「默认走模式 B」的判断** —— 模式 B 建立在「用户碰巧登着 OA」之上，这个假设**不可靠**（DMS 无权假设用户在其他系统的登录状态）。
> **改为：按模式 A 设计，模式 B 作为自动降级。**

## 3.0 两种模式（先判定走哪个）

| | **模式 A：后端取票建立会话** ★ 推荐 | 模式 B：复用已有 OA 会话 |
| --- | --- | --- |
| 做法 | 后端 `getToken` 造 `ssoToken` → 浏览器进 OA 建会话 → 再触发 `ssoapp.jsp` | 直接用浏览器里**已有的** OA 会话触发 `ssoapp.jsp` |
| 依赖方向一 | ✅ 需要 | ❌ 不需要 |
| 需要 OA 开启 Token 认证 | ✅ 需要 | ❌ 不需要 |
| 需要 DMS 在 OA 注册应用 | ✅ 需要（`OA_APP_ID`） | ❌ 不需要 |
| 需要服务器 IP 白名单 | ✅ 需要 | ❌ 不需要 |
| 需要后端代码 | ✅ 需取票接口 | ❌ 纯前端即可 |
| **依赖用户已登录 OA** | ❌ **不依赖** | ⚠️ **依赖 —— 不可靠** |
| 依赖用户**有 OA 账号** | ✅ 需要 | ✅ 需要 |
| **测试环境可用性** | ✅ **已验证可用** | ✅ 可用，但仅在用户有会话时 |
| **生产环境可用性** | ⏳ **取决于管理员是否开启 Token 认证** | ✅ 现在即可用 |

**两者的关系**：模式 A **是模式 B 的超集**。

- 模式 A：**先建会话**再触发 → 无论用户之前登没登过 OA，**一定成立**
- 模式 B：直接触发 → 用户没登 OA 就**失败**（实测报 `获取OA用户信息失败`）

**代码上只写一套**：取票成功走 A，取票失败自动降级为 B。不需要两套实现。

> ⚠️ **前提不变**：无论 A 还是 B，用户**必须在本企业 OA 有账号**。实测传一个不存在的 loginid → `Token获取失败：OA中找不到相关人员`。
> 所以本方案覆盖的是**「有 OA 账号的 DMS 用户」**，不是全部 DMS 用户。外部用户只能走 IAM。

```
模式 B 流程（无后端参与）
① 用户从 DMS 点卡片
② 浏览器 → {OA}/weaverjn/sso/ssoapp.jsp?appid=<X的appid>&url=https://X/getticket
     → OA 读浏览器里【已有的】会话 → 认出用户 → 签发 ticket
③ 302 → https://X/getticket?ticket=xxx
④ 用户进入 X ✅
```

> ⚠️ 注意：**要的是「目标系统 X 的 OA appid」，不是 DMS 的**（`LovolDMS` 是 IAM 的 appid，此处用不上）。

## 3.1 前置条件

### 两个模式共同的（最要紧的）

| # | 事项 | 谁做 | 状态 |
| --- | --- | --- | --- |
| 1 | **目标系统 X 的 appid** | OA 管理员 | ❌ 待索取 ★★★ |
| 2 | **X 的 getticket 地址** | OA 管理员 | ❌ 待索取 ★★★ |
| 3 | 确认 `ssoapp.jsp` 能否程序化触发 | — | ✅ **已解决**：可以（§4.1 V4） |
| 4 | 确认 `ssoapp.jsp?appid=` 填谁的 appid | — | ✅ **已解决**：填 **X 的**；OA 不校验、仅透传（§4.2 发现二） |
| 5 | （方案三才需要）DMS relay 地址登记进 OA 单点配置 | OA 管理员 | ❌ 待办（可选） |

> **第 1、2 项是本方案唯一的对外依赖**，拿到即可跑通 T2。
> 已知 **`d36460ec` 是测试环境 `lovol-WMS` 的 appid**（来源：[OA跳转异构功能.md](./OA跳转异构功能.md) §4），可用于 T2 实测。

### 凭据澄清：四套 appid 互不相干

| 凭据 | 属于谁 | 用在哪 | 现状 |
| --- | --- | --- | --- |
| **`LovolDMS`** | DMS 在 **IAM** 的身份 | IAM 认证、`getIDPToken` | ✅ 已有，生产在用 |
| OA **Token 应用** appid | DMS 在 OA 的身份（方向一） | OA 的 `getToken` | ✅ **测试环境已注册**（`a8c03241-…`） |
| OA **appId + appSecret** | 异构系统在 OA 注册的凭据（方向二） | OA 的 `getAccessToken` | ⚠️ 测试环境用 `d36460ec` 验证通过 |
| **X 的 OA appId** | **目标系统 X** 在 OA 的身份 | `ssoapp.jsp?appid=X` | ❌ **需向管理员索取** ★★★ |

> **四套互不相干，一个都不能替代另一个。** 走 `ssoapp.jsp` 时要的是**最后一行**（X 的 appId），**不是 DMS 自己的**。`LovolDMS` 在此处完全用不上。
> 管理员说明「OA 的 appid 是 OA 中自己创建生成的」→ 每个接入 OA 的系统都有，属**常规索取**。
>
> ⚠️ `app_secret` 实测**不参与校验**（§4.2 发现一），但仍应走正规申请流程。

**第 1、2 项是唯一的对外依赖**，拿到即可跑 T2。

### 模式 A 的生产侧待办（测试环境已完成）

| # | 事项 | 测试环境 | 生产环境 |
| --- | --- | --- | --- |
| 1 | OA 开启 **Token 认证** | ✅ 已开启 | ❌ **待确认**（需 OA 重启一次） |
| 2 | 注册 **DMS 的** Token 应用 | ✅ `a8c03241-…` | ❌ 待申请 |
| 3 | DMS 服务器出口 IP 加**白名单** | ⚠️ 待收紧 | ❌ 待配置 |
| 4 | 确认**账号映射规则** | ✅ 实测为工号（`loginid=10114463`） | ❌ 待确认 |

> ★ 第 4 项极易被忽略：传错会返回「OA中找不到相关人员」。
> ⚠️ 第 3 项在测试环境**尚未收紧**，生产必须严格限制到 DMS 服务器 / nginx 出口 IP。

**结论：按模式 A 设计；生产能否启用取决于管理员是否愿意开启 Token 认证。模式 B 作为自动降级。**

## 3.2 后端：取票接口（模式 A）

> 仅走模式 A 时需要本节；纯前端走模式 B 可跳过。
> ⚠️ **本节代码尚未在 DMS 中实现，属设计稿。**

### 配置（写入服务器 `conf/env.py`，**不进 git、不进部署包**）

```python
OA_BASE_URL = "http://10.3.61.223:8080"             # 测试环境；生产换成 OA 生产地址
OA_APP_ID = "a8c03241-a4e8-4afa-ae17-3bdec84dd4f1"  # 测试环境 DMS 的 Token 应用
OA_APP_SECRET = ""                                  # 实测不校验，可留空
OA_LOGINID_FIELD = "oaAccount"                      # 见下方 ⚠️
```

> ⚠️ **`OA_LOGINID_FIELD` 的取值已被实测修正（2026-10-09）**
>
> 实测用 `loginid=10114463` 成功，且 `getTicketInfo` 返回 `userName="10114463"` 而 **`workNo=""`（空）**。
> 说明该测试应用的**账号映射规则是「OA 账号」**，`10114463` 是 OA 账号，**不是工号**。
>
> - 若生产同样按 **OA 账号**映射 → DMS 必须拿到用户的 **OA 账号**（见 3.5），**不能直接拿工号**
> - 若希望按工号映射 → 需 OA 侧**先把人员的工号字段维护好**，再改映射规则
>
> **这与 DMS 现有的身份源（工号）不一定是同一个值，务必先确认再开发。**

### 取票客户端

```python
# backend/oa_integration/oa_client.py
import time
from urllib.parse import quote

import requests
from django.conf import settings


def get_oa_sso_token(loginid: str) -> str:
    """调用 OA 获取 ssoToken。

    必须在后端调用——OA 有 IP 白名单，前端调用会因 IP 不固定被拒。
    返回是裸 token 字符串；失败时返回「Token获取失败：xxx」文案。
    """
    resp = requests.get(
        f"{settings.OA_BASE_URL}/ssologin/getToken",
        params={"appid": settings.OA_APP_ID, "loginid": loginid},
        timeout=10,
    )
    resp.raise_for_status()
    text = (resp.text or "").strip()

    # 失败时 OA 返回中文错误文案，直接透传给前端便于排查
    if not text or "失败" in text:
        raise RuntimeError(f"OA getToken 失败：{text or '空响应'}")

    return text


def build_oa_session_url(sso_token: str) -> str:
    """方案二/三用：把浏览器送进 OA 建立会话。

    注意 ssoToken 必须拼在 # 之前（E9 单页应用）。
    """
    return f"{settings.OA_BASE_URL}/wui/index.html?ssoToken={sso_token}&_t={int(time.time()*1000)}#/main"


def build_oa_jump_url(target_appid: str, target_url: str) -> str:
    """方案一/二用：ssoapp.jsp → 目标系统。"""
    return (
        f"{settings.OA_BASE_URL}/weaverjn/sso/ssoapp.jsp"
        f"?appid={target_appid}&url={quote(target_url, safe='')}"
    )
```

### 视图

```python
# backend/oa_integration/views.py
from rest_framework.views import APIView
from rest_framework.response import Response


class OaJumpTicketView(APIView):
    """前端跳转前调用：返回 ssoToken 与各方案所需 URL。"""

    def get(self, request):
        target = request.query_params.get("target")           # 目标系统标识
        oa_app = SsoApp.objects.get(iam_target_system_id=target)

        loginid = resolve_oa_loginid(request.user)            # 见 3.5
        if not loginid:
            return Response({"code": 4000, "msg": "当前用户缺少 OA 账号，无法跳转"})

        try:
            token = get_oa_sso_token(loginid)
        except RuntimeError as e:
            return Response({"code": 4001, "msg": str(e)})     # 原文透传，便于排查

        return Response({
            "code": 2000,
            "data": {
                "oa_session_url": build_oa_session_url(token),                        # 方案二/三 第②步
                "oa_jump_url": build_oa_jump_url(oa_app.oa_target_appid,
                                                 oa_app.oa_target_url),               # 方案一/二 第③步
                "oa_frame_url": build_oa_frame_url(oa_app, token),                    # 方案三 第③步
            },
        })
```

### 路由

```python
# backend/oa_integration/urls.py
urlpatterns = [
    path("api/oa/jump-ticket/", OaJumpTicketView.as_view()),
    path("api/oa/getticket/", OaGetTicketView.as_view()),   # 方向二用（可选）
]
```

## 3.3 前端：三种方案的实现

### 公共部分（三方案共用）

```ts
// 取后端准备好的跳转上下文
async function fetchJumpContext(target: string) {
  const res = await request.get('/api/oa/jump-ticket/', { params: { target } })
  if (res.code !== 2000) throw new Error(res.msg)
  return res.data
}
```

### 方案一：可见跳转

```ts
const ctx = await fetchJumpContext(target)
window.location.href = ctx.oa_session_url        // 用户看到 OA 一闪
// ssoapp.jsp 需要 OA 会话已建立，用 setTimeout 或直接在 OA 页面里接续
setTimeout(() => { window.location.href = ctx.oa_jump_url }, 800)
```

> 说明：第 ③ 步必须等第 ② 步的会话建好。简单做法是延时；更稳的做法是让 OA 首页带 `gopage` 参数直接跳到 `ssoapp.jsp`（见「进阶」）。

### 方案二：隐藏 iframe + 顶层直达 ★

```vue
<!-- web/src/views/sso/oaJump/index.vue -->
<template>
  <div class="jump-tip">
    <p>正在跳转，请稍候…</p>
  </div>
  <!-- 隐藏 iframe：用 0 尺寸而非 display:none（个别浏览器不加载 display:none 的 iframe） -->
  <iframe ref="frameRef" class="oa-hidden-frame" title="oa-session" />
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

const frameRef = ref<HTMLIFrameElement>()

onMounted(async () => {
  const target = new URLSearchParams(location.search).get('target')!
  try {
    const ctx = await fetchJumpContext(target)

    // ② 隐藏 iframe 建立 OA 会话
    await new Promise<void>((resolve) => {
      const el = frameRef.value!
      el.onload = () => resolve()
      el.src = ctx.oa_session_url
      setTimeout(resolve, 3000)          // 兜底：OA 慢也不卡死用户
    })

    // ③ 顶层直达：ssoapp.jsp → X
    window.location.href = ctx.oa_jump_url
  } catch (e: any) {
    // 失败兜底：直接放开，不让用户卡在跳转页
    window.location.href = target
  }
})
</script>

<style scoped>
.oa-hidden-frame {
  position: absolute;
  width: 0;
  height: 0;
  border: 0;
  visibility: hidden;
}
.jump-tip { text-align: center; padding: 80px 0; color: #666; }
</style>
```

### 方案三：完全隐藏（relay 截票）

**① 隐藏 iframe 改指向 `oa_frame_url`**（`url` 参数指向 DMS 自己的 relay 页）

```ts
el.src = ctx.oa_frame_url
```

后端构造：

```python
def build_oa_frame_url(oa_app, token: str) -> str:
    from urllib.parse import quote
    relay = f"{settings.SITE_URL}/oa-relay.html"          # DMS 自己的静态页
    return (f"{settings.OA_BASE_URL}/weaverjn/sso/ssoapp.jsp"
            f"?appid={oa_app.oa_target_appid}&url={quote(relay, safe='')}")
```

**② relay 静态页**（放 `web/public/oa-relay.html`，构建后随前端发布）

```html
<!DOCTYPE html>
<html>
<body>
<script>
  // 本页唯一职责：把 OA 302 带回的 ticket 交给父窗口（同源）
  var m = location.search.match(/[?&]ticket=([^&#]+)/);
  if (m && window.parent !== window) {
    window.parent.postMessage(
      { type: 'oa-ticket', ticket: decodeURIComponent(m[1]) },
      location.origin
    );
  }
</script>
</body>
</html>
```

**③ 父窗口收票 → 顶层跳 X**

```ts
window.addEventListener('message', (e) => {
  if (e.origin !== location.origin) return            // 安全校验，必加
  if (e.data?.type !== 'oa-ticket') return
  window.location.href =
    `${targetGetticket}?ticket=${encodeURIComponent(e.data.ticket)}`
})
```

## 3.4 数据结构：怎么描述每个目标系统 X

DMS 已有 `sso_apps` 表（含 `iam_target_system_id`）。**新增 OA 通道字段**：

| 字段 | 用途 | 示例 |
| --- | --- | --- |
| `oa_target_appid` | X 在 OA 里的应用标识 | `d36460ec` |
| `oa_target_url` | X 的 getticket 地址 | `https://x.com/getticket` |
| `oa_enabled` | 是否为该 X 启用 OA 通道 | `true` |

对应改 `web/src/views/sso_apps/crud.tsx` 的表单，与现有「IAM目标系统ID」并列。

**两个通道并存**：优先 IAM（身份源统一），无 IAM 时回落 OA。前端按下发字段决定走哪条。

## 3.5 关键：DMS 怎么知道用户的 OA 账号

`getToken` 的 `loginid` 必须是用户在 OA 的账号/工号/邮箱（取决于映射规则）。获取来源：

| 来源 | 说明 | 可靠性 |
| --- | --- | --- |
| **走一次方向二**（OA→DMS） | 用户从 OA 进 DMS 时，`getTicketInfo` 会返回 `workNo`/`userName`，**存下来** | ★ 最准，推荐 |
| IAM 属性映射 | IAM 有 `employeeNumber`/`mail`，若 OA 映射规则是工号/邮箱可直接用 | 取决于映射规则 |
| 首次跳转时补录 | 取不到时提示用户输入一次，存库 | 兜底 |

**建议**：在 `system_users` 上存 `oa_loginid` 字段，走一次方向二就填上，此后跳转不再依赖用户浏览器已有 OA 会话。

---

# 第四部分：测试记录与测试路线

> ## ⚠️ 测试边界声明（务必先读）
>
> | 项 | 状态 |
> | --- | --- |
> | 测试环境 | **OA 测试环境** `http://10.3.61.223:8080`，测试应用 appid `a8c03241-a4e8-4afa-ae17-3bdec84dd4f1` |
> | 测试日期 | 2026-10-09 |
> | **覆盖范围** | OA 侧全链路 ①→④（取票 → 建会话 → 签 ticket → 换身份），**命令行 / Postman 侧** |
> | ❌ **未覆盖** | **⑤ 真正单点登录进目标系统 X —— 尚未试过** |
> | ❌ **未覆盖** | 浏览器端真实跳转（隐藏 iframe、relay 截票）—— 尚未试过 |
> | ❌ **未覆盖** | **生产环境** —— 完全未测试，且生产 **Token 认证未开启** |
>
> **本部分的任何结论都不得直接外推到生产环境。**

## 4.1 实测记录

### ✅ 已验证通过

| # | 验证项 | 方法 | 结果 |
| --- | --- | --- | --- |
| **V1** | `getToken` 取 ssoToken | `GET /ssologin/getToken?appid=…&loginid=10114463` | 返回 128 位 token |
| **V2** | token 是否一次性 | `checkToken` 用前 `true` → 用后 `false` | **确认「仅一次有效」**（该应用配置） |
| **V3** | 消费 token 能否建立 OA 会话 | 带 cookie jar 访问 `/wui/index.html?ssoToken=XXX#/main` | **会话建立成功**（拿到 `loginidweaver` 会话 cookie） |
| **V4** | ★ **T1：`ssoapp.jsp` 可程序化触发** | 带会话 GET，**无需人工点击** | **成立** —— 此前最大未知项已解决 |
| **V5** | **OA 会话是必需的** | 不带 cookie 请求 `ssoapp.jsp` → `获取OA用户信息失败` | **② 这一步不可跳过** |
| **V6** | ticket 可换出真人身份 | `getAccessToken` + `getTicketInfo` | `{userName:"10114463", realName:"王占朝", workNo:""}` |
| **V7** | `url` 参数是**追加**不是替换 | `url=…/relay?foo=bar` → `…/relay?foo=bar&appid=…&ticket=…` | 方案三落点可指向 DMS 自有页面 |
| **V8** | `ssoapp.jsp` 侧**不校验 appid** | `appid=00000000` 照样出票 | appid 仅作透传 |
| **V9** | **`app_secret` 不参与校验** | 不带 / 传错 / 传对，**均返回 token** | ⚠️ 见 4.2 发现一 |

### ❌ 尚未验证（不要当成已完成）

| # | 未验证项 | 为什么重要 | 怎么验 |
| --- | --- | --- | --- |
| **N1** | **⑤ 用户真正免密进入 X** | **这是整个方案的最终目的，唯一没走到的一步** | 拿一个已接 OA 的系统，浏览器实测 |
| **N2** | 浏览器端真实跳转（隐藏 iframe / relay 截票） | 方案二、三的前提 | 前端开发后实测 |
| **N3** | ticket 能否转发（方案三专属） | 决定方案三可用性 | N1 的后继验证 |
| **N4** | OA 是否允许被 iframe 嵌入 | 决定方案二可用性 | 看 `X-Frame-Options` / CSP |
| **N5** | **生产环境能否开启 Token 认证** | 模式 A 的硬依赖 | 与 OA 管理员确认 |

## 4.2 三个重要发现

### 发现一：`app_secret` 校验规则**两套接口不一样** ⚠️ 别混为一谈

初版结论写的是「app_secret 实际不校验」，**这个说法只对一半，2026-10-13 已订正**：

| 接口 | 属于 | appSecret 行为 | 实测 |
| --- | --- | --- | --- |
| `/ssologin/getToken` | Token 认证（方向一，DMS→OA） | **不校验** | 不带/传错/传对 —— 都返回 token |
| `/getAccessToken` | 异构系统接口（方向二，X→OA） | **必填且校验值** | 空 → `code -4「appSecret必填」`；填错 → `code -6「appSecret错误」` |

两者是**四套互不相干的凭据**里的两套（见 §1.5），规则不同很正常。

管理员给的文档 §2 印证了前一行：KB9002212 之后「**移除了 token 认证应用中的应用密钥配置项**」，
所以 `getToken` 那边参数留着只是为了兼容。

**含义（只针对 `getToken`）**：任何能通过 IP 白名单、知道 appid 的人，
可以**给任意工号签发 token，直接以该员工身份登录 OA**。

**→ IP 白名单是唯一防线。** 生产环境务必只登记 DMS 服务器 / nginx 的**出口 IP**，不要为临时测试放宽。

### 发现二：`appid` 在 `ssoapp.jsp` 侧仅透传

用不存在的 `appid=00000000` 也能出票。票是由 **OA 会话**签发的，appid 只是原样拼回目标 URL 的标识。

**→ 3.1 节「第 5 项待确认」就此解决**：`ssoapp.jsp?appid=` 填 **X 自己的 appid** 即可（保持与 OA 原生跳转一致）。**DMS 不必为此单独在 OA 注册应用。**

### 发现三：`ssoapp.jsp` 用 JS 跳转，不是 HTTP 302

响应体是 `<script>window.location.href="…?appid=…&ticket=…"</script>`。

**→ 对隐藏 iframe 有实际影响**：iframe 会**真实导航**到目标 URL，而非停在 `ssoapp.jsp`。方案三把 `url` 指向 DMS 自有 relay 页，正是为了把落点拉回同源。

## 4.3 T1 已解决 ✅

`ssoapp.jsp` **可以程序化触发**，无需人工点击 —— 见 V4。

原判断「必须人工点击则方案一/二/三全部不成立」的**风险已排除**。

## 4.4 后续测试路线

| 阶段 | 做法 | 判断标准 | 状态 |
| --- | --- | --- | --- |
| ~~T1~~ | ~~getToken → index.html → ssoapp.jsp~~ | ~~拿到 ticket~~ | ✅ **已完成**（见 V4） |
| **T2** | 可见版端到端：DMS → OA → **X**（用 §4.5 的脚本跑） | **免密进入 X** | ⏳ **下一步** |
| T3 | 第 ② 步改隐藏 iframe | 看不到 OA 页面 | ⏳ 前端开发后 |
| T4 | 升级方案三 | 完全无感 | ⏳ |

### T2 的两个硬前提

1. **一个已接 OA 的目标系统 X** —— 需要它的 appid + getticket 地址
2. **必须无痕窗口** —— 本项目踩过的坑：浏览器残留的目标系统会话会**让你误判成功**

## 4.5 自动化测试脚本

上面这些步骤已经脚本化，不用手工在 Postman 里点：

```
docs/统一身份认证restful集成文档/oa_jump_test.py
```

```bash
pip install requests
python oa_jump_test.py                    # 跑 ①~③（+④ 需 appSecret）
python oa_jump_test.py --getticket https://<X的域名>/getticket   # 加测 ⑤
python oa_jump_test.py --loginid 11016165 # 换个人测
```

**脚本内不含任何 appSecret。** 步骤 ④ 需要它（`/getAccessToken` 必填且校验，见发现一），三种传法任选：

```bash
export OA_TARGET_APPSECRET=xxx                              # 1) 环境变量
python oa_jump_test.py --target-appsecret xxx               # 2) 命令行
echo xxx > .oa_test_secret                                  # 3) 同目录本地文件（已 gitignore）
```

不传时 ④ 标为**「跳过」而非「失败」** —— 缺输入和测试没过是两回事，汇总里会分开显示。

它按 ①取 ssoToken → ②建 OA 会话 → ③取 ticket → ④换用户身份 → ⑤跳进 X 的顺序跑一遍，
每步单独打印判定依据，**卡在哪一步、为什么卡，一眼可见**，末尾出通过/失败/跳过汇总。

几个设计要点：

- **自带 cookie jar** —— ②③ 依赖同一个 OA 会话，手工用 curl/Postman 最容易在这里断掉
- **自己解析 JS 跳转** —— `ssoapp.jsp` 返回的是 `<script>window.location.href=...`，不是 HTTP 302，
  工具不执行 JS，必须从响应体里正则抠 `ticket`（见发现三）
- **没给 `--getticket` 时自动降级** —— 只跑 ①~④，`url` 参数指向一个假地址只为看票据长什么样
- **生产地址有二次确认** —— `base_url` 不含 `10.3` 时会要求输入 `yes` 才继续

> 单跑 ①~④ 全绿**只说明 OA 侧没问题**，不代表目标系统 X 能免密进 —— X 那半由 X 自己的实现决定。
> ⑤ 脚本也只能判到「最终没落到登录页」，真正的「进去了」必须**无痕窗口**人工复核（见 T2 硬前提 2）。

## 三个风险点与回退

| # | 风险 | 怎么测 | 回退 |
| --- | --- | --- | --- |
| 1 | **OA 拒绝被 iframe 嵌入**（`X-Frame-Options: DENY` / CSP `frame-ancestors`） | 写个 `<iframe src="{OA}/wui/index.html">`，看是否白屏；Console 有明确报错 | 退回**方案一**（可见跳转） |
| 2 | **第三方 Cookie 被拦**（iframe 内 OA Cookie 属第三方） | 隐藏 iframe 加载后，看第 ③ 步是否 302 回 OA 登录页 | 退回**方案一** |
| 3 | **ticket 不可转发**（方案三专属） | 比较：relay 截的 ticket 转发到 X 能否登录 | 退回**方案二** |

---

# 第五部分：踩坑清单

> 标 🧪 的条目由 2026-10-09 测试环境实测得出（见第四部分）。

1. **`ssoToken` 必须拼在 `#` 之前** —— E9 是单页应用，拼错直接失效
2. **必须在后端取 token** —— OA 有 IP 白名单；有 nginx 则登记 **nginx 出口 IP**（非应用服务器 IP）
3. **`ssoToken` 默认「仅一次有效」** 🧪 —— 实测 `checkToken` 用前 `true`、用后 `false`。每次跳转现取，**不可缓存复用**（可配 1~1800 秒内有效）
4. **`loginid` 语义取决于「账号映射规则」** —— 可能是 OA 账号 / 工号 / 邮箱，**传错报「OA中找不到相关人员」**
5. **隐藏 iframe 用 0 尺寸，不要用 `display:none`** —— 个别浏览器不加载 `display:none` 的 iframe
6. **第 ③ 步必须等第 ② 步会话建好** —— 加 `onload` + 超时兜底
7. **必设超时兜底** —— OA 慢或失败时，不能让用户卡在跳转页；失败直接放开
8. **`postMessage` 必校验 `e.origin`** —— 否则是 XSS 面
9. **测试环境凭据（`10.3.61.223:8080` / `d36460ec` / `ddb6826d56ed`）仅限测试** —— 生产凭据向 OA 管理员单独申请
10. **`OA_APP_SECRET` 只写服务器 `conf/env.py`** —— 不进 git、不进部署包
11. **端到端结论必须无痕窗口重测** —— 残留会话会误判
12. **不要在生产 OA 上刷 `getToken`**

### 🧪 本次实测新增

13. **OA 会话是 `ssoapp.jsp` 的硬前提** —— 无会话直接返回 `获取OA用户信息失败`。**这就是模式 A（先建会话）不可省的原因**
14. **`ssoapp.jsp` 用 JS 跳转，不是 HTTP 302** —— 响应体是 `<script>window.location.href=…</script>`。**隐藏 iframe 会真实导航到目标 URL**，所以方案三要把 `url` 指向同源 relay 页
15. **`ssoapp.jsp` 侧不校验 appid** —— `appid=00000000` 照样出票。票由 **OA 会话**签发，appid 仅透传。**appid 需在目标系统侧有效**（它要用它查自己的 appSecret）
16. **`app_secret` 的校验规则两套接口不同** ⚠️（2026-10-13 订正，详见 4.2 发现一）——
    `/ssologin/getToken` **不校验**（不带 / 传错 / 传对结果一样，**IP 白名单是唯一防线**）；
    `/getAccessToken` **必填且校验值**（空 → `code -4`，错 → `code -6`）。别混为一谈
17. **`url` 参数是「追加」不是「替换」** —— 带 query 的 URL 也能正确拼接，方案三因此可行
18. **ticket 每次签发都是新的** —— 不复用，符合预期
19. **`workNo` 可能为空** 🧪 —— 实测**取决于账号档案**：王占朝（10114463）返回 `workNo:""`，朱永宁（zhuyongning）返回 `workNo:"11007506"`。**若目标系统按工号匹配用户，部分账号会失败**，需先查清 X 按哪个字段匹配，并用目标用户实测（勿拿单账号结论套所有用户）
20. **用户必须有 OA 账号** —— 传不存在的 loginid 报「OA中找不到相关人员」。**本方案覆盖的是「有 OA 账号的 DMS 用户」，不是全部用户**
21. **`getAccessToken` 的 appId 大小写敏感** 🧪（2026-10-19 实测，全量 81 应用扫描）——
    注册表里大写的 appId 用小写调 → `code -5 应用未注册`（`A5CAC9A0` ✅ / `a5cac9a0` ❌，EPC 同理）。
    **程序里 appId 必须原样保存、原样传参，禁止 `lower()` 归一化**
22. **OA 拒绝被 iframe 嵌入** 🧪（2026-10-21 实测）—— 响应头 `X-Frame-Options: sameorigin`，
    外域 iframe 加载 wui 直接被浏览器拒显（Chrome「Refused to display … in a frame」），
    **方案二/三依赖 iframe，默认不可用**；顶层导航（方案一）不受影响。
    复活条件：OA 管理员放开 X-Frame-Options，或 CSP `frame-ancestors` 加白 DMS 域名

---

# 第六部分：必须告知 OA 管理员

这套做法从 OA 视角看，是 **DMS 替用户生成登录凭证**。技术上没问题（用的是用户自己的会话与身份），但：

- OA 的 **IP 白名单 + 应用注册**本就是这类调用的治理入口，**走正规流程反而更顺**
- 隐藏 iframe 的做法 OA 管理员**有权知情**——万一他们调整 framing 策略，不至于突然断链
- **DMS 会借用 X 的 appid 触发 `ssoapp.jsp`** —— 从 X 的视角看用户是「从 OA 跳过来的」。**应主动说明这个设计**
- 顺便把 DMS 的中转地址登记进 OA，避免被当成异常流量

## ⚠️ 测试中发现的安全问题（建议一并反馈）

**`app_secret` 实际不参与校验**（详见 §4.2 发现一）：

实测不带 `app_secret`、传错的、传对的，**结果完全一样，都返回 token**。管理员给的文档 §2 也印证：「KB9002212 之后移除了 token 认证应用中的应用密钥配置项」。

**含义**：任何能通过 IP 白名单、知道 appid 的人，可以**给任意工号签发 token，直接以该员工身份登录 OA**。

**→ IP 白名单是唯一防线。** 建议提醒管理员复查现网白名单范围，不要配置过宽。

## 建议话术

> **（1）业务需求**：DMS 要让用户免密跳转到已接入 OA 的存量系统，希望复用 OA 现有的单点机制。
>
> **（2）测试环境已验证**：我们已在测试环境（`10.3.61.223:8080`）跑通到「OA 能交出用户身份」这一步，用的是用户自己的 OA 会话和身份，没有伪造任何凭证。
>
> **（3）需要配合**：
> - 目标系统 X 的 **appid** 和它的 **getticket 地址**（每个系统一对）
> - 生产环境**开通 Token 认证** + 注册 DMS 的 Token 应用（测试环境已做）
> - 登记 DMS 服务器的**出口 IP 到白名单**
> - 确认**账号映射规则**（测试环境实测为「OA 账号」，需确认生产是否一致）
>
> **（4）顺带反馈**：测试中发现 `app_secret` 参数实际不校验，IP 白名单是唯一防线，建议复查现网白名单范围。

---

# 附：能力边界（避免期望偏差）

## 技术上能做到 / 做不到

| 能做到 | 不能做到 |
| --- | --- |
| 已接 OA 的 X → **零改动免密** | 没接 OA 的 X → 这条路不通，只能走 IAM |
| 用户完全无感 | 绕过 IAM 账号体系（身份源会变成 OA 账号） |
| 不用联系任何厂商 | 替代 IAM 作为统一身份中心 |
| **有 OA 账号**的用户 → 免密 | **没有 OA 账号**的用户 → 只能走 IAM |

## 已验证 / 未验证（截至 2026-10-09，测试环境）

| | 项 |
| --- | --- |
| ✅ **实测通过** | 取 token、建会话、签 ticket、换出真人身份（①→④） |
| ✅ **已被实测排除的风险** | 「`ssoapp.jsp` 必须人工点击」（T1）—— 可程序化触发 |
| ❌ **未验证** | ⑤ **用户真正免密进入目标系统 X** ← **唯一的关键缺口** |
| ❌ **未验证** | 浏览器端隐藏 iframe / relay 截票 |
| ❌ **未验证** | 生产环境（Token 认证尚未开启） |

> ⚠️ **以上「实测通过」全部限于 OA 测试环境**。生产环境的表现、生产 OA 是否开启 Token 认证，均未验证。
> **不要在汇报中把测试环境结论当作生产结论。**

**定案：新系统走 IAM；已接 OA 的存量系统走本方案。两条并行，不冲突。**

---

# 第七部分：OA 侧「集成登录设置」表单填写对照（2026-10-27）

> 场景：**DMS 作为被跳入的目标系统**（方向二）。OA 后台「第三方系统集成登录设置」的逐字段填法。
> 核心事实链：表单「标识」= `ssoapp.jsp?appid=` 的值 = 服务器 `conf/env.py` 的 `OA_APP_ID`（同一个值）；「单点登录地址」的 `url` 必须指向 DMS 的 `/api/oa/getticket/`。

| OA 表单字段 | DMS 应填 | 说明 |
| --- | --- | --- |
| 类型 | 第三方系统/异构系统 | 按 OA 版本默认 |
| **标识** | **DMS 在 OA 的应用标识（appid）** | ★ 与 `OA_APP_ID` 同一个值。正式向 OA 管理员申请 DMS 自己的；测试可先用 `d36460ec`（lovol-WMS 的——实测 appid 不参与校验，仅透传） |
| 名称 | DMS 文档管理系统 | 门户显示名 |
| 链接图标 / 图标大小 | 可选 | 门户图标 |
| 内外网自动登录 | 内网 √（按需） | 控制门户是否自动跳转 |
| **单点登录类型** | **票据方式 / ssoapp.jsp 方式** | ★ 核心项。不要选「地址拼接」方式（那才会用到账号/密码参数名） |
| 内网地址 | `http://10.4.1.161` | 门户入口/兜底 |
| 外网地址 | 外网域名（如有） | |
| 请求方式 | **GET（推荐）** | DMS 已同时兼容 GET 与 POST（2026-10-27 补 POST）；表单两种都可选，推荐 GET |
| 地址编码 | **开启（编码）** | Django 自动解码，无副作用 |
| 加密算法 | **无 / 不加密** | 票据方式不传密码 |
| 账号参数名 | **留空** | 「地址拼接」方式专用；票据方式不需要 |
| 密码参数名 | **留空** | 同上；DMS 绝不应接收 URL 里的密码 |
| 登录系统编码 | **UTF-8** | Django 默认 |
| **单点登录地址** | `{OA}/weaverjn/sso/ssoapp.jsp?appid=<标识>&url=http://10.4.1.161/api/oa/getticket/` | ★ 最核心。**不要**填表单示例的 `/interface/Entrance.jsp`（那是老式地址方式的中转页）。**`url` 不能为空、不能指向 OA 自身**——否则就是 `ssoapp.jsp?appid=&ticket=…` 的无限自跳转（2026-10-16 浏览器实测现象） |
| 显示顺序 | 随意 | |
| 其他参数 | 不需要 | `ssoapp.jsp` 会自行把 `appid` 与 `ticket` 追加到 `url` 后面（V7 实测：追加不是替换） |

**三个易错点**：

1. **「单点登录地址」的 `url` 指向 DMS 的 `/getticket`，不是 DMS 首页** —— ticket 只会拼到这个地址后面。
2. **「标识」与 `OA_APP_ID` 必须是同一个值** —— `getAccessToken` 用这对 appId/appSecret 校验；`ssoapp.jsp` 侧虽不校验，但目标系统要用它查自己的凭据。
3. **测试环境别拿 `d36460ec` 当正式标识** —— 那是 lovol-WMS 的；正式环境让 OA 管理员给 DMS 单独建一对（uuid 生成即可，见 [OA跳转异构功能.md](./OA跳转异构功能.md) §5 A1）。
