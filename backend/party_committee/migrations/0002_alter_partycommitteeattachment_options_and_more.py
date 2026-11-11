# 本地修复桩迁移（仅本地库用）：DB 已记录应用，真实文件在服务器。
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("party_committee", "0001_initial"),
    ]

    operations = []
