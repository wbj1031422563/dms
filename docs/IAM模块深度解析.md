# IAM 模块深度解析

> 项目：django-vue3-admin (DMS)
> IAM 平台：竹云 (BambooCloud) 统一身份管理系统
> 分析日期：2026-06-15

---

## 一、IAM 平台信息

| 项目 | 内容 |
|------|------|
| **产品** | 竹云 (BambooCloud) 统一身份管理平台 |
| **测试环境** | `https://iamtest.weichai.com` |
| **生产环境** | `https://iam.weichai.com` |
| **认证协议** | RESTful |
| **加密算法** | SM4（国密对称加密）、SM3（国密哈希） |
| **应用标识 (测试)** | `APP_ID: dvadmin_app`, `ENTITY_ID: dvadmin_app` |

---

## 二、模块源码文件结构

```
backend/iam_integration/
├── __init__.py                  # 包标识（空）
├── apps.py                      # Django AppConfig
├── config.py                    # IAM 全部配置（地址、密钥、路径、错误码）
├── crypto.py                    # SM4 加解密 + SM3 哈希/签名（约350行，纯Python实现）
├── auth_service.py              # RESTful 认证服务（调用 IAM 的 7 个接口）
├── auth_views.py                # 认证视图（5 个 APIView：登录/登出/SSO/Token登录/配置）
├── views.py                     # 数据同步视图（6 个 View：IAM 调用的 BIM 接口）
├── urls.py                      # 路由（/api/iam/auth/* + /api/iam/sync/*）
├── models.py                    # 空（无自定义模型）
├── admin.py                     # 空（无 Admin 注册）
├── tests.py                     # 单元测试（SM4加解密 + SM3哈希 + 登出URL）
├── README.md                    # 模块说明文档
├── migrations/
│   └── __init__.py
└── iam/                         # IAM 官方接口文档
    ├── 认证Restful接口文档.md
    ├── 统一集成-访问控制集成规范-restful.md
    ├── 统一身份管理系统&XX系统集成方案.md
    ├── 统一身份管理系统账号管理集成.md
    └── 僵尸账号管理功能接口文档.md
```

---

## 三、"双通道"架构详解

IAM 集成通过两条独立通道与 DMS 交互：

```
                          ┌──────────────────────────────────────┐
                          │      竹云 IAM 统一身份管理平台         │
                          │                                       │
                          │  ┌─────────────┐  ┌───────────────┐  │
                          │  │  BIM 模块    │  │  IDP 认证模块  │  │
                          │  │ (账号/组织/  │  │ (登录/SSO/    │  │
                          │  │  角色/资源)  │  │  票据管理)     │  │
                          │  └──────┬──────┘  └───────┬───────┘  │
                          └─────────┼──────────────────┼─────────┘
                                    │                  │
              通道 A: 数据同步       │                  │  通道 B: RESTful 认证
              IAM 主动调用 DMS       │                  │  DMS 主动调用 IAM
              (SM4加密+SM3签名)      │                  │  (SM4加密密码)
                                    │                  │
              ┌─────────────────────┼──────────────────┼─────────────────┐
              │                     ▼                  ▼                 │
              │           ┌──────────────┐  ┌──────────────────┐        │
              │           │  views.py    │  │ auth_service.py  │        │
              │           │  (6个BIM接口)│  │ (6个IDP接口)     │        │
              │           └──────────────┘  └──────────────────┘        │
              │                                                         │
              │           ┌──────────────┐  ┌──────────────────┐        │
              │           │  crypto.py   │  │  auth_views.py   │        │
              │           │  SM4 + SM3   │  │  (5个APIView)    │        │
              │           └──────────────┘  └──────────────────┘        │
              │                                                         │
              │                     iam_integration/                    │
              └─────────────────────────────────────────────────────────┘
```

### 通道 A：数据同步（BIM → DMS）

IAM 的 BIM 模块**主动调用** DMS 暴露的接口，管理账号生命周期。

**安全机制：**
- `bimRemoteUser` + `bimRemotePwd` 做调用方身份认证
- SM4 加密请求/响应报文
- SM3 签名防篡改

**调用方向：** IAM → DMS（DMS 是被调用方）

### 通道 B：RESTful 认证（DMS → IAM）

DMS **主动调用** IAM 的 IDP 模块完成用户登录认证。

**安全机制：**
- 密码使用 SM4 加密后传输
- 认证成功后获取 tokenId（IAM 票据）
- DMS 自己签发 JWT 给前端

**调用方向：** DMS → IAM（DMS 是调用方）

---

## 四、通道 A 详细分析：BIM 数据同步接口

### 4.1 已实现的接口（6/22）

| 接口 | 请求方式 | URL | 说明 | 实现质量 |
|------|----------|-----|------|----------|
| `SchemaService` | POST | `/api/iam/sync/SchemaService` | 返回账号字段定义 | ✅ 完整 |
| `UserCreateService` | POST | `/api/iam/sync/UserCreateService` | IAM 创建用户 | ✅ 完整 |
| `UserUpdateService` | POST | `/api/iam/sync/UserUpdateService` | IAM 修改用户（含启用/禁用） | ✅ 完整 |
| `UserDeleteService` | POST | `/api/iam/sync/UserDeleteService` | IAM 删除用户（硬删除） | ⚠️ 硬删除 |
| `QueryAllUserIdsService` | POST | `/api/iam/sync/QueryAllUserIdsService` | 批量查询活跃用户 ID | ✅ 完整 |
| `QueryUserByIdService` | POST | `/api/iam/sync/QueryUserByIdService` | 按 ID 查用户详情 | ✅ 完整 |

### 4.2 缺失的接口（16/22）

| 类别 | 接口 | 必要性 | 说明 |
|------|------|--------|------|
| **组织机构** | `OrgCreateService` | 高 | IAM 推送组织创建 |
| | `OrgUpdateService` | 高 | IAM 推送组织修改 |
| | `OrgDeleteService` | 中 | IAM 推送组织删除 |
| | `QueryAllOrgIdsService` | 中 | 定期回收审计 |
| | `QueryOrgByIdService` | 中 | 按 ID 查组织详情 |
| **角色** | `RoleCreateService` | **高** | IAM 推送角色创建 |
| | `RoleUpdateService` | **高** | IAM 推送角色修改 |
| | `RoleDeleteService` | 中 | IAM 推送角色删除 |
| | `QueryAllRoleIdsService` | 中 | 定期回收审计 |
| | `QueryRoleByIdService` | 中 | 按 ID 查角色详情 |
| **资源** | `ResourceCreateService` | 低 | IAM 推送资源创建 |
| | `ResourceUpdateService` | 低 | IAM 推送资源修改 |
| | `ResourceDeleteService` | 低 | IAM 推送资源删除 |
| | `QueryAllResourceIdsService` | 低 | 定期回收审计 |
| | `QueryResourceByIdService` | 低 | 按 ID 查资源详情 |
| **僵尸账号** | `syncZombieAccount` | 低 | 定期上报僵尸账号 |

### 4.3 BIM 接口通用请求/响应格式

**请求格式（以 UserCreateService 为例）：**
```json
{
    "bimRequestId": "11928d12ec8a4c1bb75283b8df71308d",
    "bimRemoteUser": "bim_dvadmin",
    "bimRemotePwd": "DvAdmin@2024#Secure",
    "username": "zhangsan",
    "fullname": "张三",
    "email": "zhangsan@example.com",
    "mobile": "13800138000",
    "gender": "男",
    "isDisabled": false,
    "signature": "sm3_hash_value"
}
```

**响应格式：**
```json
{
    "bimRequestId": "11928d12ec8a4c1bb75283b8df71308d",
    "uid": "10001",
    "resultCode": "0",
    "message": "success"
}
```

### 4.4 字段映射关系

| IAM 字段 | DMS 字段 | 类型 | 必填 |
|----------|----------|------|------|
| `username` | `username` | String | 是 |
| `fullname` | `name` | String | 是 |
| `email` | `email` | String | 否 |
| `mobile` | `mobile` | String | 否 |
| `gender` | `gender` | String(男/女) | 否 |
| `isDisabled` | `is_active` | Boolean | 否 |
| `code` (组织编码) | `dept` | FK | **未实现** |
| `roleIds` (角色ID列表) | `role` | M2M | **未实现** |

---

## 五、通道 B 详细分析：RESTful 认证流程

### 5.1 完整登录时序

```
前端 iam.vue
    │
    │  POST /api/iam/auth/login/
    │  Body: { username: "xxx", password: "xxx" }
    │
    ▼
IAMLoginView.post()
    │
    ├─ ① iam_auth_service.authenticate(username, password, remote_ip)
    │      POST https://iamtest.weichai.com/idp/restful/IDPAuthenticate
    │      密码 SM4 加密: sm4_encrypt(password, "Q8E%YTU2)gZrc~AG")
    │      请求参数: appId, userName, password(已加密), authnMethod, remoteIp
    │      返回: { data: { tokenId: "MTI3LjAuMC4x|hash|signature" } }
    │
    ├─ ② iam_auth_service.is_token_valid(token_id, remote_ip)
    │      POST https://iamtest.weichai.com/idp/restful/isIDPTokenValid
    │      参数: appId, tokenId, remoteIp
    │      返回: { data: { isValid: true } }
    │
    ├─ ③ iam_auth_service.get_user_attributes(token_id, remote_ip)
    │      POST https://iamtest.weichai.com/idp/restful/getIDPUserAttributes
    │      参数: appId, tokenId, remoteIp
    │      返回: {
    │        data: {
    │          tokenId: "...",
    │          attributes: {
    │            spRoleList: [],      ← 🔴 用户角色！当前被忽略！
    │            displayName: "gw",
    │            loginName: "xxx",
    │            mail: "xxx@xxx.com",
    │            mobile: "138xxxx"
    │          }
    │        }
    │      }
    │
    ├─ ④ sync_or_create_iam_user(loginName, displayName, mail, mobile)
    │      🔴 只同步了用户基本信息，没有处理 spRoleList
    │
    ├─ ⑤ RefreshToken.for_user(user) → 签发 JWT
    │
    └─ ⑥ 返回: { access, refresh, tokenId, setCookieUrl, user }
```

### 5.2 IAM IDP 接口清单

| 接口 | URL | 方法 | 说明 |
|------|-----|------|------|
| IDPAuthenticate | `/idp/restful/IDPAuthenticate` | POST | 认证用户，返回 tokenId |
| isIDPTokenValid | `/idp/restful/isIDPTokenValid` | POST | 验证 tokenId 有效性 |
| getIDPUserAttributes | `/idp/restful/getIDPUserAttributes` | POST | 获取用户属性（含 spRoleList） |
| setIDPCookie | `/idp/restful/setIDPCookie` | GET | JSONP 写入 SSO Cookie |
| getIDPToken | `/idp/restful/getIDPToken` | GET | 获取已登录用户的 IDP Token |
| sendSMCheckCode | `/idp/restful/sendSMCheckCode` | POST | 发送短信验证码 |
| GLO (Global Logout) | `/idp/profile/OAUTH2/Redirect/GLO` | GET | 全局注销（302 重定向） |

### 5.3 IAM 错误码表

| 错误码 | 含义 | DMS 映射消息 |
|--------|------|-------------|
| `001` | 用户名或密码错误 | 用户名或密码错误 |
| `002` | 用户密码已过期 | 用户密码已过期 |
| `003` | 用户被禁用 | 用户被禁用 |
| `004` | 用户被锁定 | 用户被锁定 |
| `005` | 管理员强制修改密码 | 管理员强制修改密码 |
| `009` | 认证方式配置异常 | 认证方式配置异常 |
| `Parameters_missing` | 参数缺失 | 参数缺失 |
| `invalid_appId` | 应用标识无效 | 应用标识无效 |
| `invalid_auth_method` | 认证方式无效 | 认证方式无效 |
| `wrong_remoteIp` | IP 验证失败 | IP地址验证失败 |

---

## 六、crypto.py：国密算法实现

### 6.1 SM4 类（对称加解密）

```python
class SM4:
    """
    纯 Python 实现的 SM4 国密算法
    - 128位密钥（16字节）
    - ECB 模式
    - PKCS7 填充
    - 32轮 Feistel 结构
    """
    def __init__(self, key: bytes)     # 初始化，生成32轮轮密钥
    def encrypt(plaintext) -> bytes    # 加密
    def decrypt(ciphertext) -> bytes   # 解密
    def encrypt_to_hex(plaintext) -> str    # 加密输出十六进制
    def decrypt_from_hex(hex_str) -> bytes  # 从十六进制解密
```

### 6.2 便捷函数

```python
def sm4_encrypt(plaintext, key) -> str    # 加密 → 十六进制字符串
def sm4_decrypt(ciphertext_hex, key) -> str  # 十六进制 → 解密 → UTF-8
def sm3_hash(message) -> str              # SM3 哈希 → 64位十六进制
def generate_signature(params, key) -> str   # 参数排序拼接 → SM3 签名
def verify_signature(params, signature, key) -> bool  # 验证签名
```

### 6.3 密钥配置

| 密钥 | 值 | 用途 |
|------|-----|------|
| `SM4_KEY` | `JLB6L6MJVIT5Z7IL` | BIM 数据同步报文加解密 |
| `PASSWORD_SM4_KEY_TEST` | `Q8E%YTU2)gZrc~AG` | 测试环境登录密码加密 |
| `PASSWORD_SM4_KEY_PROD` | `cKR)4UX~vSUN%P3v` | 生产环境登录密码加密 |

---

## 七、auth_views.py：认证视图

### 7.1 sync_or_create_iam_user() — 用户同步函数

```python
def sync_or_create_iam_user(iam_username, iam_display_name='',
                            iam_email='', iam_mobile=''):
    """
    核心逻辑：
    1. Users.objects.get_or_create(username=iam_username)
    2. 新用户 → 分配默认角色 "普通用户"
    3. 已有用户 → 更新 name/email/mobile
    🔴 缺失：没有处理 IAM 返回的 spRoleList
    """
```

### 7.2 五个认证 APIView

| 视图 | URL | 认证 | 说明 |
|------|-----|------|------|
| `IAMLoginView` | `POST /api/iam/auth/login/` | 无 | 用户名+密码 → JWT |
| `IAMLogoutView` | `POST /api/iam/auth/logout/` | 无 | 返回全局注销 URL |
| `IAMSSOView` | `GET /api/iam/auth/sso/` | 无 | 检查 IAM SSO 状态 |
| `IAMTokenLoginView` | `POST /api/iam/auth/token-login/` | 无 | 通过 tokenId 登录 |
| `IAMConfigView` | `GET /api/iam/auth/config/` | 无 | 返回前端需要的 IAM 配置 |

---

## 八、关键发现：角色相关

### 8.1 IAM 已经在返回角色！

`getIDPUserAttributes` 的响应中包含 `spRoleList` 字段：

```json
{
  "data": {
    "attributes": {
      "spRoleList": ["ROLE_DEPT_MANAGER", "ROLE_DATA_ANALYST"],
      "displayName": "张三",
      "loginName": "zhangsan"
    }
  }
}
```

**但当前 `auth_views.py` 的 `sync_or_create_iam_user()` 函数完全忽略了这个字段。**

### 8.2 IAM 还提供了角色主动推送接口

根据 IAM 官方文档，BIM 通道支持：

| 接口 | 功能 |
|------|------|
| `RoleCreateService` | IAM 推送角色创建到 DMS |
| `RoleUpdateService` | IAM 推送角色修改 |
| `RoleDeleteService` | IAM 推送角色删除 |
| `QueryAllRoleIdsService` | IAM 回收所有角色 ID |
| `QueryRoleByIdService` | IAM 查询角色详情 |

**这 5 个接口当前全部未实现。**

### 8.3 集成方案文档中的角色属性定义

```json
// IAM → DMS 账号创建时的角色字段
{
    "username": "zhangsan",
    "fullname": "张三",
    "roleIds": ["R001", "R002"],    // ← 角色 ID 列表，多值
    "code": "DEPT_001"              // ← 所属机构编码
}
```

---

## 九、模块完整度评估

| 功能 | 完成度 | 说明 |
|------|--------|------|
| RESTful 认证（登录） | ✅ 100% | 完整实现 |
| SSO 单点登录 | ✅ 100% | JSONP Cookie + Token 登录 |
| 全局注销 | ✅ 100% | GLO 重定向 |
| 短信验证码 | ✅ 100% | SM4 加密传输 |
| 用户基本信息同步 | ✅ 100% | 创建/修改/删除/查询 |
| **角色同步（拉模式）** | ❌ 0% | spRoleList 被忽略 |
| **角色同步（推模式）** | ❌ 0% | 5 个 BIM 角色接口未实现 |
| **组织机构同步** | ❌ 0% | 5 个 BIM 组织接口未实现 |
| **资源同步** | ❌ 0% | 5 个 BIM 资源接口未实现 |

---

## 十、关键文件速查

| 用途 | 路径 |
|------|------|
| IAM 全部配置 | `backend/iam_integration/config.py` |
| SM4/SM3 加密 | `backend/iam_integration/crypto.py` |
| IDP 认证服务 | `backend/iam_integration/auth_service.py` |
| 认证 API 视图 | `backend/iam_integration/auth_views.py` |
| BIM 数据同步视图 | `backend/iam_integration/views.py` |
| URL 路由 | `backend/iam_integration/urls.py` |
| 单元测试 | `backend/iam_integration/tests.py` |
| 模块 README | `backend/iam_integration/README.md` |
| RESTful 接口文档 | `backend/iam_integration/iam/认证Restful接口文档.md` |
| 集成方案 | `backend/iam_integration/iam/统一身份管理系统&XX系统集成方案.md` |
| 账号管理集成 | `backend/iam_integration/iam/统一身份管理系统账号管理集成.md` |
| 访问控制规范 | `backend/iam_integration/iam/统一集成-访问控制集成规范-restful.md` |
