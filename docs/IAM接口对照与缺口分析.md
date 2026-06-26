# IAM 接口对照与缺口分析

> 基于竹云统一身份管理系统集成规范（BIM + RESTful）
> 对比 DMS 项目当前实现状态

---

## 一、整体统计

```
IAM 规范接口总数:  27 个
DMS 已实现:        11 个 (41%)
DMS 待实现:        16 个 (59%)

其中角色相关:       7 个待实现 ← 高优先级
其中组织相关:       5 个待实现 ← 中优先级
其中资源相关:       5 个待实现 ← 低优先级
```

---

## 二、BIM 数据同步接口（IAM → DMS）

### 2.1 账号管理（6/6 ✅）

| 接口 | 状态 | 文件位置 | 说明 |
|------|------|----------|------|
| `SchemaService` | ✅ | `views.py:124` | 返回 account 字段定义 |
| `UserCreateService` | ✅ | `views.py:162` | 创建用户 + 默认角色 |
| `UserUpdateService` | ✅ | `views.py:236` | 修改用户 + 启用/禁用 |
| `UserDeleteService` | ✅ | `views.py:297` | 硬删除用户 |
| `QueryAllUserIdsService` | ✅ | `views.py:339` | 返回活跃用户 ID 列表 |
| `QueryUserByIdService` | ✅ | `views.py:374` | 按 ID 返回用户详情 |

**缺口：** 创建/修改用户时未处理 IAM 传入的 `roleIds` 和 `code`（组织编码）字段。

### 2.2 组织机构管理（0/5 ❌）

| 接口 | 状态 | 优先级 | 说明 |
|------|------|--------|------|
| `OrgCreateService` | ❌ | 高 | IAM 推送组织创建，需要返回 uid |
| `OrgUpdateService` | ❌ | 高 | IAM 推送组织修改（含启用/禁用） |
| `OrgDeleteService` | ❌ | 中 | IAM 推送组织删除 |
| `QueryAllOrgIdsService` | ❌ | 中 | IAM 定期回收组织 ID 审计 |
| `QueryOrgByIdService` | ❌ | 中 | IAM 按 ID 查询组织详情 |

**IAM 规范字段映射：**

| IAM 字段 | DMS 字段 | 说明 |
|----------|----------|------|
| `code` | `Dept.key` | 机构编码 |
| `parentCode` | `Dept.parent.key` | 父机构编码 |
| `fullname` | `Dept.name` | 机构全名 |
| `isDisabled` | `Dept.status` | 是否启用（取反） |

### 2.3 角色管理（0/5 ❌）⚠️ 高优先级

| 接口 | 状态 | 优先级 | 说明 |
|------|------|--------|------|
| `RoleCreateService` | ❌ | **高** | IAM 推送角色创建，返回 uid |
| `RoleUpdateService` | ❌ | **高** | IAM 推送角色修改 |
| `RoleDeleteService` | ❌ | 中 | IAM 推送角色删除 |
| `QueryAllRoleIdsService` | ❌ | 中 | IAM 定期回收角色 ID 审计 |
| `QueryRoleByIdService` | ❌ | 中 | IAM 按 ID 查询角色详情 |

**IAM 规范字段映射：**

| IAM 字段 | DMS 字段 | 说明 |
|----------|----------|------|
| `roleId` (code) | `Role.key` | 角色编码 |
| `roleName` (name) | `Role.name` | 角色名称 |
| `ResourceList` | `RoleMenuPermission` + `RoleMenuButtonPermission` | 角色关联的权限资源 |

**实现建议：**

```python
class RoleCreateService(IAMBaseView):
    """IAM 角色创建接口"""
    def post(self, request):
        # 1. 解析请求 (bimRequestId, bimRemoteUser, bimRemotePwd, signature)
        # 2. 验证授权 (bimRemoteUser/Pwd)
        # 3. 验证签名 (SM3)
        # 4. 获取角色属性 (roleId, roleName, ResourceList)
        # 5. 创建/更新本地 Role 记录
        # 6. 同时创建 IAMRoleMapping 记录（自动映射）
        # 7. 返回 uid (= 本地 Role.id)
```

### 2.4 资源管理（0/5 ❌）

| 接口 | 状态 | 优先级 | 说明 |
|------|------|--------|------|
| `ResourceCreateService` | ❌ | 低 | IAM 推送资源创建 |
| `ResourceUpdateService` | ❌ | 低 | IAM 推送资源修改 |
| `ResourceDeleteService` | ❌ | 低 | IAM 推送资源删除 |
| `QueryAllResourceIdsService` | ❌ | 低 | IAM 回收资源 ID |
| `QueryResourceByIdService` | ❌ | 低 | IAM 查询资源详情 |

**注意：** 资源管理对应 DMS 的菜单权限体系，与业务强耦合，建议最后实现。

---

## 三、RESTful 认证接口（DMS → IAM）

### 3.1 认证服务（6/6 ✅）

| 接口 | 状态 | 位置 | 说明 |
|------|------|------|------|
| `IDPAuthenticate` | ✅ | `auth_service.py:44` | 认证用户，返回 tokenId |
| `isIDPTokenValid` | ✅ | `auth_service.py:90` | 验证 tokenId 有效性 |
| `getIDPUserAttributes` | ✅ | `auth_service.py:120` | 获取用户属性（含 spRoleList） |
| `setIDPCookie` | ✅ | `auth_service.py:187` | JSONP 写入 SSO Cookie |
| `getIDPToken` | ✅ | `auth_service.py:157` | 获取已登录用户的 Token |
| `sendSMCheckCode` | ✅ | `auth_service.py:222` | 发送短信验证码 |
| `GLO (Global Logout)` | ✅ | `auth_service.py:205` | 全局注销 |

### 3.2 认证视图（5/5 ✅）

| 视图 | 状态 | 位置 | 说明 |
|------|------|------|------|
| `IAMLoginView` | ✅ | `auth_views.py:83` | 用户名密码登录 |
| `IAMLogoutView` | ✅ | `auth_views.py:169` | 全局注销 |
| `IAMSSOView` | ✅ | `auth_views.py:195` | SSO 状态检查 |
| `IAMTokenLoginView` | ✅ | `auth_views.py:233` | Token 登录 |
| `IAMConfigView` | ✅ | `auth_views.py:328` | 前端配置 |

---

## 四、新增模块：iam_role_integration（11/11 ✅）

| 组件 | 状态 | 位置 | 说明 |
|------|------|------|------|
| 角色映射模型 | ✅ | `models.py` | IAMRoleMapping / IAMDeptMapping / RoleSyncLog |
| IAM 角色服务 | ✅ | `role_service.py` | 拉取 IAM 角色列表 |
| 角色同步引擎 | ✅ | `sync_service.py` | 核心同步逻辑 |
| 三级缓存 | ✅ | `cache.py` | Redis → 本地内存 → DB |
| 桥接层 | ✅ | `integration.py` | 对接现有登录流程 |
| 管理 API | ✅ | `views.py` | 8 个 API 视图 |
| 认证中间件 | ✅ | `middleware.py` | 缓存检查 |
| Django 信号 | ✅ | `signals.py` | 映射变更自动清缓存 |
| Django Admin | ✅ | `admin.py` | 后台管理 |
| 管理命令 | ✅ | `sync_iam_roles.py` | 命令行工具 |
| 异常定义 | ✅ | `exceptions.py` | 7 种异常类型 |

---

## 五、实施优先级路线图

### 🔴 P0 — 立即实施（打通角色同步）

| 任务 | 工作量 | 依赖 |
|------|--------|------|
| 1. 确认 spRoleList 格式 | 0.5h | 和 IAM 管理员确认 |
| 2. 创建 IAMRoleMapping 记录 | 0.5h | Django Admin 手动配置 |
| 3. 修改 auth_views.py 接入 integration.py | 0.5h | 改 2 处函数调用 |
| 4. 测试验证 | 1h | 测试 IAM 账号登录 |

**总计：2.5h**

### 🟡 P1 — 短期（1-2周）

| 任务 | 工作量 |
|------|--------|
| 5. 实现 BIM 角色接口（RoleCreate/Update/Delete/Query） | 4h |
| 6. 前端角色切换组件 | 3h |
| 7. Token Refresh 角色同步 | 1h |

### 🟢 P2 — 中期（1个月）

| 任务 | 工作量 |
|------|--------|
| 8. 实现 BIM 组织接口（OrgCreate/Update/Delete/Query） | 4h |
| 9. IAM 部门自动映射 | 2h |

### ⚪ P3 — 长期（按需）

| 任务 | 工作量 |
|------|--------|
| 10. 实现 BIM 资源接口 | 4h |
| 11. 僵尸账号自动上报 | 2h |

---

## 六、依赖关系图

```
P0: 角色拉取（低风险，改 2 处代码）
    │
    ├── 依赖: spRoleList 格式确认
    └── 依赖: IAMRoleMapping 表中有数据
         │
         ▼
P1: BIM 角色接口（IAM 主动推送角色变更）
    │
    ├── 依赖: P0 完成（映射表已建立）
    └── 依赖: IAM 侧配置回调 URL
         │
         ▼
P2: BIM 组织接口（IAM 推送组织架构）
    │
    └── 依赖: 本地 Dept 表结构匹配
         │
         ▼
P3: 资源管理（可选）
```

---

## 七、关键风险

| 风险 | 影响 | 缓解措施 |
|------|------|----------|
| spRoleList 格式与预期不符 | P0 阻塞 | 先用测试账号登录抓取实际返回 |
| IAM 不提供独立角色查询接口 | role_service 需调整 | 直接用 getIDPUserAttributes 中的 spRoleList |
| 角色编码不一致 | 映射失败 | 在 RoleMapping 中支持正则/前缀匹配 |
| IAM 删除角色后本地残留 | 权限泄漏 | RoleDeleteService 中同步清理 |
| 现有代码改动回滚困难 | 系统不可用 | 通过 integration.py 桥接层隔离改动 |
