# 数据库与运行数据交付说明

本目录只保存可以进入 Git 的数据库结构和脱敏控制面记录，不保存生产用户数据、会话内容、审计正文、上传文件或密钥。

## 当前仓库包含

| 内容 | 文件/目录 | 用途 | 是否可直接导入 |
| --- | --- | --- | --- |
| Django 数据库结构 | `backend/**/migrations/` | 新设备按代码版本创建表和索引 | 是，执行 `python manage.py migrate` |
| 可选初始化数据 | `backend/**/fixtures/`、各模块 `initialize.py` | 菜单、角色、字典和基础配置初始化 | 按部署说明选择性执行 |
| Portal 结构补充 | `backend/portal/sql/portal_bootstrap.mysql.sql` | 特定 MySQL 环境的补充脚本 | 先检查目标数据库版本 |
| 运行控制面清单 | `dms-control-plane-inventory-*.json` | MCP、Agent、流程动作和数量统计的脱敏记录 | 否，仅供核对 |
| 控制面导出命令 | `backend/agent_registry/management/commands/export_control_plane_manifest.py` | 从目标数据库重新生成脱敏清单 | 只读导出，不是导入备份 |
| 控制面校验命令 | `backend/agent_registry/management/commands/check_control_plane_manifest.py` | 对比目标数据库与脱敏清单的配置漂移 | 只读校验，不修改数据库 |
| 智能能力中心校验接口 | `/api/agent-registry/control-plane/` | 管理员在页面查看基线、缺失项、漂移项和只读同步计划 | 只读，不自动写库 |
| 历史本地快照 | 根目录 `dms.sql` | 旧设备初始化参考 | 不代表当前生产库，不应作为跨环境同步方案 |

## 数据库同步原则

1. 新设备优先执行迁移，再执行明确的初始化命令；不要把整库快照当作代码发布物。
2. MCP 服务、工具、Agent 和流程动作属于 DMS 数据库控制面，跨设备迁移时使用初始化命令或管理页面重新登记，令牌由目标环境重新注入。
3. 真实数据库备份应放在受控备份介质或私有备份仓库，不放在 GitHub；如果必须交付，先做用户、密码、Token、日志正文和业务数据脱敏。
4. `dms-control-plane-inventory-*.json` 只用于确认“代码、迁移和运行控制面是否一致”，不具备恢复数据的能力。

## 新设备恢复顺序

```powershell
cd backend
python manage.py migrate
python manage.py init_agent_center_menu
python manage.py configure_page_mcps --help
python manage.py configure_ragflow_mcp --help
# 只读生成当前环境的脱敏控制面清单
python manage.py export_control_plane_manifest --output ../docs/database/dms-control-plane-inventory-$(Get-Date -Format yyyyMMdd).json
# 换设备或部署前校验控制面；发现缺失/漂移时返回非零状态
python manage.py check_control_plane_manifest --manifest ../docs/database/dms-control-plane-inventory-$(Get-Date -Format yyyyMMdd).json --fail-on-drift
# 生成机器可读的只读同步计划；不会自动修改数据库
python manage.py check_control_plane_manifest --manifest ../docs/database/dms-control-plane-inventory-$(Get-Date -Format yyyyMMdd).json --format json --plan-output ../docs/database/control-plane-sync-plan.json
```

之后在“智能能力中心”执行 MCP 探测、启用工具并配置授权。RAGFlow API Key、MCP Token、数据库密码和 MinIO 密钥只通过部署环境注入。导出命令不会包含这些秘密，也不会包含用户、会话、日志或业务数据。

智能能力中心的“控制面一致性”卡片会读取 `DMS_CONTROL_PLANE_MANIFEST_PATH` 指定的脱敏基线；本地开发未配置时会尝试使用仓库 `docs/database/` 下最新的 `dms-control-plane-inventory-*.json`。页面只显示摘要和人工复核计划，任何同步仍需通过部署流程或管理员确认完成。
