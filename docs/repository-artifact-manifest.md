# DMS 仓库交付物清单

本文是跨设备同步和 GitHub 交付的边界记录。目标是让新设备能够复现代码、数据库结构、MCP 和部署方式，同时不把本机秘密或生产业务数据带入仓库。

## 应同步的仓库内容

| 类别 | 目录/文件 | 说明 |
| --- | --- | --- |
| 后端代码 | `backend/` | Django API、Agent Runtime、Agent Registry、门户和业务模块 |
| 前端代码 | `web/src/`、`web/package.json`、`web/pnpm-lock.yaml` | Vue 3 + Element Plus 页面与依赖锁定 |
| MCP Gateway | `mcp_gateway/` | DMS Portal MCP、RAGFlow Streamable HTTP MCP、测试和 `uv.lock` |
| MCP 配置模板 | `.env.example`、`backend/conf/env.example.py`、`mcp_gateway/.env.example`、`web/.env.example` | 复制后按目标设备填写；模板不含真实值 |
| 启动编排 | `docker-compose*.yml`、`docker_env/`、`mcp_gateway/Dockerfile` | 默认服务、AI overlay、MinIO 和离线部署配置 |
| 数据库结构 | `backend/**/migrations/`、`backend/**/sql/` | 通过迁移和补充脚本复现结构 |
| MCP 注册命令 | `backend/agent_registry/management/commands/` | 新设备登记外部 MCP、RAGFlow 和页面 MCP |
| 控制面导出命令 | `backend/agent_registry/management/commands/export_control_plane_manifest.py` | 只读生成脱敏的 Agent/MCP/流程动作清单 |
| 控制面校验命令 | `backend/agent_registry/management/commands/check_control_plane_manifest.py` | 只读检查目标环境是否缺少能力或发生配置漂移 |
| 控制面一致性接口 | `/api/agent-registry/control-plane/`、智能能力中心“控制面一致性”卡片 | 面向管理员展示基线摘要、差异和不会自动写库的同步计划 |
| 组织角色治理摘要 | `backend/sso_apps/organization_governance.py`、SSO 总览“组织与角色治理”卡片 | 只读展示 IAM 角色/部门映射与同步状态，不保存或回显 IAM 原始响应 |
| 部署与切换文档 | `docs/agent-runtime/`、`docs/database/`、`docs/CentOS7离线Docker部署指南.md` | 环境变量、令牌、离线包和恢复顺序 |
| 脱敏运行记录 | `docs/database/dms-control-plane-inventory-*.json` | 仅记录控制面摘要和数量，不含业务正文 |

## 不应同步到公共或普通代码仓库

- 根目录 `.env`、`web/.env*`、`backend/conf/env.py`、`mcp_gateway/.env`；
- RAGFlow API Key、`RAGFLOW_MCP_AUTH_TOKEN`、DMS JWT、IAM 密钥、MinIO Secret、数据库/Redis 密码；
- 生产数据库完整 dump、用户/角色真实数据、登录日志、Agent 会话、MCP 请求正文和上传文件；
- `backend/media/`、`qa-artifacts/`、运行日志和部署压缩包。

## 依赖与版本记录

- Python 主应用：`backend/requirements.txt`；
- MCP Gateway：`mcp_gateway/pyproject.toml`、`mcp_gateway/uv.lock`；
- 前端：`web/package.json`、`web/pnpm-lock.yaml`；
- Docker：根目录和 `docker_env/` 下的 Dockerfile 与 Compose 文件。

依赖安装建议在目标设备重新执行，不把 `node_modules`、Python 虚拟环境和构建产物作为源码上传。

## 设备切换最小步骤

1. 克隆目标分支并复制对应 `*.example` 模板。
2. 注入目标设备的数据库、Redis、Ollama、RAGFlow 和 MCP Token。
3. 执行迁移和菜单/能力初始化命令。
4. 在智能能力中心重新探测 MCP，确认工具状态和授权。
5. 用测试账号验证只读查询、流程预览、确认写入和审计回执。
6. 如需记录当前环境控制面状态，执行 `python manage.py export_control_plane_manifest --output <脱敏清单路径>`；该文件只用于核对，不可替代数据库迁移或备份恢复。
7. 部署到另一设备后，执行 `python manage.py check_control_plane_manifest --manifest <脱敏清单路径> --fail-on-drift`，通过后再启动 Agent/MCP Gateway；如需给自动化流水线消费，可增加 `--format json --plan-output <计划路径>`。
