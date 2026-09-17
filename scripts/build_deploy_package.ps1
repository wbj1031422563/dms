# DMS 部署包构建脚本
# 在 Windows 上运行，生成可部署到 CentOS 7 服务器的 tar.gz
$ErrorActionPreference = "Stop"
$ROOT = Split-Path -Parent $PSScriptRoot
$OUTPUT = Join-Path $ROOT "..\..\dms-deploy-package"
$TIMESTAMP = Get-Date -Format "yyyyMMdd_HHmmss"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  DMS 服务器部署包构建" -ForegroundColor Cyan
Write-Host "  时间: $TIMESTAMP" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

# ── 1. 构建前端 ──────────────────────────────────
Write-Host "`n[1/4] 构建前端 dist..." -ForegroundColor Yellow
$webDir = Join-Path $ROOT "web"
if (Test-Path (Join-Path $webDir "package.json")) {
    Set-Location $webDir
    npm run build
    if ($LASTEXITCODE -ne 0) {
        Write-Host "前端构建失败!" -ForegroundColor Red
        exit 1
    }
    Write-Host "  前端构建完成" -ForegroundColor Green
} else {
    Write-Host "  跳过 (package.json 不存在)" -ForegroundColor Yellow
}
Set-Location $ROOT

# ── 2. 准备输出目录 ──────────────────────────────
Write-Host "`n[2/4] 准备输出目录..." -ForegroundColor Yellow

$PKG = Join-Path $OUTPUT "dms-deploy-$TIMESTAMP"
$PKG_BACKEND = Join-Path $PKG "backend"
$PKG_WEB = Join-Path $PKG "web"
$PKG_SCRIPTS = Join-Path $PKG "scripts"

# 清理旧输出
if (Test-Path $PKG) { Remove-Item -Recurse -Force $PKG }
New-Item -ItemType Directory -Force -Path $PKG_BACKEND, $PKG_WEB, $PKG_SCRIPTS | Out-Null

# ── 3. 复制后端源码 ──────────────────────────────
Write-Host "`n[3/4] 复制后端源码..." -ForegroundColor Yellow

$backendSrc = Join-Path $ROOT "backend"
$excludeDirs = @("__pycache__", ".git", "media", "static", "*.egg-info")
$excludeFiles = @("*.pyc", "*.pyo", "db.sqlite3", "celerybeat-schedule*")

# 使用 robocopy 复制（排除缓存和本地文件）
$robocopyArgs = @(
    $backendSrc, $PKG_BACKEND,
    "/E", "/NFL", "/NDL", "/NJH", "/NJS",
    "/XD", "__pycache__", "media", "static",
    "/XF", "*.pyc", "*.pyo", "db.sqlite3"
)
& robocopy @robocopyArgs
# robocopy 返回码 >= 8 表示错误
if ($LASTEXITCODE -ge 8) {
    Write-Host "  robocopy 出错 (exit: $LASTEXITCODE)" -ForegroundColor Red
} else {
    Write-Host "  后端源码复制完成" -ForegroundColor Green
}

# 替换 conf/env.py 为服务器版本
$serverEnv = Join-Path $ROOT "scripts\server_env.py"
$targetEnv = Join-Path $PKG_BACKEND "conf\env.py"
if (Test-Path $serverEnv) {
    Copy-Item -Force $serverEnv $targetEnv
    Write-Host "  已替换 conf/env.py → 服务器生产配置" -ForegroundColor Green
} else {
    Write-Host "  警告: server_env.py 不存在，使用本地 env.py" -ForegroundColor Yellow
}

# ── 4. 复制前端 dist ──────────────────────────────
Write-Host "`n[4/4] 复制前端 dist..." -ForegroundColor Yellow
$distSrc = Join-Path $ROOT "web\dist"
if (Test-Path $distSrc) {
    Copy-Item -Recurse -Force "$distSrc\*" $PKG_WEB
    Write-Host "  前端 dist 复制完成" -ForegroundColor Green
} else {
    Write-Host "  错误: web/dist 不存在，请先构建前端!" -ForegroundColor Red
    exit 1
}

# ── 复制部署脚本 ──────────────────────────────────
# 创建服务器端部署脚本
$deployScript = @'
#!/bin/bash
# DMS 服务器一键部署脚本
# 在服务器上以 root 执行: bash /opt/dms-deploy/scripts/deploy.sh
set -e

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="/opt/dms-backups/dms_${TIMESTAMP}"
DEPLOY_DIR="$(cd "$(dirname "$0")/.." && pwd)"

echo "========================================"
echo "  DMS 服务器部署"
echo "  时间: ${TIMESTAMP}"
echo "  来源: ${DEPLOY_DIR}"
echo "========================================"

# 1. 备份现有后端
if [ -d /opt/dms/backend ]; then
    echo "[1/6] 备份现有后端..."
    mkdir -p "${BACKUP_DIR}"
    cp -r /opt/dms/backend "${BACKUP_DIR}/backend"
    echo "  已备份到 ${BACKUP_DIR}"
else
    echo "[1/6] 无现有后端，跳过备份"
fi

# 2. 停止服务
echo "[2/6] 停止服务..."
systemctl stop dms-backend dms-celery 2>/dev/null || true
sleep 2

# 3. 部署后端
echo "[3/6] 部署后端..."
# 保留旧的 env.py 中的数据库密码等敏感信息（如果存在）
if [ -f /opt/dms/backend/conf/env.py ]; then
    cp /opt/dms/backend/conf/env.py /tmp/env.py.bak
fi

# 清理旧文件
rm -rf /opt/dms/backend
cp -r "${DEPLOY_DIR}/backend" /opt/dms/backend

# 恢复 env.py（如果有备份且想保留旧配置）
# 如果要用新配置，注释下面两行
# if [ -f /tmp/env.py.bak ]; then
#     cp /tmp/env.py.bak /opt/dms/backend/conf/env.py
# fi

# 清理缓存
find /opt/dms/backend -name "*.pyc" -delete
find /opt/dms/backend -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true

echo "  后端部署完成"

# 4. 部署前端
echo "[4/6] 部署前端..."
rm -rf /opt/dms/web/dist
cp -r "${DEPLOY_DIR}/web" /opt/dms/web/dist
echo "  前端部署完成"

# 5. 验证 Python 导入
echo "[5/6] 验证 Python 导入..."
cd /opt/dms/backend
/opt/dms/venv/bin/python -c "
import os, sys
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'application.settings')
sys.path.insert(0, '.')
import django; django.setup()
print('  Django 初始化 OK')
from django.test.client import Client
c = Client()
resp = c.get('/api/init/settings/')
assert resp.status_code == 200, f'Status: {resp.status_code}'
print('  请求测试 OK (200)')
"
echo "  验证通过"

# 6. 重启服务
echo "[6/6] 重启服务..."
systemctl restart dms-backend dms-celery
sleep 3

# 最终测试
echo ""
echo "========================================"
echo "  部署完成!"
echo "========================================"
echo "  服务状态:"
systemctl status dms-backend --no-pager | head -3
echo ""
echo "  HTTP 测试:"
curl -s -o /dev/null -w "  HTTP %{http_code}" http://127.0.0.1:8000/api/init/settings/
echo ""
echo "  备份目录: ${BACKUP_DIR}"
'@
$deployScript | Out-File -Encoding ASCII -FilePath (Join-Path $PKG_SCRIPTS "deploy.sh")
Write-Host "  部署脚本已生成" -ForegroundColor Green

# ── 计算大小 ──────────────────────────────────────
Write-Host "`n========================================" -ForegroundColor Cyan
Write-Host "  打包汇总" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

$backendSize = (Get-ChildItem -Recurse $PKG_BACKEND | Measure-Object -Property Length -Sum).Sum / 1MB
$webSize = (Get-ChildItem -Recurse $PKG_WEB | Measure-Object -Property Length -Sum).Sum / 1MB
Write-Host "  后端: $([math]::Round($backendSize, 1)) MB"
Write-Host "  前端: $([math]::Round($webSize, 1)) MB"
Write-Host "  输出: $PKG"
Write-Host ""
Write-Host "  下一步:" -ForegroundColor Yellow
Write-Host "  1. 将 $PKG 整个目录传到服务器 /opt/"
Write-Host "  2. 服务器上执行: bash /opt/dms-deploy-${TIMESTAMP}/scripts/deploy.sh"
