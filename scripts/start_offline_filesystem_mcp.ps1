[CmdletBinding()]
param(
    [string]$Root = (Join-Path -Path (Split-Path -Parent $PSScriptRoot) -ChildPath 'docs'),
    [int]$Port = 8934,
    [string]$HostAddress = '127.0.0.1'
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$proxyVersion = if ($env:OFFLINE_MCP_PROXY_VERSION) { $env:OFFLINE_MCP_PROXY_VERSION } else { 'mcp-proxy@6.11.4' }
$filesystemPackage = if ($env:OFFLINE_MCP_FILESYSTEM_PACKAGE) { $env:OFFLINE_MCP_FILESYSTEM_PACKAGE } else { '@modelcontextprotocol/server-filesystem' }
$token = if ($env:OFFLINE_FILESYSTEM_MCP_TOKEN) { $env:OFFLINE_FILESYSTEM_MCP_TOKEN } else { '' }

if (-not $token) {
    throw 'Set OFFLINE_FILESYSTEM_MCP_TOKEN before starting the offline filesystem MCP.'
}

$resolvedRoot = (Resolve-Path -Path $Root -ErrorAction Stop).Path
$logDir = Join-Path -Path $repoRoot -ChildPath 'qa-artifacts\offline-mcp'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$npx = (Get-Command npx.cmd -ErrorAction Stop).Source

$proxyArgs = @(
    '--yes'
    $proxyVersion
    '--server'
    'stream'
    '--shell'
    '--host'
    $HostAddress
    '--port'
    [string]$Port
    '--apiKey'
    $token
    '--streamEndpoint'
    '/mcp'
    '--sessionIdleTimeout'
    '1800000'
    '--no-eventStore'
    '--'
    'npx'
    '--yes'
    $filesystemPackage
    $resolvedRoot
)

$stdoutPath = Join-Path -Path $logDir -ChildPath 'filesystem.stdout.log'
$stderrPath = Join-Path -Path $logDir -ChildPath 'filesystem.stderr.log'
$process = Start-Process -FilePath $npx -ArgumentList $proxyArgs -WorkingDirectory $repoRoot -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath -WindowStyle Hidden -PassThru

Write-Output ('offline filesystem MCP started: pid={0}; endpoint=http://{1}:{2}/mcp; root={3}' -f $process.Id, $HostAddress, $Port, $resolvedRoot)
