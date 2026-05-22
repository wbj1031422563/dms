# Add MySQL 8.x bin to current Windows USER Path (new terminals pick it up).
$ErrorActionPreference = "Stop"
$candidates = @(
    "C:\Program Files\MySQL\MySQL Server 8.4\bin",
    "C:\Program Files\MySQL\MySQL Server 8.0\bin",
    "C:\Program Files (x86)\MySQL\MySQL Server 8.0\bin"
)
$mysqlBin = $null
foreach ($d in $candidates) {
    if (Test-Path (Join-Path $d "mysql.exe")) {
        $mysqlBin = $d
        break
    }
}
if (-not $mysqlBin) {
    throw "mysql.exe not found. Edit candidates in this script."
}

$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$parts = @()
if (-not [string]::IsNullOrWhiteSpace($userPath)) {
    $parts = $userPath.Split(";", [StringSplitOptions]::RemoveEmptyEntries)
}
$norm = { param($x) $x.TrimEnd("\/") }
foreach ($p in $parts) {
    if ((& $norm $p) -ieq (& $norm $mysqlBin)) {
        Write-Host "Already in user Path: $mysqlBin"
        exit 0
    }
}

$newPath = if ([string]::IsNullOrWhiteSpace($userPath)) { $mysqlBin } else { $userPath.TrimEnd(";") + ";" + $mysqlBin }
[Environment]::SetEnvironmentVariable("Path", $newPath, "User")
Write-Host "Added to user Path: $mysqlBin"
Write-Host "Restart the terminal, or refresh: `$env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')"
