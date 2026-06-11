# Generated migration: clean duplicate ProductAsset rows + add unique_together

from django.db import migrations, models


def clean_duplicate_product_assets(apps, schema_editor):
    """
    删除 dvadmin_product_asset 表中的重复绑定记录（保留 id 最小的那条）。
    兼容 MySQL 对 NULL 的处理：NULL 与 NULL 视为相等。
    """
    ProductAsset = apps.get_model("product", "ProductAsset")

    # 找出所有重复组
    duplicates = (
        ProductAsset.objects.values(
            "product_id", "gallery_image_id", "version_id", "view_type_id"
        )
        .annotate(
            min_id=models.Min("id"),
            cnt=models.Count("id"),
        )
        .filter(cnt__gt=1)
    )

    deleted_total = 0
    for group in duplicates:
        filters: dict = {
            "product_id": group["product_id"],
            "gallery_image_id": group["gallery_image_id"],
        }
        # 正确处理 NULL：Django ORM 用 __isnull 精确匹配
        for fk_field in ("version_id", "view_type_id"):
            val = group[fk_field]
            if val is None:
                filters[f"{fk_field}__isnull"] = True
            else:
                filters[fk_field] = val

        # 删除该组中除了 min_id 之外的所有记录
        qs = ProductAsset.objects.filter(**filters).exclude(id=group["min_id"])
        count, _ = qs.delete()
        deleted_total += count

    if deleted_total:
        print(f"  ✓ 已清理 {deleted_total} 条重复的产品图片绑定记录")


class Migration(migrations.Migration):

    dependencies = [
        ("product", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            clean_duplicate_product_assets,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.AlterUniqueTogether(
            name="productasset",
            unique_together={("product", "gallery_image", "version", "view_type")},
        ),
    ]
