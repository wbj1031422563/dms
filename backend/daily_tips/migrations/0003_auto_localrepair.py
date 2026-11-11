# 本地修复桩迁移（仅本地库用）：占位补齐服务器 0003 节点。
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("daily_tips", "0002_dailytipcategory_and_more"),
    ]

    operations = []
