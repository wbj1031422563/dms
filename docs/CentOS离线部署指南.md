# DMS 项目 CentOS 离线部署指南

> 适用场景：CentOS 7 服务器无法访问外网，需通过 Windows 设备准备安装包并拷贝部署
> 项目：django-vue3-admin (DMS)
> 技术栈：Django 4.2 + Vue 3 + MySQL 8.0 + Redis + Celery + Nginx

---

## 一、核心思路

```
你的 Windows 电脑（有网）              CentOS 7 服务器（无网）
┌─────────────────────────┐          ┌──────────────────────────────┐
│ npm run build → dist/   │ ──U盘──→ │ Nginx 直接托管静态文件        │
│ 下载 Python whl 离线包   │ ──U盘──→ │ pip install --no-index       │
│ 下载 RPM 包             │ ──U盘──→ │ yum localinstall *.rpm       │
│ 下载 Python 源码         │ ──U盘──→ │ 编译 Python 3.10             │
└─────────────────────────┘          │                              │
                                     │ Django + MySQL + Redis +     │
                                     │ Celery + Nginx               │
                                     └──────────────────────────────┘
```

**核心原则：前端在 Windows 上构建，服务器不需要 Node.js**

---

## 二、准备阶段（在 Windows 上操作）

### 2.1 构建前端

```powershell
cd dms\web
npm install
npm run build

# 生成的 dist/ 目录拷贝出来备用
```

### 2.2 下载 Python 3.10 源码

CentOS 7 自带 Python 3.6，Django 4.2 要求 Python ≥ 3.8，需编译安装 Python 3.10。

```powershell
# 下载 Python 源码（任选一个源）
# 华为云镜像（国内快）
curl -O https://mirrors.huaweicloud.com/python/3.10.13/Python-3.10.13.tgz

# 或官网
curl -O https://www.python.org/ftp/python/3.10.13/Python-3.10.13.tgz
```

### 2.3 下载 Python 依赖离线包

在项目 `backend/` 目录下操作：

```powershell
cd dms\backend

# 创建离线包目录
mkdir wheels

# 下载所有依赖（包括二进制 wheel 和源码包）
pip download -r requirements.txt -d wheels

# 如果部分包下载失败，可单独下载
# pip download 包名 -d wheels
```

### 2.4 下载 RPM 离线包（需要联网的 CentOS 7 虚拟机）

如果手头没有 CentOS 7 环境，可以用 VirtualBox/VMware 装一个临时的 CentOS 7 虚拟机：

```bash
# === 在联网的 CentOS 7 虚拟机上执行 ===

# 配置阿里云 CentOS 7 Vault 源（官方源已停止维护）
sudo curl -o /etc/yum.repos.d/CentOS-Base.repo \
  https://mirrors.aliyun.com/repo/Centos-7.repo

# 安装 EPEL 源
sudo yum install -y epel-release

# 创建下载目录
mkdir -p /tmp/offline-rpms
cd /tmp/offline-rpms

# 安装 yumdownloader 工具
sudo yum install -y yum-utils

# 下载所有需要的 RPM（自动解析依赖）
yumdownloader --resolve --destdir=./ \
  nginx \
  gcc gcc-c++ make \
  mysql-devel \
  libffi-devel \
  openssl-devel \
  bzip2-devel \
  zlib-devel \
  readline-devel \
  sqlite-devel \
  pcre pcre-devel \
  libxml2-devel \
  libxslt-devel

# 下载 MySQL 8.0（CentOS 7 需要用 MySQL 官方源）
# 1. 先在有网的机器下载 MySQL RPM
wget https://dev.mysql.com/get/mysql80-community-release-el7-7.noarch.rpm
# 2. 用 yumdownloader 下载 MySQL Server 及其依赖
yumdownloader --resolve --destdir=./mysql_rpms mysql-community-server

# 下载 Redis
yumdownloader --resolve --destdir=./redis_rpms redis

# 打包
tar -czf /tmp/dms-offline-rpms.tar.gz /tmp/offline-rpms/
```

### 2.5 准备 MySQL 8.0 安装包（备选方案）

如果 yumdownloader 获取 MySQL RPMS 失败，可以直接从 MySQL 官网下载：

```powershell
# 在 Windows 浏览器打开：
# https://dev.mysql.com/downloads/mysql/8.0.html
# 选择 Red Hat Enterprise Linux 7 / Oracle Linux 7
# 下载 mysql-8.0.xx-1.el7.x86_64.rpm-bundle.tar
```

### 2.6 整理 U 盘内容

```
U 盘目录结构：
├── Python-3.10.13.tgz         # Python 源码
├── wheels/                     # Python whl 离线包
├── dms-offline-rpms.tar.gz    # CentOS RPM 包
├── dist/                       # 前端构建产物
├── backend/                    # Django 后端源码（整个目录）
├── docker_env/nginx/my.conf   # Nginx 配置参考
└── dms.sql                     # 如有初始数据库备份
```

---

## 三、服务器部署（在 CentOS 7 上操作）

### 3.1 挂载 U 盘并拷贝文件

```bash
# 查看 U 盘设备
sudo fdisk -l

# 挂载 U 盘（假设为 /dev/sdb1）
sudo mkdir -p /mnt/usb
sudo mount /dev/sdb1 /mnt/usb

# 拷贝所有文件到服务器
sudo mkdir -p /opt/dms
sudo cp -r /mnt/usb/backend /opt/dms/
sudo cp -r /mnt/usb/dist /opt/dms/web/dist
sudo mkdir -p /opt/setup
sudo cp /mnt/usb/Python-3.10.13.tgz /opt/setup/
sudo cp -r /mnt/usb/wheels /opt/setup/
sudo cp /mnt/usb/dms-offline-rpms.tar.gz /opt/setup/
```

### 3.2 安装基础软件（离线）

```bash
# 解压 RPM 包
cd /opt/setup
tar xzf dms-offline-rpms.tar.gz -C rpms/
cd rpms/offline-rpms

# 离线安装 RPM（自动处理依赖）
sudo yum localinstall *.rpm -y --skip-broken

# 如果 yum 提示缺少依赖，可以先装核心包
sudo rpm -ivh gcc-*.rpm --nodeps --force
sudo rpm -ivh nginx-*.rpm --nodeps --force
```

### 3.3 编译安装 Python 3.10

```bash
cd /opt/setup
sudo tar xzf Python-3.10.13.tgz
cd Python-3.10.13

# 安装编译依赖
sudo yum install -y gcc gcc-c++ make openssl-devel bzip2-devel libffi-devel zlib-devel readline-devel sqlite-devel

# 配置编译（指定安装路径）
./configure --prefix=/usr/local/python3.10 --enable-optimizations
# 如果 --enable-optimizations 太慢，可以去掉

# 编译（-j 指定并行编译数，一般是 CPU 核心数）
make -j$(nproc)

# 安装
sudo make install

# 创建软链接
sudo ln -sf /usr/local/python3.10/bin/python3.10 /usr/local/bin/python3
sudo ln -sf /usr/local/python3.10/bin/pip3.10 /usr/local/bin/pip3

# 验证
python3 --version
# 应输出：Python 3.10.13
```

### 3.4 安装 MySQL 8.0

```bash
# 方式 A：用 RPM 包离线安装
cd /opt/setup/rpms/mysql_rpms
sudo yum localinstall *.rpm -y

# 方式 B：如果用 tar 包
sudo tar xvf mysql-8.0.*.el7.x86_64.rpm-bundle.tar
sudo yum localinstall mysql-community-*.rpm -y

# 启动 MySQL
sudo systemctl start mysqld
sudo systemctl enable mysqld

# 获取临时密码
sudo grep 'temporary password' /var/log/mysqld.log

# 修改 root 密码
mysql -u root -p
# 输入临时密码后：
ALTER USER 'root'@'localhost' IDENTIFIED BY '你的强密码';
CREATE DATABASE dms CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
exit
```

### 3.5 安装并配置 Redis

```bash
# 启动 Redis
sudo systemctl start redis
sudo systemctl enable redis

# 设置 Redis 密码
sudo sed -i 's/# requirepass foobared/requirepass 你的强密码/' /etc/redis.conf
sudo systemctl restart redis

# 验证
redis-cli -a 你的强密码 ping
# 应输出：PONG
```

---

## 四、部署 Django 后端

### 4.1 创建虚拟环境并安装依赖

```bash
# 创建虚拟环境
python3 -m venv /opt/dms/venv
source /opt/dms/venv/bin/activate

# 离线安装 Python 依赖
pip install --no-index --find-links=/opt/setup/wheels/ -r /opt/dms/backend/requirements.txt
```

### 4.2 配置生产环境

```bash
vim /opt/dms/backend/conf/env.py
```

关键修改：

```python
# ============ 基础配置 ============
DEBUG = False                        # 必须关闭
ALLOWED_HOSTS = ["你的服务器IP", "你的域名"]

# ============ 数据库 ============
DATABASE_ENGINE = "django.db.backends.mysql"
DATABASE_NAME = "dms"
DATABASE_USER = "root"
DATABASE_PASSWORD = "你的强密码"       # 改掉默认的 123456
DATABASE_HOST = "127.0.0.1"
DATABASE_PORT = 3306

# ============ Redis ============
REDIS_PASSWORD = "你的强密码"          # 改掉默认的 123456
REDIS_HOST = "127.0.0.1"
REDIS_PORT = 6379

# ============ IAM ============
IS_TEST_ENV = False                   # 生产环境切为 False

# ============ 文件存储 ============
FILE_ENGINE = "local"                 # 本地存储
```

### 4.3 初始化数据库

```bash
cd /opt/dms/backend
source /opt/dms/venv/bin/activate

# 数据库迁移
python manage.py makemigrations
python manage.py migrate

# 初始化系统基础数据（菜单、角色、权限等）
python manage.py init_system

# 收集静态文件
python manage.py collectstatic --noinput

# 创建超级管理员
python manage.py createsuperuser
```

---

## 五、配置 Nginx

### 5.1 创建站点配置

```bash
sudo vim /etc/nginx/conf.d/dms.conf
```

完整配置：

```nginx
server {
    listen 80;
    server_name 你的服务器IP或域名;

    # 前端静态文件
    location / {
        root /opt/dms/web/dist;
        index index.html;
        try_files $uri $uri/ /index.html;
        add_header Cache-Control "no-store";
    }

    # 代理后端 API
    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
        proxy_connect_timeout 10s;
    }

    # 媒体文件
    location /media/ {
        alias /opt/dms/backend/media/;
        expires 7d;
        add_header Cache-Control "public, immutable";
    }

    # 静态文件（Django admin 等）
    location /static/ {
        alias /opt/dms/backend/static/;
        expires 7d;
        add_header Cache-Control "public, immutable";
    }

    # WebSocket（如使用）
    location /ws/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_read_timeout 86400s;
    }

    client_max_body_size 1024M;

    # 访问日志
    access_log /var/log/nginx/dms_access.log;
    error_log /var/log/nginx/dms_error.log;
}
```

### 5.2 启动 Nginx

```bash
# 测试配置
sudo nginx -t

# 启动
sudo systemctl start nginx
sudo systemctl enable nginx

# SELinux 放行（如果启用了）
sudo setsebool -P httpd_can_network_connect 1

# 防火墙放行 80 端口
sudo firewall-cmd --permanent --add-port=80/tcp
sudo firewall-cmd --reload
```

---

## 六、使用 Systemd 管理后端服务

### 6.1 创建 Django 服务

```bash
sudo vim /etc/systemd/system/dms-backend.service
```

```ini
[Unit]
Description=DMS Django Backend (Uvicorn)
After=network.target mysqld.service redis.service
Requires=mysqld.service redis.service

[Service]
Type=simple
User=root
Group=root
WorkingDirectory=/opt/dms/backend
Environment="PATH=/opt/dms/venv/bin:/usr/local/bin:/usr/bin"
ExecStart=/opt/dms/venv/bin/uvicorn application.asgi:application --host 0.0.0.0 --port 8000 --workers 4
Restart=always
RestartSec=5
StandardOutput=append:/var/log/dms-backend.log
StandardError=append:/var/log/dms-backend-error.log

[Install]
WantedBy=multi-user.target
```

### 6.2 创建 Celery 服务

```bash
sudo vim /etc/systemd/system/dms-celery.service
```

```ini
[Unit]
Description=DMS Celery Worker
After=network.target mysqld.service redis.service
Requires=mysqld.service redis.service

[Service]
Type=simple
User=root
Group=root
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

### 6.3 启动服务

```bash
sudo systemctl daemon-reload

sudo systemctl start dms-backend
sudo systemctl start dms-celery

sudo systemctl enable dms-backend
sudo systemctl enable dms-celery

# 检查状态
sudo systemctl status dms-backend
sudo systemctl status dms-celery

# 查看日志
sudo journalctl -u dms-backend -f
```

---

## 七、验证部署

```bash
# 1. 检查 Nginx
curl -I http://127.0.0.1/
# 应返回 200 OK

# 2. 检查后端 API
curl http://127.0.0.1:8000/api/
# 应返回 JSON 响应

# 3. 检查通过 Nginx 代理
curl http://127.0.0.1/api/
# 应返回与步骤 2 相同的结果

# 4. 登录测试
# 浏览器访问 http://服务器IP
# 使用创建的超级管理员账号登录
```

---

## 八、服务管理命令速查

```bash
# 后端服务
sudo systemctl start dms-backend        # 启动
sudo systemctl stop dms-backend         # 停止
sudo systemctl restart dms-backend      # 重启
sudo systemctl status dms-backend       # 状态
sudo journalctl -u dms-backend -f       # 实时日志

# Celery
sudo systemctl start dms-celery
sudo systemctl restart dms-celery

# Nginx
sudo systemctl reload nginx             # 重载配置（不中断服务）
sudo nginx -t                           # 测试配置

# MySQL
sudo systemctl start mysqld

# Redis
sudo systemctl start redis
```

---

## 九、后续更新部署流程

每次代码更新后：

```bash
# === 在 Windows 上 ===
cd dms\web
npm run build
# 拷贝 dist/ 和更新的 backend/ 到 U 盘

# === 在服务器上 ===
# 1. 备份数据库
mysqldump -u root -p dms > /opt/backup/dms_$(date +%Y%m%d).sql

# 2. 更新后端代码
sudo cp -r /mnt/usb/backend/* /opt/dms/backend/

# 3. 更新前端
sudo rm -rf /opt/dms/web/dist/*
sudo cp -r /mnt/usb/dist/* /opt/dms/web/dist/

# 4. 安装新依赖（如有）
source /opt/dms/venv/bin/activate
pip install --no-index --find-links=/opt/setup/wheels/ -r /opt/dms/backend/requirements.txt

# 5. 数据库迁移
cd /opt/dms/backend
python manage.py migrate

# 6. 收集静态文件
python manage.py collectstatic --noinput

# 7. 重启服务
sudo systemctl restart dms-backend dms-celery
```

---

## 十、故障排查

| 问题 | 排查命令 |
|------|----------|
| Python 版本不对 | `python3 --version` |
| MySQL 连不上 | `mysql -u root -p`、`sudo systemctl status mysqld` |
| Redis 连不上 | `redis-cli -a 密码 ping`、`sudo systemctl status redis` |
| Nginx 502 | `sudo tail -100 /var/log/nginx/dms_error.log` |
| 后端启动失败 | `sudo journalctl -u dms-backend -n 50` |
| 静态文件 404 | 检查 `collectstatic` 是否执行、Nginx `alias` 路径 |
| 端口占用 | `sudo ss -tlnp \| grep -E '80\|8000\|3306\|6379'` |
| SELinux 拦截 | `sudo getenforce`、`sudo ausearch -m avc` |

---

## 十一、安全检查清单

| # | 检查项 | 操作 |
|---|--------|------|
| 1 | `DEBUG = False` | `vim backend/conf/env.py` |
| 2 | `ALLOWED_HOSTS` | 改为实际 IP/域名 |
| 3 | `SECRET_KEY` | 换随机长字符串 |
| 4 | MySQL 密码 | 不用 `123456` |
| 5 | Redis 密码 | 不用 `123456` |
| 6 | IAM 生产环境 | `IS_TEST_ENV = False` |
| 7 | 防火墙 | `sudo firewall-cmd --list-ports` |
| 8 | HTTPS | 内网环境如不需要可跳过 |
| 9 | 数据库备份 | 定期 `mysqldump` |
| 10 | 日志轮转 | 配置 `logrotate` |

---

## 十二、CentOS 7 兼容性说明

| 问题 | 解决方案 |
|------|----------|
| CentOS 7 yum 源已停更（2024-06） | 使用阿里云 Vault 源或离线 RPM 包 |
| 自带 Python 3.6 不支持 Django 4.2 | 编译安装 Python 3.10 |
| glibc 版本低（2.17） | 部分新版 whl 不兼容，需在 CentOS 7 虚拟机上重新 `pip download` |
| MySQL 官方源证书过期 | 使用 RPM 离线包安装 |
| systemd 版本旧 | 本文档的 systemd 配置兼容 CentOS 7 |
| Docker 支持有限 | 本文档采用裸机部署，不使用 Docker |
