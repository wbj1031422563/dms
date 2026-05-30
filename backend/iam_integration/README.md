# IAM 统一身份认证集成模块

本模块实现了 DVAdmin 与统一身份管理系统（IAM）的集成，包含**账号数据同步**与**RESTful认证**两大核心功能。

## 目录结构

```
backend/iam_integration/
├── __init__.py          # 模块初始化
├── apps.py              # Django App配置
├── config.py            # IAM配置参数
├── crypto.py            # SM4加密/SM3签名工具类
├── auth_service.py      # IAM认证服务（调用IAM接口）
├── auth_views.py        # 认证视图（前端调用）
├── views.py             # 数据同步接口（IAM调用）
├── urls.py              # 路由配置
├── tests.py             # 单元测试
└── README.md            # 本文档
```

## 一、配置说明

### 1.1 修改配置参数

编辑 `backend/iam_integration/config.py` 文件，配置以下参数：

```python
IAM_CONFIG = {
    # IAM认证中心地址
    'IAM_HOST': 'https://iamtest.weichai.com',
    
    # 应用标识（向IAM申请）
    'APP_ID': 'your_app_id',
    'ENTITY_ID': 'your_entity_id',
    
    # BIM数据同步授权（提供给IAM）
    'BIM_REMOTE_USER': 'bim_dvadmin',
    'BIM_REMOTE_PWD': 'your_secure_password',
    
    # SM4加密密钥（16位）
    'SM4_KEY': 'JLB6L6MJVIT5Z7IL',
    
    # 密码加密密钥（IAM提供）
    'PASSWORD_SM4_KEY_TEST': 'Q8E%YTU2)gZrc~AG',
    'PASSWORD_SM4_KEY_PROD': 'cKR)4UX~vSUN%P3v',
}
```

### 1.2 确保已注册应用

在 `backend/application/settings.py` 中已自动添加：

```python
My_Apps = [
    ...
    'iam_integration',  # IAM统一身份认证集成
]
```

### 1.3 确保已配置路由

在 `backend/application/urls.py` 中已自动添加：

```python
path('api/iam/', include('iam_integration.urls')),
```

---

## 二、数据同步接口

### 2.1 接口清单

| 接口 | URL | 说明 |
|------|-----|------|
| SchemaService | `/api/iam/sync/SchemaService` | 获取账号字段定义 |
| UserCreateService | `/api/iam/sync/UserCreateService` | 创建账号 |
| UserUpdateService | `/api/iam/sync/UserUpdateService` | 修改账号 |
| UserDeleteService | `/api/iam/sync/UserDeleteService` | 删除账号 |
| QueryAllUserIdsService | `/api/iam/sync/QueryAllUserIdsService` | 批量查询账号ID |
| QueryUserByIdService | `/api/iam/sync/QueryUserByIdService` | 查询账号详情 |

### 2.2 接口调用示例

#### 创建账号（UserCreateService）

**请求：**
```json
POST /api/iam/sync/UserCreateService
Content-Type: application/json

{
    "bimRequestId": "uuid-12345",
    "bimRemoteUser": "bim_dvadmin",
    "bimRemotePwd": "your_password",
    "username": "zhangsan",
    "fullname": "张三",
    "email": "zhangsan@example.com",
    "mobile": "13800138000",
    "gender": "男",
    "isDisabled": false,
    "signature": "sm3_signature_value"
}
```

**响应：**
```json
{
    "bimRequestId": "uuid-12345",
    "uid": "10001",
    "resultCode": "0",
    "message": "success"
}
```

### 2.3 账号字段映射

| IAM字段 | DVAdmin字段 | 说明 |
|---------|-------------|------|
| username | username | 用户名 |
| fullname | name | 姓名 |
| email | email | 邮箱 |
| mobile | mobile | 手机号 |
| gender | gender | 性别 |
| isDisabled | is_active | 启用状态 |

---

## 三、认证接口

### 3.1 接口清单

| 接口 | URL | 说明 |
|------|-----|------|
| IAM登录 | `/api/iam/auth/login/` | IAM认证登录 |
| IAM登出 | `/api/iam/auth/logout/` | IAM全局登出 |
| SSO检查 | `/api/iam/auth/sso/` | 检查SSO状态 |
| Token登录 | `/api/iam/auth/token-login/` | 通过Token登录 |
| 配置信息 | `/api/iam/auth/config/` | 获取IAM配置 |

### 3.2 登录流程

```
1. 前端调用 /api/iam/auth/login/ 进行认证
   ↓
2. 后端调用IAM认证接口获取tokenId
   ↓
3. 后端验证tokenId有效性
   ↓
4. 后端获取用户信息并同步到本地
   ↓
5. 生成JWT token返回给前端
```

### 3.3 接口调用示例

#### IAM登录

**请求：**
```json
POST /api/iam/auth/login/
Content-Type: application/json

{
    "username": "zhangsan",
    "password": "user_password"
}
```

**响应：**
```json
{
    "code": 2000,
    "msg": "登录成功",
    "data": {
        "access": "jwt_access_token",
        "refresh": "jwt_refresh_token",
        "tokenId": "iam_token_id",
        "user": {
            "id": 1,
            "username": "zhangsan",
            "name": "张三",
            "email": "zhangsan@example.com",
            "mobile": "13800138000"
        }
    }
}
```

#### IAM登出

**请求：**
```json
POST /api/iam/auth/logout/
```

**响应：**
```json
{
    "code": 2000,
    "msg": "登出成功",
    "data": {
        "logoutUrl": "https://iam.xxx.com/idp/profile/OAUTH2/Redirect/GLO?..."
    }
}
```

---

## 四、前端集成

### 4.1 API调用

前端API已定义在 `web/src/views/system/login/api.ts`：

```typescript
import * as loginApi from '/@/views/system/login/api';

// IAM登录
loginApi.iamLogin({ username: 'xxx', password: 'xxx' });

// IAM登出
loginApi.iamLogout();

// 检查SSO状态
loginApi.checkSSOStatus();

// Token登录
loginApi.iamTokenLogin({ tokenId: 'xxx' });
```

### 4.2 登录组件

IAM登录组件位于 `web/src/views/system/login/component/iam.vue`。

登录页面已添加"IAM认证"选项卡，用户可以通过两种方式登录：
1. 本地账号登录
2. IAM统一认证登录

### 4.3 SSO自动登录

IAM登录组件会自动检查SSO状态：
- 如果用户已在IAM登录，将自动完成本地登录
- 无效会话则显示登录表单

---

## 五、安全机制

### 5.1 数据同步安全

- **用户认证**：通过 `bimRemoteUser` 和 `bimRemotePwd` 验证调用方身份
- **报文加密**：支持SM4对称加密（16位密钥）
- **签名验证**：支持SM3签名算法防止数据篡改

### 5.2 密码传输

- 密码传输使用SM4加密，不能明文传输
- 测试环境和生产环境使用不同密钥

---

## 六、错误码说明

| 错误码 | 说明 |
|--------|------|
| 001 | 用户名或密码错误 |
| 002 | 用户密码已过期 |
| 003 | 用户被禁用 |
| 004 | 用户被锁定 |
| 005 | 管理员强制修改密码 |
| 009 | 认证方式配置异常 |
| 400 | 请求参数错误 |
| 401 | 认证失败 |
| 404 | 资源不存在 |
| 500 | 服务器内部错误 |

---

## 七、测试

运行单元测试：

```bash
cd backend
python manage.py test iam_integration
```

---

## 八、部署注意事项

1. **生产环境配置**
   - 修改 `IS_TEST_ENV` 为 `False`
   - 使用生产环境密钥
   - 修改 `IAM_HOST` 为正式环境地址

2. **IAM配置**
   - 向IAM管理员申请 `appId` 和 `entityId`
   - 提供数据同步接口地址给IAM配置

3. **HTTPS要求**
   - 生产环境必须使用HTTPS
   - 全局登出接口需要前端跳转调用

4. **高并发支持**
   - 数据同步接口支持高并发
   - 可能批量推送数千条账号

---

## 九、常见问题

### Q1: IAM认证失败怎么办？

检查以下配置：
- IAM_HOST 是否正确
- APP_ID 和 ENTITY_ID 是否正确
- 密码加密密钥是否匹配

### Q2: 数据同步接口调用失败？

检查以下配置：
- bimRemoteUser 和 bimRemotePwd 是否正确
- 签名验证是否通过
- 接口地址是否配置到IAM

### Q3: SSO自动登录不生效？

- 确保用户已在IAM登录
- 检查Cookie是否正确设置
- 验证tokenId是否有效

### Q4: 运行测试报错 `No module named 'iam_tntegration'`？

命令中的应用名必须拼写为 **`iam_integration`**（注意是 `integration`），不要写成 `iam_tntegration`。

### Q5: `test_sm4_encrypt_decrypt` 失败？

已修复 SM4 解密实现：密文块按与加密输出一致的顺序（X35→X32）做逆向轮。请拉取最新 `crypto.py` 后重新执行 `python manage.py test iam_integration`。

---

## 十、技术支持

如有问题，请联系系统集成负责人或参考IAM官方文档。
