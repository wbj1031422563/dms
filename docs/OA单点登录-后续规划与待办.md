# OA 单点登录 —— 后续规划与待办（2026-10-21 版）

> 本文件是「现在处于什么状态、接下来怎么干」的活页。实测细节见
> 《真实系统⑤实测记录.md》《OA单点登录方案与开发指南.md》《IAM-SSO全景记录.md》。

## 一、状态快照（2026-10-21）

| 面 | 状态 |
|---|---|
| 测试环境 ①~④ | ✅ 82/82 凭据有效（10-19 / 10-21 两次全量，王占朝与朱永宁会话各一遍） |
| ⑤ 免密进入 | PMS 生产 ✅、PMS UAT ✅、访客系统「账号未注册」⚠️（机制通）、其余 79 个未测 |
| 生产凭据 | 注册表 = 生产建模表镜像（抽样 3/3 getAccessToken 200，含 DMS 自身 A5CAC9A0） |
| 生产方向一 | Token 认证已开启，但 DMS 的应用未注册（「认证应用未注册」） |
| iframe 嵌入 | ❌ 被拦（`X-Frame-Options: sameorigin`）→ 前端默认方案一（顶层可见跳转） |
| 测试账号 | zhuyongning（表单+Token 双可用、workNo=11007506）★主用；10114463 兜底；lovoladmin 不可用（message=17） |
| 自建应用 | LOVOL-DMS `692b0bcd` 测试建模表已注册 ✅；生产未注册（-5，符合预期） |

## 二、已固化的方法（怎么做）

1. **⑤ 点亮法（逐系统）**：从清单 CSV 拿 appid → 拼
   `ssoapp.jsp?appid=<X>&url=<X的收票地址>` → 在朱永宁的测试 OA 会话里点击 → 记三种结局：
   **登录成功** / **账号未注册**（机制通）/ **无响应**（可能无 UAT 实例）。
2. **getticket 地址获取法**：OA 里点该系统 → F12 抓 `ssoapp.jsp` 请求的**响应体**
   （200 非 302）读 url 参数；或直接问 OA 管理员「某 appid 配的单点地址」。
3. **生产验证法**：只读 + 真实用户真实点击（浏览器）；校验类接口可最小探测
   （getAccessToken 抽样，不建会话、不出票、不换身份）。
4. **全量复测**：`oa_multi_app_test.py --all --out <CSV>`（会保留人工填过的 ⑤ 列）。
5. **账号档案矩阵**：每个候选测试账号跑一次 ④，记录 userName/realName/workNo
   （workNo 是账号档案差异，非全局规则）。

## 三、给 OA 管理员的申请单（合并后 5 项）

| # | 事项 | 用途 | 优先级 |
|---|---|---|---|
| 1 | **生产 Token 应用注册**（appid + IP 白名单 + 账号映射规则） | 方向一（DMS→OA）生产上线 | ★★★ |
| 2 | **各系统的 getticket 地址**（逐个按 appid 点名；已得 1 个：LOVOL_PMS） | ⑤ 逐系统点亮 | ★★★ |
| 3 | **放开 X-Frame-Options / CSP `frame-ancestors` 加白 DMS 域名** | 复活 iframe 方案（二/三），可选 | ★★ |
| 4 | **lovoladmin 账号问题排查**（表单登录 message=17） | 测试便利 | ★ |
| 5 | 已接入系统清单 + 各系统对接方式/厂商/账号映射字段 | 分流情报（11.7） | ★★ |

## 四、DMS 侧开发待办

| # | 事项 | 量级 |
|---|---|---|
| 1 | **前端方案一（顶层可见跳转）开发** —— iframe 被拦后的默认方案 | 极少 |
| 2 | DMS `/getticket` 端点（复用本地用户匹配逻辑）—— 方向二，A5CAC9A0 凭据已就绪 | 80~120 行 |
| 3 | `resolve_oa_loginid()`（用户 → OA 账号映射；工号数据修复关联） | 小 |
| 4 | `sso_apps` 表加 `oa_target_appid` / `oa_target_url` 字段 | 小 |
| 5 | `OA_BASE_URL` / Token appid 写服务器 `conf/env.py`（不进 git、不进部署包） | 配置 |
| 6 | 工号数据修复：`UPDATE system_users SET first_name='11016165' WHERE username='wangbaijing'` | 一行 |

## 五、边界与安全（硬规则，不可变）

- 测试凭据/账号只存 gitignore 文件（`.oa_test_app.txt` / `.oa_test_secret` / 注册表 TSV），**绝不入库**
- 生产票据（ticket/ST）**不贴聊天、不写文档**；文档引用一律剔除
- 不拿测试票敲生产系统；生产 getToken 在应用注册前不刷
- 生产 OA 密码不碰、不存 —— 方案设计不依赖密码
- appId 大小写**原样**传参；appSecret 校验规则两套接口不同（getToken 不校验 / getAccessToken 必填）
- 测试结论不得当生产结论；生产验证只读 + 真实用户真实点击
