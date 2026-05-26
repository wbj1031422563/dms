#Requires -Version 5.1
<#
.SYNOPSIS
  将 export_gallery_tables.ps1 生成的 SQL 导入到目标 MySQL 库。

.EXAMPLE
  .\scripts\import_gallery_tables.ps1 -SqlPath .\gallery_tables_export_20260101_120000.sql -Database dms
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$SqlPath,
    [string]$MysqlPath = "mysql",
    [string]$DbHost = "127.0.0.1",
    [int]$Port = 3306,
    [string]$User = "root",
    [string]$Password = "123456",
    [string]$Database = "dms"
)

$ErrorActionPreference = "Stop"

function Resolve-MysqlExe {
    param([string]$Candidate)
    if ($Candidate -eq "mysql") {
        $cmd = Get-Command mysql -ErrorAction SilentlyContinue
        if ($cmd) { return $cmd.Source }
        foreach ($guess in @(
                "C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe",
                "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe",
                "C:\Program Files (x86)\MySQL\MySQL Server 8.0\bin\mysql.exe"
            )) {
            if (Test-Path -LiteralPath $guess) { return (Resolve-Path -LiteralPath $guess).Path }
        }
        return $null
    }
    if (Test-Path -LiteralPath $Candidate) { return (Resolve-Path -LiteralPath $Candidate).Path }
    return $null
}

if (-not (Test-Path -LiteralPath $SqlPath)) {
    throw "找不到 SQL 文件: $SqlPath"
}

$mysqlExe = Resolve-MysqlExe -Candidate $MysqlPath
if (-not $mysqlExe) {
    throw "未找到 mysql 客户端。"
}

$sqlFileFull = (Resolve-Path -LiteralPath $SqlPath).Path
$commonArgs = @("--host=$DbHost", "--port=$Port", "--user=$User", "--password=$Password", "--default-character-set=utf8mb4")

Write-Host "使用 mysql: $mysqlExe"
Write-Host "目标库: $Database"
Write-Host "SQL: $sqlFileFull"

$createDbSql = "CREATE DATABASE IF NOT EXISTS ``$Database`` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
& $mysqlExe @commonArgs -e $createDbSql
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "导入中（若含 DROP TABLE 将覆盖目标库中同名图库表）..."
$fso = New-Object -ComObject Scripting.FileSystemObject
$mysqlShort = $fso.GetFile($mysqlExe).ShortPath
$sqlShort = $fso.GetFile($sqlFileFull).ShortPath
$argLine = $mysqlShort + " " + (($commonArgs + @($Database)) -join " ") + " < " + $sqlShort
$proc = Start-Process -FilePath "cmd.exe" -ArgumentList @("/c", $argLine) -Wait -PassThru -NoNewWindow
if ($proc.ExitCode -ne 0) {
    throw "导入失败，退出码: $($proc.ExitCode)"
}

Write-Host "完成。请确认 backend/media/gallery 或 MinIO 中图片文件已一并迁移。"
