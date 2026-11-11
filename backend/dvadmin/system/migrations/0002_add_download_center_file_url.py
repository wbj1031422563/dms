# 本地修复桩迁移（仅本地库用）：DB 已记录应用，真实文件在服务器。
# 全新环境初始化请用 scripts/restore_local_mysql.ps1 + dms.sql，不要依赖本文件。
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("system", "0001_initial"),
    ]

    operations = []
