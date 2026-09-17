#!/bin/bash
# ============================================
#  DMS 宿主机部署脚本（非 docker-compose）
#  用法: DB_PASSWORD=xxx bash deploy-host.sh
# ============================================
set -e

# MySQL root 口令从环境变量读取，勿写死在脚本里
: "${DB_PASSWORD:?请先设置 DB_PASSWORD 环境变量，如 export DB_PASSWORD=xxx}"

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="/opt/dms-backups/dms_${TIMESTAMP}"
DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "========================================"
echo "  DMS 宿主机部署"
echo "  时间: ${TIMESTAMP}"
echo "========================================"

# 0. 停掉所有相关服务
echo "[0/6] 停止现有服务..."
# 停 docker-compose 服务（如果在跑）
cd /opt/dms 2>/dev/null && docker compose -f docker-compose.minio.yml down 2>/dev/null || true
# 停宿主机服务
systemctl stop dms-backend dms-celery nginx 2>/dev/null || true
sleep 2
echo "  已停止"

# 1. 备份
echo "[1/6] 备份现有 /opt/dms/..."
if [ -d /opt/dms/backend ]; then
    mkdir -p "${BACKUP_DIR}"
    cp -r /opt/dms/backend "${BACKUP_DIR}/backend" 2>/dev/null || true
    cp -r /opt/dms/web "${BACKUP_DIR}/web" 2>/dev/null || true
    echo "  已备份到 ${BACKUP_DIR}"
fi

# 2. 部署后端
echo "[2/6] 部署后端..."
rm -rf /opt/dms/backend
tar xzf "${DEPLOY_DIR}/backend.tar.gz" -C /opt/dms/
# 替换 env.py
if [ -f "${DEPLOY_DIR}/server_env.py" ]; then
    cp "${DEPLOY_DIR}/server_env.py" /opt/dms/backend/conf/env.py
    echo "  env.py 已更新"
fi
# 清理缓存
find /opt/dms/backend -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
find /opt/dms/backend -name "*.pyc" -delete 2>/dev/null || true
echo "  后端部署完成"

# 3. 部署前端
echo "[3/6] 部署前端..."
rm -rf /opt/dms/web/dist
mkdir -p /opt/dms/web
tar xzf "${DEPLOY_DIR}/web-dist.tar.gz" -C /opt/dms/web/
echo "  前端部署完成"

# 4. 确保 Nginx 配置
echo "[4/6] 配置 Nginx..."
cat > /etc/nginx/conf.d/dms.conf << 'NGINXEOF'
server {
    listen 80 default_server;
    server_name _;
    client_max_body_size 1024M;

    location / {
        root /opt/dms/web/dist;
        index index.html;
        try_files $uri $uri/ /index.html;
        add_header Cache-Control "no-store";
    }

    location /media/ {
        alias /opt/dms/backend/media/;
        expires 7d;
    }

    location /swagger.json { proxy_pass http://127.0.0.1:8000; }
    location /swagger.yaml { proxy_pass http://127.0.0.1:8000; }
    location /redoc/      { proxy_pass http://127.0.0.1:8000; }

    location /api/api/ {
        rewrite ^/api/api/(.*)$ /api/$1 break;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 300s;
    }

    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 300s;
    }

    location /ws/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
NGINXEOF
nginx -t && echo "  Nginx 配置 OK"

# 5. 启动基础设施容器
echo "[5/6] 启动 Docker 容器..."
docker start dms-mysql dms-redis dms-minio 2>/dev/null || true
echo "  等待 MySQL 就绪..."
until docker exec dms-mysql mysqladmin ping -uroot -p"${DB_PASSWORD}" --silent 2>/dev/null; do sleep 2; done
echo "  MySQL 已就绪"

# 6. 验证并启动
echo "[6/6] 验证 & 启动..."
cd /opt/dms/backend
/opt/dms/venv/bin/python -c "
import os, sys
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'application.settings')
sys.path.insert(0, '.')
import django; django.setup()
print('  Django 初始化 OK')
from django.test.client import Client
r = Client().get('/api/init/settings/')
assert r.status_code == 200, f'Status: {r.status_code}'
print('  API 测试 OK (200)')
"

systemctl restart dms-backend dms-celery nginx
sleep 2

echo ""
echo "========================================"
echo "  部署完成!"
echo "========================================"
echo "  后端: $(systemctl is-active dms-backend)"
echo "  Celery: $(systemctl is-active dms-celery)"
echo "  Nginx: $(systemctl is-active nginx)"
curl -s -o /dev/null -w "  API: HTTP %{http_code}\n" http://127.0.0.1:8000/api/init/settings/
echo ""
echo "  浏览器访问: http://$(hostname -I | awk '{print $1}')"
