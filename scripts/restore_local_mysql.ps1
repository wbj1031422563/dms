#Requires -Version 5.1
<#
.SYNOPSIS
  在本地 MySQL 中创建库 dms，并导入项目根目录下的 dms.sql（Navicat/MySQL 8 导出）。

.DESCRIPTION
  需已安装 MySQL 客户端（mysql.exe），且本机 MySQL 服务已启动。
  导入前会执行 DROP/CREATE 表（由 dms.sql 内语句决定），相当于覆盖目标库中的同名对象。

.PARAMETER MysqlPath
  mysql.exe 全路径；省略则在 PATH 中查找 mysql。

.PARAMETER DbHost
.PARAMETER Port
.PARAMETER User
.PARAMETER Password
.PARAMETER Database
  与 backend/conf/env.py 中 DATABASE_* 保持一致（默认库名 dms）。

.PARAMETER SqlPath
  dms.sql 路径；省略则使用「本脚本所在目录的上一级」下的 dms.sql（即仓库根目录）。
#>
param(
    [string]$MysqlPath = "mysql",
    [string]$DbHost = "127.0.0.1",
    [int]$Port = 3306,
    [string]$User = "root",
    [string]$Password = "123456",
    [string]$Database = "dms",
    [string]$SqlPath = ""
)

$ErrorActionPreference = "Stop"

function Resolve-MysqlExe {
    param([string]$Candidate)
    if ([string]::IsNullOrWhiteSpace($Candidate)) { return $null }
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

$mysqlExe = Resolve-MysqlExe -Candidate $MysqlPath
if (-not $mysqlExe) {
    throw "未找到 mysql 客户端。请安装 MySQL 或将 MysqlPath 设为 mysql.exe 的完整路径。"
}

$repoRoot = Split-Path -Parent $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($SqlPath)) {
    $SqlPath = Join-Path $repoRoot "dms.sql"
}
if (-not (Test-Path -LiteralPath $SqlPath)) {
    throw "找不到 SQL 文件: $SqlPath"
}

Write-Host "使用 mysql: $mysqlExe"
Write-Host "SQL 文件: $SqlPath"

$sqlFileFull = (Resolve-Path -LiteralPath $SqlPath).Path

$createDbSql = "CREATE DATABASE IF NOT EXISTS ``$Database`` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"

$commonArgs = @(
    "-h$DbHost",
    "-P$Port",
    "-u$User",
    "-p$Password",
    "--default-character-set=utf8mb4"
)

Write-Host "创建数据库（若不存在）: $Database ..."
& $mysqlExe @commonArgs -e $createDbSql
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "导入 dms.sql（耗时取决于文件大小）..."
$fso = New-Object -ComObject Scripting.FileSystemObject
$mysqlShort = $fso.GetFile($mysqlExe).ShortPath
$sqlShort = $fso.GetFile($sqlFileFull).ShortPath
$argLine = $mysqlShort + " " + (($commonArgs + @($Database)) -join " ") + " < " + $sqlShort
$proc = Start-Process -FilePath "cmd.exe" -ArgumentList @("/c", $argLine) -Wait -PassThru -NoNewWindow
if ($proc.ExitCode -ne 0) {
    throw "导入失败，退出码: $($proc.ExitCode)"
}

Write-Host "完成。请在 backend/conf/env.py 中将 DATABASE_HOST/PORT/USER/PASSWORD/NAME 指向上述连接后执行: python manage.py migrate（若仅需与备份一致可跳过未覆盖的迁移）。"
