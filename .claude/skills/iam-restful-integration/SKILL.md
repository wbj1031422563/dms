---
name: iam-restful-integration
description: IAM 统一身份认证 RESTful 集成知识库 — 认证接口规范、SSO 单点登录流程、BIM 数据同步协议、僵尸账号上报、测试用例与已知坑。当开发/调试 IAM 登录、SSO 免密跳转、账号/组织/角色同步、全局注销时使用。
---

# IAM RESTful 集成技术手册

> 来源：`docs/统一身份认证restful集成文档/` 全部文档（集成方案、访问控制规范、认证接口 v1.1、报文统计实例、自测报告、测试用例库、认证日志、僵尸账号接口、get-token-demo 源码）
> 注意：本文不含密钥明文，密钥以 DMS 工程配置为准（`backend/conf/env.py`、`backend/iam_integration/config.py`）
> 门户怎么接新系统、应用目录和权限分组见技能 `rd-portal-architecture`。进泛微 OA、经 OA 去老异构系统见技能 `weaver-oa-sso`。竹云的票不能交给泛微。

## 1. 环境

| 环境 | 地址 |
|------|------|
| 测试 | `https://iamtest.weichai.com` |
| 正式 | `https://iam.weichai.com` |

- 应用需在 IAM 注册获取 **appId**（如 `SSPNEW`、`wcrmt`、`restdemo`）
- 认证链（认证方式/加密算法）需 IAM 集成人员**提前配置完成**才能调通

---

## 2. 认证接口（7 个，全部基于 `/idp/restful/`）

### 2.1 IDPAuthenticate — 账号密码认证
- `POST {host}/idp/restful/IDPAuthenticate`，`Content-Type: application/x-www-form-urlencoded`
- 参数：`appId`★、`userName`★、`password`（加密，不能明文）、`authnMethod`★（`UsernamePassword`/`UsernameSM`/`UsernameOTP`）、`remoteIp`★、`checkcode`（短信）、`j_otpcode`（OTP）
- 成功：`{"data":{"tokenId":"..."}}`；失败：`{"message":{"name":"...","content":"001","count":"8"}}`
- tokenId 为三段式：`IP段|哈希段|加密段`，各段 Base64，以 `|` 分隔

### 2.2 isIDPTokenValid — 验证票据
- `POST {host}/idp/restful/isIDPTokenValid`，参数 `appId`、`tokenId`、`remoteIp`
- 返回 `{"data":{"isValid":true/false}}`

### 2.3 getIDPUserAttributes — 获取用户属性
- `POST {host}/idp/restful/getIDPUserAttributes`，参数 `appId`、`tokenId`、`remoteIp`、`attributeNames`（可选逗号分隔）
- 关键字段（attributes 内）：
  - **`spRoleList`**：账号名数组，**登录名取 `spRoleList[0]`**（不是 loginName）
  - `displayName`：中文姓名；`uid`：IAM 账号 UID；`mail`、`mobile`、`employeeNumber`
  - `orgNamePath`/`orgCodePath`：组织路径；`spNameList`：该用户有权访问的应用列表
  - `secAccValid`：账号有效标志（1=有效）

### 2.4 setIDPCookie — 种 SSO Cookie（前端 JSONP，仅 GET）
- `GET {host}/idp/restful/setIDPCookie?appId=&jsonpCallback=&tokenId=&remoteIp=`
- **tokenId 必须 urlEncode 后再传**；必须预定义同名全局回调函数
- 成功：`Token({"data":{"setCookie":true}})`（JSONP 包裹）
- ⚠️ 常见翻车：把 URL 误写成 `isIDPTokenValid`，报 `com.am.rest.setIDPCookie.error.015 / Parameters_missing`

### 2.5 getIDPToken — 免密获取票据（前端 JSONP）
- `GET {host}/idp/restful/getIDPToken?appId=&jsonpCallback=&remoteIp=`
- 读浏览器 SSO Cookie 验证：有 Cookie 返回 `{"data":{"isValid":true,"tokenid":"..."}}`（**字段名小写 `tokenid`**）；无 Cookie 返回 `{}`（长度≤2）
- 错误：页面显示 `invalid_remoteIp`（IP 不匹配）/ `invalid_appId_error`

### 2.6 GLO 全局注销（必须前端调用）
- `GET {host}/idp/profile/OAUTH2/Redirect/GLO?redirctToUrl=<urlEncode的应用登录地址>&redirectToLogin=true&entityId=<应用ID>`
- IAM 清 SSO Cookie 后 302 回跳 redirctToUrl
- ⚠️ 后台 httpclient 调用无效，必须浏览器跳转

### 2.7 sendSMCheckCode — 发短信验证码
- `POST {host}/idp/restful/sendSMCheckCode`，参数 `appId`、`userName`、`remoteIp`
- 错误码：`0` 成功、`301` 短信服务失败、`302` 无手机号、`303` 间隔过短、`304` 用户不存在

---

## 3. SSO 单点登录流程（三场景）

### 场景 A：应用登录页输账号密码
```
前端登录页 → 后端调 IDPAuthenticate 拿 tokenId
          → 后端调 isIDPTokenValid 验证
          → tokenId 返回前端 → 前端 JSONP 调 setIDPCookie 种 SSO Cookie
          → 进入应用首页
```

### 场景 B：已登录 IAM，免密进入（get-token-demo 场景）
```
前端 JSONP 调 getIDPToken → IAM 读 SSO Cookie → 回调返回 tokenid
→ 前端调后端代理 getIDPUserAttributes（tokenId 不要浏览器直调 IAM）
→ 拿 spRoleList[0] 用户名 + displayName → 应用建自己的会话
```
关键实现细节（get-token-demo）：
- `window.GetToken` 全局回调必须预定义（`global.d.ts` 声明 + tsconfig include）
- 判断空返回：`String(tokenData).length > 2`
- remoteIp 从服务端取真实客户端 IP，不能写死 127.0.0.1

### 场景 C：应用中心（apphub）跳转其他系统 ⭐
```
index.jsp 参考逻辑：
1. 请求自身 /detect/proxy，读响应头 AppHub
2. 有 AppHub 头（从应用中心跳来，Cookie 已种好）→ 直接跳 apphubUrl/index
3. 无 AppHub 头 → JSONP setIDPCookie 种 Cookie → 跳 apphubUrl/index
```
- **同账号系统间免密**：A 系统登录种下 SSO Cookie 后，B 系统调 getIDPToken 即可免密，反之亦然（所有系统共用 IDP 域 Cookie）
- **⚠️ 重要**：全部官方文档中 **不存在 getSSOSecurityCode / 安全码接口**。门户跳转其他 IAM 系统的正确方式：登录时种 SSO Cookie + 目标系统自己走 getIDPToken 场景 B。
- **2026-09-18 已清理**：`sso_apps/views.py` 的 `iam_redirect` 中基于 getSSOSecurityCode 的换票实现已移除 —— 该分支要求 `iam_target_system_id` 非空才触发，而生产库 21 条记录该字段**全为空**，从未执行过。现 `iam_redirect` 只记跳转日志后 302 到目标 URL（即场景 C 的正确行为）。出站 SSO 排查清单见 `docs/IAM出站SSO-浏览器Cookie验证.md`

---

## 4. 密码加密（文档冲突，对接前需与 IAM 确认）

| 来源 | 算法 | 备注 |
|------|------|------|
| 潍柴访问控制规范 | SM4 | 测试/生产密钥见 `backend/iam_integration/config.py` |
| 竹云接口文档 v1.1 | DES | 密钥见文档（CryptoJS 带盐格式 `U2FsdGVkX1+` 前缀） |
| 真实日志 | 有系统明文传密码 | 老系统遗留，规范要求加密 |

DMS 工程实现以 SM4 为准（`iam_integration/crypto.py`），对接前确认当前生效算法与密钥。

---

## 5. 错误码表

| code | 含义 |
|------|------|
| 001 | 用户名/密码错误 |
| 002 | 密码已过期 |
| 003 | 用户被禁用 |
| 004 | 用户被锁定 |
| 005 | 管理员强制改密 |
| 009 | 认证方式未配置 |
| Parameters_missing | 参数缺失 |
| invalid_appId / invalid_appId_error | appId 无效 |
| invalid_auth_method | 认证方式无效 |
| invalid_remoteIp / wrong_remoteIp | IP 不一致 |
| wrong_tokenId | tokenId 错误（setToken 页面） |
| com.am.rest.setIDPCookie.error.015 | setIDPCookie 参数缺失 |

---

## 6. BIM 数据同步接口（21 个，应用侧实现，BIM 推送）

通用：全 POST、UTF-8 JSON、必传 `bimRequestId`/`bimRemoteUser`/`bimRemotePwd`/`signature`（SM3 64位hex）
响应：`resultCode`（0=成功）、`message`、回传 `bimRequestId`；创建类额外返回 `uid`（主键，不可修改）

### 6.1 接口清单
| 接口 | 关键业务字段 | 返回列表字段 |
|------|------------|-------------|
| SchemaService ★必实现 | 无 | `account`/`organization`/`role` 数组（name/type/required/multivalued） |
| UserCreateService | userName/nickName/phonenumber/email/deptCode/roleIds(数组) | uid |
| UserUpdateService | `bimUid`★ + 仅修改字段；`__ENABLE__` 启停 | — |
| UserDeleteService | `bimUid`★ | — |
| QueryAllUserIdsService | 无 | `userIdList`(String[]) |
| QueryUserByIdService | `bimUid`★ | `account`(对象) |
| OrgCreateService | deptName/deptCode/parentCode | uid |
| OrgUpdateService | `bimOrgId`★ + 修改字段；`__ENABLE__` | — |
| OrgDeleteService | `bimOrgId`★ | — |
| QueryAllOrgIdsService | 无 | `orgIdList` |
| QueryOrgByIdService | `bimOrgId`★ | `organization` |
| RoleCreateService | roleId/roleName/ResourceList | uid |
| RoleUpdateService | `bimRid`★ + 修改字段；`__ENABLE__` | — |
| RoleDeleteService | `bimRid`★ | — |
| QueryAllRoleIdsService | 无 | `roleIdList` |
| QueryRoleByIdService | `bimRid`★ | `role` |
| ResourceCreateService | resourceType(如"area")/resourceId/resourceName/desc | uid |
| ResourceUpdateService | `bimResourceId`★ + resourceType + 修改字段 | — |
| ResourceDeleteService | `bimResourceId`★ + resourceType | — |
| QueryAllResourceIdsService | resourceType | `resourceIdList` |
| QueryResourceByIdService | resourceType + `resourceId`★ | `resource` |

### 6.2 安全要求
- **SM4**：16字节密钥，报文加密（密钥在 DMS config.py，须与 IAM 一致）
- **SM3**：签名，`signature` 字段 64 位 hex；实现参考 `backend/iam_integration/crypto.py`
- **敏感字段脱敏**：日志中 bimRemotePwd 恒为 `***`；password/passwd/pwd 类字段默认脱敏
- **多值属性**：配置后为数组（如 `roleIds:["111","109"]`），未配置单值为字符串
- 高并发：批量推送数千条账号，不能限制并发量

### 6.3 真实报文要点
- 业务字段直接用业务名（deptName/userName/nickName），不是 attr1/attr2
- 启停用 `"__ENABLE__": false/true`（日志打印为 `**ENABLE**` 是脱敏显示）
- DMS 实现路径：`/api/iam/sync/{ServiceName}`（`backend/iam_integration/views.py`）

---

## 7. 僵尸账号上报接口

- URL：`POST {host}/bim-server/api/rest/customization/ExtApiCustSyncZombieAccountService/syncZombieAccount`
- **鉴权**：header `token` = `系统code:接口鉴权密钥`（integrationKey 由 IAM 提供；密钥在 `backend/conf/env.py` 的 `IAM_ZOMBIE_TOKEN`）
- **频率**：每月月初一次，上报前六个月未登录的有效账号
- 请求体：`{"accounts":["test11","test12",...]}`
- 响应：内外两层 `success` 均 true 才算成功
- 注意：会覆盖未被标记"已处理/已确认"的同名数据

---

## 8. 测试用例要点（13 条）

- 回收（3）：角色/机构/账号回收，验证数量、状态、层级、GUID 与 IAM 一致；账号回收须在角色和机构回收完成后
- 供应（8）：机构/账号的新增、修改、禁用、启用，验证与 IAM 各字段一致
- SSO（2）：① 登录页输账号密码被拦截到统一认证 → 登录成功；② 登录 IAM 应用导航点图标 → 单点进入
- 前置依赖：IAM 侧需配置【映射定义】【过程定义】【回收设置】【应用可见范围=有账号可见】

---

## 9. 已知坑（务必遵守）

1. **remoteIp 全程一致**：authenticate 到后续所有接口必须同一 IP，且为客户端真实 IP
2. **urlEncode**：tokenId 含 `|`、`+`、`/`、`=`，所有参数值必须先编码，尤其 setIDPCookie
3. **登录名在 `spRoleList[0]`**，displayName 才是中文姓名
4. **字段大小写**：getIDPToken 返回小写 `tokenid`；authenticate/getUserAttributes 返回大写 `tokenId`
5. **setIDPCookie 必须前端 JSONP**（预定义全局回调），GLO 必须前端跳转，后台调用无效
6. **接口名不能改**：IDPAuthenticate / isIDPTokenValid / getIDPUserAttributes / getIDPToken / setIDPCookie / GLO
7. **接口地址用域名不用 IP**，建议 POST，form-urlencoded
8. 单点登录统一拦截地址 = 系统登录页面，其他地址作逃生通道
9. 数据同步接口返回字段必须与 SchemaService 定义一致
10. 内网应用优先 OAuth，外网应用用 REST 认证
11. **特殊字符密码登录失败（★ 2026-08-18 现场问题）**：竹云协议要求参数值（含密码）含 `+` 空格 `/` `?` `%` `#` `&` `=` 或中文时先 urlEncode。DMS 侧 requests 自动编码已合规，但 **IAM 认证接口对特殊字符的解码/校验有缺陷**：
    - `<>` → IAM 直接拒绝（Parameters_missing）
    - `+` `/` `&` `=` 空格 → IAM 解码不标准导致密码被改，返回 001（密码错误）
    - **排查方法**：先在 IAM 官网直接登录测试 → 官网能登而 DMS 不行 = 认证接口解码问题，找 IAM 管理员；官网也登不上 = 密码本身问题
    - DMS 可加防御：登录前对密码含 `<>` 做预检提示用户修改 IAM 密码

---

## 10. DMS 工程关键文件对照

| 用途 | 路径 |
|------|------|
| IAM 配置（密钥/地址/开关） | `backend/iam_integration/config.py`、`backend/conf/env.py` |
| SM4/SM3 实现 | `backend/iam_integration/crypto.py` |
| 认证视图（登录/登出/SSO） | `backend/iam_integration/views.py`、`auth_views.py` |
| BIM 同步视图 | `backend/iam_integration/views.py`（`/api/iam/sync/`） |
| 前端 IAM 登录 | `web/src/views/system/login/component/iam.vue` |
| SSO 快捷入口 | `backend/sso_apps/`、首页 `web/src/views/system/home/index.vue` |
| 角色集成 | `backend/iam_role_integration/` |

**遗留待办**：~~① sso_apps `iam_redirect` 的 getSSOSecurityCode 实现无文档依据，需按第 3 节场景 C 改造~~（✅ 2026-09-18 已清理）；② 密码加密算法 SM4/DES 待与 IAM 确认；③ SM4 模式（ECB/CBC）与填充、SM3 签名字段序列以 crypto.py 实现为准；**④ 出站 SSO：DMS 侧已全链路打通（2026-09-21 实测）** —— 中转页 `/sso-jump`（v3）浏览器直连 IAM getIDPToken 换票 + setIDPCookie 种票全绿；**剩余阻塞全在目标系统侧（A4）**：WeiLearning/ITSM/法务/OA 均不实现换票，待信息化答复 Q4；**票据有效期仅 16 分钟**（IAM 侧配置），待信息化答复 Q5（可否延长至 8 小时）。要点：getIDPToken 必须浏览器直连（带 Cookie），服务端代调必被拒（hasSSO=false 实测）。验证记录见 `docs/IAM出站SSO-浏览器Cookie验证.md` 第七节。

---

## 11. DMS 侧 IAM 字段映射（★ 与 IAM 映射定义对齐）

**IAM 侧映射定义（已与 IAM 管理员确认）：**

| IAM 源属性 | IAM 远程对象属性 | DMS 数据库字段 | DMS 优先级 |
|-----------|----------------|--------------|-----------|
| 所在科室 | `bm` | `dept_id` | **优先** |
| 所在部门 | `sectionBm` | `section_dept_id` | 兜底 |

代码逻辑（`backend/iam_integration/views.py` UserCreate/UserUpdate 两处）：
```python
resolved_bm = bm if bm else section_bm  # bm优先（科室）
```

**踩坑历史：** 曾误写成 `section_bm if section_bm else bm`，导致 IAM 更新后 664 人全部挂到院本级（收获机械研究院 11000121）。修正后按 bm（科室）优先。

**常用组织编码：** `11000121`=收获机械研究院、`11000125`=研发数据工程管理部、`11000143`=液压电控技术中心、`11000034`=拖拉机研究院、`11000048`=农机具技术中心。

---

## 12. 生产环境实测配置（server_snapshot 快照）

| 配置项 | 生产值 |
|--------|--------|
| IAM_HOST | `https://iam.weichai.com` |
| IAM_APP_ID | `LovolDMS` |
| BIM 同步账号 | `dms_bim_sync` / `Dms#Bim@Sync!2026#Kx9` |
| SM4 密钥（BIM） | `K7M2XQ9FVT3BGL6R` |
| 密码 SM4 测试密钥 | `Q8E%YTU2)gZrc~AG` |
| 密码 SM4 生产密钥 | `cKR)4UX~vSUN%P3v` |
| 签名验证 | `IAM_SYNC_SIGNATURE_VERIFY=False`（关闭） |
| 密码传输 | **明文**（auth_service.py 直传，IAM 生产环境接受明文） |

---

## 13. 本次会话新增实战经验

1. **IAM 密码不支持 `<>` 尖括号** — 返回 `Parameters_missing`，四种编码方式均失败。让用户改密码避开 `<>` 即可。DMS 已加友好提示。
2. **IAM 登录日志** — `login_type=3` 标识 IAM 登录（模型 choices 只有 1=普通/2=微信，3 是扩展值）。`auth_views.py` 的 `_save_iam_login_log()` 写日志，与本地登录同表 `dvadmin_system_login_log`。
3. **登录统计 SQL** — 按周统计：`YEARWEEK(create_datetime,1)` + `COUNT(DISTINCT ip)` + `COUNT(DISTINCT username)`。周报脚本 `/opt/weekly_login_report.sh`。
4. **SSO 免密跳转** — ⚠️ **2026-09-18 修正**：原记录的「调 `getSSOSecurityCode` 换安全码」实现已于该日移除（该接口在官方文档中**不存在**，且生产库 21 条记录 `iam_target_system_id` 全为空，从未执行过）。**出站免密的真实机制是「IDP 域 Cookie」**：登录时前端调 `setIDPCookie` 在 IAM 域种 Cookie，跳转后由**目标系统自己**调 `getIDPToken` 换票，本系统不做换票动作。前端首页 SSO 卡片 href 指向 `/api/sso_app_links/{id}/iam_redirect/`，该 action 现在只记日志后 302 到目标 URL。
5. **错误码补充** — `login.form.error.otpCode.invalidNumber`=OTP 动态码错误；`login.form.error.userpass.invalidNumber`(001)=用户名密码错误。
6. **SSO 全景记录** — 失败/成功/技术路线/时间线/责任边界/待办的完整沉淀见 **`docs/IAM-SSO全景记录.md`**（2026-09-24 汇总）。出站免密定案：DMS 侧 100% 完成（种 Cookie + v3 中转页换票续期），4 个目标系统全 A4，阻塞全在信息化侧（Q4/Q5）。
