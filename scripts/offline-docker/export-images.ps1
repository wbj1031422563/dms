# DMS 离线 Docker 镜像一键拉取、构建、导出
# 用法: .\scripts\offline-docker\export-images.ps1 -ExportDir "E:\下载-wbj"

param(
    [string]$ExportDir = "E:\下载-wbj",
    [string]$ProjectRoot = (Resolve-Path "$PSScriptRoot\..\..").Path
)

$ErrorActionPreference = "Stop"
Set-Location $ProjectRoot

# 固定版本，与 docker-compose.prod.yml / 部署文档一致
$Images = @{
    PythonBase   = "python:3.10.13-slim"
    NginxBase    = "nginx:1.25.3-alpine"
    MySQL        = "mysql:8.0.35"
    Redis        = "redis:6.2.14-alpine"
    MinIO        = "minio/minio:RELEASE.2024-01-16T16-07-38Z"
    DjangoApp    = "dms-django:v1"
    NginxApp     = "dms-nginx:v1"
}

if (-not (Test-Path $ExportDir)) {
    New-Item -ItemType Directory -Path $ExportDir -Force | Out-Null
}

Write-Host "========================================" -ForegroundColor Cyan
Write-Host " DMS 离线镜像导出" -ForegroundColor Cyan
Write-Host " 项目目录: $ProjectRoot" -ForegroundColor Cyan
Write-Host " 导出目录: $ExportDir" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

# 1. 构建前端
Write-Host "`n[1/5] 构建前端 web/dist ..." -ForegroundColor Yellow
if (-not (Test-Path "web\dist\index.html")) {
    Push-Location web
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "前端构建失败" }
    Pop-Location
} else {
    Write-Host "  web/dist 已存在，跳过 npm build（删除 dist 可强制重建）"
}

# 2. 拉取基础镜像
Write-Host "`n[2/5] 拉取基础镜像 ..." -ForegroundColor Yellow
$Mirror = "docker.m.daocloud.io"
function Pull-Image {
    param([string]$Image)
    Write-Host "  pulling $Image ..."
    docker pull $Image
    if ($LASTEXITCODE -eq 0) { return }
    # Docker Hub 超时时回退到 DaoCloud 镜像
    $parts = $Image -split '/', 2
    if ($parts.Length -eq 2) {
        $mirrorImg = "$Mirror/$($parts[0])/$($parts[1])"
    } else {
        $mirrorImg = "$Mirror/library/$Image"
    }
    Write-Host "  回退镜像: $mirrorImg" -ForegroundColor DarkYellow
    docker pull $mirrorImg
    if ($LASTEXITCODE -ne 0) { throw "拉取 $Image 失败" }
    docker tag $mirrorImg $Image
}

foreach ($img in @($Images.PythonBase, $Images.NginxBase, $Images.MySQL, $Images.Redis, $Images.MinIO)) {
    Pull-Image $img
}

# 3. 构建应用镜像
Write-Host "`n[3/5] 构建应用镜像 ..." -ForegroundColor Yellow
Write-Host "  building $($Images.DjangoApp) ..."
docker build -t $Images.DjangoApp -f scripts/offline-docker/Dockerfile.django .
if ($LASTEXITCODE -ne 0) { throw "构建 Django 镜像失败" }

Write-Host "  building $($Images.NginxApp) ..."
docker build -t $Images.NginxApp -f scripts/offline-docker/Dockerfile.nginx .
if ($LASTEXITCODE -ne 0) { throw "构建 Nginx 镜像失败" }

# 4. 导出镜像
$AllImages = @(
    $Images.DjangoApp,
    $Images.NginxApp,
    $Images.MySQL,
    $Images.Redis,
    $Images.MinIO
)

$TarAll = Join-Path $ExportDir "dms-all-images.tar"
$TarDjango = Join-Path $ExportDir "dms-django-v1.tar"
$TarNginx = Join-Path $ExportDir "dms-nginx-v1.tar"
$TarInfra = Join-Path $ExportDir "dms-infra-mysql-redis-minio.tar"

Write-Host "`n[4/5] 导出镜像到 $ExportDir ..." -ForegroundColor Yellow

Write-Host "  导出合集: dms-all-images.tar"
docker save -o $TarAll @AllImages
if ($LASTEXITCODE -ne 0) { throw "导出合集失败" }

Write-Host "  导出 Django/Celery: dms-django-v1.tar"
docker save -o $TarDjango $Images.DjangoApp

Write-Host "  导出 Nginx: dms-nginx-v1.tar"
docker save -o $TarNginx $Images.NginxApp

Write-Host "  导出基础设施: dms-infra-mysql-redis-minio.tar"
docker save -o $TarInfra $Images.MySQL, $Images.Redis, $Images.MinIO

# 5. 生成清单与加载脚本
Write-Host "`n[5/5] 生成清单与离线加载脚本 ..." -ForegroundColor Yellow

$Manifest = @"
DMS 离线 Docker 镜像清单
生成时间: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
项目路径: $ProjectRoot

========================================
一、镜像列表（运行时共 5 个镜像，6 个服务）
========================================

| 镜像名 | 用途 | 对应服务 |
|--------|------|----------|
| dms-django:v1 | Python 3.10 + Django + Celery 依赖 | dvadmin3-django、dvadmin3-celery |
| dms-nginx:v1 | Nginx 1.25 + 前端静态文件 | dvadmin3-web |
| mysql:8.0.35 | MySQL 8.0 数据库 | dvadmin3-mysql |
| redis:6.2.14-alpine | Redis 6.2 缓存/消息队列 | dvadmin3-redis |
| minio/minio:RELEASE.2024-01-16T16-07-38Z | MinIO 对象存储 | dvadmin3-minio（需 compose 中追加） |

说明:
- Celery 不是独立镜像，与 Django 共用 dms-django:v1
- Python/Django 环境已打入 dms-django:v1（Python 3.10.13，非 3.11/3.12）
- 前端已打入 dms-nginx:v1；生产环境也可通过 volume 挂载 web/dist 热更新

========================================
二、导出文件
========================================

| 文件 | 内容 |
|------|------|
| dms-all-images.tar | 上述全部 5 个镜像（推荐，一次 load） |
| dms-django-v1.tar | 仅 Django/Celery |
| dms-nginx-v1.tar | 仅 Nginx 前端 |
| dms-infra-mysql-redis-minio.tar | MySQL + Redis + MinIO |

========================================
三、离线 CentOS 7 服务器导入
========================================

# 1. 导入全部镜像
docker load -i dms-all-images.tar

# 2. 验证
docker images | grep -E 'dms-|mysql|redis|minio'

# 3. 将项目代码拷贝到服务器后，参考 docs/CentOS7-Docker部署指南.md 部署
docker compose -f docker-compose.prod.yml up -d

========================================
四、镜像大小参考
"@

$Manifest | Out-File -FilePath (Join-Path $ExportDir "images-manifest.txt") -Encoding utf8

# 追加文件大小
Get-ChildItem $ExportDir -Filter "*.tar" | ForEach-Object {
    $sizeMB = [math]::Round($_.Length / 1MB, 1)
    Add-Content (Join-Path $ExportDir "images-manifest.txt") "  $($_.Name)  $sizeMB MB"
}

# Linux 加载脚本
@'
#!/bin/bash
# 在离线 CentOS 7 服务器上执行
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
echo "正在导入 DMS 全部镜像..."
docker load -i "$DIR/dms-all-images.tar"
echo ""
echo "已导入镜像:"
docker images | grep -E 'dms-|mysql|redis|minio'
echo ""
echo "下一步: 将 dms 项目代码拷贝到服务器，配置 backend/conf/env.py 和 .env 后执行:"
echo "  docker compose -f docker-compose.prod.yml up -d"
'@ | Out-File -FilePath (Join-Path $ExportDir "load-images.sh") -Encoding utf8 -NoNewline

Write-Host "`n========================================" -ForegroundColor Green
Write-Host " 导出完成!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Get-ChildItem $ExportDir | Format-Table Name, @{N='Size(MB)';E={[math]::Round($_.Length/1MB,1)}}
