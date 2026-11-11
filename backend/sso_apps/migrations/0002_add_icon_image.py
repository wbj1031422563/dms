# 本地重建（与 DB 记录同名）：原 0002 内容是加 icon_image，本地 0001 已含该字段；
# 本文件承担 creator 字段的状态登记。target_dept/target_role 由 0004 真实添加。
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("sso_apps", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="ssoapplink",
            name="creator",
            field=models.ForeignKey(
                db_constraint=False,
                help_text="创建人",
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_query_name="creator_query",
                to=settings.AUTH_USER_MODEL,
                verbose_name="创建人",
            ),
        ),
    ]
