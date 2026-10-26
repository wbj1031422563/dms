# DMS 项目指引

DMS（潍柴雷沃智能门户/文档管理系统），基于 django-vue3-admin（dvadmin 3.x）二次开发：Django 4.2 后端 + Vue3 前端，统一身份认证（IAM RESTful + OA 泛微中转 + 本地账号）。

## 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Django 4.2.14 + DRF + SimpleJWT + Celery + channels（SSE/WebSocket）+ MySQL 8.0 + Redis 6.2 + MinIO/OSS |
| 前端 | Vue 3.4 + Vite 5 + TypeScript 4.9 + element-plus 2.8 + pinia + fast-crud |
| 运行 | Python 3.10（alpine/slim）、Node ≥16（构建基座 node 16.19-alpine）、docker-compose（dev 构建 / prod 预构建镜像） |

## 目录地图

- `backend/` — Django 工程：`application/`（settings/urls/celery）、16 个业务 app（`ai_knowledge`~`tool_software`）、`dvadmin/`（框架 + system/gallery/product）、`iam_integration`/`iam_role_integration`/`sso_apps`（统一认证）、`conf/`（env.py 配置）、`plugins/`
- `web/` — 前端：`src/views/`（页面）、`src/api/`、`src/utils/request.ts`、`src/stores/`、`src/router/`
- `docs/` — 文档；`docs/工程规范/`（开发规范）、`docs/统一认证框架设计/`（认证架构）、`docs/统一身份认证restful集成文档/`（IAM 原始文档+实测脚本）、`docs/work-log/`（工作日志）
- `scripts/` — 部署/运维脚本（deploy.sh、build_deploy_package.ps1、offline-docker/）
- `docker_env/` — Dockerfile 与 nginx 配置；`deploy_backups/`、`server_snapshot/`、`help/` 均为 gitignore 的本地区

## 常用命令

```bash
# 后端（开发）
cd backend && python manage.py runserver          # 或 docker compose up
python manage.py makemigrations && python manage.py migrate

# 前端（开发）
cd web && npm install && npm run dev

# 部署（服务器，非 docker）
bash scripts/deploy.sh                             # 裸机一键部署（自动备份/停服/替换/重启）
# 生产 docker：docker-compose.prod.yml（换前后端代码无需重打镜像）
```

## 架构要点

- **认证**：登录页默认走 IAM 统一认证；架构设计（Provider 适配层、验证体系 L0~L3、存储分层）见 `docs/统一认证框架设计/`；接口速查与已知坑见项目技能 `iam-restful-integration`。
- **模型惯例**：业务模型继承 `dvadmin/utils/models.py` 的 `CoreModel` / `SoftDeleteCoreModel`；统一响应用 `dvadmin/utils/json_response.py` 的 `SuccessResponse`/`DetailResponse`/`ErrorResponse`。
- **服务器运维**：操作服务器/部署/备份/排障前先查技能 `dms-server-ops`。
- **工作日志**：每天进展记 `docs/work-log/工作日志.md`（技能 `work-log`）。

## 铁律（违反会出事）

1. **密钥不进 git、不进文档、不进聊天**：生产值只在服务器 `conf/env.py` / 环境变量；测试凭据走 gitignore 文件（如 `.oa_test_app.txt`）。文档只写配置项名字。
2. **部署包绝不带 `backend/conf/`**：服务器 env.py 是生产唯一真值（三份副本已分叉，勿再扩散）。
3. **生产最小探测**：生产只做只读校验请求；免密实测只允许真实用户真实点击；测试环境结论不得当生产结论用。
4. 出站 SSO 的 `setIDPCookie`/GLO 必须前端调用，后台 httpclient 无效；IAM `remoteIp` 全程一致；OA `ssoapp.jsp` 是 JS 跳转不是 302。
5. 提交遵循 `type(scope): 中文描述`（scope 如 oa/iam/模块名），不提交 *.tar.gz/备份 SQL/密钥。

## 规范入口

- 开发规范（目录/代码/配置/部署/测试/文档/检查单）：`docs/工程规范/`
- 认证框架设计（现状/架构/验证/存储/路线）：`docs/统一认证框架设计/`
