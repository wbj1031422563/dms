# IAM 角色集成模块

基于竹云统一身份管理系统 (BambooCloud IAM)，实现角色映射、同步、缓存与多角色管理。

## 快速开始

```bash
# 1. 数据库迁移
python manage.py makemigrations iam_role_integration
python manage.py migrate

# 2. 创建角色映射（Django Admin 或命令行）
# 访问 /admin/ → IAM角色映射表 → 添加映射

# 3. 接入登录流程（修改 iam_integration/auth_views.py）
# 详见 docs/IAM角色集成方案.md

# 4. 测试
python manage.py sync_iam_roles --stats
```

## 目录结构

```
iam_role_integration/
├── config.py          # 角色同步配置（SYNC_MODE、缓存TTL等）
├── models.py          # IAMRoleMapping / IAMDeptMapping / RoleSyncLog
├── role_service.py    # IAM 角色拉取服务（SM4加密通信）
├── sync_service.py    # 角色同步引擎（核心业务逻辑）
├── cache.py           # 三级缓存（Redis → 本地内存 → DB）
├── views.py           # 8个管理API视图
├── urls.py            # 路由（/api/iam/roles/...）
├── middleware.py       # 请求级缓存中间件
├── signals.py         # Django信号（映射变更→清缓存）
├── integration.py     # 与 iam_integration 的桥接层
├── admin.py           # Django Admin
├── exceptions.py      # 自定义异常
└── management/commands/sync_iam_roles.py  # 管理命令
```

## 相关文档

| 文档 | 路径 |
|------|------|
| IAM 模块深度解析 | `docs/IAM模块深度解析.md` |
| IAM 角色集成方案 | `docs/IAM角色集成方案.md` |
| IAM 接口对照与缺口分析 | `docs/IAM接口对照与缺口分析.md` |
| IAM 集成注意事项 | `docs/IAM集成注意事项.md` |
| IAM 原始接口文档 | `iam_integration/iam/` |
