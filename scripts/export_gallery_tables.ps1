#Requires -Version 5.1
param(
    [string]$MysqldumpPath = "mysqldump",
    [string]$DbHost = "127.0.0.1",
    [int]$Port = 3306,
    [string]$User = "root",
    [string]$Password = "123456",
    [string]$Database = "django-vue3-admin",
    [string]$OutFile = "",
    [switch]$DataOnly,
    [switch]$NoDropTable
)

$ErrorActionPreference = "Stop"

$GalleryTables = @(
    "dvadmin_gallery_enterprise",
    "dvadmin_gallery_machine_type",
    "dvadmin_gallery_platform",
    "dvadmin_gallery_theme",
    "dvadmin_gallery_album",
    "dvadmin_gallery_image"
)

function Resolve-MysqldumpExe {
    param([string]$Candidate)
    if ($Candidate -eq "mysqldump") {
        $cmd = Get-Command mysqldump -ErrorAction SilentlyContinue
        if ($cmd) { return $cmd.Source }
        foreach ($guess in @(
                "C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqldump.exe",
                "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe",
                "C:\Program Files (x86)\MySQL\MySQL Server 8.0\bin\mysqldump.exe"
            )) {
            if (Test-Path -LiteralPath $guess) { return (Resolve-Path -LiteralPath $guess).Path }
        }
        return $null
    }
    if (Test-Path -LiteralPath $Candidate) { return (Resolve-Path -LiteralPath $Candidate).Path }
    return $null
}

$dumpExe = Resolve-MysqldumpExe -Candidate $MysqldumpPath
if (-not $dumpExe) {
    throw "mysqldump not found. Install MySQL client or set -MysqldumpPath."
}

$repoRoot = Split-Path -Parent $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($OutFile)) {
    $stamp = (Get-Date).ToString("yyyyMMdd_HHmmss")
    $OutFile = Join-Path $repoRoot ("gallery_tables_export_" + $stamp + ".sql")
}
$OutFile = [System.IO.Path]::GetFullPath($OutFile)
$outDir = Split-Path -Parent $OutFile
if ($outDir -and -not (Test-Path -LiteralPath $outDir)) {
    New-Item -ItemType Directory -Path $outDir -Force | Out-Null
}

$dumpArgs = @(
    "--host=$DbHost",
    "--port=$Port",
    "--user=$User",
    "--password=$Password",
    "--default-character-set=utf8mb4",
    "--single-transaction",
    "--set-charset",
    "--complete-insert",
    "--hex-blob",
    "--routines=false",
    "--triggers",
    $Database
) + $GalleryTables

if ($DataOnly) { $dumpArgs += "--no-create-info" }
if (-not $NoDropTable -and -not $DataOnly) { $dumpArgs += "--add-drop-table" }

Write-Host "mysqldump: $dumpExe"
Write-Host "source: $Database at ${DbHost}:$Port"
Write-Host "tables: $($GalleryTables -join ', ')"
Write-Host "output: $OutFile"

$exportTime = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
$sqlFileName = [System.IO.Path]::GetFileName($OutFile)
$lines = New-Object System.Collections.Generic.List[string]
$lines.Add("-- Gallery export for DMS")
$lines.Add("-- time: $exportTime")
$lines.Add("-- database: $Database")
$lines.Add("-- file: $sqlFileName")
$lines.Add("")
$lines.Add("SET NAMES utf8mb4;")
$lines.Add("SET FOREIGN_KEY_CHECKS = 0;")
$lines.Add("SET SQL_MODE = 'NO_AUTO_VALUE_ON_ZERO';")
$lines.Add("")
$lines | Out-File -FilePath $OutFile -Encoding utf8

$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
try {
    & $dumpExe @dumpArgs 2>&1 | Out-File -FilePath $OutFile -Append -Encoding utf8
} finally {
    $ErrorActionPreference = $prevEap
}
if ($LASTEXITCODE -ne 0) {
    Remove-Item -LiteralPath $OutFile -Force -ErrorAction SilentlyContinue
    throw "mysqldump failed with exit code $LASTEXITCODE"
}

Add-Content -Path $OutFile -Encoding utf8 -Value ""
Add-Content -Path $OutFile -Encoding utf8 -Value "SET FOREIGN_KEY_CHECKS = 1;"
Add-Content -Path $OutFile -Encoding utf8 -Value "-- done"

$sizeMb = [math]::Round((Get-Item -LiteralPath $OutFile).Length / 1MB, 2)
Write-Host "done. size MB: $sizeMb"
Write-Host "path: $OutFile"
