# 05 · OpenAPI 认证、消息推送与集成扩展（weaver-e9-dev 专题分析）

> 2026-11-03 建立。来源：用户技能 `weaver-e9-dev`（[GitHub](https://github.com/silent-reader-cn/weaver-e9-dev)，MIT 打包、内容版权归泛微）`references/auth/`（2 篇）+ `references/04_integration/`（4 篇）六篇通读整理。
>
> 与本知识库 01~04 的分工：01~04 是「官方路线 + 来源清单」，本篇是「字段级实操参数与避坑」；与技能 `weaver-oa-sso` 的分工：技能管**浏览器免密链路**（ssoToken/ticket 实测），本篇管**服务器对服务器链路**（OpenAPI token）。

## 一、OpenAPI 认证三步（服务器 → OA 调任何 REST 接口的钥匙）

### 1.1 三步握手

| 步骤 | 接口 | 上送 | 换回 | 频率 |
|---|---|---|---|---|
| ① regist | `POST /api/ec/dev/auth/regist` | appid + cpk（我方客户端公钥，双向校验用） | `spk`（OA 系统公钥）+ `secret`（私钥） | **一生一次** |
| ② applytoken | `POST /api/ec/dev/auth/applytoken` | header：appid + `secret`=RSA(spk, secret) + time=3600（秒） | 动态 `token` | token 过期即重取 |
| ③ 业务调用 | `GET/POST /api/<业务接口>` | header：appid + token + **`userid`=RSA(spk, 操作人工号/用户ID)** | 业务数据 | 每次 |

- 算法固定：`RSA/ECB/PKCS1Padding + Base64`。
- **`userid` 必传且是密文**：OA 用它模拟「当前用户会话上下文」——待办、权限资源、流程可见性全靠它定位视角，不是摆设。
- 集群部署 token 默认存 Redis（节点不共享时查 Redis 或改数据库存储）。

### 1.2 五条避坑红线

| 红线 | 机理 | 对策 |
|---|---|---|
| **Cookie 串号** | OA 发现 `JSESSIONID` 就复用旧 Session，**忽略 header 里的新 userid** → 拉到的待办全是上一个人的 | HTTP 客户端彻底禁 Cookie（hutool `disableCookie()` / Python requests 不复用 Session） |
| **regist 重刷密钥** | regist 每次都重新生成密钥对，旧 `secret` 密文全废（报「解密失败！」） | regist 只调一次，spk/secret 固化；DMS 规矩：只进 `backend/conf/env.py`，不进 git/文档/聊天 |
| jar 冲突 | 北森 SDK / bcprov「unsigned entries」→ OA 侧 500 | OA 侧换 jar（管理员配合项） |
| 集群 token 丢失 | 多节点不共享 Redis 时换节点即失效 | 确认 Redis 共享或改数据库存储 |
| 老 KB Session bug | KB900210208 之前 `session.invalidate()` 误杀会话 | 升 KB（测试 OA 为 E9 9.00.2504.01，无此问题） |

### 1.3 服务端三件套配置（需 OA 管理员配合）

1. **插 appid**：`INSERT INTO ECOLOGY_BIZ_EC(ID, APPID, NAME) VALUES(...)` + COMMIT + 清缓存（`/commcache/cacheMonitor.jsp` 重启加载配置）——OpenAPI 与消息推送共用此 appid；
2. **IP 白名单**：`weaver_rest_token.properties` 的 `allowIp`（生产必配，只放 DMS 出口 IP）；
3. **免登录白名单**：`weaver_session_filter.properties` 的 `unchecksessionurl`（按需）。

### 1.4 ⚠️ 三套票辨析（OA 侧有三个"token"，互不通用）

| 票 | 签发接口 | 用途 | 谁持有 | DMS 现状 |
|---|---|---|---|---|
| ssoToken | `ssologin/getToken` | 浏览器免密**进入 OA 页面** | 用户浏览器 | ✅ 测试环境已通（生产 Token 认证未开） |
| ticket | `ssoapp.jsp` 出站 | OA 跳**异构系统**时携带，异构后台 `getTicketInfo` 验票 | 用户浏览器 | ✅ mock 通过，缺真实验票地址 |
| OpenAPI token | `api/ec/dev/auth/applytoken` | 服务器**调 OA REST 接口取数据** | DMS 后端 | ❌ 未开始（本篇即图纸） |

边界铁律不变：A 的票 A 用、C 的票 C 用；浏览器带票跳转，后台 httpclient 不代做 `setIDPCookie` 类操作。

## 二、消息推送：第三方 → OA 消息中心（KB1912+）

DMS 可**反向**把通知推进 OA 消息中心，用户在 OA 内看到、点击 `linkUrl` 回跳 DMS。

### 2.1 三个 HTTP 接口（均走 OpenAPI 认证，header 加 `skipsession=1`）

| 接口 | 作用 |
|---|---|
| `POST /api/ec/dev/message/sendCustomMessageSingle` | 发消息 |
| `POST /api/ec/dev/message/alterCustomMessageSingle` | 改业务状态（待办→已办） |
| `POST /api/ec/dev/message/deleteCustomMessageSingle` | 删消息 |

### 2.2 参数设计（可直接借鉴的四个设计点）

| 参数 | 说明 | B 可借之处 |
|---|---|---|
| `code` | 消息来源标识：OA 后台先注册「消息来源」得 code，再建「消息类型」配接收 | **分类注册**：B 推送骨架的业务分类同理 |
| 接收人四选一 | `userIdList / loginIdList / workCodeList / lastNameList`（逗号分隔） | `loginIdList` 与 DMS 的 IAM loginid 直接对齐 |
| **`targetId` = `code\|业务id`** | 业务锚点：发改/删都靠它定位同一条消息 | **B 的 push_record 学这个**：item+recipient 之外保留业务锚点字段，支撑状态回写/撤销 |
| `bizState` | 0 待处理 / 1 已处理 / 2 已同意 / 3 已拒绝 / 27 已删除 / 34 已暂停 / 35 已撤销 | **待办生命周期状态机**参考 |
| `linkUrl` / `linkMobileUrl` | PC/移动双端链接 | 指回 DMS 详情页 |
| `emParams` | 桥接转发企业微信/钉钉/云之家 | 远期通道 |

### 2.3 前置条件（OA 侧）

KB≥1912；`ECOLOGY_BIZ_EC` 插 appid（同 §1.3）；`web.xml` 确认 `EMFilter` 在 `SessionFilter` 之前；清缓存；后台建「消息来源」+「消息类型」。

### 2.4 对 DMS 的意义（重大）

**A2 统一推送骨架必须加 `channel`（投递通道）一等字段**：同一贴推送（贴士/党建/BI）可双通道投递——DMS 消息中心 + OA 消息中心各投一份，linkUrl 指回 DMS。OA 通道的实现 = `sendCustomMessageSingle`。骨架设计时 channel 缺位、事后补 = 改表。

## 三、SSO 全景补完（`sso_and_sync.md` 增量）

在 [02-SSO技术矩阵](02-SSO技术矩阵.md) 五机制之外，补两个「C 作为被进入方」的服务端建会话模式：

1. **第三方 App code 免登**（钉钉/企微/飞书 H5）：URL 带 IM 授权 code → OA 后端调 IM 接口换工号 → `weaver.login.VerifyLogin.getUser(workcode, request, response)` 建 OA 会话。与 B 无关（B 不是 IM），仅登记。
2. **自定义 SSO 拦截器 + VerifyLogin 注入**：外部系统带自家票 → OA 侧自定义 `CustomSsoHandler` 验票 → `VerifyLogin` 注入会话。本质与 `getToken` 线同族（**服务端验票 → 建会话**），说明 E9 免密链路可自定义扩展——生产若 `ssologin/getToken` 开不了，这是备选路线（需 OA 侧部署 class，成本高，仅备案）。

合并后的三方向矩阵不变：入站（getToken 线为主）/ 出站（ssoapp.jsp ticket）/ 旁路（OpenAPI token，本文 §一）。

## 四、组织同步策略：双轨制（`sso_and_sync.md`）

| 轨 | 机制 | 说明 |
|---|---|---|
| 增量 | WebHook 监听通讯录事件（user_add/user_modify/user_leave/org_dept_*） | OA 侧回调 + 刷 `ResourceCominfo.removeResourceCache()` |
| 全量 | `BaseCronJob` 每日凌晨对账兜底 | 防增量丢事件 |

对 DMS 的 A3：`iam_role_integration` 补对账任务按此双轨——**增量**：竹云是否支持 webhook 待查（不支持则暂缺）；**全量**：Celery beat 每日比对 IAM↔B 角色/部门映射，差异写 sync_log。

## 五、Java 二开与 SOAP：只取模式对照，不拿代码

### 5.1 模式对照（C 的 Java 机制 ↔ B 的 Django 机制）

| C（E9 Java 二开） | B（Django） | 同构说明 |
|---|---|---|
| `BaseCronJob` 定时任务 | Celery beat | 调度 + 日志套路一致 |
| 流程 `Action`（节点前后附加、校验阻断 `FAILURE_AND_CONTINUE`、回写） | Django signals（dvadmin 已用 post_save 等） | 挂点/阻断返回值思想一致 |
| `RecordSetTrans`（参数化 + 编程式事务） | ORM + `transaction.atomic` | 一致 |
| JAX-RS 自定义 REST | DRF ViewSet | 一致 |

### 5.2 核心系统表字典（将来 DB 中间表模式直读 OA 时用）

| 表 | 用途 |
|---|---|
| `HrmResource` / `HrmDepartment` / `HrmSubCompany` / `HrmJobTitles` | 人员/部门/分部/岗位 |
| `workflow_requestbase` / `workflow_base` | 流程请求主表/流程定义 |
| **`workflow_currentoperator`** | **当前操作人 = 待办表**（requestid+userid+isremark） |
| `workflow_requestLog` | 流转签字意见 |
| `DocDetail` / `DocImageFile` / `ImageFile` | 文档/附件关联/物理附件 |
| `ECOLOGY_BIZ_EC` | 第三方 appid 注册表（§1.3） |

### 5.3 SOAP（存量参考）

四大服务 `WorkflowService`/`DocService`/`HrmService`/`ModeDataService`（`/services/Xxx?wsdl`），IP 白名单走 `HrmWebserviceIP.properties`。**官方 2020-05 起不再维护 WSDL** → DMS 不新增任何 SOAP 依赖，仅作存量理解。

## 六、对 DMS 的行动映射

| # | 行动 | 落点 | 前置 |
|---|---|---|---|
| 1 | L3 顶栏待办：调 OA 待办对外接口（工作流程_01/02），认证走本文 §1.1 三步 | `oa_integration`；技能库 `ecology_token_client.py`（零依赖）可改造 | OA 管理员插 appid + 配 IP 白名单；**测试环境先行**，生产最小探测铁律不变 |
| 2 | A2 推送骨架加 `channel` 字段（dms/oa/…）+ 业务锚点（学 `targetId=code\|bizId`）+ 状态机（学 `bizState`） | [02-借鉴增量](../研发门户B侧规划/02-借鉴增量-布局与架构.md) A2（已同步更新） | 阶段 1 建模前定稿 |
| 3 | A3 同步双轨：每日全量对账（Celery beat）先做；竹云 webhook 能力待查 | `iam_role_integration` | 阶段 2 |
| 4 | 远期：DMS 推送双通道投递 OA 消息中心 | A2 骨架的 OA channel 实现 | OA 侧建消息来源/消息类型 + §2.3 前置 |
| 5 | 三套票辨析（§1.4）写进 `oa_integration` 代码注释与 README，防后人混用 | 代码注释 | 随做 |

---

**关联文档**：[00-总览](00-总览.md) · [01-官方集成体系](01-官方集成体系.md) · [02-SSO技术矩阵](02-SSO技术矩阵.md) · [03-DMS对接对照](03-DMS对接对照.md) · [04-参考文档清单](04-参考文档清单.md)（weaver-e9-dev 登记于 13.1）· B 侧落地：[02-借鉴增量-布局与架构](../研发门户B侧规划/02-借鉴增量-布局与架构.md)
