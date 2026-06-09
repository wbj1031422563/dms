# DMS CentOS 7 内网离线部署与运维手册

> 适用场景：CentOS 7 服务器无法访问外网，通过联网设备经 **WEB_SFTP / U 盘** 摆渡代码与安装包  
> 项目：django-vue3-admin (DMS)  
> 技术栈：Django 4.2 + Vue 3 + MySQL 8.0 + Redis + Celery + Nginx  
> 日期：2026-06-08

---

## 目录

1. [部署方案选择](#一部署方案选择)
2. [总体架构与原则](#二总体架构与原则)
3. [服务器目录规划](#三服务器目录规划)
4. [首次全量部署](#四首次全量部署)
5. [日常增量更新](#五日常增量更新)
6. [文件存储方案](#六文件存储方案)
7. [生产环境配置](#七生产环境配置)
8. [服务管理与验证](#八服务管理与验证)
9. [回滚与故障排查](#九回滚与故障排查)
10. [安全检查清单](#十安全检查清单)
11. [附录：脚本与命令速查](#十一附录脚本与命令速查)

---

## 一、部署方案选择

### 1.1 推荐结论

**CentOS 7 + 纯内网 + SFTP 摆渡 → 优先采用「源码部署（裸机 + systemd）」，不以 Docker 镜像为主方案。**

| 对比项          | 源码部署（推荐）                      | Docker 镜像部署                            |
| --------------- | ------------------------------------- | ------------------------------------------ |
| CentOS 7 兼容性 | ✅ 文档已验证                         | ⚠️ 仅支持 Docker ≤ 20.10，内核 3.10 限制多 |
| SFTP 传包大小   | ✅ 增量包通常几 MB～几十 MB           | ❌ 镜像 tar 常达数百 MB～GB                |
| 日常功能更新    | ✅ 替换 backend/dist + migrate + 重启 | ❌ 需重打镜像、load、重启容器              |
| 首次部署复杂度  | 中等（装 Python/MySQL/Redis/Nginx）   | 较高（镜像 + compose + 卷）                |
| 数据与代码分离  | ✅ media/MySQL 独立，代码随时替换     | ✅ 可以，但卷管理更复杂                    |
| 适合场景        | 单台/少量内网服务器、频繁小更新       | 多台同构环境、团队熟悉 Docker 集群         |

### 1.2 两种路径说明

```
方案 A：源码部署（本文档主方案，推荐）
  外网构建前端 → SFTP 传 backend + dist + wheels
  内网：Python venv + systemd + Nginx + MySQL + Redis

方案 B：Docker 镜像部署（备选，CentOS 7 非首选）
  外网 docker build + docker save
  内网：Docker 20.10 + docker load + compose up
  详见 docs/项目环境分析与内网部署方案.md
```

### 1.3 核心原则

1. **前端永远在外网（Windows）构建**，内网服务器不需要 Node.js
2. **数据与代码分离**：MySQL、`media/`（或 MinIO）长期保留，程序可随时替换
3. **首次全量、日常增量**：不要每次更新都重打全量包
4. **生产 `env.py` 不打包进更新包**，密码与地址在服务器本地单独维护

---

## 二、总体架构与原则

```
┌──────────────────────────────┐         WEB_SFTP / U 盘          ┌─────────────────────────────────┐
│  外网 Windows（有网）           │  ────────────────────────────→  │  CentOS 7 内网（无网）           │
│                              │                                  │                                 │
│  npm run build  →  dist/     │                                  │  Nginx (:80)  →  前端静态文件    │
│  pip download   →  wheels/   │                                  │  Uvicorn (:8000) → Django API  │
│  打 tar.gz 增量/全量包        │                                  │  MySQL (:3306)                  │
│                              │                                  │  Redis (:6379)                  │
│                              │                                  │  Celery Worker + Beat           │
└──────────────────────────────┘                                  │  media/ 或 MinIO（文件存储）    │
                                                                  └─────────────────────────────────┘
```

**服务端口清单：**

| 服务              | 端口        | 说明             |
| ----------------- | ----------- | ---------------- |
| Nginx（用户入口） | 80          | 需防火墙放行     |
| Django / Uvicorn  | 8000        | 仅内网，可不对外 |
| MySQL             | 3306        | 仅内网           |
| Redis             | 6379        | 仅内网           |
| MinIO（可选）     | 9000 / 9001 | 控制台 9001      |

---

## 三、服务器目录规划

首次部署前，在 CentOS 7 上创建标准目录：

```bash
sudo mkdir -p /opt/dms/{backend,web/dist,media,static,logs}
sudo mkdir -p /opt/dms/incoming          # SFTP 上传区（只传到这里，不直接覆盖运行目录）
sudo mkdir -p /opt/dms/releases          # 按版本/时间戳归档
sudo mkdir -p /opt/dms/backup            # 数据库与配置备份
sudo mkdir -p /opt/setup/{wheels,rpms}   # 首次安装离线包（长期保留）
```

| 路径                      | 用途                                   |
| ------------------------- | -------------------------------------- |
| `/opt/dms/backend/`       | Django 后端源码                        |
| `/opt/dms/web/dist/`      | 前端构建产物                           |
| `/opt/dms/backend/media/` | 本地文件存储（`FILE_ENGINE=local` 时） |
| `/opt/dms/incoming/`      | SFTP 上传压缩包                        |
| `/opt/dms/releases/`      | 每次更新解压后的归档，便于回滚         |
| `/opt/dms/backup/`        | mysqldump 备份                         |
| `/opt/setup/wheels/`      | Python 离线 whl 包                     |
| `/opt/setup/rpms/`        | CentOS RPM 离线包                      |

---

## 四、首次全量部署

### 4.1 外网 Windows：准备全量安装包

#### 4.1.1 构建前端

```powershell
cd dms\web
npm install
npm run build
# 产物：web\dist\
```

#### 4.1.2 下载 Python 离线依赖

```powershell
cd dms\backend
mkdir wheels
pip download -r requirements.txt -d wheels
```

> 若部分 whl 在 Windows 下载后在 CentOS 7 不兼容，需在有网的 **CentOS 7 虚拟机** 上重新 `pip download`（manylinux2014 格式）。

#### 4.1.3 下载 Python 3.10 源码

CentOS 7 自带 Python 3.6，Django 4.2 要求 Python ≥ 3.8，需编译安装 Python 3.10.13：

```
https://mirrors.huaweicloud.com/python/3.10.13/Python-3.10.13.tgz
```

#### 4.1.4 下载 CentOS RPM 离线包

在**有网的 CentOS 7 虚拟机**上执行（详见 `docs/CentOS离线部署指南.md` 第 2.4 节）：

```bash
sudo yum install -y yum-utils epel-release
mkdir -p /tmp/offline-rpms && cd /tmp/offline-rpms

yumdownloader --resolve --destdir=./ \
  nginx gcc gcc-c++ make mysql-devel libffi-devel openssl-devel \
  bzip2-devel zlib-devel readline-devel sqlite-devel pcre pcre-devel

yumdownloader --resolve --destdir=./mysql_rpms mysql-community-server
yumdownloader --resolve --destdir=./redis_rpms redis

tar -czf dms-offline-rpms.tar.gz /tmp/offline-rpms/
```

#### 4.1.5 整理全量包并压缩

```powershell
mkdir dms-full-deploy
xcopy /E /I backend dms-full-deploy\backend
xcopy /E /I web\dist dms-full-deploy\dist
xcopy /E /I backend\wheels dms-full-deploy\wheels
copy dms.sql dms-full-deploy\
copy Python-3.10.13.tgz dms-full-deploy\

tar -czf dms-full-v1.0.0.tar.gz dms-full-deploy
```

**全量包内容清单：**

```
dms-full-deploy/
├── backend/              # Django 后端完整源码
├── dist/                 # 前端构建产物
├── wheels/               # Python 离线 whl
├── dms.sql               # 初始数据库（Git 仓库 develop 分支）
└── Python-3.10.13.tgz    # Python 源码（RPM 包单独传）
```

#### 4.1.6 通过 WEB_SFTP 上传

上传到内网服务器：`/opt/dms/incoming/dms-full-v1.0.0.tar.gz`  
RPM 包上传到：`/opt/setup/rpms/`

---

### 4.2 内网 CentOS 7：安装基础环境

#### 4.2.1 解压全量包

```bash
cd /opt/dms/incoming
tar -xzf dms-full-v1.0.0.tar.gz

cp -r dms-full-deploy/backend/* /opt/dms/backend/
cp -r dms-full-deploy/dist/*   /opt/dms/web/dist/
cp -r dms-full-deploy/wheels/* /opt/setup/wheels/
cp  dms-full-deploy/dms.sql    /opt/dms/backup/
```

#### 4.2.2 离线安装 RPM

```bash
cd /opt/setup/rpms
tar -xzf dms-offline-rpms.tar.gz
cd offline-rpms
sudo yum localinstall *.rpm -y --skip-broken
```

#### 4.2.3 编译安装 Python 3.10

```bash
cd /opt/setup
tar -xzf Python-3.10.13.tgz
cd Python-3.10.13

sudo yum install -y gcc gcc-c++ make openssl-devel bzip2-devel \
  libffi-devel zlib-devel readline-devel sqlite-devel

./configure --prefix=/usr/local/python3.10
make -j$(nproc)
sudo make install

sudo ln -sf /usr/local/python3.10/bin/python3.10 /usr/local/bin/python3
sudo ln -sf /usr/local/python3.10/bin/pip3.10 /usr/local/bin/pip3
python3 --version   # 应输出 Python 3.10.13
```

#### 4.2.4 安装 MySQL 8.0

```bash
cd /opt/setup/rpms/mysql_rpms
sudo yum localinstall *.rpm -y

sudo systemctl start mysqld
sudo systemctl enable mysqld

# 获取临时密码
sudo grep 'temporary password' /var/log/mysqld.log

mysql -u root -p
# ALTER USER 'root'@'localhost' IDENTIFIED BY '你的强密码';
# CREATE DATABASE dms CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

#### 4.2.5 安装并配置 Redis

```bash
sudo systemctl start redis
sudo systemctl enable redis

sudo sed -i 's/# requirepass foobared/requirepass 你的强密码/' /etc/redis.conf
sudo systemctl restart redis
redis-cli -a 你的强密码 ping   # 应输出 PONG
```

---

### 4.3 部署 Django 后端

#### 4.3.1 创建虚拟环境并离线安装依赖

```bash
python3 -m venv /opt/dms/venv
source /opt/dms/venv/bin/activate
pip install --no-index --find-links=/opt/setup/wheels/ \
  -r /opt/dms/backend/requirements.txt
```

#### 4.3.2 配置生产环境

复制模板并修改（**此文件留在服务器，不随更新包覆盖**）：

```bash
cp /opt/dms/backend/conf/env.example.py /opt/dms/backend/conf/env.py
vim /opt/dms/backend/conf/env.py
```

关键配置见 [第七章](#七生产环境配置)。

#### 4.3.3 导入数据库

Git 仓库中的 `dms.sql` 首行可能含 mysqldump 警告，导入前需去掉：

```bash
sed '1d' /opt/dms/backup/dms.sql > /tmp/dms_clean.sql
mysql -u root -p dms < /tmp/dms_clean.sql

cd /opt/dms/backend
source /opt/dms/venv/bin/activate
python manage.py migrate          # 补齐新迁移
python manage.py collectstatic --noinput
python manage.py createsuperuser  # 如需新建管理员（dms.sql 已含用户可跳过）
```

---

### 4.4 配置 Nginx

```bash
sudo vim /etc/nginx/conf.d/dms.conf
```

```nginx
server {
    listen 80;
    server_name 你的服务器IP或域名;

    location / {
        root /opt/dms/web/dist;
        index index.html;
        try_files $uri $uri/ /index.html;
        add_header Cache-Control "no-store";
    }

    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }

    location /media/ {
        alias /opt/dms/backend/media/;
        expires 7d;
    }

    location /static/ {
        alias /opt/dms/backend/static/;
        expires 7d;
    }

    location /ws/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_read_timeout 86400s;
    }

    client_max_body_size 1024M;
    access_log /var/log/nginx/dms_access.log;
    error_log  /var/log/nginx/dms_error.log;
}
```

```bash
sudo nginx -t
sudo systemctl start nginx
sudo systemctl enable nginx
sudo setsebool -P httpd_can_network_connect 1
sudo firewall-cmd --permanent --add-port=80/tcp
sudo firewall-cmd --reload
```

---

### 4.5 配置 Systemd 服务

**Django 后端** `/etc/systemd/system/dms-backend.service`：

```ini
[Unit]
Description=DMS Django Backend (Uvicorn)
After=network.target mysqld.service redis.service
Requires=mysqld.service redis.service

[Service]
Type=simple
User=root
WorkingDirectory=/opt/dms/backend
Environment="PATH=/opt/dms/venv/bin:/usr/local/bin:/usr/bin"
ExecStart=/opt/dms/venv/bin/uvicorn application.asgi:application \
  --host 0.0.0.0 --port 8000 --workers 4
Restart=always
RestartSec=5
StandardOutput=append:/var/log/dms-backend.log
StandardError=append:/var/log/dms-backend-error.log

[Install]
WantedBy=multi-user.target
```

**Celery** `/etc/systemd/system/dms-celery.service`：

```ini
[Unit]
Description=DMS Celery Worker + Beat
After=network.target mysqld.service redis.service
Requires=mysqld.service redis.service

[Service]
Type=simple
User=root
WorkingDirectory=/opt/dms/backend
Environment="PATH=/opt/dms/venv/bin:/usr/local/bin:/usr/bin"
ExecStart=/opt/dms/venv/bin/celery -A application worker -B --loglevel=info
Restart=always
RestartSec=5
StandardOutput=append:/var/log/dms-celery.log
StandardError=append:/var/log/dms-celery-error.log

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl start dms-backend dms-celery
sudo systemctl enable dms-backend dms-celery
sudo systemctl status dms-backend
```

---

## 五、日常增量更新

### 5.1 什么情况传什么

| 场景                        | 传什么                      | 服务器操作                |
| --------------------------- | --------------------------- | ------------------------- |
| 改了后端接口/逻辑           | `backend/`                  | update.sh                 |
| 改了前端页面                | `web/dist/`                 | update.sh                 |
| 新增 Python 依赖            | `backend/` + 新 `wheels/`   | update.sh + pip install   |
| 有数据库迁移                | `backend/`（含 migrations） | update.sh（自动 migrate） |
| 换服务器 / 新环境           | 全量包 + RPM + Python 源码  | 第四章首次部署            |
| 大版本升级（Python/Django） | 全量包 + 新 wheels          | 新建 venv 或全量重装      |

### 5.2 外网 Windows：打增量包

```powershell
cd dms

# 前端有改动才 build
cd web
npm run build
cd ..

# 整理增量包
$date = Get-Date -Format "yyyyMMdd"
mkdir "dms-update-$date"
xcopy /E /I backend "dms-update-$date\backend"
xcopy /E /I web\dist "dms-update-$date\dist"

# requirements.txt 有变化时，额外打包 wheels
# xcopy /E /I backend\wheels "dms-update-$date\wheels"

tar -czf "dms-update-$date.tar.gz" "dms-update-$date"
# 经 WEB_SFTP 上传到 /opt/dms/incoming/
```

**命名规范：** `dms-update-YYYYMMDD-简述.tar.gz`，避免传错版本。

### 5.3 内网：一键更新脚本

将以下脚本保存为 `/opt/dms/update.sh`（首次部署时写入，后续复用）：

```bash
#!/bin/bash
set -e

PKG=$1
DB_PASS=${DB_PASS:-"你的MySQL密码"}

if [ -z "$PKG" ]; then
  echo "用法: DB_PASS=密码 /opt/dms/update.sh /opt/dms/incoming/dms-update-YYYYMMDD.tar.gz"
  exit 1
fi

STAMP=$(date +%Y%m%d_%H%M%S)
RELEASE="/opt/dms/releases/$STAMP"
SRC=$(tar -tzf "$PKG" | head -1 | cut -d/ -f1)

echo "=== 1. 备份数据库 ==="
mkdir -p /opt/dms/backup
mysqldump -u root -p"$DB_PASS" dms > "/opt/dms/backup/dms_$STAMP.sql"

echo "=== 2. 解压更新包 ==="
mkdir -p "$RELEASE"
tar -xzf "$PKG" -C "$RELEASE"

echo "=== 3. 更新后端（保留 conf/env.py） ==="
rsync -a --delete \
  --exclude='conf/env.py' \
  "$RELEASE/$SRC/backend/" /opt/dms/backend/

echo "=== 4. 更新前端 ==="
rsync -a --delete "$RELEASE/$SRC/dist/" /opt/dms/web/dist/

echo "=== 5. 安装新依赖（如有 wheels） ==="
source /opt/dms/venv/bin/activate
if [ -d "$RELEASE/$SRC/wheels" ]; then
  pip install --no-index \
    --find-links="$RELEASE/$SRC/wheels" \
    -r /opt/dms/backend/requirements.txt
fi

echo "=== 6. 数据库迁移 ==="
cd /opt/dms/backend
python manage.py migrate

echo "=== 7. 收集静态文件 ==="
python manage.py collectstatic --noinput

echo "=== 8. 重启服务 ==="
systemctl restart dms-backend dms-celery
nginx -t && systemctl reload nginx

echo "=== 更新完成: $STAMP ==="
echo "备份: /opt/dms/backup/dms_$STAMP.sql"
echo "归档: $RELEASE"
```

使用方式：

```bash
chmod +x /opt/dms/update.sh
DB_PASS='你的密码' /opt/dms/update.sh /opt/dms/incoming/dms-update-20260608.tar.gz
```

### 5.4 SFTP 摆渡最佳实践

1. **只传到 `incoming/`**，确认文件完整后再执行 update.sh
2. **每次更新前自动备份数据库**（脚本已内置）
3. **保留最近 3～5 个 releases**，便于回滚
4. **`conf/env.py` 不随更新包覆盖**（脚本已 exclude）
5. **`requirements.txt` 未变时不传 wheels**，减小包体积
6. **不要覆盖 `media/` 目录**，用户上传的文件与代码分离

---

## 六、文件存储方案

### 6.1 推荐分阶段策略

| 阶段         | 方案       | 配置                    | 说明                             |
| ------------ | ---------- | ----------------------- | -------------------------------- |
| 先跑起来     | 本地存储   | `FILE_ENGINE = "local"` | 最简单，Nginx 直接代理 `/media/` |
| 文件量增大后 | 内网 MinIO | `FILE_ENGINE = "minio"` | 数据与代码分离，适合大文件       |

### 6.2 本地存储（内网首推）

`backend/conf/env.py`：

```python
FILE_ENGINE = "local"
```

文件目录：`/opt/dms/backend/media/`  
Nginx 已在 `/media/` location 中配置。

### 6.3 MinIO（可选，后期升级）

MinIO **不在** 项目 `docker-compose.yml` 中，需单独部署。开发环境启动命令：

```bash
docker run -d --name lsm-minio --restart=always \
  -p 9000:9000 -p 9001:9001 \
  -e "MINIO_ROOT_USER=minioadmin" \
  -e "MINIO_ROOT_PASSWORD=minioadmin" \
  -v /opt/minio/data:/data \
  minio/minio server /data --console-address ":9001"
```

生产 `env.py` 配置：

```python
FILE_ENGINE = "minio"       # 或通过管理后台 file_storage.file_engine 设置
MINIO_HOST = "127.0.0.1"    # Django 与 MinIO 同机
MINIO_PORT = 9000
MINIO_ACCESS_KEY = "minioadmin"
MINIO_SECRET_KEY = "minioadmin"
MINIO_BUCKET = "dms"
```

**注意：**

- 数据库默认 `file_engine=minio`，若未部署 MinIO 且未设置 `FILE_ENGINE`，上传功能会失败
- 内网离线环境 **不要使用** 阿里云 OSS / 腾讯 COS（依赖公网）
- 更新代码时 **MinIO 数据目录不动**，只更新 backend/dist
- IP/域名变更后可用 `python manage.py migrate_minio_urls` 修复历史 URL

---

## 七、生产环境配置

基于 `backend/conf/env.example.py`，生产环境需修改 `backend/conf/env.py`：

```python
# ============ 基础 ============
DEBUG = False
ALLOWED_HOSTS = ["服务器IP", "域名"]

# ============ 数据库 ============
DATABASE_ENGINE = "django.db.backends.mysql"
DATABASE_NAME = "dms"
DATABASE_HOST = "127.0.0.1"
DATABASE_PORT = 3306
DATABASE_USER = "root"
DATABASE_PASSWORD = "强密码"          # 改掉 123456

# ============ Redis ============
REDIS_PASSWORD = "强密码"
REDIS_HOST = "127.0.0.1"
REDIS_URL = f"redis://:{REDIS_PASSWORD}@{REDIS_HOST}:6379"
# 生产环境删除或注释 CACHES 内存缓存段，使用 django_redis

# ============ 文件存储 ============
FILE_ENGINE = "local"               # 内网首推 local；有 MinIO 时改 minio

# ============ IAM 单点登录 ============
IS_TEST_ENV = False                 # 生产环境必须为 False

# ============ 功能开关 ============
ENABLE_LOGIN_ANALYSIS_LOG = False     # 内网无需 IP 归属地查询
LOGIN_NO_CAPTCHA_AUTH = False         # 生产建议开启验证码
```

| 配置项              | 开发环境       | 生产环境               |
| ------------------- | -------------- | ---------------------- |
| `DEBUG`             | `True`         | **`False`**            |
| `ALLOWED_HOSTS`     | `["*"]`        | **实际 IP/域名**       |
| `DATABASE_PASSWORD` | `123456`       | **强密码**             |
| `REDIS_PASSWORD`    | `123456`       | **强密码**             |
| `FILE_ENGINE`       | 可不设 / local | **`local` 或 `minio`** |
| `IS_TEST_ENV`       | `True`         | **`False`**            |
| `SECRET_KEY`        | 硬编码         | **随机长字符串**       |

---

## 八、服务管理与验证

### 8.1 常用命令

```bash
# 后端
systemctl start|stop|restart|status dms-backend
journalctl -u dms-backend -f

# Celery
systemctl restart dms-celery

# Nginx
nginx -t
systemctl reload nginx

# MySQL / Redis
systemctl start mysqld
systemctl start redis
```

### 8.2 部署验证

```bash
curl -I http://127.0.0.1/                  # 前端 200
curl http://127.0.0.1:8000/api/              # 后端 JSON
curl http://127.0.0.1/api/                   # Nginx 代理正常
# 浏览器访问 http://服务器IP 登录测试
```

---

## 九、回滚与故障排查

### 9.1 回滚步骤

```bash
# 1. 恢复数据库
mysql -u root -p dms < /opt/dms/backup/dms_20260608_143000.sql

# 2. 恢复代码（从 releases 选上一个版本）
rsync -a /opt/dms/releases/上次/backend/ /opt/dms/backend/
rsync -a /opt/dms/releases/上次/dist/     /opt/dms/web/dist/

# 3. 重启
systemctl restart dms-backend dms-celery
systemctl reload nginx
```

### 9.2 常见问题

| 问题             | 排查命令 / 处理                               |
| ---------------- | --------------------------------------------- |
| Python 版本不对  | `python3 --version`                           |
| MySQL 连不上     | `mysql -u root -p`、`systemctl status mysqld` |
| Redis 连不上     | `redis-cli -a 密码 ping`                      |
| Nginx 502        | `tail -100 /var/log/nginx/dms_error.log`      |
| 后端启动失败     | `journalctl -u dms-backend -n 50`             |
| 静态文件 404     | 检查 `collectstatic`、Nginx alias 路径        |
| 上传失败         | 检查 `FILE_ENGINE` 与 MinIO 是否运行          |
| dms.sql 导入报错 | 去掉首行 mysqldump 警告：`sed '1d' dms.sql`   |
| 端口占用         | `ss -tlnp \| grep -E '80\|8000\|3306\|6379'`  |
| SELinux 拦截     | `setsebool -P httpd_can_network_connect 1`    |

### 9.3 CentOS 7 兼容性

| 问题                       | 解决方案                                   |
| -------------------------- | ------------------------------------------ |
| CentOS 7 yum 源停更        | 使用阿里云 Vault 源或离线 RPM              |
| 自带 Python 3.6            | 编译安装 Python 3.10.13                    |
| glibc 2.17 导致 whl 不兼容 | 在 CentOS 7 虚拟机上重新 pip download      |
| Node.js 18+ 需要新 glibc   | 前端在外网 Windows 构建，服务器不需要 Node |
| Docker 24.x 不支持         | 若用 Docker，限 Docker 20.10.24            |

---

## 十、安全检查清单

| #   | 检查项          | 操作                               |
| --- | --------------- | ---------------------------------- |
| 1   | `DEBUG = False` | `vim /opt/dms/backend/conf/env.py` |
| 2   | `ALLOWED_HOSTS` | 改为实际 IP/域名                   |
| 3   | `SECRET_KEY`    | 换随机长字符串                     |
| 4   | MySQL 密码      | 不用默认 `123456`                  |
| 5   | Redis 密码      | 不用默认 `123456`                  |
| 6   | IAM 生产环境    | `IS_TEST_ENV = False`              |
| 7   | 防火墙          | 仅放行 80（用户访问）              |
| 8   | 数据库备份      | 每次更新前 mysqldump，定期归档     |
| 9   | SFTP 权限       | incoming 目录权限控制，避免误覆盖  |
| 10  | 日志轮转        | 配置 logrotate 防止磁盘占满        |

---

## 十一、附录：脚本与命令速查

### 11.1 外网 Windows 打包命令（PowerShell）

```powershell
# 全量包
cd dms
mkdir dms-full-deploy
xcopy /E /I backend dms-full-deploy\backend
xcopy /E /I web\dist dms-full-deploy\dist
xcopy /E /I backend\wheels dms-full-deploy\wheels
copy dms.sql dms-full-deploy\
tar -czf dms-full-v1.0.0.tar.gz dms-full-deploy

# 增量包
$date = Get-Date -Format "yyyyMMdd"
mkdir "dms-update-$date"
xcopy /E /I backend "dms-update-$date\backend"
xcopy /E /I web\dist "dms-update-$date\dist"
tar -czf "dms-update-$date.tar.gz" "dms-update-$date"
```

### 11.2 内网更新一行命令

```bash
DB_PASS='密码' /opt/dms/update.sh /opt/dms/incoming/dms-update-YYYYMMDD.tar.gz
```

### 11.3 相关文档

| 文档                                 | 说明                               |
| ------------------------------------ | ---------------------------------- |
| `docs/CentOS离线部署指南.md`         | 原始 CentOS 7 离线部署详细步骤     |
| `docs/项目环境分析与内网部署方案.md` | 技术栈、Docker 镜像清单、版本兼容  |
| `docs/IAM集成注意事项.md`            | IAM 单点登录内网配置               |
| `dvadmin环境部署方式`                | MySQL/Redis/MinIO 独立 Docker 命令 |
| `scripts/restore_local_mysql.ps1`    | Windows 本地导入 dms.sql 脚本      |

### 11.4 推荐版本

| 组件                  | 生产推荐 |
| --------------------- | -------- |
| Python                | 3.10.13  |
| MySQL                 | 8.0.35   |
| Redis                 | 6.2.14   |
| Nginx                 | 1.20+    |
| Django                | 4.2.14   |
| Node.js（外网构建用） | 18.20    |

---

## 更新记录

| 日期       | 说明                                                              |
| ---------- | ----------------------------------------------------------------- |
| 2026-06-08 | 初版：整合 CentOS 离线部署、SFTP 摆渡、源码部署建议、增量更新流程 |
