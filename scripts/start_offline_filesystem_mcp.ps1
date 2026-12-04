[CmdletBinding()]
param(
    [string]$Root = '',
    [int]$Port = 8934,
    [string]$HostAddress = '127.0.0.1'
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$defaultRoot = Join-Path -Path $repoRoot -ChildPath 'docs'
if (-not $Root) { $Root = $defaultRoot }
$proxyVersion = if ($env:OFFLINE_MCP_PROXY_VERSION) { $env:OFFLINE_MCP_PROXY_VERSION } else { 'mcp-proxy@6.11.4' }
$filesystemPackage = if ($env:OFFLINE_MCP_FILESYSTEM_PACKAGE) { $env:OFFLINE_MCP_FILESYSTEM_PACKAGE } else { '@modelcontextprotocol/server-filesystem' }
$token = if ($env:OFFLINE_FILESYSTEM_MCP_TOKEN) { $env:OFFLINE_FILESYSTEM_MCP_TOKEN } else { '' }
$offline = @('1', 'true', 'yes', 'on') -contains ([string]$env:OFFLINE_MCP_OFFLINE).ToLowerInvariant()
$npxModeArgs = if ($offline) { @('--offline', '--yes') } else { @('--yes') }
$packageRoot = ''

if ($env:OFFLINE_MCP_PACKAGE_ROOT) {
    $packageRoot = (Resolve-Path -Path $env:OFFLINE_MCP_PACKAGE_ROOT -ErrorAction Stop).Path
}
if ($env:OFFLINE_MCP_NPM_CACHE) {
    $env:npm_config_cache = (Resolve-Path -Path $env:OFFLINE_MCP_NPM_CACHE -ErrorAction Stop).Path
}

if (-not $token) {
    throw 'Set OFFLINE_FILESYSTEM_MCP_TOKEN before starting the offline filesystem MCP.'
}

$resolvedRoot = (Resolve-Path -Path $Root -ErrorAction Stop).Path
$logDir = Join-Path -Path $repoRoot -ChildPath 'qa-artifacts\offline-mcp'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$npx = (Get-Command npx.cmd -ErrorAction Stop).Source

function Get-NpmPackageName {
    param([string]$PackageSpec)
    if ($PackageSpec.StartsWith('@')) {
        $slash = $PackageSpec.IndexOf('/')
        $at = $PackageSpec.IndexOf('@', $slash)
        if ($at -gt 0) { return $PackageSpec.Substring(0, $at) }
        return $PackageSpec
    }
    $at = $PackageSpec.IndexOf('@')
    if ($at -gt 0) { return $PackageSpec.Substring(0, $at) }
    return $PackageSpec
}

function Get-NpmShim {
    param([string]$PackageSpec)
    $packageName = Get-NpmPackageName $PackageSpec
    $packageJson = Join-Path -Path $packageRoot -ChildPath ('node_modules\{0}\package.json' -f $packageName)
    if (-not (Test-Path $packageJson)) { throw ('Package metadata not found: {0}' -f $packageName) }
    $metadata = Get-Content -Raw -Path $packageJson | ConvertFrom-Json
    $binProperty = $metadata.bin.PSObject.Properties | Select-Object -First 1
    $binName = if ($metadata.bin -is [string]) { [System.IO.Path]::GetFileNameWithoutExtension($metadata.bin) } else { $binProperty.Name }
    $shim = Join-Path -Path $packageRoot -ChildPath ('node_modules\.bin\{0}.cmd' -f $binName)
    if (-not (Test-Path $shim)) { throw ('Package command shim not found: {0}' -f $shim) }
    return $shim
}

$launcher = $npx
$proxyPrefixArgs = $npxModeArgs + @($proxyVersion)
$upstreamCommand = 'npx'
$upstreamPrefixArgs = $npxModeArgs
$upstreamArgs = @($filesystemPackage, $resolvedRoot)
if ($packageRoot) {
    $launcher = Get-NpmShim 'mcp-proxy'
    $proxyPrefixArgs = @()
    $upstreamCommand = Get-NpmShim $filesystemPackage
    $upstreamPrefixArgs = @()
    $upstreamArgs = @($resolvedRoot)
}

$proxyArgs = $proxyPrefixArgs + @(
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
    $upstreamCommand
) + $upstreamPrefixArgs + $upstreamArgs

$stdoutPath = Join-Path -Path $logDir -ChildPath 'filesystem.stdout.log'
$stderrPath = Join-Path -Path $logDir -ChildPath 'filesystem.stderr.log'
$process = Start-Process -FilePath $launcher -ArgumentList $proxyArgs -WorkingDirectory $repoRoot -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath -WindowStyle Hidden -PassThru

Write-Output ('offline filesystem MCP started: pid={0}; endpoint=http://{1}:{2}/mcp; root={3}; offline={4}' -f $process.Id, $HostAddress, $Port, $resolvedRoot, $offline)
