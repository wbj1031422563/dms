# MCP、设备切换与文件导出配置清单

本文说明 DMS 在不同电脑、服务器和 Docker 环境之间切换时，哪些文件需要复制，哪些配置必须重新注入，以及文件导出能力应该如何复用。

## 1. 配置分层

| 层级 | 文件 | 是否提交 Git | 作用 |
| --- | --- | --- | --- |
| Compose 基础 | `.env` | 否 | MySQL、Redis、MinIO 和 Compose 网络变量 |
| DMS 后端 | `backend/conf/env.py` | 否 | 数据库、Redis、文件存储、Ollama、MCP 客户端策略 |
| MCP Gateway | `mcp_gateway/.env` | 否 | RAGFlow 地址、RAGFlow API Key、MCP 访问令牌 |
| 安全模板 | `.env.example`、`backend/conf/env.example.py`、`mcp_gateway/.env.example` | 是 | 新设备复制后填写的模板 |
| 稳定代码配置 | `docker-compose.ai.yml`、`docker-compose.minio.yml` | 是 | MCP Gateway、RAGFlow 和 MinIO 的启动编排 |
| 运行时注册 | DMS“智能能力中心”或 `configure_ragflow_mcp` 命令 | 数据在数据库 | MCP 服务、工具风险、授权和健康状态 |

不要把真实 `.env`、`backend/conf/env.py`、RAGFlow API Key、MCP Token、MinIO Secret 或数据库密码提交到 GitHub。

## 2. 本地 Windows 设备

适合开发和联调：

1. 复制 `backend/conf/env.example.py` 为 `backend/conf/env.py`。
2. 设置 `DMS_FILE_ENGINE=local`，文件写入 `backend/media`。
3. 如果本机运行 Ollama，配置 `DMS_OLLAMA_BASE_URL=http://127.0.0.1:11434`。
4. Agent 执行权限按环境选择：本机能力试验可临时使用 `DMS_AGENT_EXECUTION_MODE=autonomous`，生产复制后应改回 `strict`。
5. 如果本机运行 MCP Gateway，设置：

```text
RAGFLOW_BASE_URL=http://127.0.0.1:9380
MCP_HOST=127.0.0.1
MCP_PORT=8200
MCP_PATH=/mcp
```

6. 将 Gateway 的 Token 通过环境变量注入，不写进代码或数据库明文。

## 3. Docker + RAGFlow 设备

根目录创建 `.env`，至少配置：

```text
RAGFLOW_BASE_URL=http://host.docker.internal:9380
RAGFLOW_API_KEY=<部署环境注入>
RAGFLOW_MCP_AUTH_TOKEN=<随机生成的长令牌>
```

启动 MCP Gateway：

```powershell
docker compose --env-file .env -f docker-compose.yml -f docker-compose.ai.yml up -d --build dms-ragflow-mcp
```

然后在 DMS 后端登记 MCP 服务。登记时使用容器网络地址：

```powershell
python manage.py configure_ragflow_mcp --endpoint http://dms-ragflow-mcp:8200/mcp --activate
```

如果 RAGFlow 位于另一台机器，只修改 `RAGFLOW_BASE_URL` 和允许访问的主机白名单，不新增一套业务 MCP。

## 3.1 离线文档只读 MCP

离线服务器可以使用仓库中的 `scripts/start_offline_filesystem_mcp.ps1` 暴露一个受限目录，适合让 Agent 阅读部署手册、接口说明和内部文档。建议只把 `docs` 或专门的知识资料目录作为 Root，不要把整个工作区、用户目录或密钥目录暴露给 MCP。

```powershell
$env:OFFLINE_FILESYSTEM_MCP_TOKEN = "<随机生成的长令牌>"
.\scripts\start_offline_filesystem_mcp.ps1 -Root .\docs -Port 8934

cd backend
$env:DMS_MCP_CLIENT_ALLOWED_HOSTS = "127.0.0.1,localhost"
$env:DMS_MCP_TOKEN_OFFLINE_FILESYSTEM_READONLY = $env:OFFLINE_FILESYSTEM_MCP_TOKEN
python manage.py configure_external_mcp `
  --server-code offline.filesystem.readonly `
  --name "离线文档只读 MCP" `
  --endpoint http://127.0.0.1:8934/mcp `
  --auth-mode api_key --probe --activate
```

远端文件 MCP 的读取工具会按 `readOnlyHint` 自动进入只读 Agent 路由；写入、移动、复制和编辑类工具会保留为确认/写入级，不会因为服务探测成功而自动开放。文件 Root 限制仍由 MCP 进程执行，DMS 的动态路由和审计策略是第二层保护。

### 3.1.1 离线包预热

联网设备可以先构建 Node MCP 包目录，再把该目录通过受控介质复制到离线服务器。构建产物默认位于 `qa-artifacts/offline-mcp-bundle`，不会进入 Git：

```powershell
.\scripts\prepare_offline_mcp_bundle.ps1
```

离线服务器启动文件 MCP 和页面 MCP 时，分别设置包根目录和离线模式：

```powershell
$env:OFFLINE_MCP_PACKAGE_ROOT = "D:\dms-mcp\offline-mcp-bundle"
$env:OFFLINE_MCP_OFFLINE = "true"
$env:PAGE_MCP_PACKAGE_ROOT = "D:\dms-mcp\offline-mcp-bundle"
$env:PAGE_MCP_OFFLINE = "true"
```

Browser Use 使用 Python/uvx，不包含在 Node 包目录内；离线服务器应预装对应 Python 环境，并通过 `PAGE_MCP_BROWSER_USE_LOCAL_PYTHON` 指向该环境。若使用 uv 缓存，则需要在联网设备预热并整体迁移 uv 缓存目录。

如果离线服务器暂时没有 Browser Use 的 Python 环境，可以先用 `.\scripts\start_page_mcps.ps1 -SkipBrowserUse` 启动 Playwright 和 Chrome DevTools 两个 Node MCP，后续再补齐 Browser Use。

## 4. MinIO / 文件导出设备

`DMS_FILE_ENGINE` 决定文件落点：

- `local`：适合单机开发，文件位于 DMS 的 `backend/media`；切换设备时需要迁移该目录。
- `minio`：适合多实例和生产环境，数据库只保存对象键，文件由 MinIO 统一管理；切换 DMS 设备时通常只修改 MinIO 地址和凭据。

MinIO 相关配置：

```text
DMS_FILE_ENGINE=minio
DMS_MINIO_HOST=dvadmin3-minio
DMS_MINIO_PORT=9000
DMS_MINIO_ACCESS_KEY=<部署环境注入>
DMS_MINIO_SECRET_KEY=<部署环境注入>
DMS_MINIO_BUCKET=dms
DMS_MINIO_SECURE=false
DMS_MINIO_PATH=media/
```

文件导出建议复用一个 DMS 统一能力，不为每台设备重新写 MCP：

```text
Agent / 页面
  -> ProcessAction：file.export.create
  -> DMS 后台导出任务
  -> local / MinIO / 外部文件系统适配器
  -> 文件任务状态与受权限控制的下载地址
```

只有在外部设备使用完全不同的协议、认证或返回结构时，才新增 MCP Adapter。设备相同、地址不同、Token 不同的情况只切换配置和 MCP 注册信息。

## 5. 切换设备检查清单

- 复制安全模板，不复制旧设备的真实 `.env`。
- 修改数据库、Redis、文件存储、Ollama 和 RAGFlow 地址。
- 检查 `MCP_CLIENT_ALLOWED_HOSTS` 是否包含当前 MCP 主机。
- 检查 MCP 服务 Token 是否和 Gateway 使用的 Token 一致。
- 在智能能力中心执行 MCP 健康探测。
- 确认只读工具可发现，写入工具仍处于确认/授权策略下。
- 用测试用户验证文件导出权限、下载地址有效期和审计记录。
- 生产环境不要把数据库完整快照、媒体文件、API Key 或用户审计数据上传 GitHub。
