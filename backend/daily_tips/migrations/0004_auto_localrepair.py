# 本地修复桩迁移（仅本地库用）：占位补齐服务器 0004 节点。
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("daily_tips", "0003_auto_localrepair"),
    ]

    operations = []
