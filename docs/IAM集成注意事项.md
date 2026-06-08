# IAM（身份与访问管理）集成注意事项

> 项目：django-vue3-admin (DMS)
> IAM 平台：潍柴统一身份管理系统
> 集成方式：RESTful 认证 + 数据同步

---

## 一、架构概览

```
┌──────────────┐     SM4加密认证      ┌──────────────┐
│   DMS 系统   │ ←──────────────────→ │  IAM 平台     │
│              │    SM3签名同步       │  iamtest      │
│  JWT 会话    │ ←──────────────────→ │  weichai.com  │
└──────────────┘                      └──────────────┘
```

该集成涵盖两个核心能力：
- **RESTful 认证**：用户名密码登录、Token 验证、SSO 单点登录、全局注销
- **账号数据同步**：IAM 统一管理用户生命周期（创建/更新/删除）

---

## 二、密码安全 — SM4 加密

### 机制

密码传输使用 **国密 SM4** 加密，测试和生产环境使用**不同的密钥**：

```python
# backend/iam_integration/config.py
'PASSWORD_SM4_KEY_TEST': 'Q8E%YTU2)gZrc~AG',   # 测试环境
'PASSWORD_SM4_KEY_PROD': 'cKR)4UX~vSUN%P3v',   # 生产环境
'IS_TEST_ENV': True,  # ⚠️ 当前为测试模式
```

### 注意事项

| 检查项 | 说明 |
|--------|------|
| **生产环境切换** | 部署生产前必须 `IS_TEST_ENV = False`，否则会用测试密钥加密，IAM 无法解密 |
| **密钥一致性** | SM4 密钥必须与 IAM 平台侧**完全一致**，两边不匹配 = 所有登录失败 |
| **密钥保管** | 密钥泄露 = 所有用户密码可被解密，切勿提交到公开仓库 |
| **传输加密** | SM4 只加密密码字段，整体通信应走 HTTPS |

---

## 三、SSO 单点登录

### JSONP Cookie 写入机制

前端 `iam.vue` 登录成功后通过 **JSONP** 调用 IAM 的 `setIDPCookie` 写入跨域 Cookie：

```typescript
// 动态创建 script 标签，回调写入 IAM SSO cookie
setIAMCookie(setCookieUrl) {
  const script = document.createElement('script');
  script.src = setCookieUrl; // IAM 的 setIDPCookie?jsonpCallback=Token
  document.body.appendChild(script);
}
```

### SSO 自动检测流程

```
用户打开登录页
  → GET /api/iam/auth/sso/
  → 检查 IAM 是否有活跃会话
  → 有 → 调用 /api/iam/auth/token-login/ 自动登录
  → 无 → 显示登录表单
```

### 注意事项

| 检查项 | 说明 |
|--------|------|
| **第三方 Cookie** | Safari 默认阻止第三方 Cookie，JSONP 方案会失效，用户每次都要手动登录 |
| **JSONP 白名单** | `setIDPCookie` 的 callback URL 必须在 IAM 白名单中 |
| **SSO 超时** | `checkSSOStatus()` 在登录页加载时触发，IAM 不可达会导致登录页卡顿，需加超时保护 |
| **跨域** | IAM 域名与系统域名不同时需确保 CORS 配置正确 |

---

## 四、用户同步

### IAM 主动推送用户变更

IAM 通过数据同步接口直接操作用户表：

| 接口 | HTTP 方法 | 说明 |
|------|-----------|------|
| `/api/iam/sync/SchemaService` | POST | 获取用户模式定义 |
| `/api/iam/sync/UserCreateService` | POST | IAM 创建用户 |
| `/api/iam/sync/UserUpdateService` | POST | IAM 更新用户 |
| `/api/iam/sync/UserDeleteService` | POST | IAM 删除用户 |
| `/api/iam/sync/QueryAllUserIdsService` | POST | 获取全部用户 ID |
| `/api/iam/sync/QueryUserByIdService` | POST | 按 ID 查询用户 |

### 安全机制

- 使用 `bimRemoteUser / bimRemotePwd` 进行基础认证
- 使用 **SM3 签名** 验证数据完整性
- 签名校验不能跳过

### 注意事项

| 检查项 | 说明 |
|--------|------|
| **用户被 IAM 删除** | 系统中该用户创建的数据（报表、通知等）需定义处理策略：级联删除 or 保留标记 |
| **本地用户管理** | `ALLOW_LOCAL_USER_MANAGEMENT: False` 意味着开启 IAM 后**禁止本地手动管理用户** |
| **字段映射** | IAM 字段名（如 `department`）和系统字段（`dept_info.dept_name`）必须对应一致 |
| **同步签名验证** | SM3 签名校验不能跳过，否则存在伪造请求风险 |

---

## 五、登出 — 全局注销

```bash
POST /api/iam/auth/logout/
  → 后端生成 IAM 全局注销 URL
  → 前端重定向浏览器到：
     https://iamtest.weichai.com/idp/profile/OAUTH2/Redirect/GLO
       ?redirctToUrl=...&entityId=...
```

### 注意事项

| 检查项 | 说明 |
|--------|------|
| **影响范围** | 全局注销会清除**所有**接入 IAM 系统的会话，不只是本系统 |
| **回调白名单** | `redirctToUrl` 参数控制注销后跳回地址，必须在 IAM 白名单中 |
| **网络故障** | 如果 IAM 不可达导致重定向失败，浏览器会停留在 IAM 页面 |
| **用户体验** | 确保用户理解注销会退出所有关联系统 |

---

## 六、OAuth2 第三方登录

### 当前实现

```typescript
// router/index.ts 从 URL 提取 _oauth2_token
if (to.query._oauth2_token) {
  Session.set('token', to.query._oauth2_token);
  next({ ...to, query: {} }); // 清除 URL 中的 token
}
```

### 注意事项

| 检查项 | 说明 |
|--------|------|
| **Token 泄露** | Token 出现在 URL query 中，会被浏览器历史、服务器日志记录。建议改为 `location.hash` 或 PKCE 流程 |
| **Callback URL** | OAuth2 回调地址必须在第三方平台注册白名单 |
| **Session 同步** | OAuth2 登录用户与 IAM 登录用户的账户关联策略 |

---

## 七、环境切换

### 配置项

```python
# backend/iam_integration/config.py
IAM_HOST = 'https://iamtest.weichai.com'  # 测试环境地址
IS_TEST_ENV = True                          # True=测试密钥
PASSWORD_SM4_KEY_PROD = 'cKR)4UX~vSUN%P3v' # 生产密钥
```

### 注意事项

| 切换项 | 说明 |
|--------|------|
| `IAM_HOST` | 测试/生产 IAM 地址不同 |
| `IS_TEST_ENV` | 控制 SM4 密钥选择 |
| `PASSWORD_SM4_KEY_*` | 两端密钥必须匹配 |

**建议用环境变量管理：**

```python
import os
IAM_HOST = os.getenv('IAM_HOST', 'https://iamtest.weichai.com')
IS_TEST_ENV = os.getenv('IAM_ENV', 'test') != 'prod'
PASSWORD_SM4_KEY = os.getenv('IAM_SM4_KEY', 'Q8E%YTU2)gZrc~AG')
```

---

## 八、容错与降级

### 场景：IAM 服务不可用

| 措施 | 说明 |
|------|------|
| **保留本地管理员** | 确保至少有一个本地 `admin` 账号可以在 IAM 不可用时登录 |
| **IAM 开关** | 使用 `iamConfig.enableIAM` 控制是否展示 IAM 登录入口 |
| **超时保护** | SSO 自动检测应设置合理超时（建议 5-10 秒） |
| **本地登录兜底** | `CustomBackend` 支持本地 Django 认证，不依赖 IAM |

### 场景：数据库故障

| 措施 | 说明 |
|------|------|
| **定期备份** | IAM 同步的用户数据需要纳入备份策略 |
| **数据恢复** | 恢复后需要与 IAM 进行全量数据对账 |

---

## 九、检查清单

| # | 检查项 | 状态 |
|---|--------|------|
| 1 | SM4 密钥与 IAM 平台一致（测试/生产分别确认） | ☐ |
| 2 | `IS_TEST_ENV` 与部署环境匹配 | ☐ |
| 3 | `IAM_HOST` 指向正确的 IAM 地址 | ☐ |
| 4 | JSONP `setIDPCookie` URL 在 IAM 白名单中 | ☐ |
| 5 | Safari 下第三方 Cookie 对 SSO 的影响已验证 | ☐ |
| 6 | 数据同步接口鉴权（bimRemoteUser/Pwd + SM3 签名） | ☐ |
| 7 | 用户删除策略已定义（级联删除 / 软删除） | ☐ |
| 8 | 字段映射（IAM ↔ 本地）已确认 | ☐ |
| 9 | 保留本地管理员账号作为容灾 | ☐ |
| 10 | OAuth2 Token 不在 URL 中暴露（或已评估风险） | ☐ |
| 11 | 注销重定向 URL 在 IAM 白名单中 | ☐ |
| 12 | `ALLOW_LOCAL_USER_MANAGEMENT` 与预期一致 | ☐ |
| 13 | SSO 自动检测有超时保护 | ☐ |

---

## 十、关键文件路径

| 用途 | 路径 |
|------|------|
| IAM 配置 | `backend/iam_integration/config.py` |
| IAM 加密 | `backend/iam_integration/crypto.py` |
| IAM 认证服务 | `backend/iam_integration/auth_service.py` |
| IAM 认证视图 | `backend/iam_integration/auth_views.py` |
| IAM 数据同步视图 | `backend/iam_integration/views.py` |
| IAM URL 路由 | `backend/iam_integration/urls.py` |
| 前端 IAM 组件 | `web/src/views/system/login/component/iam.vue` |
| 前端 OAuth2 组件 | `web/src/views/system/login/component/oauth2.vue` |
| 前端 IAM API | `web/src/views/system/login/api.ts` |
| 首页 IAM 配置 | `web/src/views/system/home/index.vue` (iamConfig) |
| IAM RESTful 接口文档 | `backend/iam_integration/iam/认证Restful接口文档.md` |
| IAM 集成规范 | `backend/iam_integration/iam/统一集成-访问控制集成规范-restful.md` |
| IAM 集成方案 | `backend/iam_integration/iam/统一身份管理系统&XX系统集成方案.md` |
| IAM 模块 README | `backend/iam_integration/README.md` |
