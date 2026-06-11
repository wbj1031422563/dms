# DMS 系统 CentOS 7 Docker 部署指南

> 适用场景：CentOS 7 服务器已安装 Docker，通过 Docker Compose 一键部署 DMS（django-vue3-admin）系统  
> 技术栈：Vue 3 + Django 4.2 + MySQL 8.0 + Redis 6.2 + Celery + Nginx + **MinIO**

---

## 一、部署架构

```
                    ┌─────────────────────────────────────────┐
                    │           CentOS 7 宿主机                │
                    │                                         │
  用户浏览器 ──────→│  :8080  dvadmin3-web (Nginx)            │
                    │           │                             │
                    │           │ /api/* 反向代理              │
                    │           ▼                             │
                    │  :8000  dvadmin3-django (Uvicorn)       │
                    │           │                             │
                    │     ┌─────┴─────┐                       │
                    │     ▼           ▼                       │
                    │  MySQL 8.0   Redis 6.2                  │
                    │  :3306       :6379                      │
                    │                                         │
                    │  dvadmin3-celery (异步任务 + 定时任务)    │
                    │           │                             │
                    │           │ 文件上传/下载                  │
                    │           ▼                             │
                    │  :9000  dvadmin3-minio (对象存储)        │
                    │  :9001  MinIO Console（管理控制台）      │
                    └─────────────────────────────────────────┘
```


| 容器名称              | 服务             | 端口              | 说明                         |
| ----------------- | -------------- | --------------- | -------------------------- |
| `dvadmin3-web`    | Nginx          | **8080**        | 前端静态资源 + API 反向代理（用户访问入口）  |
| `dvadmin3-django` | Django/Uvicorn | 8000            | 后端 API                     |
| `dvadmin3-mysql`  | MySQL 8.0      | 3306            | 数据库                        |
| `dvadmin3-redis`  | Redis 6.2      | 6379            | 缓存 / Session / Celery 消息队列 |
| `dvadmin3-celery` | Celery Worker  | —               | 异步任务与定时任务                  |
| `dvadmin3-minio`  | MinIO          | **9000** / 9001 | 对象存储（附件、图库、公告文件等）          |


默认登录账号：`superadmin` / `admin123456`

---

## 二、服务器要求

### 2.1 硬件建议


| 项目  | 最低配置  | 推荐配置                  |
| --- | ----- | --------------------- |
| CPU | 2 核   | 4 核及以上                |
| 内存  | 4 GB  | 8 GB 及以上              |
| 磁盘  | 40 GB | 100 GB 及以上（含数据库与上传文件） |


### 2.2 软件要求


| 组件             | 版本要求                     | 说明                                    |
| -------------- | ------------------------ | ------------------------------------- |
| 操作系统           | CentOS 7.9               | 内核 >= 3.10                            |
| Docker Engine  | **20.10.x**              | CentOS 7 最高兼容 20.10.24，不支持 Docker 24+ |
| Docker Compose | **v2.24.x** 或 **1.29.x** | 推荐使用 Compose V2 插件                    |
| Git            | 任意                       | 用于拉取代码（可选，也可直接上传压缩包）                  |


> 若服务器无法访问外网，请参考本文「第八章：离线部署」及 [CentOS离线部署指南.md](./CentOS离线部署指南.md)。

---

## 三、部署前检查

在服务器上依次执行以下命令，确认环境满足要求。

### 3.1 检查 Docker 版本

```bash
docker --version
# 期望输出类似：Docker version 20.10.24, build ...

docker compose version
# 或旧版：docker-compose --version
# 期望输出类似：Docker Compose version v2.24.7
```

若未安装 Docker Compose V2，可执行：

```bash
# 安装 Compose 插件（需能访问外网）
sudo yum install -y docker-compose-plugin

# 或手动安装独立版 docker-compose 1.29.2
sudo curl -L "https://github.com/docker/compose/releases/download/1.29.2/docker-compose-$(uname -s)-$(uname -m)" \
  -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose
```

### 3.2 启动 Docker 并设置开机自启

```bash
sudo systemctl start docker
sudo systemctl enable docker

# 将当前用户加入 docker 组（可选，避免每次 sudo）
sudo usermod -aG docker $USER
# 重新登录后生效
```

### 3.3 配置内核参数（Redis 需要）

```bash
# 临时生效
sudo sysctl -w vm.overcommit_memory=1

# 永久生效
echo "vm.overcommit_memory = 1" | sudo tee -a /etc/sysctl.conf
sudo sysctl -p
```

### 3.4 配置防火墙

```bash
# 查看防火墙状态
sudo systemctl status firewalld

# 放行 Web 访问端口（用户访问入口）
sudo firewall-cmd --permanent --add-port=8080/tcp

# 放行 MinIO 端口（使用 MinIO 存储时必须）
sudo firewall-cmd --permanent --add-port=9000/tcp   # MinIO API（文件访问）
sudo firewall-cmd --permanent --add-port=9001/tcp   # MinIO Console（管理后台，可选）

sudo firewall-cmd --reload

# 如需从外部直接访问后端 API（一般不需要，仅调试时开放）
# sudo firewall-cmd --permanent --add-port=8000/tcp
# sudo firewall-cmd --reload
```

### 3.5 检查端口占用

```bash
sudo ss -tlnp | grep -E '8080|8000|3306|6379|9000|9001'
```

以上端口均未被占用方可继续部署。

---

## 四、获取项目代码

### 方式 A：Git 克隆（服务器可访问 Git 仓库时）

```bash
cd /opt
sudo git clone <你的仓库地址> dms
cd dms
```

### 方式 B：上传压缩包（内网/离线环境）

```bash
# 在本地将项目打包后上传到服务器
# scp dms.tar.gz root@服务器IP:/opt/

cd /opt
sudo tar -xzf dms.tar.gz
cd dms
```

---

## 五、部署方式选择

项目提供两种 Docker Compose 配置，请根据场景选择：


| 对比项    | `docker-compose.yml`（开发/快速体验） | `docker-compose.prod.yml`（生产推荐） |
| ------ | ----------------------------- | ------------------------------- |
| 镜像来源   | 构建时从网络拉取基础镜像并编译               | 使用预构建镜像 + 源码挂载                  |
| 是否需要外网 | **需要**（构建前端、拉取镜像）             | 可离线（提前 `docker load` 导入镜像）      |
| 前端更新   | 需重新 build 镜像                  | 替换 `web/dist/` 后重启 Nginx 容器     |
| 后端更新   | 需重新 build 镜像                  | 替换 `backend/` 后重启 Django/Celery |
| 适用场景   | 首次体验、开发测试                     | **生产环境、内网部署**                   |


---

## 六、方式一：快速部署（docker-compose.yml）

> 适合服务器能访问外网、首次快速体验的场景。项目根目录提供了 `init.sh` 一键初始化脚本。

### 6.1 创建数据目录

```bash
cd /opt/dms

# 确保 MySQL、Redis 数据目录存在
mkdir -p docker_env/mysql/data docker_env/mysql/logs docker_env/mysql/conf.d
mkdir -p docker_env/redis/data
mkdir -p logs/log
mkdir -p backend/media
```

### 6.2 一键初始化并启动

```bash
chmod +x init.sh
./init.sh
```

`init.sh` 会自动完成以下操作：

1. 生成 `.env` 文件（随机 MySQL / Redis 密码）
2. 从 `backend/conf/env.example.py` 复制并生成 `backend/conf/env.py`
3. 将数据库、Redis 地址改为 Docker 内网 IP
4. 执行 `docker-compose up -d` 启动所有容器
5. 等待 MySQL 就绪后自动执行数据库迁移与初始化

### 6.3 手动部署（不使用 init.sh 时）

```bash
cd /opt/dms

# 1. 创建 .env 环境变量文件
cat > .env << 'EOF'
MYSQL_PASSWORD=你的MySQL强密码
REDIS_PASSWORD=你的Redis强密码
EOF

# 2. 配置后端环境文件
cp backend/conf/env.example.py backend/conf/env.py

# 3. 修改 env.py 中的数据库和 Redis 地址（Docker 内网 IP）
sed -i "s|DATABASE_HOST = '127.0.0.1'|DATABASE_HOST = '177.10.0.13'|g" backend/conf/env.py
sed -i "s|REDIS_HOST = '127.0.0.1'|REDIS_HOST = '177.10.0.15'|g" backend/conf/env.py
sed -i "s|DATABASE_PASSWORD = '123456'|DATABASE_PASSWORD = '你的MySQL强密码'|g" backend/conf/env.py
sed -i "s|REDIS_PASSWORD = '123456'|REDIS_PASSWORD = '你的Redis强密码'|g" backend/conf/env.py

# 4. 构建并启动（首次需要较长时间）
docker compose up -d --build
# 旧版命令：docker-compose up -d --build

# 5. 等待 MySQL 启动完成（约 30~60 秒），初始化数据库
docker exec dvadmin3-django python3 manage.py makemigrations
docker exec dvadmin3-django python3 manage.py migrate
docker exec dvadmin3-django python3 manage.py init
docker exec dvadmin3-django python3 manage.py init_area
```

### 6.4 验证

```bash
# 查看容器状态（所有容器应为 Up）
docker compose ps

# 测试前端
curl -I http://127.0.0.1:8080/

# 测试后端 API
curl http://127.0.0.1:8080/api/captcha/
```

浏览器访问：`http://服务器IP:8080`

> **重要**：系统初始化后默认存储引擎为 **MinIO**（见 `backend/dvadmin/system/fixtures/init_systemconfig.json`）。完成上述步骤后，请继续阅读「第六章补充：MinIO 部署」，否则附件上传、图库等功能将无法正常使用。

---

## 六补充、MinIO 对象存储部署

### 为什么需要 MinIO

本项目**默认使用 MinIO 作为文件存储引擎**（`file_storage.file_engine = minio`），以下模块依赖对象存储：

- 系统附件管理、通知公告、党建专栏等文件上传
- 图库模块（支持大文件分片上传）
- 导入导出产生的临时文件

> 若仅做功能体验、不需要云存储，可在 `backend/conf/env.py` 中设置 `FILE_ENGINE = 'local'`，文件将保存到 `backend/media/` 目录（Nginx 已通过 `/media` 路径代理）。**生产环境推荐使用 MinIO。**

当前 `docker-compose.yml` **未内置 MinIO 服务**，需单独部署并配置 `backend/conf/env.py`。

### 6B.1 创建数据目录

```bash
cd /opt/dms
mkdir -p docker_env/minio/data
```

### 6B.2 启动 MinIO 容器

**方式 A：独立启动（快速）**

```bash
docker run -d \
  --name dvadmin3-minio \
  --restart=always \
  --network dms_network \
  --ip 177.10.0.16 \
  -p 9000:9000 \
  -p 9001:9001 \
  -e "MINIO_ROOT_USER=minioadmin" \
  -e "MINIO_ROOT_PASSWORD=你的MinIO强密码" \
  -v /opt/dms/docker_env/minio/data:/data \
  minio/minio server /data --console-address ":9001"
```

> 注意：`dms_network` 为 `docker compose up` 后自动创建的网络名（项目目录名为 `dms` 时）。若网络尚未创建，可先执行 `docker compose up -d` 启动其他服务，再启动 MinIO；或使用下方「方式 B」一并管理。

**方式 B：写入 docker-compose（推荐）**

在项目根目录 `docker-compose.yml`（或 `docker-compose.prod.yml`）的 `services` 中追加：

```yaml
  dvadmin3-minio:
    image: minio/minio:RELEASE.2024-01-16T16-07-38Z
    container_name: dvadmin3-minio
    restart: always
    ports:
      - "9000:9000"
      - "9001:9001"
    environment:
      MINIO_ROOT_USER: ${MINIO_ROOT_USER:-minioadmin}
      MINIO_ROOT_PASSWORD: ${MINIO_ROOT_PASSWORD}
      TZ: Asia/Shanghai
    volumes:
      - ./docker_env/minio/data:/data
    command: server /data --console-address ":9001"
    networks:
      network:
        ipv4_address: 177.10.0.16
```

同时在 `.env` 中追加：

```ini
MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=你的MinIO强密码
```

然后执行：

```bash
docker compose up -d dvadmin3-minio
```

### 6B.3 配置 backend/conf/env.py

在 `env.py` 末尾追加 MinIO 相关配置：

```python
# ================================================= #
# ****************** MinIO 配置  ****************** #
# ================================================= #
# 文件存储引擎：minio / local（local 时保存到 backend/media/）
FILE_ENGINE = 'minio'

# MinIO 地址：填服务器对外 IP 或域名（浏览器需能访问此地址查看文件）
# 不要用 Docker 内网 IP（177.10.0.16），否则用户浏览器无法打开附件链接
MINIO_HOST = '你的服务器IP'
MINIO_PORT = 9000
MINIO_ACCESS_KEY = 'minioadmin'          # 与 MINIO_ROOT_USER 一致
MINIO_SECRET_KEY = '你的MinIO强密码'      # 与 MINIO_ROOT_PASSWORD 一致
MINIO_BUCKET = 'dms'                     # 桶名，首次上传时自动创建
MINIO_SECURE = False                     # 未配置 HTTPS 时保持 False
MINIO_PATH = 'media/'                    # 对象键前缀
```

配置完成后重启 Django 和 Celery：

```bash
docker compose restart dvadmin3-django dvadmin3-celery
```

### 6B.4 验证 MinIO

```bash
# 1. 检查容器状态
docker ps | grep minio

# 2. 从宿主机测试 API 端口
curl -I http://127.0.0.1:9000/minio/health/live

# 3. 从 Django 容器内测试连通性（将 IP 和密码替换为实际值）
docker exec dvadmin3-django python3 -c "
from minio import Minio
c = Minio('你的服务器IP:9000', access_key='minioadmin', secret_key='你的MinIO强密码', secure=False)
print('bucket exists:', c.bucket_exists('dms'))
"

# 4. 浏览器访问 MinIO 管理控制台
# http://服务器IP:9001  账号/密码即 MINIO_ROOT_USER / MINIO_ROOT_PASSWORD
```

登录 DMS 系统后，在「系统管理 → 系统配置 → 文件存储配置」中确认**存储引擎**为 `minio`。图库模块可在「图库管理」中单独切换 `local` / `minio` 存储。

### 6B.5 离线环境导入 MinIO 镜像

```bash
# 有网机器上
docker pull minio/minio:RELEASE.2024-01-16T16-07-38Z
docker save -o minio.tar minio/minio:RELEASE.2024-01-16T16-07-38Z

# CentOS 7 服务器上
docker load -i minio.tar
```

### MinIO 部署注意事项


| 注意点                | 说明                                                   |
| ------------------ | ---------------------------------------------------- |
| `MINIO_HOST` 填对外地址 | 系统生成的文件 URL 供浏览器直接访问，必须填用户能访问的 IP/域名                 |
| 桶自动创建              | 首次上传时 Django 会自动创建 `dms` 桶并设置公开读策略                   |
| 数据持久化              | 数据目录 `docker_env/minio/data`，升级容器不会丢失文件              |
| 修改密码               | 需同时修改 `.env`、`env.py` 中的密钥，并重启 MinIO 与 Django        |
| 不使用 MinIO          | 设置 `FILE_ENGINE = 'local'`，并确保 `backend/media/` 目录可写 |


---

## 七、方式二：生产部署（docker-compose.prod.yml，推荐）

> 适合生产环境及内网服务器。前端在有网机器预先构建，Docker 镜像预先打包导入，服务器无需 Node.js 和外网。

### 7.1 在有网机器上准备部署包

#### 步骤 1：构建前端

```bash
# 在 Windows 或 Linux 开发机上执行
cd dms/web
npm config set registry https://registry.npmmirror.com
npm install
npm run build
# 产物位于 web/dist/
```

#### 步骤 2：构建 Docker 镜像

```bash
cd dms

# 构建 Django 后端镜像
cat > Dockerfile.django << 'EOF'
FROM python:3.10.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc default-libmysqlclient-dev pkg-config && \
    rm -rf /var/lib/apt/lists/*
WORKDIR /backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    -i https://mirrors.aliyun.com/pypi/simple/
COPY backend/ .
EXPOSE 8000
CMD ["uvicorn", "application.asgi:application", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
EOF
docker build -t dms-django:v1 -f Dockerfile.django .

# 构建 Nginx 前端镜像
cat > Dockerfile.nginx << 'EOF'
FROM nginx:1.25.3-alpine
COPY docker_env/nginx/my.conf /etc/nginx/conf.d/default.conf
COPY web/dist /usr/share/nginx/html
EXPOSE 8080
EOF
docker build -t dms-nginx:v1 -f Dockerfile.nginx .

# 拉取数据库、缓存与 MinIO 镜像
docker pull mysql:8.0.35
docker pull redis:6.2.14-alpine
docker pull minio/minio:RELEASE.2024-01-16T16-07-38Z
```

#### 步骤 3：导出镜像

```bash
docker save -o dms-images.tar \
  dms-nginx:v1 \
  dms-django:v1 \
  mysql:8.0.35 \
  redis:6.2.14-alpine \
  minio/minio:RELEASE.2024-01-16T16-07-38Z
```

#### 步骤 4：打包项目文件

```bash
tar -czf dms-deploy.tar.gz \
  dms-images.tar \
  docker-compose.prod.yml \
  docker_env/ \
  backend/ \
  web/dist/
```

将 `dms-deploy.tar.gz` 上传到 CentOS 7 服务器。

### 7.2 在 CentOS 7 服务器上部署

```bash
# 1. 解压部署包
cd /opt
tar -xzf dms-deploy.tar.gz
cd dms   # 或解压后的项目目录

# 2. 导入 Docker 镜像
docker load -i dms-images.tar

# 3. 创建数据目录
mkdir -p docker_env/mysql/data docker_env/mysql/logs docker_env/mysql/conf.d
mkdir -p docker_env/redis/data
mkdir -p docker_env/minio/data
mkdir -p logs/log
mkdir -p backend/media

# 4. 创建 .env 环境变量
cat > .env << 'EOF'
MYSQL_PASSWORD=你的MySQL强密码
REDIS_PASSWORD=你的Redis强密码
MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=你的MinIO强密码
EOF

# 5. 配置生产环境 backend/conf/env.py
cp backend/conf/env.example.py backend/conf/env.py
```

编辑 `backend/conf/env.py`，修改以下关键配置：

```python
# 数据库（Docker 内网地址）
DATABASE_HOST = '177.10.0.13'
DATABASE_PASSWORD = '你的MySQL强密码'   # 与 .env 中 MYSQL_PASSWORD 一致
DATABASE_NAME = 'dms'

# Redis（Docker 内网地址）
REDIS_HOST = '177.10.0.15'
REDIS_PASSWORD = '你的Redis强密码'      # 与 .env 中 REDIS_PASSWORD 一致

# 生产环境必改项
DEBUG = False
ALLOWED_HOSTS = ["你的服务器IP", "你的域名"]
LOGIN_NO_CAPTCHA_AUTH = False           # 生产环境建议开启验证码

# MinIO（见「六补充」章节）
FILE_ENGINE = 'minio'
MINIO_HOST = '你的服务器IP'             # 对外 IP，非 Docker 内网 IP
MINIO_PORT = 9000
MINIO_ACCESS_KEY = 'minioadmin'
MINIO_SECRET_KEY = '你的MinIO强密码'      # 与 .env 中 MINIO_ROOT_PASSWORD 一致
MINIO_BUCKET = 'dms'
MINIO_SECURE = False
```

```bash
# 6. 启动所有服务（含 MinIO，需先在 compose 文件中添加 dvadmin3-minio 服务）
docker compose -f docker-compose.prod.yml up -d

# 若 compose 中尚未添加 MinIO，按「六补充」方式 A 单独启动

# 7. 等待 MySQL 就绪后初始化数据库（首次部署）
sleep 30
docker exec dvadmin3-django python3 manage.py makemigrations
docker exec dvadmin3-django python3 manage.py migrate
docker exec dvadmin3-django python3 manage.py init
docker exec dvadmin3-django python3 manage.py init_area
```

### 7.3 验证

```bash
docker compose -f docker-compose.prod.yml ps
curl -I http://127.0.0.1:8080/
```

浏览器访问：`http://服务器IP:8080`

---

## 八、生产环境配置清单

部署前请逐项确认 `backend/conf/env.py` 中的配置：


| 配置项                     | 开发默认值              | 生产环境应改为                            |
| ----------------------- | ------------------ | ---------------------------------- |
| `DEBUG`                 | `True`             | `**False**`                        |
| `ALLOWED_HOSTS`         | `["*"]`            | `**["服务器IP", "域名"]**`              |
| `DATABASE_HOST`         | `127.0.0.1`        | `**177.10.0.13**`（Docker 内网）       |
| `DATABASE_PASSWORD`     | `123456`           | **强密码**（与 `.env` 一致）               |
| `DATABASE_NAME`         | `dms`              | `dms`                              |
| `REDIS_HOST`            | `127.0.0.1`        | `**177.10.0.15`**（Docker 内网）       |
| `REDIS_PASSWORD`        | `123456`           | **强密码**（与 `.env` 一致）               |
| `LOGIN_NO_CAPTCHA_AUTH` | `True`             | `**False`**（启用登录验证码）               |
| `FILE_ENGINE`           | 未设置（读数据库，默认 minio） | `**'minio'`** 或 `'local'`          |
| `MINIO_HOST`            | `192.168.8.222`    | **服务器对外 IP/域名**                    |
| `MINIO_ACCESS_KEY`      | `minioadmin`       | 与 MinIO 容器 `MINIO_ROOT_USER` 一致    |
| `MINIO_SECRET_KEY`      | `minioadmin`       | **强密码**，与 `MINIO_ROOT_PASSWORD` 一致 |
| `MINIO_BUCKET`          | `dms`              | `dms`（可自定义，需与业务一致）                 |


`.env` 文件内容示例：

```ini
MYSQL_PASSWORD=Ab3xK9mP2nQ7rT5wL8
REDIS_PASSWORD=Zx9kL2mN4pQr
MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=Mn8pQ2rT5xYz
```

> 注意：`.env` 中的密码会注入 MySQL / Redis / MinIO 容器；`env.py` 中的密码供 Django 连接使用，两者必须保持一致。

---

## 九、日常运维

### 9.1 常用命令

```bash
cd /opt/dms

# 查看容器状态
docker compose ps
# 生产环境加 -f docker-compose.prod.yml

# 查看日志
docker compose logs -f                    # 所有服务
docker compose logs -f dvadmin3-django    # 仅后端
docker compose logs -f dvadmin3-celery     # 仅 Celery

# 停止服务
docker compose down

# 重启服务
docker compose restart

# 重新构建并启动（方式一）
docker compose up -d --build

# 进入后端容器调试
docker exec -it dvadmin3-django bash
```

### 9.2 更新前端（生产环境）

```bash
# 在有网机器重新 npm run build，将 dist/ 上传到服务器
# 替换 web/dist/ 后重启 Nginx 容器
docker compose -f docker-compose.prod.yml restart dvadmin3-web
```

### 9.3 更新后端代码（生产环境）

```bash
# 替换 backend/ 目录中的代码文件后
docker compose -f docker-compose.prod.yml restart dvadmin3-django dvadmin3-celery

# 如有数据库结构变更
docker exec dvadmin3-django python3 manage.py migrate
```

### 9.4 数据库备份

```bash
# 备份
docker exec dvadmin3-mysql mysqldump -u root -p"${MYSQL_PASSWORD}" dms \
  > /opt/backup/dms_$(date +%Y%m%d_%H%M%S).sql

# 恢复
docker exec -i dvadmin3-mysql mysql -u root -p"${MYSQL_PASSWORD}" dms \
  < /opt/backup/dms_20260609.sql
```

### 9.5 查看默认密码

若使用 `init.sh` 自动部署，密码保存在项目根目录 `.env` 文件中：

```bash
cat /opt/dms/.env
```

---

## 十、故障排查


| 现象               | 可能原因                          | 排查方法                              |
| ---------------- | ----------------------------- | --------------------------------- |
| 浏览器无法访问 `:8080`  | 防火墙未放行                        | `firewall-cmd --list-ports`       |
| 容器反复重启           | 配置错误或端口冲突                     | `docker compose logs 容器名`         |
| 后端报数据库连接失败       | MySQL 未就绪或密码不一致               | 检查 `.env` 与 `env.py` 密码是否一致       |
| Redis 连接失败       | 密码不一致或内核参数未设置                 | `sysctl vm.overcommit_memory`     |
| 页面能打开但 API 报错    | Nginx 代理配置或 Django 未启动        | `curl http://127.0.0.1:8000/`     |
| `init.sh` 初始化失败  | MySQL 启动慢                     | 手动等待后执行 migrate/init 命令           |
| 构建镜像失败           | 无法访问外网或 Docker 版本过低           | 改用 `docker-compose.prod.yml` 离线部署 |
| 上传文件失败           | MinIO 未部署或 `FILE_ENGINE` 配置错误 | 检查 MinIO 容器、`env.py` 中 MinIO 配置   |
| 附件能上传但无法打开       | `MINIO_HOST` 填了 Docker 内网 IP  | 改为服务器对外 IP，确保 `:9000` 可访问         |
| MinIO 连接拒绝       | 容器未启动或防火墙未放行                  | `docker ps                        |
| 上传文件失败（local 模式） | 目录权限或 `client_max_body_size`  | 检查 `backend/media/` 权限            |


### 常用诊断命令

```bash
# 查看所有容器状态
docker compose ps -a

# 查看某个容器最近 100 行日志
docker compose logs --tail=100 dvadmin3-django

# 测试 MySQL 连通性
docker exec dvadmin3-mysql mysql -u root -p"密码" -e "SHOW DATABASES;"

# 测试 Redis 连通性
docker exec dvadmin3-redis redis-cli -a "密码" ping

# 测试 MinIO 健康状态
curl http://127.0.0.1:9000/minio/health/live

# 检查 Docker 网络
docker network inspect dms_network
```

---

## 十一、安全建议

1. **修改默认密码**：部署后立即修改 `superadmin` 账号密码
2. **关闭 DEBUG**：`backend/conf/env.py` 中设置 `DEBUG = False`
3. **限制 ALLOWED_HOSTS**：不要使用 `["*"]`
4. **不要对外暴露数据库端口**：生产环境无需将 3306、6379 映射到公网
5. **修改 MinIO 默认密码**：不要使用 `minioadmin` / `minioadmin`
6. **MinIO Console 端口**：9001 管理后台建议仅内网访问，不对公网开放
7. **定期备份**：至少每日备份 MySQL 数据及 `docker_env/minio/data`
8. **保护 `.env` 文件**：`chmod 600 .env`，避免密码泄露
9. **启用 HTTPS**：如有条件，在宿主机或前置 Nginx 配置 SSL 证书（MinIO 需同步设置 `MINIO_SECURE = True`）

---

## 十二、附录

### A. Docker 内网 IP 分配

项目使用自定义 Docker 网络 `177.10.0.0/16`：


| 服务                   | 内网 IP       |
| -------------------- | ----------- |
| dvadmin3-web (Nginx) | 177.10.0.11 |
| dvadmin3-django      | 177.10.0.12 |
| dvadmin3-mysql       | 177.10.0.13 |
| dvadmin3-celery      | 177.10.0.14 |
| dvadmin3-redis       | 177.10.0.15 |
| dvadmin3-minio       | 177.10.0.16 |


Nginx 配置（`docker_env/nginx/my.conf`）中 API 代理目标为 `177.10.0.12:8000`，请勿随意修改网络子网。

> MinIO 的 `env.py` 中 `MINIO_HOST` 应填**宿主机对外 IP**，不要填 `177.10.0.16`（该地址仅容器间通信，浏览器无法访问）。

### B. 相关文档


| 文档                                     | 说明                |
| -------------------------------------- | ----------------- |
| [CentOS离线部署指南.md](./CentOS离线部署指南.md)   | 无 Docker、裸机离线部署方案 |
| [项目环境分析与内网部署方案.md](./项目环境分析与内网部署方案.md) | 技术栈与镜像版本详细说明      |
| [README.zh.md](../README.zh.md)        | 项目功能介绍与开发指南       |


### C. CentOS 7 Docker 版本兼容说明


| 问题                      | 解决方案                        |
| ----------------------- | --------------------------- |
| Docker 24+ 不支持 CentOS 7 | 使用 Docker 20.10.24          |
| CentOS 7 yum 源已停更       | 切换阿里云 Vault 源               |
| 容器内 Redis 启动警告          | 设置 `vm.overcommit_memory=1` |
| 前端构建需要 Node.js          | 在有网机器构建，服务器只运行镜像            |


---

*文档版本：2026-06-09 | 适用于 DMS 项目 docker-compose.yml / docker-compose.prod.yml（含 MinIO 对象存储）*