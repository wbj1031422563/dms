# DMS × IAM SSO 全景记录

> 失败记录、成功记录、技术路线的完整沉淀。维护人：王柏景。最后更新：2026-09-24。
> 相关文档：[IAM出站SSO-浏览器Cookie验证.md](./IAM出站SSO-浏览器Cookie验证.md)、[IAM对接确认清单.md](./IAM对接确认清单.md)、[IAM登录改造方案-顶层跳转评估.md](./IAM登录改造方案-顶层跳转评估.md)、**[OA单点登录方案与开发指南.md](./OA单点登录方案与开发指南.md)**（三方案 + 开发代码）、[OA跳转异构功能.md](./OA跳转异构功能.md)、[泛微OA_Token认证功能介绍(异构跳转OA).md](<./统一身份认证restful集成文档/泛微OA_Token认证功能介绍(异构跳转OA).md>)、skill：`iam-restful-integration`、`dms-server-ops`

---

## 一、一句话总结

**DMS 侧出站 SSO 已 100% 完成并生产验证：浏览器侧 Cookie 链端到端实测通过（getIDPToken+remoteIp → isValid:true，2026-09-24）。免密进入目标系统失败的全部原因都在目标系统侧（未注册 appId / 未实现 getIDPToken 换票）；接入推进已定案「IAM 管理员单一对接点 + 三路线」（见第九节）。**

---

## 二、SSO 两条链路总览

### 2.1 入站（用户登录 DMS）

```
登录页 iam.vue → POST /api/iam/auth/login/
  → auth_service.full_authenticate → IAM IDPAuthenticate（明文 plain 模式，requests 自动 form 编码）
  → 本地 sync_or_create_iam_user（多字段兜底匹配 + 自动建号 + 角色同步）
  → 返回 JWT + tokenId + setCookieUrl
  → 前端 JSONP 调 setIDPCookie 在 iam.weichai.com 域种下 SSO Cookie ← 出站免密的前提
```

### 2.2 出站（点卡片免密进入其他系统）

```
登录时已种 IAM 域 Cookie（前提）
点卡片 → #/sso-jump?target=…&name=…（仅当卡片填了 iam_target_system_id）
  → ① fetch /api/iam/sso-browser-context/ 取 iam_base_url / appId / remoteIp
  → ② 浏览器 JSONP 直连 IAM getIDPToken（自动携带 IDP Cookie）→ isValid / tokenid
  → ③ 经 /api/iam/setIDPCookie 302 把新票种回 Cookie（16 分钟窗口续期）
  → ④ 兜底：重放登录时存的旧 setCookieUrl
  → ⑤ 无论成败 800ms 后跳转目标系统（不阻塞入口）
目标系统自己调 getIDPToken 换票 → 建自己的会话 → 免密进入
```

### 2.3 三场景（IAM 文档框架）

| 场景 | 描述                                         | 状态                     |
| ---- | -------------------------------------------- | ------------------------ |
| A    | 登录页 → 后端 IDPAuthenticate → setIDPCookie | ✅ 生产在用（入站）      |
| B    | 已登录密码免密：前端 JSONP 直连 getIDPToken  | ✅ 生产在用（中转页 v3） |
| C    | apphub `index.jsp` `AppHub` 头检查           | 参考实现，DMS 未采用     |

---

## 三、技术路线定案（历经三次修正）

| 代     | 方案                                              | 结论                                          |
| ------ | ------------------------------------------------- | --------------------------------------------- |
| v0     | 静态挂载入口链接                                  | 只能打开目标系统，不能免密                    |
| v1     | 服务端代调 getIDPToken 换票（`auth/sso`）         | ❌ **实测 hasSSO=false，必被拒**              |
| v1.5   | 调 `getSSOSecurityCode` 换安全码                  | ❌ 官方文档不存在该接口，2026-09-18 移除实现  |
| v2     | 我推断「IAM 按 remoteIp 解析票据」                | ❌ **被受控实验推翻**（Test A：hasSSO=false） |
| **v3** | **浏览器直连 JSONP getIDPToken + 中转页换票续期** | ✅ **2026-09-21 实测三步全绿，定案**          |

### 核心机理（实证得出，非猜测）

1. **getIDPToken 读取「浏览器请求里的 IDP Cookie」** —— 服务端代调（requests 不带浏览器 Cookie）必被拒；浏览器直连 JSONP（自动携带 Cookie）成功。受控实验（Test A vs 浏览器直连）实锤。
2. **票据三绑定**：每次认证发新 tokenId；绑定 `remoteIp`（IP 段编码在 tokenId 里）；绑定 appId。
3. **票据寿命 16 分钟**：Cookie 值内 `created`→`expire` 差值 960 秒。DMS 改不了（IAM 侧），但中转页每次点卡片都换新票 = 窗口续期机制。
4. **跨站写 Cookie 无阻碍**：Chrome/Edge 生产实测 Set-Cookie 落地、零 SameSite 警告（与理论担忧相反）。

---

## 四、时间线

| 日期           | 事件                                                                                                                                                                                                                                                                                                                                                                                       |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 06-16          | IAM 配置统一 + 角色同步接入（224fb73）                                                                                                                                                                                                                                                                                                                                                     |
| 06-17          | RSA 登录模块上服务器                                                                                                                                                                                                                                                                                                                                                                       |
| 07-20          | 登录页优先统一身份认证 + 记住账号密码（98c7341）                                                                                                                                                                                                                                                                                                                                           |
| **08-13 前后** | **特殊字符密码事故**：含 `<>` 的密码登录失败                                                                                                                                                                                                                                                                                                                                               |
| 08-14          | SSO 免密跳转链路打通（3cd2d32，后被 9-18 修正推翻）                                                                                                                                                                                                                                                                                                                                        |
| 08-18          | 现场问题定案：`<>`→Parameters_missing；`+` `/` `&` `=` 空格→001（密码被改）                                                                                                                                                                                                                                                                                                                |
| **08-20**      | **特殊字符密码处理**：失败提示增强（9faf632）+ iam-restful-integration skill 建立（2ee7af7）                                                                                                                                                                                                                                                                                               |
| 09-17          | 版本快照（cc7d0ee）                                                                                                                                                                                                                                                                                                                                                                        |
| 09-18          | 出站 SSO 机制修正：移除 getSSOSecurityCode，定案「IDP 域 Cookie」机制                                                                                                                                                                                                                                                                                                                      |
| **09-20**      | **浏览器 Cookie 验证实验**：A1 ✅（Cookie 落地无拦截）、A2/A3 排除；**全部 4 个目标系统判 A4**；16 分钟票据寿命发现；服务器脚本重写（清锁/周报）                                                                                                                                                                                                                                           |
| **09-21**      | **v3 中转页实测**：上下文获取 ✅ → 浏览器直连 getIDPToken isValid=true ✅ → setIDPCookie 种新票 ✅；WeiLearning 端到端仍要登录（A4 定案）                                                                                                                                                                                                                                                  |
| 09-14          | SSE 未读推送 404 修复：后端路由补 `api/` 前缀（全表唯一漏加）+ Nginx 新增 `/api/sse/` 长连接 location；直连 8000/经 Nginx 双验证 404→401                                                                                                                                                                                                                                                   |
| 09-15          | 特殊字符密码受控实验：plain→Parameters_missing；openssl_des_salted→001（DES 格式被接受、口令不匹配，count=4）；确认 getIDPToken `remoteIp` 必传（缺失=Parameters_missing）                                                                                                                                                                                                                 |
| 09-24          | **浏览器 Cookie 链端到端验证**：fetch getIDPToken → isValid:true+tokenid ✅；get-token-demo 本地跑通（URL 传参版）；目标系统接入三路线定案（IAM 管理员单一对接点）；getSSOSecurityCode 生产 200 确认兜底可用                                                                                                                                                                               |
| 09-28          | OA（泛微）异构 SSO 分析：两份 OA 文档方向厘清（DMS→OA / OA→DMS）；★ **发现 OA 两套 token 互不相通**（ssoToken 无身份交换能力、ticket 后端造不出）；→ **第二轮修正**：区分「后端直达」（❌）与「**浏览器经 OA 中转**」（✅，已接 OA 的系统零改动），推翻早前「成本完全一样」的判断；定案「**新系统走 IAM，已接 OA 的存量系统走 OA 中转**」；遗留一个待实测项（`ssoapp.jsp` 能否程序化触发） |
| **10-09**      | ★ **OA 中转路线实测突破（限测试环境）**：OA 测试环境开启 Token 认证后，**①→④ 全链路跑通** —— `getToken` → 建 OA 会话 → `ssoapp.jsp` 签票 → `getTicketInfo` **换出真人身份**（`10114463` / 王占朝）。**11.5.1 挂了很久的 ★★★ 未验证项就此解决：`ssoapp.jsp` 可以程序化触发，无需人工点击**。另实测三条边界：**OA 会话是硬前提**（无会话 → `获取OA用户信息失败`，故「用户碰巧登着 OA」不可依赖）、`ssoapp.jsp` 侧不校验 appid、**`app_secret` 不参与校验 ⚠️**（IP 白名单是唯一防线）。**仍未验证：⑤ 真正免密进入目标系统 X —— 尚未试过；浏览器端跳转未开发；生产环境 Token 认证未开启**。详见 [OA单点登录方案与开发指南.md](./OA单点登录方案与开发指南.md) 第四部分 |
| **10-19**      | **OA 全量验证 + 首个真实系统 ⑤ 实证**：注册表 81 条 + 自建 LOVOL-DMS 全量 ③④ **82/82 通过**（工具 `oa_multi_app_test.py --all`）；发现 **appId 大小写敏感**（`A5CAC9A0` ✅ / `a5cac9a0` -5）；自建凭据写入测试建模表并被认可；**生产最小探测 6 请求**：注册表=生产镜像（抽样 3/3 `getAccessToken` 200，含 DMS 自身 `A5CAC9A0`）、生产 Token 认证已开启但应用未注册；**用户在生产 OA 点击 PMS 免密登录成功**（LOVOL_PMS `ed4763ed`，链型：OA 出票→收票端点→内部 CAS→落地，用友 diwork 底座）—— **⑤ 首个真实系统实证** |
| **10-21**      | **测试环境 ⑤ 继续点亮 + iframe 实测被拦**：PMS UAT（pmsuat.lovol.com）收测试 OA 票**登录成功**（ST 后缀 -test）→「**测试 OA ↔ 各系统 UAT 各自闭合**」定案；访客系统（`e008bf52`）票达系统但「账号没有注册」—— **机制通、账号库不通**首个实证；测试账号定妆 **zhuyongning**（表单+Token 双可用、workNo=11007506；王占朝 workNo 空 → **workNo 是账号档案差异非全局规则**）；getToken/checkToken 全套程序化验证（用前 true / 用后 false）；**iframe 测试：`X-Frame-Options: sameorigin` 被拦 → 前端默认改方案一（顶层可见跳转），方案二/三需 OA 放开 framing** |
| 09-24          | 服务器 IAM 配置/代码/进程三层铁证（新目录 + 生产 URL + 单 uvicorn）；特殊字符提示缺口补齐（auth/login 后端 + 前端预检，待部署）；db_backup.sh v2 修复（17 天空窗）；clear_stale_message_unread.sh 重建（9-07 方案从未部署）                                                                                                                                                                |

---

## 五、成功记录 ✅

| #   | 内容                                     | 证据                                                                                                   |
| --- | ---------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| 1   | 入站登录链 Postman 全绿                  | auth/login → 2000 + tokenId + setCookieUrl；token-login 同理                                           |
| 2   | **跨站 JSONP 种 Cookie 生产成功**        | Set-Cookie 落地、`iam.weichai.com` 域出现 iamTokenId、Console 零拒绝警告                               |
| 3   | **种下的票被 IAM 认可**                  | 无痕登录 DMS 后新窗口打开登录页 → 自动登录                                                             |
| 4   | **v3 中转页三步全绿**（9-21）            | 上下文 app=LovolDMS ✅ / getIDPToken isValid=true ✅ / setIDPCookie ✅                                 |
| 5   | 16 分钟窗口续期                          | 中转页每次点卡片先换新票再跳转（机制已在 v3 内）                                                       |
| 6   | 服务器运行态三层铁证（9-24）             | Nginx 全量 → 127.0.0.1:8000；唯一 uvicorn cwd=/opt/dms/backend；无 PYTHONPATH；4 条 IAM URL 全生产域名 |
| 7   | 编码链路合规                             | tokenId 两处 urlencode；密码由 requests 自动 form 编码；Django/requests/IAM 三方自动解码，无双重编码   |
| 8   | **浏览器侧 Cookie 链端到端验证（9-24）** | fetch getIDPToken?appId=LovolDMS&remoteIp=<本机IP> → `isValid:true + tokenid`                          |
| 9   | apphub 中转生产可用（9-24）              | getSSOSecurityCode POST → 200                                                                          |
| 10  | get-token-demo 本地跑通（9-24）          | npm run dev → 5173 端口，URL 传参 appId/remoteIp                                                       |

---

## 六、失败记录 ❌（含根因与教训）

| #   | 失败                                                                        | 根因                                                                                                            | 处理/教训                                                                                                                                                                        |
| --- | --------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | **全部 4 个目标系统免密失败**（WeiLearning / ITSM / 法务 / OA，含无痕重测） | A4：目标系统未在潍柴 IAM 注册 appId 或未实现 getIDPToken 换票                                                   | DMS 无可改之处；走信息化 Q4                                                                                                                                                      |
| 2   | `auth/sso` 返回 hasSSO=false                                                | 服务端代调 getIDPToken 不带浏览器 Cookie，必被拒                                                                | **教训：getIDPToken 必须浏览器直连**                                                                                                                                             |
| 3   | 「OA 直接进入」一度误判成功                                                 | 浏览器残留 OA 自己域的会话                                                                                      | **教训：端到端结论必须无痕窗口重测**                                                                                                                                             |
| 4   | 我的推断「IAM 按 remoteIp 解析票据」                                        | 被受控实验 Test A（hasSSO=false）推翻                                                                           | 教训：以受控实验为准，不以单次现象推理                                                                                                                                           |
| 5   | login_exchange 返回 4000「工号 11016165 无匹配用户」                        | 本地 first_name 缺工号数据（数据问题非代码 bug）                                                                | 待办：UPDATE first_name 补数据                                                                                                                                                   |
| 6   | `/api/iam/auth/IDPAuthenticate` 404                                         | 路径歧义：8 个代理在 `/api/iam/`，仅 5 个 auth-\* 路由带 `auth/` 前缀                                           | 已澄清（urls.py 为准）                                                                                                                                                           |
| 7   | sso-browser-context 浏览器直接打开 500                                      | DRF 模板渲染缺 csrf_token（仅浏览器直开触发，fetch 正常）                                                       | 待办一行修：`renderer_classes=[JSONRenderer]`                                                                                                                                    |
| 8   | **特殊字符密码登录失败（8-13 事故）**                                       | **IAM 认证接口解码缺陷**：`<>`→Parameters_missing；`+` `/` `&` `=` 空格→密码被改返回 001。官网能登、REST 不能登 | 8-20 加失败提示；**9-24 发现缺口**：主登录入口 auth/login 与前端无提示，已补（待部署）                                                                                           |
| 9   | 服务器 db_backup.sh 静默失败 17 天（9-07~9-24 零自动备份）                  | 8-20 旧脚本依赖 docker，docker 已卸载；报错只进 root 邮件                                                       | 9-24 v2 重写（mysqldump 直连 + 失败检测 + 14 天保留）                                                                                                                            |
| 10  | clear_stale_message_unread.sh「9-07 已建立」是假记录                        | 当时只写了方案从未部署（服务器无脚本、cron 无条目）                                                             | 9-24 重建并补 cron（3:35）                                                                                                                                                       |
| 11  | DES 加密密码 → 001（9-15 受控实验）                                         | 密文格式被 IAM 接受，但文档示例口令 `PassB01II71` 与生产不匹配                                                  | 待 IAM 管理员提供 DES 口令/SM4 密钥；⚠️ 001 消耗剩余尝试次数（count=4），勿连续刷                                                                                                |
| 12  | getIDPToken 不带 remoteIp → Parameters_missing（9-15）                      | `remoteIp` 是必传参数（v1.1 §3.6.5），非链路故障                                                                | 教训：先对照官方文档参数表，再判故障                                                                                                                                             |
| 13  | 「后端进 OA 拿 token 再进其他系统」设想（9-28）                             | 见第 11.2/11.4 节：后端能拿的 ssoToken **无身份交换接口**；能换身份的 ticket 后端造不出                         | 教训一：**SSO 不是"有了 A 的会话就能进 B"**。教训二（同日自我修正）：**"后端不行"≠"整条路不行"** —— 换成「浏览器经 OA 中转」就成立，我最初把两者混为一谈，险些否掉一条零改动捷径 |

---

## 七、代码变更清单

### 前端

| 文件                                           | 变更                                                                                                                                |
| ---------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `web/src/views/sso/ssoJump/index.vue`          | v3 中转页：JSONP 直连 getIDPToken → setIDPCookie 种新票 → 兜底旧票 → 800ms 跳转；`&hold=1` 调试驻留                                 |
| `web/src/router/route.ts`                      | `/sso-jump` 静态路由（meta: SSO跳转中）                                                                                             |
| `web/src/views/system/home/index.vue`          | `ssoAppHref`：卡片填了 `iam_target_system_id` 才走中转页                                                                            |
| `web/src/views/sso_apps/crud.tsx`              | 「IAM目标系统ID」表单字段（非空=启用中转，留空=直开）                                                                               |
| `web/src/views/system/login/component/iam.vue` | 登录/token-login 保存 `iamSetCookieUrl` 到 Session + 调 `setIAMCookie`；**9-24 补**：特殊字符密码登录前预检（ElMessageBox，不拦截） |

### 后端

| 文件                                      | 变更                                                                                                                                                                        |
| ----------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `backend/iam_integration/urls.py`         | 8 个票据代理在 `/api/iam/`；5 个 auth-\* 在 `/api/iam/auth/`；`sso-browser-context/`、`login_exchange/` 等                                                                  |
| `backend/iam_integration/views.py`        | 8 代理（AllowAny、无认证）；`IamSsoBrowserContextView`（返回 iam_base_url/app_id/remote_ip）；`SetIDPCookieRedirectView`（302 到 IAM）；`_password_has_risky_chars`（8-20） |
| `backend/iam_integration/auth_views.py`   | `IAMLoginView`（明文 plain、6 开头工号拦截、特殊字符提示 **9-24 补**）；`IAMSSOView`（服务端 getIDPToken，恒 hasSSO=false，仅作探测）；`IAMTokenLoginView`                  |
| `backend/iam_integration/auth_service.py` | 登录认证路径；`get_set_cookie_url()`（quote_plus）；明文直传（注释：SM4 切勿开启）                                                                                          |
| `backend/iam_integration/iam_client.py`   | 代理路径：`idp_authenticate`、`build_set_idp_cookie_url()`（quote_via=quote，`/` 不编但实测无害）；`prepare_idp_authenticate_password`（plain）                             |
| `backend/iam_integration/config.py`       | IAM_HOST/APP_ID/AUTH_PATHS/错误码映射                                                                                                                                       |

### 服务器文件（不在 git）

| 文件                                                                                    | 状态                                                                      |
| --------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| `/opt/dms/backend/conf/env.py`（≥126 行）                                               | **唯一完整配置真值**（IAM 生产默认值被就地改过；本地两份是残缺/脱敏副本） |
| `/opt/clear_login_locks.sh`、`/opt/weekly_login_report.sh`、`/opt/iam_weekly_report.py` | 9-20 重写（Django ORM 版），运行正常                                      |
| `/opt/db_backup.sh`                                                                     | 9-24 v2 重写（去 docker），已验证                                         |
| `/opt/clear_stale_message_unread.sh`                                                    | 9-24 重建，cron 3:35                                                      |

---

## 八、责任边界（谁还能做什么）

| 方                | 职责                                                                                                                                                     | 现状                  |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------- |
| **DMS（本系统）** | 种 IAM 域 Cookie；中转页换票续期；不拼接票据到目标地址                                                                                                   | ✅ 100% 完成          |
| **目标系统**      | ① 在潍柴 IAM 注册自己的 appId（接口逐条放行）② 自己实现 getIDPToken 换票 + 建会话                                                                        | ❌ 4 个已测系统全缺   |
| **IAM/信息化**    | 票据寿命、appId 注册授权、提供各系统「统一认证跳转入口地址」（apphub 模式可零代码救卡片）；**新增三问：已注册应用清单、应用中心 URL、DES 口令/SM4 密钥** | 待沟通 Q1–Q5 + 新三问 |
| 浏览器            | SameSite 跨站种 Cookie                                                                                                                                   | ✅ 实测无阻碍         |

---

## 九、目标系统接入三路线（2026-09-24 定案）

**协调模式转变：不逐个找外包厂商，唯一对接点是 IAM 管理员。**

| 路线                  | 做法                                                               | 厂商工作量 | 适用                   |
| --------------------- | ------------------------------------------------------------------ | ---------- | ---------------------- |
| ① apphub 标准协议     | IAM 管理员在应用中心后台配置 CAS/OIDC/SAML                         | **零开发** | 支持标准协议的成熟系统 |
| ② 门户代劳 + 验票接口 | 门户 JSONP 拿票 → 带 tokenid 跳转；厂商按模板加 ~50 行后端验票接口 | 半天       | 自研系统（最推荐）     |
| ③ 照 demo 自研        | 发 get-token-demo 给厂商，登录页自己实现 getIDPToken               | 1-2 天     | 厂商坚持自持时         |

### 9.1 落地步骤

1. 找 IAM 管理员拉「已注册应用清单」（IAM 后台可导出，无需知道各系统是谁开发的）
2. 已注册 → IAM 管理员确认 SSO 入口配置 → 门户卡片指过去
3. 未注册 → 清单提给 IAM 管理员走接入流程
4. 治理：推动「新系统上线验收必须含 IAM 接入」进验收标准，此后外包交付自带 SSO 能力

### 9.2 get-token-demo 本地运行（已跑通）

- 位置：`docs/统一身份认证restful集成文档/get-token-demo/`（已改为 URL 传参：appId 默认 LovolDMS、remoteIp 从 query 取）
- 启动：`cd get-token-demo && npm install && npm run dev`
- 验证：`http://localhost:5173/?appId=LovolDMS&remoteIp=<本机IP>`（**必须与登录过门户的同一浏览器**，凭 IAM 域 Cookie）
- 页面显示 `isValid:true + tokenid` 即成功；这是发给路线③厂商的官方参考实现

### 9.3 测试方案（待执行）

| #   | 测试                                                           | 前置条件     | 风险/注意                                                                                |
| --- | -------------------------------------------------------------- | ------------ | ---------------------------------------------------------------------------------------- |
| T1  | SM4 模式 IDPAuthenticate（用 BIM 同步密钥 `K7M2XQ9FVT3BGL6R`） | 无           | ⚠️ 账号剩余尝试次数仅 4（count=4），最多测 1-2 次                                        |
| T2  | DES 模式（IAM 管理员提供正确口令后）                           | 等 IAM 答复  | 改 `IAM_IDP_PASSWORD_MODE` + `IAM_RESTFUL_DES_PASSPHRASE` 后全站生效，先受控实验再切配置 |
| T3  | 首个目标系统端到端（路线①或②任一系统就位后）                   | 目标系统配合 | **必须无痕窗口重测**（教训：残留目标系统自身会话会误判成功）                             |

### 9.4 特殊字符密码受控实验命令（2026-09-15 已执行，服务器上无损运行）

```bash
cd /opt/dms/backend
/opt/dms/venv/bin/python - <<'PY'
import django, os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "application.settings")
django.setup()
from django.conf import settings as s
from iam_integration.iam_client import idp_authenticate

user = "换成测试账号"
pwd  = "换成该账号真实密码（含 > 或 #~ 之类）"
ip   = "10.4.1.161"   # 单次认证任意IP即可

for mode in ("plain", "openssl_des_salted"):
    s.IAM_IDP_PASSWORD_MODE = mode
    try:
        data = idp_authenticate(user, pwd, ip)
        print(f"[{mode}] OK  tokenId={str(data.get('tokenId'))[:16]}...")
    except Exception as e:
        print(f"[{mode}] FAIL  {e}")
PY
```

- 不改生产配置、不动服务，直接复用部署代码的函数级测试
- 已知结果：plain→Parameters_missing（IAM 拒明文 `<>`）；openssl_des_salted→001（DES 格式被接受、口令不匹配）
- ⚠️ 每次 001 消耗账号剩余尝试次数（响应 count 字段），同一账号最多再测 1-2 次，或换测试账号

---

## 十、待办清单

| #   | 事项                                                                                                                                                                                                                                                                 | 优先级                 |
| --- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------- |
| 1   | **找 IAM 管理员三连问**：① 已注册应用清单 + 应用中心 URL；② LovolDMS 的 DES 口令/SM4 密钥；③ 原 Q1–Q5（票据 16min→8h、各系统统一认证跳转入口地址）                                                                                                                   | ★★★ 阻塞项             |
| 2   | **找 OA 管理员索取**：① 已接入系统清单 + 各系统对接方式（11.7，加速分流、解决「不知道谁开发的」）；② ~~测试环境地址 + 测试 appid~~ ✅ **已获取**（`10.3.61.223:8080` / `a8c03241-…`）；③ **各系统的 getticket 地址** —— ⏳ **已拿到 1 个**：LOVOL_PMS `ed4763ed` → `https://tpms.lovol.com/c-plm-sdwf-xtjc/sync/oa/auth`（生产）/ pmsuat 同路径（测试 UAT）；**其余 80 个仍缺**（逐个按 appid 点名要，或 F12 抓响应体）；④ ~~DMS↔OA 互通的 appid/appSecret/IP 白名单~~ ✅ 测试环境已跑通（生产仍待办）；⑤ **生产 Token 应用注册**（appid+IP 白名单+账号映射规则 —— 生产 Token 认证已开启，仅缺注册）；⑥ **放开 X-Frame-Options / CSP frame-ancestors 加白 DMS 域名**（iframe 方案复活用，可选） | ★★★ 阻塞项             |
| 3   | 目标系统按三路线分流接入（第九节）；首个系统就位后执行 T3 端到端测试                                                                                                                                                                                                 | ★★★                    |
| 4   | 部署 9-24 改动：前端（特殊字符预检）需 `npm run build`；后端（auth/login 提示）打 tar（**排除 backend/conf**）                                                                                                                                                       | ★★                     |
| 5   | SSE 异步化改造（sync view + sleep(1) 占线程；uvicorn 8 workers ≈ 320 并发 SSE 上限，用户量上来前完成）                                                                                                                                                               | ★★                     |
| 6   | iam_role_integration 两表迁移补跑（`dvadmin_iam_role_mapping` / `dvadmin_iam_role_sync_log`，当前每次 IAM 登录角色同步必失败）+ `/idp/restful/getUserRoles` 404 与 IAM 管理员确认正确接口                                                                            | ★★                     |
| 7   | **★ OA 中转路线**：~~第一步 验证 `ssoapp.jsp` 程序化触发~~ ✅（2026-10-09）；~~第二步 T2 实测「⑤ 免密进入 X」~~ ✅ **基本完成（2026-10-19/21：PMS 生产+UAT 真实登录成功、访客系统账号层失败）** —— 其余系统 ⑤ 按「点亮法」逐个补；**第三步（当前）** DMS↔OA 双边互通实现（11.6）：路线 A「DMS→OA 免密卡片」（前端默认**方案一可见跳转**，iframe 被拦）+ 路线 B「OA→DMS `/getticket` 端点」（`A5CAC9A0` 生产凭据已就绪） | ★★★ 第三步 |
| 8   | 本地工号数据修复：`UPDATE system_users SET first_name='11016165' WHERE username='wangbaijing'`（login_exchange 依赖）                                                                                                                                                | ★                      |
| 9   | sso-browser-context 加 `renderer_classes=[JSONRenderer]`（浏览器直开不再 500）                                                                                                                                                                                       | ★ 一行                 |
| 10  | `iam_target_system_id` help_text 迁移（需 makemigrations，刻意缓做）                                                                                                                                                                                                 | ☆                      |
| 11  | 顶层跳转改造（浏览器真实建立 IAM 会话，根治 16 分钟窗口）——待 Q1–Q3 答复后评估                                                                                                                                                                                       | ☆                      |
| 12  | git 提交本次会话改动（SSO 缺口补齐 + OA 分析 + skill 更新 + 本文档）                                                                                                                                                                                                 | ★                      |

---

## 十一、OA（泛微 e-cology9）异构 SSO 分析与决策边界（2026-09-28）

> 来源：`docs/OA跳转异构功能.md`、`docs/统一身份认证restful集成文档/泛微OA_Token认证功能介绍(异构跳转OA).md`
> 背景：OA 已接入公司大量系统，探讨「DMS 借道 OA 实现跨系统 SSO」的可行性
> **结论（2026-09-28 定稿；2026-10-09 在 OA 测试环境实测确认）**：**后端拿票直达 → 不可行**；**浏览器经 OA 中转 → 可行，且对已接 OA 的存量系统是零改动捷径**。定案「新系统走 IAM，已接 OA 的存量系统走 OA 中转」。
>
> ✅ **2026-10-09（限测试环境）**：①→④ 全链路已跑通，11.5.1 未验证项已解决。
> ✅ **2026-10-19/21**：⑤ 已获真实系统实证（PMS 生产 + PMS UAT 登录成功；访客系统机制通、账号层失败）；注册表=生产镜像；iframe 被 `X-Frame-Options` 拦截 → 前端默认方案一。
> ❌ **仍未验证**：其余 ~79 个系统的 ⑤（缺 getticket 地址）、浏览器端跳转（未开发）、生产环境方向一（Token 应用未注册）。**不得把测试结论当生产结论。**

### 11.1 两份 OA 文档是两个相反方向

| 文档                     | 方向         | 发起方       | 机制                                  |
| ------------------------ | ------------ | ------------ | ------------------------------------- |
| 泛微OA_Token认证功能介绍 | **DMS → OA** | DMS 后端取票 | `getToken` 拿 ssoToken → 拼 URL 跳 OA |
| OA跳转异构功能           | **OA → DMS** | OA 用户点击  | OA 发 ticket → DMS 换用户信息         |

### 11.2 ★ 决定性发现：OA 两套 token 互不相通

| 维度       | `getToken`（文档1）                                     | `ssoapp.jsp`（文档2）                                   |
| ---------- | ------------------------------------------------------- | ------------------------------------------------------- |
| 产出       | `ssoToken`                                              | `ticket`                                                |
| 谁能获取   | **DMS 后端**（IP 白名单，必须后端）                     | **仅 OA 在用户点击时生成**，后端造不出                  |
| 能否换身份 | ❌ `checkToken` 只返回 `true/false`，**不返回用户是谁** | ✅ `getTicketInfo` 返回 userName/realName/workNo/avatar |
| 实际用途   | 登录 **OA 自己**                                        | 异构系统建**自己的**本地会话                            |

**结论**：后端能拿到的 `ssoToken` **没有任何身份交换能力**；能换出身份的 `ticket` **后端无法自行生成**。所以「后端进 OA 拿 token → 去其他系统用」在协议层面就不成立。

### 11.3 更根本的原因：SSO 信任是点到点的，不可传递

```
DMS 信任 IAM    → IAM 能把人送进 DMS   ✅
X 系统 信任 IAM → IAM 能把人送进 X     ✅
DMS 信任 OA     → OA 能把人送进 DMS    ✅
但：DMS 持有 IAM/OA 凭证  ⇏  X 系统认这个凭证   ❌
```

每个系统必须**独立与 IdP 建立信任关系**（X 要在 OA/IAM 注册自己的 appId，并自己实现「收到 ticket → 调 IdP 验证」这段代码）。X 不写这段代码，OA/IAM 发什么它都不认。**这份对接工作无法由 DMS 代劳。**

### 11.4 ★ 关键区分：后端直达（❌）vs 浏览器中转（✅）

**「借道 OA」有两种做法，结论完全相反，必须分清：**

**做法一：后端拿 OA 票据直接去登录 X —— ❌ 堵死**

```
DMS 后端 → getToken → ssoToken
              ↓
      后端拿 ssoToken 直接调 X      ← ❌ X 不认识 ssoToken
              ↓
      后端想自己造一个 ticket       ← ❌ ticket 只能由 OA 依据「浏览器会话」生成
```

`ssoToken` 校验接口只回 `true/false`，**不告知用户身份**；能换出身份的 `ticket`，后端无法凭空生成。

**做法二：浏览器经 OA 中转 —— ✅ 可行（前提见 11.5）**

```
用户点 DMS 卡片「去 X 系统」
  ├─ ① DMS 后端调 OA getToken?appid=&loginid= → ssoToken   [IP白名单，必须后端]
  ├─ ② 浏览器跳 OA /wui/index.html?ssoToken=XXX#/main
  │       → 浏览器建立 OA 会话                          ← 关键：OA 认人了
  ├─ ③ 浏览器跳 OA /weaverjn/sso/ssoapp.jsp?appid=X&url=https://X/getticket
  │       → OA 依据会话生成 ticket → 302 跳转到 X
  └─ ④ X 收到 ticket → 调 OA getTicketInfo 换身份 → 建自己的会话 → 免密进入 ✅
```

**实质**：不是「后端拿票去换」，而是**让用户的浏览器真的走进 OA**，由 OA 认人后自己发 ticket。全程用户免密，中间闪过一下 OA。

### 11.5 ★ 成本对比：取决于 X 是否已接 OA（修正早前「完全一样」的判断）

| 情况              | 走 IAM                  | 走 OA 中转              | 结论                      |
| ----------------- | ----------------------- | ----------------------- | ------------------------- |
| X **还没接** OA   | 注册 appId + 写换票接口 | 得先接 OA，同样要写接口 | **一样，不如直接走 IAM**  |
| X **已经接了** OA | 要新写一套 IAM 接口     | **X 一行代码都不用改**  | **走 OA 中转，零成本** ✅ |

第二行是关键：X 已接 OA 意味着它**早已实现** `/getticket` + `getTicketInfo`，DMS 经 OA 中转过去，**X 零改动、不需联系任何厂商**——正好绕开「不知道新系统谁开发的、外包一堆」的难题。

**修正说明**：早前记为「借道 OA 严格劣于直走 IAM，工作量完全一样」，该判断仅对**未接 OA 的系统**成立，对**已接 OA 的存量系统**不成立。定位修正为：**新系统走 IAM（统一身份源）；已接 OA 的存量系统走 OA 中转是捷径。**

**代价（若采用）**：

| 方面   | 说明                                                |
| ------ | --------------------------------------------------- |
| 收益   | OA 已接入的系统**全部**可免密，零厂商配合           |
| 依赖   | OA 成为 DMS 硬依赖，OA 故障则链路断                 |
| 身份源 | OA 账号（**非工号**），与 IAM 路线账号体系不一致 —— ✅ **2026-10-09 实测证实**：`getTicketInfo` 返回 `userName="10114463"` 而 **`workNo=""` 为空**，映射规则确认是 OA 账号而非工号 |
| 体验   | DMS → OA → X 两跳。⚠️ **不能假设「用户本来就有 OA 会话」** —— 实测证实**会话是硬前提**（无会话 → `获取OA用户信息失败`）。必须走**模式 A** 主动建会话，该假设已推翻 |
| 迁移   | X 日后迁 IAM 时此段需重做                           |

### 11.5.1 ✅ 该未验证项已解决（2026-10-09，测试环境）

> **结论：`ssoapp.jsp` 可以程序化触发，无需人工点击。** 整条路线的最大不确定性已排除。

文档原文「**OA 中用户点击该地址后**」曾让人担心必须人手点击。**2026-10-09 在 OA 测试环境（`10.3.61.223:8080`）实测：带 OA 会话直接 GET 即可出票。**

实测链路 ①→④ 全部通过：

| 步骤     | 内容                                                    | 结果                                        |
| -------- | ------------------------------------------------------- | ------------------------------------------- |
| ①        | `getToken` 取 ssoToken                                  | ✅ 128 位 token                             |
| ②        | 浏览器带 ssoToken 访问 → 建立 OA 会话                   | ✅ 拿到 `loginidweaver` 会话 cookie         |
| ③        | `ssoapp.jsp` 签出 ticket                                | ✅ 无需点击                                 |
| ④        | `getAccessToken` + `getTicketInfo` → **真人身份**       | ✅ `{userName:"10114463", realName:"王占朝"}` |

**同时实测证伪/证实的三件事**：

- **OA 会话是硬前提** —— 无会话 GET → `获取OA用户信息失败`。**「用户碰巧登着 OA」不可依赖**，必须走模式 A 主动建会话
- **`ssoapp.jsp` 侧不校验 appid** —— `appid=00000000` 照样出票，appid 仅透传
- **`app_secret` 不参与校验** ⚠️ —— 不带/传错/传对结果一样，**IP 白名单是唯一防线**

**仍未验证**：⑤ 用户真正免密进入目标系统 X（**尚未试过**）、浏览器端跳转、**生产环境（Token 认证未开启）**。

> 📄 **完整实测记录、未验证项清单、开发指南见 [OA单点登录方案与开发指南.md](./OA单点登录方案与开发指南.md) 第四部分。**
>
> ⚠️ **以上全部限于 OA 测试环境**，不得外推为生产结论。

**现在唯一的对外依赖**：某个已接入系统的 **appid + getticket 地址**（已知测试环境 `d36460ec` 为 `lovol-WMS`）。

**测试工具**：`docs/统一身份认证restful集成文档/OA接口测试.postman_collection.json`（13 个请求 / 5 组，④-1/②-1/⑤-1 的 test 脚本会自动串起链路）。

### 11.5.2 反直觉利好

X 既然已接 OA，就证明**它有 SSO 对接能力**。推动它接 IAM 时，同构代码已写过一遍，改造阻力远小于从零开始。

### 11.6 OA 接口速查（备查）

**DMS → OA（文档 1）**

- 获取 token：`GET/POST {OA}/ssologin/getToken?appid=&loginid=` → `ssoToken`
- 校验 token：`GET/POST {OA}/ssologin/checkToken?token=` → `true/false`
- 跳转 OA：`{OA}/wui/index.html?ssoToken=XXX#/main`
- 前置：OA 端开启 Token 认证（【集成中心】-【统一认证中心】-【认证服务管理】-【Token认证】）+ 注册 Token 应用（appid、IP 白名单、账号映射规则、生效规则）

**OA → DMS（文档 2）**

- 获取凭证：`POST {OA}/getAccessToken` `{appId, appSecret}` → `accessToken`
- 换取身份：`POST {OA}/getTicketInfo` `{accessToken, ticket}` → `userName/realName/workNo/avatar`
- 前置：OA 配置单点地址 `{OA}/weaverjn/sso/ssoapp.jsp?appid=&url=https://dms域名/getticket`
- DMS 侧需新增 `/getticket` 接收端点（约 80~120 行，可复用 `match_local_user_for_iam_emp_mail_attrs` 的本地用户匹配）

### 11.7 OA 集成清单的真正价值：既是情报，也是通道

向 OA 管理员索取「**OA 已接入系统清单 + 各系统对接方式**」，**两种用法**：

- **当情报** —— 加速 **IAM 路线**（第九节）分流：
- **当通道** —— 清单上的系统**已实现 `/getticket`**，经 11.4 做法二中转即可免密，**零厂商配合**（✅ 前提已于 2026-10-09 验证通过，见 11.5.1）

以下为「当情报」的用途拆解：

| 从清单获取                             | 用途                                              |
| -------------------------------------- | ------------------------------------------------- |
| 哪些系统有 SSO 能力                    | 排除完全无认证对接的系统，缩短分流工作            |
| 各系统协议（CAS/OIDC/SAML/私有 token） | 对应第九节路线 ① / ② / ③                          |
| 厂商 / 负责人                          | 解决「不知道新系统是谁开发的」——OA 管理员处有台账 |
| 账号映射规则（用户名/工号/邮箱）       | 提前确定匹配字段，避免像 IAM 那样反复试           |

### 11.8 踩坑清单

1. **ssoToken 必须拼在 `#` 之前** —— E9 是单页应用：`...index.html?ssoToken=XXX#/main` ✅；`...index.html#/main?ssoToken=XXX` ❌ 失效
2. **必须在 DMS 后端取 token** —— OA 有 IP 白名单；有 nginx 则需登记 **nginx 出口 IP**（非调用服务器 IP）
3. **ssoToken 默认「仅一次有效」** —— 每次点卡片都要现取，不可缓存复用（可配 1~1800 秒内有效，最大 30 分钟）
4. **文档 2 的 `10.3.61.223:8080` + `d36460ec/ddb6826d56ed` 是测试环境凭据** —— 勿用于生产，生产 appId/appSecret 需向 OA 管理员申请
5. **appSecret 只写服务器 `conf/env.py`** —— 不进 git、不进部署包（沿用现有密钥管理规矩）
6. **禁止「后端拿 OA 票据直接去登录 X」** —— 见 11.2 / 11.4 做法一，协议层面不成立（`ssoToken` 无身份交换、`ticket` 后端造不出）
7. **但「浏览器经 OA 中转」是另一回事** —— 见 11.4 做法二，可行；勿因第 6 条把整条路一起否掉
8. **别在 OA 会话已存在时重复走第 ② 步** —— 用户往往本来就有 OA 会话，可直接跳 ③

---

## 十二、附录：编码与特殊字符速查

### 12.1 tokenId 必须 urlencode（IAM §3.5.5 硬要求）

- 登录链：`auth_service.get_set_cookie_url()` → `urlencode(params)`（quote_plus，与文档示例完全一致 ✅）
- 中转页链：`iam_client.build_set_idp_cookie_url()` → `quote_via=quote`（`/` 不编，实测无害；待统一）
- 前端 `ssoJump` 先 `encodeURIComponent(tokenid)`，Django `query_params` 自动解码，再 urlencode —— **每跳只编一次，无双重编码**

### 12.2 URL 参数值编码唯一正解

- JS：`encodeURIComponent`（`encodeURI`/`escape` 都有漏字符；`+` 不编会被解成空格，`#` 不编会截断参数）
- Python：`quote(v, safe='')` 或 `urlencode(d)`；⚠️ 默认 `quote(v)` 的 `safe='/'` 会漏 `/`

### 12.3 密码特殊字符

- **DMS 传输层已合规**：`requests.post(data=dict)` 自动 form 编码，`<` `>` `+` `&` `=` 空格中文都能正确送达
- **真正的坑在 IAM 侧**：`<>` → Parameters_missing；`+` `/` `&` `=` 空格 → 001（解码不标准改密码）
- 排查法：IAM 官网能登而 DMS 不能 = IAM 认证接口解码问题；官网也不能 = 密码本身错
- ⚠️ **禁止**手动给密码再加一层编码（双重编码更难查）
