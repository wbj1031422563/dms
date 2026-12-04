[CmdletBinding()]
param(
    [switch]$Headed
)

$ErrorActionPreference = "Stop"

# The three upstream servers are stdio-first. mcp-proxy gives them a local,
# authenticated Streamable HTTP endpoint so DMS can use its existing registry.
$proxyVersion = if ($env:PAGE_MCP_PROXY_VERSION) { $env:PAGE_MCP_PROXY_VERSION } else { "mcp-proxy@6.11.4" }
$playwrightPackage = if ($env:PAGE_MCP_PLAYWRIGHT_PACKAGE) { $env:PAGE_MCP_PLAYWRIGHT_PACKAGE } else { "@playwright/mcp@0.0.86" }
$devtoolsPackage = if ($env:PAGE_MCP_CHROME_DEVTOOLS_PACKAGE) { $env:PAGE_MCP_CHROME_DEVTOOLS_PACKAGE } else { "chrome-devtools-mcp@1.15.0" }
$browserUsePackage = if ($env:PAGE_MCP_BROWSER_USE_PACKAGE) { $env:PAGE_MCP_BROWSER_USE_PACKAGE } else { "browser-use@1.0.1" }
$browserUsePython = if ($env:PAGE_MCP_BROWSER_USE_PYTHON) { $env:PAGE_MCP_BROWSER_USE_PYTHON } else { "3.12" }
$browserUseLocalPython = if ($env:PAGE_MCP_BROWSER_USE_LOCAL_PYTHON) { $env:PAGE_MCP_BROWSER_USE_LOCAL_PYTHON } else { "" }
if (-not $browserUseLocalPython) {
    $browserUseEntry = Get-Command browser-use.exe -ErrorAction SilentlyContinue
    if ($browserUseEntry) {
        $candidatePython = Join-Path (Split-Path $browserUseEntry.Source -Parent) "python.exe"
        if (Test-Path $candidatePython) {
            $browserUseLocalPython = $candidatePython
        }
    }
}
$listenHost = if ($env:PAGE_MCP_HOST) { $env:PAGE_MCP_HOST } else { "127.0.0.1" }
$authToken = if ($env:PAGE_MCP_AUTH_TOKEN) { $env:PAGE_MCP_AUTH_TOKEN } else { "" }
if (-not $authToken) {
    throw "请先设置 PAGE_MCP_AUTH_TOKEN；它必须同时配置为 DMS_MCP_TOKEN_PAGE_*。"
}

$portPlaywright = if ($env:PAGE_MCP_PLAYWRIGHT_PORT) { [int]$env:PAGE_MCP_PLAYWRIGHT_PORT } else { 8931 }
$portDevtools = if ($env:PAGE_MCP_CHROME_DEVTOOLS_PORT) { [int]$env:PAGE_MCP_CHROME_DEVTOOLS_PORT } else { 8932 }
$portBrowserUse = if ($env:PAGE_MCP_BROWSER_USE_PORT) { [int]$env:PAGE_MCP_BROWSER_USE_PORT } else { 8933 }
$logDir = Join-Path $PSScriptRoot "..\qa-artifacts\page-mcp"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$npx = (Get-Command npx.cmd -ErrorAction Stop).Source

function Start-PageMcpProxy {
    param(
        [string]$Name,
        [int]$Port,
        [string]$UpstreamCommand = "npx",
        [string[]]$UpstreamPrefixArgs = @(),
        [string[]]$UpstreamArgs = @()
    )

    $stdout = Join-Path $logDir "$Name.stdout.log"
    $stderr = Join-Path $logDir "$Name.stderr.log"
    $args = @(
        "--yes", $proxyVersion,
        "--server", "stream",
        "--shell",
        "--host", $listenHost,
        "--port", "$Port",
        "--apiKey", $authToken,
        "--streamEndpoint", "/mcp",
        "--sessionIdleTimeout", "1800000",
        "--no-eventStore",
        "--",
        $UpstreamCommand
    ) + $UpstreamPrefixArgs + $UpstreamArgs

    # mcp-proxy 6.x exposes --apiKey (X-API-Key) as its stable CLI option.
    # The token is not written to the repository or proxy logs.
    $process = Start-Process -FilePath $npx -ArgumentList $args -WorkingDirectory (Join-Path $PSScriptRoot "..") -RedirectStandardOutput $stdout -RedirectStandardError $stderr -WindowStyle Hidden -PassThru
    Write-Output ("{0}: pid={1}; endpoint=http://{2}:{3}/mcp" -f $Name, $process.Id, $listenHost, $Port)
}

$playwrightArgs = @($playwrightPackage, "--headless", "--allowed-hosts", "127.0.0.1,localhost", "--allowed-origins", "http://127.0.0.1:8081;http://localhost:8081")
if ($Headed -or $env:PAGE_MCP_HEADED -eq "true") {
    $playwrightArgs = @($playwrightPackage, "--allowed-hosts", "127.0.0.1,localhost", "--allowed-origins", "http://127.0.0.1:8081;http://localhost:8081")
}

$devtoolsArgs = @($devtoolsPackage, "--headless", "--isolated", "--no-javascript-evaluation", "--fileNavigations=false", "--allowedUrlPattern", "http://127.0.0.1:8081/*", "--allowedUrlPattern", "http://localhost:8081/*", "--no-usage-statistics")
if ($env:PAGE_MCP_ALLOW_JAVASCRIPT -eq "true") {
    $devtoolsArgs = @($devtoolsPackage, "--headless", "--isolated", "--fileNavigations=false", "--allowedUrlPattern", "http://127.0.0.1:8081/*", "--allowedUrlPattern", "http://localhost:8081/*", "--no-usage-statistics")
}

$browserUseCommand = "uvx"
$browserUsePrefixArgs = @("--python", $browserUsePython)
$browserUseArgs = @($browserUsePackage, "--cli-mcp")
if ($browserUseLocalPython -and (Test-Path $browserUseLocalPython)) {
    # The official Python package exposes a stdio MCP module. Reusing an
    # already-installed uv tool makes this adapter usable without a second
    # package download on another machine or after the first warm-up.
    $browserUseCommand = $browserUseLocalPython
    $browserUsePrefixArgs = @("-m")
    $browserUseArgs = @("browser_use.mcp.cli_mcp")
}
$env:BROWSER_USE_HEADLESS = if ($env:BROWSER_USE_HEADLESS) { $env:BROWSER_USE_HEADLESS } else { "true" }
$env:BROWSER_USE_ALLOWED_DOMAINS = if ($env:BROWSER_USE_ALLOWED_DOMAINS) { $env:BROWSER_USE_ALLOWED_DOMAINS } else { "127.0.0.1,localhost" }

Start-PageMcpProxy -Name "playwright" -Port $portPlaywright -UpstreamPrefixArgs @("--yes") -UpstreamArgs $playwrightArgs
Start-PageMcpProxy -Name "chrome-devtools" -Port $portDevtools -UpstreamPrefixArgs @("--yes") -UpstreamArgs $devtoolsArgs
Start-PageMcpProxy -Name "browser-use" -UpstreamCommand $browserUseCommand -Port $portBrowserUse -UpstreamPrefixArgs $browserUsePrefixArgs -UpstreamArgs $browserUseArgs

Write-Output "页面 MCP 已启动；日志目录：$logDir"
