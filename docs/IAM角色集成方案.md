# IAM 角色集成方案

> 模块：`backend/iam_role_integration/`
> 依赖：`backend/iam_integration/`
> 状态：已创建框架，待接入 IAM 角色数据源

---

## 一、背景与目标

### 1.1 现状问题

当前 `iam_integration` 模块只实现了认证和用户基本信息同步，**角色管理完全缺失**：

```
IAM 登录成功 → 获取 spRoleList → 🔴 被忽略 → 分配固定默认角色 "普通用户"
```

这导致所有通过 IAM 登录的用户都只能获得"普通用户"角色，需要在 DMS 中手动分配角色，违背了 IAM 统一管理的初衷。

### 1.2 目标

完全体 IAM 角色集成应实现：

```
IAM 登录成功 → 获取 spRoleList → IAMRoleMapping 映射 → 自动更新本地角色 → 用户立即获得权限
```

---

## 二、模块架构

```
backend/iam_role_integration/
├── __init__.py                      # 包标识
├── apps.py                          # Django AppConfig（注册信号）
├── config.py                        # 角色同步配置
├── exceptions.py                    # 7 种自定义异常
├── models.py                        # 3 个数据模型
│   ├── IAMRoleMapping               # IAM 角色 → 本地角色 映射表
│   ├── IAMDeptMapping               # IAM 部门 → 本地部门 映射表
│   └── RoleSyncLog                  # 角色同步日志
├── role_service.py                  # IAM 角色拉取服务
├── sync_service.py                  # 角色同步引擎（核心）
├── cache.py                         # 三级缓存（Redis → 本地内存 → DB）
├── views.py                         # 8 个 API 视图
├── urls.py                          # 路由（/api/iam/roles/...）
├── middleware.py                     # 请求级缓存检查中间件
├── signals.py                       # Django 信号（映射变更 → 清缓存）
├── integration.py                   # 与 iam_integration 的桥接层
├── admin.py                         # Django Admin 注册
├── management/commands/
│   └── sync_iam_roles.py            # manage.py 管理命令
└── migrations/
    └── __init__.py
```

---

## 三、数据模型

### 3.1 IAMRoleMapping — 角色映射表

```python
class IAMRoleMapping:
    iam_role_code: str      # IAM 角色编码（如 "DEPT_MANAGER"）
    iam_role_name: str      # IAM 角色名称（如 "部门经理"）
    iam_role_type: str      # IAM 角色类型（org / app）
    local_role: FK(Role)    # 映射到的本地角色
    auto_sync: bool         # 登录时是否自动同步
    is_active: bool         # 是否启用
    priority: int           # 优先级（多映射冲突时取最高）
    remark: str             # 备注
```

**数据库表名：** `dms_iam_role_mapping`

### 3.2 IAMDeptMapping — 部门映射表

```python
class IAMDeptMapping:
    iam_dept_code: str           # IAM 部门编码
    iam_dept_name: str           # IAM 部门名称
    iam_dept_path: str           # IAM 部门完整路径
    iam_parent_dept_code: str    # 上级部门编码
    local_dept: FK(Dept)         # 映射到的本地部门
    auto_sync: bool              # 是否自动同步
    is_active: bool              # 是否启用
```

### 3.3 RoleSyncLog — 同步日志表

```python
class RoleSyncLog:
    user: FK(Users)             # 被同步的用户
    sync_action: str            # login / refresh / manual / iam_push
    sync_result: str            # success / partial / failed / skipped
    iam_roles_raw: JSON         # IAM 返回的原始角色数据
    mapped_roles: JSON          # 映射后的本地角色
    added_roles: JSON           # 新增的角色
    removed_roles: JSON         # 移除的角色
    error_message: str          # 错误信息
    iam_response_time: float    # IAM 响应耗时
```

---

## 四、角色同步引擎 (sync_service.py)

### 4.1 三种同步模式

| 模式 | 配置值 | 行为 |
|------|--------|------|
| **IAM 权威** | `iam_authoritative` | IAM 角色完全覆盖本地角色（超级管理员角色可保留） |
| **合并**（默认推荐） | `merge` | IAM 角色 + 本地手动分配角色取并集，不主动移除 |
| **本地降级** | `local_fallback` | IAM 可用时同步，不可用时保留本地角色不动 |

### 4.2 同步流程

```
sync_user_roles_from_iam(user, iam_roles)
    │
    ├── Step 1: 映射 IAM 角色 → 查 IAMRoleMapping 表
    │     iam_roles: [{"roleCode": "DEPT_MANAGER", ...}, ...]
    │           ↓
    │     mapped: [(iam_role_dict, local_Role_obj), ...]
    │     skipped: [{...reason: "未找到有效映射"}, ...]
    │
    ├── Step 2: 更新用户角色
    │     ┌─ iam_authoritative: user.role.set(new_roles)
    │     ├─ merge: user.role.add(new_roles)         ← 默认
    │     └─ local_fallback: user.role.add(new_roles) if IAM OK
    │
    ├── Step 3: 缓存更新 → role_cache_manager.set_user_roles()
    │
    └── Step 4: 记录日志 → RoleSyncLog.objects.create()
```

---

## 五、缓存层 (cache.py)

### 三级降级策略

```
查询角色缓存
    │
    ├── Level 1: Redis (USE_REDIS_CACHE=True 时)
    │     Key: iam:role:user:{user_id}
    │     TTL: 30 min (可配置)
    │
    ├── Level 2: 本地内存 (线程安全)
    │     TTL: 5 min
    │     降级触发: Redis 连接失败
    │
    └── Level 3: 数据库 (由调用方 sync_service 处理)
          通过 user.role.all() 获取
          降级触发: 缓存未命中 + IAM 不可用
```

---

## 六、IAM 角色获取服务 (role_service.py)

### 与现有 IAM 对接方式

```python
# 方式一：从 getIDPUserAttributes 的 spRoleList 提取（无需新接口）
# 位置：iam_integration/auth_service.py 的 get_user_attributes()
# 返回的 attributes 中已包含 spRoleList

# 方式二：独立角色查询接口（如果 IAM 提供了）
GET /idp/restful/getUserRoles?appId=xxx&tokenId=xxx
# 注意：这个接口路径是占位的，需要和 IAM 确认实际接口

# 如果 IAM 没有独立角色接口，直接使用方式一即可
```

---

## 七、桥接层 (integration.py) — 接入现有登录流程

### 最小改动方案

在 `iam_integration/auth_views.py` 的 `IAMLoginView.post()` 中：

```python
# 原代码（第 132 行）：
user, created = sync_or_create_iam_user(
    iam_username, iam_display_name, iam_email, iam_mobile
)

# 改为：
from iam_role_integration.integration import sync_or_create_iam_user_with_roles

user, created, role_summary = sync_or_create_iam_user_with_roles(
    iam_username=iam_username,
    iam_display_name=iam_display_name,
    iam_email=iam_email,
    iam_mobile=iam_mobile,
    iam_roles=attributes.get('spRoleList', []),  # ← 关键改动
    iam_token_id=token_id,
    remote_ip=remote_ip,
)
```

`sso_apps` 中的 `IAMTokenLoginView` 也需要同样的修改。

### 完整改动清单

| 文件 | 改动内容 |
|------|----------|
| `iam_integration/auth_views.py:132` | 替换 `sync_or_create_iam_user` 调用 |
| `iam_integration/auth_views.py:291` | IAMTokenLoginView 同样替换 |

---

## 八、API 接口总览

### 8.1 路由前缀：`/api/iam/roles/`

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/iam/roles/mappings/role/` | CRUD | IAM 角色映射管理 |
| `/api/iam/roles/mappings/dept/` | CRUD | IAM 部门映射管理 |
| `/api/iam/roles/remote-roles/` | GET | 查看 IAM 远程角色列表 |
| `/api/iam/roles/logs/` | GET | 同步日志查询（只读） |
| `/api/iam/roles/sync/manual/` | POST | 手动触发角色同步 |
| `/api/iam/roles/user/switch-role/` | POST/GET | 切换/查看当前活跃角色 |
| `/api/iam/roles/user/roles/` | GET | 用户完整角色信息（含 IAM 来源） |
| `/api/iam/roles/sync/stats/` | GET | 同步统计信息 |

---

## 九、管理命令

```bash
# 同步指定用户
python manage.py sync_iam_roles --user-id=1 --token-id=xxx

# 清除所有缓存
python manage.py sync_iam_roles --clear-cache

# 查看统计
python manage.py sync_iam_roles --stats

# 列出所有映射
python manage.py sync_iam_roles --list-mappings

# 批量同步（需 IAM 支持）
python manage.py sync_iam_roles --all-users
```

---

## 十、配置参考 (config.py)

```python
IAM_ROLE_CONFIG = {
    # 角色获取接口路径（需与 IAM 确认）
    'ROLE_PATHS': {
        'get_user_roles': '/idp/restful/getUserRoles',
        'get_all_roles': '/idp/restful/getAllRoles',
    },

    # 同步模式: iam_authoritative | merge | local_fallback
    'SYNC_MODE': 'merge',

    # 登录时自动同步
    'AUTO_SYNC_ON_LOGIN': True,

    # Token 刷新时也同步
    'REFRESH_ROLES_ON_TOKEN_REFRESH': True,

    # Redis 缓存（依赖项目 REDIS_ENABLE 设置）
    'USE_REDIS_CACHE': False,

    # 缓存 TTL（秒）
    'ROLE_CACHE_TTL': 1800,  # 30 分钟

    # IAM 调用超时和重试
    'IAM_REQUEST_TIMEOUT': 15,
    'MAX_RETRIES': 2,
    'RETRY_DELAY': 0.5,

    # 多角色策略: union | first | select
    'MULTI_ROLE_DEFAULT_STRATEGY': 'union',

    # 是否允许前端切换活跃角色
    'ALLOW_ROLE_SWITCHING': True,

    # 部门同步（默认关闭，按需开启）
    'SYNC_IAM_DEPT': False,

    # 默认角色
    'DEFAULT_ROLE_NAME': '普通用户',
    'AUTO_ASSIGN_DEFAULT_ROLE': True,
}
```

---

## 十一、实施步骤

### Phase 1：基础数据准备
```bash
# 1. 执行数据库迁移
python manage.py makemigrations iam_role_integration
python manage.py migrate

# 2. 创建角色映射（Django Admin 或 API）
# 示例：IAM 角色 "DEPT_MANAGER" → 本地角色 "部门经理"
```

### Phase 2：接入 spRoleList
```python
# 修改 iam_integration/auth_views.py
# 将 sync_or_create_iam_user 替换为 sync_or_create_iam_user_with_roles
# 传入 attributes.get('spRoleList', [])
```

### Phase 3：验证
```bash
# 1. 用 IAM 账号登录
# 2. 查看同步日志
python manage.py sync_iam_roles --stats
# 3. 检查用户角色
GET /api/iam/roles/user/roles/
```

### Phase 4（可选）：实现 BIM 角色推送接口
```python
# 在 views.py 中补充：
# - RoleCreateService
# - RoleUpdateService
# - RoleDeleteService
# - QueryAllRoleIdsService
# - QueryRoleByIdService
```

---

## 十二、注意事项

| 注意点 | 说明 |
|--------|------|
| **spRoleList 格式** | 需要确认 IAM 返回的角色是编码（如 `ROLE_ADMIN`）还是名称（如 `管理员`） |
| **角色映射维护** | IAM 新增角色后，必须同步创建 IAMRoleMapping 记录，否则用户得不到角色 |
| **映射停用影响** | 停用映射后，已通过该映射获得角色的用户不会自动失去角色（合并模式下） |
| **IAM 权威模式风险** | 开启后 IAM 无返回角色 = 用户失去所有角色，建议先用 merge 模式 |
| **部门同步** | `SYNC_IAM_DEPT` 默认关闭，因为当前 IAM 没有推送部门信息到属性中 |
| **信号依赖** | iam_role_integration 的 signals.py 依赖 app 的 ready() 方法注册 |

---

## 十三、关键文件速查

| 用途 | 路径 |
|------|------|
| 角色集成配置 | `backend/iam_role_integration/config.py` |
| 数据模型 | `backend/iam_role_integration/models.py` |
| IAM 角色服务 | `backend/iam_role_integration/role_service.py` |
| 角色同步引擎 | `backend/iam_role_integration/sync_service.py` |
| 缓存层 | `backend/iam_role_integration/cache.py` |
| 桥接层 | `backend/iam_role_integration/integration.py` |
| 管理 API | `backend/iam_role_integration/views.py` |
| URL 路由 | `backend/iam_role_integration/urls.py` |
| Django 信号 | `backend/iam_role_integration/signals.py` |
| 中间件 | `backend/iam_role_integration/middleware.py` |
| 管理命令 | `backend/iam_role_integration/management/commands/sync_iam_roles.py` |
| IAM 模块解析 | `docs/IAM模块深度解析.md` |
| 注意事项 | `docs/IAM集成注意事项.md` |
