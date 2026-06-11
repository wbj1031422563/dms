# DMS — CentOS 7 离线 Docker 部署指南

> 适用场景：目标服务器运行 CentOS 7，**无法访问互联网**，在本地 Windows 机器上构建并打包 Docker 镜像，通过 SFTP 或 U 盘传输到服务器后完成部署。

---

## 目录

1. [架构总览](#1-架构总览)
2. [前置条件](#2-前置条件)
3. [本地 Windows：构建并导出镜像](#3-本地-windows构建并导出镜像)
4. [传输文件到服务器](#4-传输文件到服务器)
5. [服务器：安装 Docker](#5-服务器安装-docker)
6. [服务器：加载镜像](#6-服务器加载镜像)
7. [服务器：配置环境变量](#7-服务器配置环境变量)
8. [服务器：配置后端参数](#8-服务器配置后端参数)
9. [服务器：启动所有服务](#9-服务器启动所有服务)
10. [服务器：初始化数据库](#10-服务器初始化数据库)
11. [MinIO 初始化](#11-minio-初始化)
12. [验证部署](#12-验证部署)
13. [日常运维](#13-日常运维)
14. [常见问题](#14-常见问题)

---

## 1. 架构总览

```
浏览器
  │
  ▼
Nginx (:8080)          → 静态前端 + 反代 /api/ 到 Django
  │
  ├── Django/Uvicorn (:8000)
  │       ├── MySQL 8.0  (:3306)
  │       ├── Redis 6.2  (:6379)
  │       └── MinIO      (:9000)
  │
  └── Celery Worker + Beat（与 Django 共用镜像）

MinIO Web Console (:9001)  → 浏览器可直接访问管理界面
```

### Docker 内网地址


| 服务        | 容器名             | 内网 IP       | 对外端口       |
| --------- | --------------- | ----------- | ---------- |
| Nginx 前端  | dvadmin3-web    | 177.10.0.11 | 8080       |
| Django 后端 | dvadmin3-django | 177.10.0.12 | 8000       |
| MySQL     | dvadmin3-mysql  | 177.10.0.13 | 3306       |
| Celery    | dvadmin3-celery | 177.10.0.14 | —          |
| Redis     | dvadmin3-redis  | 177.10.0.15 | 6379       |
| MinIO     | dvadmin3-minio  | 177.10.0.16 | 9000, 9001 |


---

## 2. 前置条件

### 本地 Windows 机器

- Docker Desktop 已安装并运行
- Node.js 16+ 已安装（`node -v` 验证）
- npm 或 yarn 已安装
- PowerShell 5.1+

### CentOS 7 服务器

- CentOS 7.6+（`cat /etc/centos-release` 查看）
- 至少 **4 GB 内存**，建议 8 GB
- 至少 **50 GB 磁盘**（镜像 + 数据库 + MinIO 存储）
- 已开放端口：`8080`、`9001`（控制台，可选对内）
- 有 sudo 权限的用户或 root 账号

---

## 3. 本地 Windows：构建并导出镜像

在项目根目录（`e:\cursor_workspace\dms`）打开 PowerShell，执行一键导出脚本：

```powershell
# 导出目录可自行修改
.\scripts\offline-docker\export-images.ps1 -ExportDir "E:\dms-offline-package"
```

脚本会自动完成以下步骤：


| 步骤       | 说明                                                                                                                |
| -------- | ----------------------------------------------------------------------------------------------------------------- |
| 构建前端     | 执行 `npm run build`，生成 `web/dist/`                                                                                 |
| 拉取基础镜像   | python:3.10.13-slim、nginx:1.25.3-alpine、mysql:8.0.35、redis:6.2.14-alpine、minio/minio:RELEASE.2024-01-16T16-07-38Z |
| 构建应用镜像   | `dms-django:v1`（Django + Celery）、`dms-nginx:v1`（Nginx + 前端）                                                       |
| 导出 tar 包 | 见下表                                                                                                               |


导出完成后，`E:\dms-offline-package\` 目录内容：

```
dms-all-images.tar          ← 所有镜像合集（推荐，一次 load）
dms-django-v1.tar           ← 仅 Django/Celery 镜像
dms-nginx-v1.tar            ← 仅 Nginx 前端镜像
dms-infra-mysql-redis-minio.tar  ← MySQL + Redis + MinIO
images-manifest.txt         ← 镜像清单
load-images.sh              ← 服务器端加载脚本
```

> **提示**：`dms-all-images.tar` 通常在 2–3 GB 左右，传输前确认磁盘空间充足。

---

## 4. 传输文件到服务器

需传输到服务器的内容：

```
本地                                     服务器目标路径
─────────────────────────────────────────────────────────
E:\dms-offline-package\dms-all-images.tar  → /opt/dms-deploy/
E:\dms-offline-package\load-images.sh     → /opt/dms-deploy/
项目根目录（整个 dms 文件夹）              → /opt/dms/
```

### 方式一：SFTP（推荐，有内网可达的 Windows 机器）

```powershell
# 使用 scp（Windows PowerShell 或 Git Bash）
scp -r "E:\dms-offline-package\*" root@<服务器IP>:/opt/dms-deploy/
scp -r "E:\cursor_workspace\dms" root@<服务器IP>:/opt/

# 或使用 WinSCP 图形界面工具
```

### 方式二：U 盘 / 移动硬盘

1. 将 `dms-offline-package\` 目录和整个 `dms\` 项目目录复制到移动硬盘
2. 插到服务器上，挂载后复制到目标路径

```bash
# 查看挂载的 U 盘设备
lsblk
# 挂载（以 /dev/sdb1 为例）
mkdir -p /mnt/usb
mount /dev/sdb1 /mnt/usb

cp -r /mnt/usb/dms-offline-package/* /opt/dms-deploy/
cp -r /mnt/usb/dms /opt/
```

---

## 5. 服务器：安装 Docker

> 如服务器已安装 Docker，可跳过此节。执行 `docker --version` 验证。

CentOS 7 无网环境需要提前在**有网络的机器**上下载 RPM 包，再拷贝到服务器安装。

### 5.1 在有网环境下载 Docker RPM（可在本地 Linux 虚拟机或同型服务器上操作）

```bash
# 添加 Docker 源（有网机器执行）
yum install -y yum-utils
yum-config-manager --add-repo https://download.docker.com/linux/centos/docker-ce.repo

# 仅下载不安装，将 RPM 包保存到 /tmp/docker-rpms/
mkdir -p /tmp/docker-rpms
yum install --downloadonly --downloaddir=/tmp/docker-rpms \
    docker-ce docker-ce-cli containerd.io docker-compose-plugin
```

将 `/tmp/docker-rpms/` 目录一并拷贝到目标服务器，然后：

### 5.2 在目标服务器安装

```bash
cd /tmp/docker-rpms/
rpm -ivh *.rpm --nodeps --force

# 启动并设为开机自启
systemctl start docker
systemctl enable docker

# 验证
docker --version
docker compose version
```

### 5.3 调整 Docker 数据目录（可选，磁盘空间不足时）

```bash
# 查看当前数据目录（默认 /var/lib/docker）
docker info | grep "Docker Root Dir"

# 修改为数据盘（如 /data/docker）
mkdir -p /data/docker
cat > /etc/docker/daemon.json <<'EOF'
{
  "data-root": "/data/docker"
}
EOF
systemctl restart docker
```

---

## 6. 服务器：加载镜像

```bash
cd /opt/dms-deploy/

# 加载所有镜像（约需 2–5 分钟）
docker load -i dms-all-images.tar

# 验证镜像已加载
docker images | grep -E 'dms-|mysql|redis|minio'
```

预期输出：

```
dms-django                  v1      ...
dms-nginx                   v1      ...
mysql                       8.0.35  ...
redis                       6.2.14-alpine  ...
minio/minio                 RELEASE.2024-01-16T16-07-38Z  ...
```

---

## 7. 服务器：配置环境变量

进入项目目录，创建 `.env` 文件（**请修改密码**）：

```bash
cd /opt/dms

cat > .env <<'EOF'
# MySQL root 密码（首次初始化后不可修改！）
MYSQL_PASSWORD=请替换为强密码

# Redis 密码
REDIS_PASSWORD=请替换为强密码

# MinIO 管理员账号（首次初始化后不可修改！）
MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=请替换为强密码(最少8位)
EOF
```

> **安全提示**：`.env` 文件包含敏感密码，不要提交到 Git，不要设置为 777 权限。
>
> ```bash
> chmod 600 .env
> ```

---

## 8. 服务器：配置后端参数

复制并编辑后端配置文件：

```bash
cp backend/conf/env.example.py backend/conf/env.py
vi backend/conf/env.py
```

按下方说明修改各项（`<服务器IP>` 替换为服务器的实际 IP 地址）：

```python
import os
from application.settings import BASE_DIR

# ── 数据库 ────────────────────────────────────────
DATABASE_ENGINE = "django.db.backends.mysql"
DATABASE_NAME   = 'dms'
DATABASE_HOST   = 'dvadmin3-mysql'   # Docker 容器名，勿改
DATABASE_PORT   = 3306
DATABASE_USER   = 'root'
DATABASE_PASSWORD = '与 .env 中 MYSQL_PASSWORD 保持一致'

TABLE_PREFIX = "dvadmin_"

# ── Redis ─────────────────────────────────────────
REDIS_DB          = 1
CELERY_BROKER_DB  = 3
REDIS_PASSWORD    = '与 .env 中 REDIS_PASSWORD 保持一致'
REDIS_HOST        = 'dvadmin3-redis'  # Docker 容器名，勿改
REDIS_URL         = f'redis://:{REDIS_PASSWORD}@{REDIS_HOST}:6379'

# ── MinIO ─────────────────────────────────────────
# MINIO_HOST 使用服务器实际 IP，因为浏览器需要直接访问（预签名 URL）
MINIO_HOST       = '<服务器IP>'       # ← 改为服务器实际 IP，如 192.168.1.100
MINIO_PORT       = 9000
MINIO_ACCESS_KEY = '与 .env 中 MINIO_ROOT_USER 保持一致'
MINIO_SECRET_KEY = '与 .env 中 MINIO_ROOT_PASSWORD 保持一致'
MINIO_BUCKET     = 'dms'
MINIO_SECURE     = False
MINIO_PATH       = 'media/'

# ── 功能开关 ──────────────────────────────────────
DEBUG                  = False         # 生产环境必须关闭
ALLOWED_HOSTS          = ["*"]         # 或指定服务器 IP / 域名
ENABLE_LOGIN_ANALYSIS_LOG = False      # 内网环境关闭，无法解析外部 IP
LOGIN_NO_CAPTCHA_AUTH  = False         # 生产环境建议开启验证码
```

> **为什么 MINIO_HOST 用服务器真实 IP？**
>
> Django 后端（容器内部）通过 Docker 内网访问 MinIO 没有问题，但 MinIO 生成的
> **预签名 URL**（用于前端直传/直下载）需要从用户浏览器可达的地址。如果写成
> 容器内网 IP（177.10.0.16），浏览器无法访问。因此统一使用服务器真实 IP，
> 同时在 docker-compose.minio.yml 中 MinIO 的 9000 端口已映射到宿主机。

---

## 9. 服务器：启动所有服务

```bash
cd /opt/dms

# 创建必要的目录（首次）
mkdir -p docker_env/mysql/data docker_env/mysql/logs docker_env/mysql/conf.d
mkdir -p docker_env/redis/data
mkdir -p docker_env/minio/data
mkdir -p logs/log
mkdir -p wheels

# 启动所有服务（后台运行）
docker compose -f docker-compose.minio.yml up -d

# 查看启动状态（等待约 30 秒让 MySQL 完全就绪）
docker compose -f docker-compose.minio.yml ps
```

预期所有服务状态为 `Up`：

```
NAME                 STATUS
dvadmin3-web         Up
dvadmin3-django      Up
dvadmin3-celery      Up
dvadmin3-mysql       Up
dvadmin3-redis       Up
dvadmin3-minio       Up
```

> 若 MySQL 还在初始化中，`dvadmin3-django` 和 `dvadmin3-celery` 可能会重启几次，属正常现象，等待 1–2 分钟后自动恢复。

---

## 10. 服务器：初始化数据库

```bash
cd /opt/dms

# 等待 MySQL 完全启动（看到 dvadmin3-mysql 状态为 healthy 或 Up 超过 30s）
docker compose -f docker-compose.minio.yml ps

# 执行数据库迁移
docker compose -f docker-compose.minio.yml exec dvadmin3-django python manage.py migrate

# 初始化基础数据（字典、系统配置、初始账号等）
docker compose -f docker-compose.minio.yml exec dvadmin3-django python manage.py init

# 若上面报错，可手动导入 SQL（二选一）
# docker compose -f docker-compose.minio.yml exec -T dvadmin3-mysql \
#   mysql -uroot -p${MYSQL_PASSWORD} dms < dms.sql
```

默认管理员账号：


| 字段  | 值             |
| --- | ------------- |
| 用户名 | `superadmin`  |
| 密码  | `admin123456` |


> **首次登录后请立即修改密码！**

---

## 11. MinIO 初始化

### 11.1 访问 MinIO Web 控制台

在浏览器打开：`http://<服务器IP>:9001`

使用 `.env` 中设置的 `MINIO_ROOT_USER` 和 `MINIO_ROOT_PASSWORD` 登录。

### 11.2 创建存储桶

1. 点击左侧 **Buckets** → **Create Bucket**
2. Bucket Name 填写 `dms`（需与 `env.py` 中 `MINIO_BUCKET` 一致）
3. 点击 **Create Bucket**

### 11.3 设置存储桶为公开读

> 如需前端直接访问 MinIO 中的文件（图片、文档预览等），桶需要设置公开读策略。

1. 点击 `dms` 桶 → **Access Policy** → **Add Access Rule**
2. 选择 **public**，前缀填 `*`，点击 **Add**

或通过命令行自动完成（后端已内置自动建桶逻辑）：

```bash
# Django 首次上传文件时会自动创建 bucket 并设置公开读策略
# 也可手动触发初始化
docker compose -f docker-compose.minio.yml exec dvadmin3-django \
    python manage.py init_gallery_storage_config
```

### 11.4 验证 MinIO 连通性

```bash
# 在 Django 容器内验证能否连接 MinIO
docker compose -f docker-compose.minio.yml exec dvadmin3-django \
    python -c "
from minio import Minio
from django.conf import settings
import django, os
os.environ['DJANGO_SETTINGS_MODULE'] = 'application.settings'
django.setup()
c = Minio(settings.MINIO_ENDPOINT, settings.MINIO_ACCESS_KEY, settings.MINIO_SECRET_KEY, secure=False)
print('buckets:', [b.name for b in c.list_buckets()])
print('MinIO 连通正常')
"
```

---

## 12. 验证部署

### 12.1 服务健康检查

```bash
# 查看所有容器状态
docker compose -f docker-compose.minio.yml ps

# 查看各服务日志（最近 50 行）
docker compose -f docker-compose.minio.yml logs --tail=50 dvadmin3-django
docker compose -f docker-compose.minio.yml logs --tail=50 dvadmin3-minio
docker compose -f docker-compose.minio.yml logs --tail=50 dvadmin3-mysql
```

### 12.2 接口连通性

```bash
# 测试 Django 后端（应返回 {"code":2000,...} 类 JSON）
curl http://localhost:8000/api/system/user/info/ -H "Authorization: Bearer xxx"

# 测试 Nginx 代理（应返回同上）
curl http://localhost:8080/api/system/user/info/

# 测试 MinIO S3 接口
curl http://localhost:9000/minio/health/live
# 正常返回 HTTP 200
```

### 12.3 浏览器访问


| 地址                    | 说明        |
| --------------------- | --------- |
| `http://<服务器IP>:8080` | DMS 前端主页  |
| `http://<服务器IP>:9001` | MinIO 控制台 |


---

## 13. 日常运维

### 13.1 常用命令

```bash
cd /opt/dms

# 查看运行状态
docker compose -f docker-compose.minio.yml ps

# 重启单个服务
docker compose -f docker-compose.minio.yml restart dvadmin3-django
docker compose -f docker-compose.minio.yml restart dvadmin3-celery

# 停止全部服务（数据不丢失）
docker compose -f docker-compose.minio.yml down

# 启动全部服务
docker compose -f docker-compose.minio.yml up -d

# 查看日志（实时）
docker compose -f docker-compose.minio.yml logs -f dvadmin3-django
```

### 13.2 更新前端

```bash
# 在本地 Windows 重新 npm build，将 web/dist/ 传到服务器覆盖
rsync -avz --delete web/dist/ root@<服务器IP>:/opt/dms/web/dist/

# 无需重启容器，刷新浏览器即生效（注意浏览器缓存）
```

### 13.3 更新后端代码

```bash
# 将修改后的 backend/ 传到服务器
rsync -avz backend/ root@<服务器IP>:/opt/dms/backend/

# 重启 Django 和 Celery
docker compose -f docker-compose.minio.yml restart dvadmin3-django dvadmin3-celery

# 如有新的数据库迁移
docker compose -f docker-compose.minio.yml exec dvadmin3-django python manage.py migrate
```

### 13.4 更新 Nginx 配置

```bash
# 修改 docker_env/nginx/my.conf 并传到服务器后执行
docker compose -f docker-compose.minio.yml exec dvadmin3-web nginx -s reload
```

### 13.5 数据库备份

```bash
# 备份 MySQL 数据
docker compose -f docker-compose.minio.yml exec dvadmin3-mysql \
    mysqldump -uroot -p${MYSQL_PASSWORD} dms > /opt/backup/dms-$(date +%Y%m%d).sql

# 备份 MinIO 数据（直接打包数据目录）
tar -czf /opt/backup/minio-$(date +%Y%m%d).tar.gz docker_env/minio/data/
```

---

## 14. 常见问题

### Q1：Django 容器一直重启，日志显示数据库连接失败

**原因**：MySQL 容器首次启动需要初始化数据，耗时约 30–60 秒。

**解决**：等待 MySQL 完全就绪后，容器会自动恢复。也可手动重启：

```bash
docker compose -f docker-compose.minio.yml restart dvadmin3-django dvadmin3-celery
```

---

### Q2：MinIO 文件上传成功，但前端无法预览/下载

**原因**：`env.py` 中 `MINIO_HOST` 配置为容器内网 IP（177.10.0.16），浏览器无法访问。

**解决**：将 `MINIO_HOST` 改为服务器的**真实 IP 地址**（必须从浏览器可达），然后重启 Django：

```bash
# 编辑 backend/conf/env.py，修改 MINIO_HOST 后
docker compose -f docker-compose.minio.yml restart dvadmin3-django dvadmin3-celery
```

---

### Q3：MinIO 存储桶 `dms` 不存在，上传报错

**解决**：手动创建桶或执行管理命令：

```bash
docker compose -f docker-compose.minio.yml exec dvadmin3-django \
    python manage.py init_gallery_storage_config
```

---

### Q4：执行 `docker compose` 报 `command not found`

CentOS 7 的旧版 Docker 使用 `docker-compose`（带连字符），新版使用 `docker compose`（插件式）。

```bash
# 检查版本
docker-compose --version   # 旧版
docker compose version     # 新版插件

# 如使用旧版，将本指南中的 docker compose 替换为 docker-compose
```

---

### Q5：`docker load` 后镜像列表为空

```bash
# 确认 tar 包完整性（文件大小是否正常）
ls -lh /opt/dms-deploy/dms-all-images.tar

# 重新加载
docker load -i /opt/dms-deploy/dms-all-images.tar

# 查看所有本地镜像
docker images
```

---

### Q6：端口 8080 / 9000 / 9001 无法从外部访问

CentOS 7 默认开启 firewalld，需要放行端口：

```bash
# 开放端口
firewall-cmd --permanent --add-port=8080/tcp
firewall-cmd --permanent --add-port=9000/tcp
firewall-cmd --permanent --add-port=9001/tcp
firewall-cmd --reload

# 验证
firewall-cmd --list-ports
```

---

### Q7：首次 `migrate` 报 `Table already exists`

说明数据库已有旧数据，使用 `--fake-initial` 跳过已存在的表：

```bash
docker compose -f docker-compose.minio.yml exec dvadmin3-django \
    python manage.py migrate --fake-initial
```

---

## 附录：文件目录说明

部署完成后，服务器上 `/opt/dms/` 目录结构如下：

```
/opt/dms/
├── .env                        ← 密码配置（600 权限）
├── docker-compose.minio.yml    ← 部署使用的 Compose 文件
├── backend/
│   ├── conf/env.py             ← 后端运行配置（已修改）
│   └── ...
├── web/dist/                   ← 前端构建产物（Nginx 直接 serve）
├── docker_env/
│   ├── nginx/my.conf           ← Nginx 配置
│   ├── mysql/data/             ← MySQL 数据（持久化）
│   ├── redis/data/             ← Redis 持久化数据
│   └── minio/data/             ← MinIO 对象存储数据（持久化）
├── logs/log/                   ← Django / Celery 运行日志
└── wheels/                     ← 离线 pip 包（按需放入）
```

