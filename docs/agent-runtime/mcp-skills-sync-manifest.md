# MCP 与 Skills 同步清单

生成日期：2026-12-03
适用分支：`codex/portal-workspace`

本文是换设备、换部署环境和审查 GitHub 内容时使用的清单。它只记录代码、模板和脱敏元数据，不记录密钥、用户数据、会话内容或运行时结果。

## 已纳入仓库的 MCP 代码

`mcp_gateway/` 已作为可迁移源码提交，包含：

- DMS 门户只读 MCP Gateway；
- RAGFlow 只读 Streamable HTTP Bridge；
- 离线文件只读 MCP 的启动脚本和通用外部 MCP 注册命令；
- Node MCP 离线包预热脚本和启动时的 offline/package-root 模式；
- HTTP mock 测试；
- `Dockerfile`、`pyproject.toml`、`uv.lock`；
- `.env.example` 和启动/登记说明。

相关编排文件：

- `docker-compose.ai.yml`；
- `mcp_gateway/README.md`；
- `docs/agent-runtime/mcp-device-export-config.md`。
- `scripts/start_offline_filesystem_mcp.ps1` + `scripts/start_page_mcps.ps1`；
- `scripts/prepare_offline_mcp_bundle.ps1` + `python manage.py configure_external_mcp`。

设备切换时只复制代码和模板，再由部署环境注入 `RAGFLOW_API_KEY`、`RAGFLOW_MCP_AUTH_TOKEN`、数据库密码等真实值。不要复制旧设备的 `.env`、`backend/conf/env.py` 或 MCP 运行时目录。

## 已纳入仓库的 DMS 自有 Skills

以下 Skill 是普通 Git 文件，克隆后可以直接使用：

- `.claude/skills/dms-server-ops/SKILL.md`
- `.claude/skills/iam-restful-integration/SKILL.md`
- `.claude/skills/rd-portal-architecture/SKILL.md`
- `.claude/skills/weaver-oa-sso/SKILL.md`
- `.claude/skills/work-log/SKILL.md`

## 外部 Skill 指针

以下路径目前是 Gitlink，仓库只保存提交指针：

- `.claude/skills/NanoBanana-PPT`：`0c18b9abde04ad42f4f62c7e9ead346b7bb39260`
- `.claude/skills/skill-from-masters`：`c4d27d29bfda00f73c23abd4990f700a6d3df480`
- `.claude/skills/skill-vision-control`：`bc16238a016e426e48d53595cc60b173a63201ec`
- `.claude/skills/skills-updater`：`ffa587cc7ea12a888f3b6679563b325a443763a0`

当前仓库没有有效的 `.gitmodules` 映射，且这些目录在新工作树中没有实际文件。因此不能把它们误称为“已完整同步”。要实现完全可复现，需要后续补充每个外部 Skill 的上游 URL，或者在确认许可证后把固定版本 vendor 到仓库。当前先保留指针，避免把来源不明的第三方代码直接并入 DMS。

## 新设备初始化

```powershell
git clone https://github.com/wbj1031422563/dms.git
cd dms
git checkout codex/portal-workspace

# MCP Gateway
cd mcp_gateway
uv sync --extra dev
uv run pytest
cd ..

# 后端和前端按各自的环境模板配置；真实密钥通过环境变量或未跟踪的本机配置注入。
```

## 凭据处理

`.claude/settings.json` 已移除硬编码的模型访问令牌；本机令牌应通过环境变量或被 `.gitignore` 忽略的 `settings.local.json` 注入。由于旧令牌曾经进入过 Git 历史，部署侧仍应尽快轮换该令牌，单纯删除当前文件不会清除历史提交中的凭据。
