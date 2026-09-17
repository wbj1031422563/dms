"""检查各模块图片 URL 是否返回 MinIO 地址"""
import os, sys, json
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'application.settings')

sys.path.insert(0, '/opt/dms/backend')
import django; django.setup()

from django.test.client import Client
c = Client()

def check(label, url, key, field='results'):
    resp = c.get(url)
    data = resp.json()
    items = data.get('data', {})
    if isinstance(items, list):
        results = items
    elif isinstance(items, dict):
        results = items.get(field, [])
    else:
        results = []
    
    print(f"\n=== {label} ===")
    for r in (results or [])[:3]:
        val = r.get(key, '') or ''
        prefix = 'http://10.4.1.161:9000/dms/' if val.startswith('http') else ''
        status = '✅ MinIO' if val.startswith('http://10.4.1.161:9000') else ('⚠️ 本地' if val else '⚠️ 空值')
        print(f"  {status} | {str(val)[:100]}")

check("BI报表", "/api/biReportManage/?limit=2", "icon_image")
check("SSO应用", "/api/sso_app_links/?limit=2", "icon_image")
check("党委信息", "/api/party_committee/public/list/?limit=2", "cover")
check("AI助手", "/api/aiAssistantManage/?limit=2", "icon_image")
print()
