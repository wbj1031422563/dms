"""检查图库 & 产品数据一致性"""
import os, sys
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'application.settings')
sys.path.insert(0, '/opt/dms/backend')
import django; django.setup()

from dvadmin.gallery.models import GalleryEnterprise, GalleryMachineType, GalleryPlatform, GalleryTheme, GalleryImage
from dvadmin.product.models import Product, ProductVersion, ProductViewType, ProductAsset

def hdr(s):
    print(f"\n{'='*50}\n  {s}\n{'='*50}")

# ── 1. 基础数据量 ──
hdr("1. 数据量统计")
for label, model in [
    ("企业", GalleryEnterprise), ("机型/业务", GalleryMachineType),
    ("平台", GalleryPlatform), ("主题/机型", GalleryTheme),
    ("产品", Product), ("产品版本", ProductVersion),
    ("视图类型", ProductViewType), ("绑定记录", ProductAsset),
]:
    print(f"  {label}: {model.objects.count()} 条")

# ── 2. 产品 FK 关联检查 ──
hdr("2. 产品 FK 完整性")
for p in Product.objects.all()[:5]:
    e = p.enterprise_id and GalleryEnterprise.objects.filter(id=p.enterprise_id).exists()
    m = p.machine_type_id and GalleryMachineType.objects.filter(id=p.machine_type_id).exists()
    pl = p.platform_id and GalleryPlatform.objects.filter(id=p.platform_id).exists()
    print(f"  {p.name[:20]:20s} | enterprise:{e} machine:{m} platform:{pl}")

# ── 3. 产品版本 FK 检查 ──
hdr("3. 产品版本 FK 完整性")
for v in ProductVersion.objects.all()[:5]:
    ok = Product.objects.filter(id=v.product_id).exists()
    print(f"  {v.version:10s} | product_id={v.product_id} exist={ok}")

# ── 4. 绑定记录 FK 检查 ──
hdr("4. 绑定记录 FK 完整性")
for a in ProductAsset.objects.select_related('product','gallery_image','version','view_type')[:5]:
    print(f"  产品={a.product.name if a.product else '?'}")
    print(f"  图片={a.gallery_image.title if a.gallery_image else '?'}")
    print(f"  版本={a.version.version if a.version else '?'}")
    print(f"  视图={a.view_type.name if a.view_type else '?'}")
    print()

# ── 5. API 测试 ──
hdr("5. API 可访问性")
from django.test.client import Client
from dvadmin.system.models import Users
c = Client()
c.force_login(Users.objects.get(username='superadmin'))

for label, url in [
    ("企业列表", "/api/gallery/enterprises/"),
    ("机型列表", "/api/gallery/machine-types/"),
    ("平台列表", "/api/gallery/platforms/"),
    ("产品列表", "/api/product/products/"),
    ("版本列表", "/api/product/versions/"),
    ("视图类型列表", "/api/product/view-types/"),
    ("绑定记录", "/api/product/assets/"),
]:
    resp = c.get(url)
    code = resp.json().get('code')
    count = 0
    data = resp.json().get('data', {})
    if isinstance(data, list):
        count = len(data)
    elif isinstance(data, dict):
        count = len(data.get('results', []))
    print(f"  {label:12s} | code={code} | 返回 {count} 条")

print()
