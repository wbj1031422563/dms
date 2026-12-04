[CmdletBinding()]
param(
    [string]$BundleRoot = '',
    [switch]$SkipPageMcps,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $BundleRoot) { $BundleRoot = 'qa-artifacts\offline-mcp-bundle' }
$bundlePath = if ([System.IO.Path]::IsPathRooted($BundleRoot)) {
    [System.IO.Path]::GetFullPath($BundleRoot)
} else {
    [System.IO.Path]::GetFullPath((Join-Path -Path $repoRoot -ChildPath $BundleRoot))
}
$npm = (Get-Command npm.cmd -ErrorAction Stop).Source

$packages = [System.Collections.Generic.List[string]]::new()
$packages.Add('mcp-proxy@6.11.4')
$packages.Add('@modelcontextprotocol/server-filesystem')
if (-not $SkipPageMcps) {
    $packages.Add('@playwright/mcp@0.0.86')
    $packages.Add('chrome-devtools-mcp@1.15.0')
}

New-Item -ItemType Directory -Force -Path $bundlePath | Out-Null
$installArgs = @('install', '--prefix', $bundlePath, '--no-save', '--ignore-scripts')
if ($Force) { $installArgs += '--force' }
$installArgs += $packages

Write-Output ('Preparing offline MCP bundle: {0}' -f $bundlePath)
Write-Output ('Packages: {0}' -f ($packages -join ', '))
& $npm @installArgs
if ($LASTEXITCODE -ne 0) {
    throw ('npm install failed with exit code {0}' -f $LASTEXITCODE)
}

$manifest = [ordered]@{
    generated_at = (Get-Date).ToUniversalTime().ToString('o')
    package_root = $bundlePath
    packages = @($packages)
    start_filesystem = 'scripts/start_offline_filesystem_mcp.ps1'
    start_pages = 'scripts/start_page_mcps.ps1'
    offline_environment = @{
        filesystem = @('OFFLINE_MCP_PACKAGE_ROOT', 'OFFLINE_MCP_OFFLINE=true')
        pages = @('PAGE_MCP_PACKAGE_ROOT', 'PAGE_MCP_OFFLINE=true')
    }
    note = 'Browser Use uses uvx or a local Python environment and is not included in this Node bundle.'
}
$manifestPath = Join-Path -Path $bundlePath -ChildPath 'manifest.json'
$manifest | ConvertTo-Json -Depth 5 | Set-Content -Path $manifestPath -Encoding UTF8
Write-Output ('Offline MCP bundle ready. Copy this directory to the offline host: {0}' -f $bundlePath)
