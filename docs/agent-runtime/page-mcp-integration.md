# 页面识别 MCP 接入说明

本项目把页面理解和页面操作分为三个独立 MCP：

| MCP | 主要用途 | 默认策略 |
| --- | --- | --- |
| Playwright MCP | 可访问性快照、元素定位、表单和页面操作 | 页面读取类工具自动开放；点击、填写、提交类工具需确认 |
| Chrome DevTools MCP | 控制台、网络、样式、截图和性能诊断 | 读取与诊断类工具自动开放；脚本执行默认关闭 |
| Browser Use MCP | 结构化能力不足时的复杂/视觉页面兜底 | 通过官方 Python MCP 模块暴露直接浏览器控制，不让它自行调用第二个大模型 |

Playwright、Chrome DevTools 和 Browser Use 原生主要面向本地 STDIO MCP 客户端。DMS 的后端连接器统一使用 Streamable HTTP，因此启动脚本会在本机为每个 MCP 启动一个 `mcp-proxy`，只监听 `127.0.0.1`，并使用同一份页面 MCP Token 保护入口。DMS 对这类服务使用 `X-API-Key`；RAGFlow 等 Bearer 服务仍使用 `Authorization`，两种模式共用同一套注册表和审计链路。

## 本机启动

在 PowerShell 中执行：

```powershell
$token = [Convert]::ToBase64String((1..32 | ForEach-Object { Get-Random -Maximum 256 } | ForEach-Object { [byte]$_ }))
$env:PAGE_MCP_AUTH_TOKEN = $token
$env:DMS_MCP_TOKEN_PAGE_PLAYWRIGHT = $token
$env:DMS_MCP_TOKEN_PAGE_CHROME_DEVTOOLS = $token
$env:DMS_MCP_TOKEN_PAGE_BROWSER_USE = $token
$env:DMS_MCP_CLIENT_ALLOWED_HOSTS = "127.0.0.1,localhost"
.\scripts\start_page_mcps.ps1
```

脚本默认固定当前已验证的 npm/Python 包版本，必要时可通过 `PAGE_MCP_*_PACKAGE` 或 `PAGE_MCP_BROWSER_USE_PYTHON` 环境变量升级；如果本机已有 uv 安装的 `browser-use`，脚本会优先复用其 Python 环境和 `browser_use.mcp.cli_mcp` 模块，否则回退到 `uvx browser-use@1.0.1 --cli-mcp`。升级后应重新执行健康探测和回归测试。日志写入 `qa-artifacts/page-mcp/`，该目录不应提交业务数据或 Token。

然后登记并探测 DMS 服务：

```powershell
cd backend
$env:DMS_MCP_CLIENT_ALLOWED_HOSTS = "127.0.0.1,localhost"
$env:DMS_MCP_TOKEN_PAGE_PLAYWRIGHT = $token
$env:DMS_MCP_TOKEN_PAGE_CHROME_DEVTOOLS = $token
$env:DMS_MCP_TOKEN_PAGE_BROWSER_USE = $token
python manage.py configure_page_mcps --probe --activate
```

不带 `--activate` 时只登记为 `testing`。`--probe` 会执行 `initialize`、`tools/list`，同步远端工具名称、输入结构和工具注解。带 `--reset-policy` 才会覆盖管理员已经在“智能能力中心”调整过的风险等级和 Agent 开关。

## DMS 中的调用路径

```text
当前页面上下文
  -> Ollama/其他规划模型提出结构化 MCP 路由
  -> DMS Agent Runtime 校验当前用户路由、服务健康、工具 Schema 和 Token
  -> 页面 MCP 执行快照/搜索/诊断
  -> DMS 返回可预览的页面结果或内部导航卡片
```

模型可以优先负责识别“打开图库”“找小麦机照片”“查看当前页面下半部分”等自然语言意图；DMS Runtime 仍负责把结果限定在已授权的本地页面和已登记工具。动态 MCP 路由只有在服务 `active`、健康、工具 `enabled + readonly + allow_agent` 时才进入模型可发现目录。

## Docker / 另一台设备

如果 DMS 后端在 Docker 中，而页面 MCP 代理运行在宿主机，登记地址要改为：

```powershell
python manage.py configure_page_mcps `
  --playwright-endpoint http://host.docker.internal:8931/mcp `
  --chrome-devtools-endpoint http://host.docker.internal:8932/mcp `
  --browser-use-endpoint http://host.docker.internal:8933/mcp `
  --probe --activate
```

同时把 `host.docker.internal` 加入 `DMS_MCP_CLIENT_ALLOWED_HOSTS`。不要把真实 Token、浏览器用户目录、登录态或页面截图提交到 Git；新设备只需复制本脚本、安装 Node.js 20+，再注入 Token 和端口配置。

## 权限和升级边界

- 页面识别优先使用只读快照、截图、内容提取、控制台/网络诊断；这些工具会在探测时自动标记为 `readonly + allow_agent`。
- 导航、点击、输入、拖动、上传、关闭页面等工具默认标记为 `confirm + allow_agent=false`，不会因为远端工具存在就直接进入 Agent 动态只读目录。
- Chrome DevTools 的 JavaScript 执行默认关闭；本地联调确实需要时才设置 `PAGE_MCP_ALLOW_JAVASCRIPT=true`，并重新启动代理。
- 页面 MCP 只负责浏览器层，不能替代 DMS 业务 API 的权限。库存、图库数据、流程提交等业务动作仍应走 DMS 领域服务或受控流程动作。
- 若后续需要让模型自动点击某个低风险页面控件，应在 DMS 中为该动作登记 `ProcessAction`、输入 Schema、授权范围、确认策略和幂等规则，而不是直接把整个浏览器工具集改成无限制写入。

## MCP 客户端和版本来源

- [Playwright MCP 官方文档](https://playwright.dev/docs/getting-started-mcp)
- [Chrome DevTools MCP 官方仓库](https://github.com/ChromeDevTools/chrome-devtools-mcp)
- [Browser Use MCP 官方实现](https://github.com/browser-use/browser-use/blob/main/browser_use/mcp/cli_mcp.py)
- [mcp-proxy STDIO → Streamable HTTP](https://github.com/punkpeye/mcp-proxy)
