#!/bin/bash
# ============================================
#  DMS 服务器一键部署脚本
#  用法: bash /opt/dms-deploy-*/scripts/deploy.sh
# ============================================
set -e

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="/opt/dms-backups/dms_${TIMESTAMP}"
DEPLOY_DIR="$(cd "$(dirname "$0")/.." && pwd)"

echo "========================================"
echo "  DMS 服务器部署"
echo "  时间: ${TIMESTAMP}"
echo "  来源: ${DEPLOY_DIR}"
echo "========================================"

# 检查虚拟环境
if [ ! -f /opt/dms/venv/bin/python ]; then
    echo "  错误: 虚拟环境不存在 /opt/dms/venv/"
    exit 1
fi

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
rm -rf /opt/dms/backend
cp -r "${DEPLOY_DIR}/backend" /opt/dms/backend

# 清理所有缓存（关键！）
find /opt/dms/backend -name "*.pyc" -delete 2>/dev/null || true
find /opt/dms/backend -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true

echo "  后端部署完成"

# 4. 部署前端
echo "[4/6] 部署前端..."
rm -rf /opt/dms/web/dist
mkdir -p /opt/dms/web
cp -r "${DEPLOY_DIR}/web" /opt/dms/web/dist
echo "  前端部署完成"

# 5. 验证
echo "[5/6] 验证 Django..."
cd /opt/dms/backend
/opt/dms/venv/bin/python -c "
import os, sys
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'application.settings')
sys.path.insert(0, '.')
import django; django.setup()
print('  Django 初始化 OK')

# 测试关键导入
from inform_bulletin.serializers import _cover_display_url
from inform_notic.serializers import NoticeDetailSerializer
from party_committee.views import PartyCommitteeItemViewSet
print('  所有模块导入 OK')

# 测试请求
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

# 检查服务状态
if systemctl is-active --quiet dms-backend; then
    echo "  dms-backend: 运行中"
else
    echo "  dms-backend: 启动失败!"
    journalctl -u dms-backend --no-pager -n 10
    exit 1
fi

# 最终测试
echo ""
echo "========================================"
echo "  部署完成!"
echo "========================================"
echo "  HTTP 测试:"
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8000/api/init/settings/)
echo "  HTTP ${HTTP_CODE}"
if [ "$HTTP_CODE" != "200" ]; then
    echo "  警告: API 返回非 200，请检查日志"
    journalctl -u dms-backend --no-pager -n 5
fi
echo ""
echo "  备份目录: ${BACKUP_DIR}"
echo "  日志查看: journalctl -u dms-backend --no-pager -n 30"
