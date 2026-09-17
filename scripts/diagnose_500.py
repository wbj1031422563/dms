#!/usr/bin/env python3
"""
DMS 500 错误诊断脚本
在服务器上运行: /opt/dms/venv/bin/python /opt/dms/backend/../scripts/diagnose_500.py
或从 backend 目录运行:
  cd /opt/dms/backend && /opt/dms/venv/bin/python ../scripts/diagnose_500.py
"""
import sys
import os
import traceback

STEPS_PASSED = 0
STEPS_FAILED = 0

def step(title):
    global STEPS_PASSED, STEPS_FAILED
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")

def ok(msg=""):
    global STEPS_PASSED
    STEPS_PASSED += 1
    suffix = f" — {msg}" if msg else ""
    print(f"  ✅ PASS{suffix}")

def fail(msg=""):
    global STEPS_FAILED
    STEPS_FAILED += 1
    suffix = f" — {msg}" if msg else ""
    print(f"  ❌ FAIL{suffix}")

# ── Step 1: Check env.py syntax ──────────────────────────────
step("1. 检查 conf/env.py 语法")

try:
    env_path = "/opt/dms/backend/conf/env.py"
    with open(env_path, "r") as f:
        source = f.read()
    compile(source, env_path, "exec")
    ok("env.py 语法正确")

    # Check key settings
    print("  关键配置项:")
    for key in ["MINIO_HOST", "MINIO_PORT", "FILE_ENGINE", "DEBUG", "DATABASE_HOST",
                "REDIS_HOST", "REDIS_PASSWORD"]:
        # Extract value using simple heuristic
        for line in source.split("\n"):
            stripped = line.strip()
            if stripped.startswith(f"{key} ") or stripped.startswith(f"{key}="):
                print(f"    {stripped}")
                break
        else:
            print(f"    {key} = <未设置>")
except SyntaxError as e:
    fail(f"env.py 语法错误: {e}")
except FileNotFoundError:
    fail("conf/env.py 文件不存在!")
except Exception as e:
    fail(str(e))

# ── Step 2: Test raw Python imports ──────────────────────────
step("2. 测试核心 Python 模块导入（不依赖 Django）")

modules_to_test = [
    ("django", "Django"),
    ("rest_framework", "DRF"),
    ("minio", "MinIO SDK"),
    ("PIL", "Pillow"),
    ("celery", "Celery"),
    ("MySQLdb", "mysqlclient"),
    ("redis", "redis-py"),
    ("uvicorn", "Uvicorn"),
    ("channels", "Django Channels"),
]

for mod, label in modules_to_test:
    try:
        __import__(mod)
        ok(label)
    except Exception as e:
        fail(f"{label}: {e}")

# ── Step 3: Test Django setup ────────────────────────────────
step("3. 初始化 Django 环境")

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "application.settings")
sys.path.insert(0, "/opt/dms/backend")

try:
    import django
    django.setup()
    from django.conf import settings
    ok(f"Django {django.get_version()} — DB: {settings.DATABASES['default']['NAME']}")
except Exception as e:
    fail(f"Django 初始化失败:\n{traceback.format_exc()}")
    print("\n  ⛔ Django 无法启动，跳过后续步骤")
    print(f"\n  结果: {STEPS_PASSED} 通过, {STEPS_FAILED} 失败")
    sys.exit(1)

# ── Step 4: Check MinIO config ───────────────────────────────
step("4. 检查 MinIO 配置")

print(f"  MINIO_ENDPOINT = {getattr(settings, 'MINIO_ENDPOINT', 'N/A')}")
print(f"  MINIO_URL      = {getattr(settings, 'MINIO_URL', 'N/A')}")
print(f"  MINIO_BUCKET   = {getattr(settings, 'MINIO_BUCKET', 'N/A')}")
print(f"  MINIO_SECURE   = {getattr(settings, 'MINIO_SECURE', 'N/A')}")
print(f"  FILE_ENGINE    = {getattr(settings, 'FILE_ENGINE', 'N/A')}")

try:
    from dvadmin.utils.minio_storage import _get_minio_client, minio_build_url
    client = _get_minio_client()
    buckets = client.list_buckets()
    bucket_names = [b.name for b in buckets]
    ok(f"MinIO 连接成功，buckets: {bucket_names}")
except Exception as e:
    fail(f"MinIO 连接: {e}")

# ── Step 5: Test DB connection ───────────────────────────────
step("5. 测试数据库连接")

try:
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()
    ok("数据库连接正常")
except Exception as e:
    fail(f"数据库连接: {e}")

# ── Step 6: Test SystemConfig table ──────────────────────────
step("6. 测试 SystemConfig 表查询")

try:
    from dvadmin.system.models import SystemConfig
    count = SystemConfig.objects.filter(parent_id__isnull=False).count()
    ok(f"SystemConfig 子配置: {count} 条")

    # Check for file_storage config
    file_storage = SystemConfig.objects.filter(
        parent__key="file_storage", parent_id__isnull=False
    ).values("key", "value", "form_item_type")
    for item in file_storage:
        print(f"    file_storage.{item['key']} = {repr(item['value'])[:100]} (type={item['form_item_type']})")
except Exception as e:
    fail(f"SystemConfig 查询:\n{traceback.format_exc()}")

# ── Step 7: Test dispatch.get_system_config() ────────────────
step("7. 测试 dispatch.get_system_config()")

try:
    from application import dispatch
    data = dispatch.get_system_config()
    if not data:
        print("  缓存为空，刷新...")
        dispatch.refresh_system_config()
        data = dispatch.get_system_config()
    ok(f"获取到 {len(data)} 条配置")

    file_engine = data.get("file_storage.file_engine", "N/A")
    print(f"  file_storage.file_engine = {file_engine}")
except Exception as e:
    fail(f"get_system_config:\n{traceback.format_exc()}")

# ── Step 8: Test problematic imports ─────────────────────────
step("8. 测试关键 App 导入")

app_imports = [
    ("inform_bulletin.serializers", "资讯快报序列化器"),
    ("inform_bulletin.views", "资讯快报视图"),
    ("inform_bulletin.services", "资讯快报服务"),
    ("inform_notic.serializers", "通知公告序列化器"),
    ("inform_notic.views", "通知公告视图"),
    ("inform_notic.services", "通知公告服务"),
    ("party_committee.views", "党建天地视图"),
    ("dvadmin.utils.minio_storage", "MinIO 工具"),
    ("dvadmin.utils.content_attachment", "附件工具"),
]

for mod_path, label in app_imports:
    try:
        __import__(mod_path)
        ok(label)
    except Exception as e:
        fail(f"{label}: {e}")

# ── Step 9: Test _get_all_system_config directly ─────────────
step("9. 测试 _get_all_system_config() 内部逻辑")

try:
    from application.dispatch import _get_all_system_config
    data = _get_all_system_config()
    ok(f"_get_all_system_config 返回 {len(data)} 条")
except Exception as e:
    fail(f"_get_all_system_config:\n{traceback.format_exc()}")

# ── Step 10: Simulate InitSettingsViewSet ────────────────────
step("10. 模拟 /api/init/settings/ 请求")

try:
    from dvadmin.system.views.system_config import InitSettingsViewSet
    from rest_framework.test import APIRequestFactory

    factory = APIRequestFactory()
    request = factory.get("/api/init/settings/")
    view = InitSettingsViewSet.as_view()
    response = view(request)
    status = response.status_code
    if 200 <= status < 300:
        ok(f"HTTP {status} — 响应正常 ({len(str(response.data))} bytes)")
    else:
        fail(f"HTTP {status} — 非预期状态码")
except Exception as e:
    fail(f"模拟请求:\n{traceback.format_exc()}")

# ── Summary ──────────────────────────────────────────────────
print(f"\n{'='*60}")
print(f"  诊断结果: {STEPS_PASSED} 通过, {STEPS_FAILED} 失败")
print(f"{'='*60}")

if STEPS_FAILED > 0:
    print("\n  请将上述 ❌ 步骤的完整输出发给开发人员分析。")
else:
    print("\n  所有检查通过，500 错误可能来自其他原因。")
    print("  请在服务器上运行: journalctl -u dms-backend --no-pager -n 100")
    print("  或查看: tail -100 /var/log/dms-backend.log")
