# 本地重建（与 DB 记录同名）：承担 creator/外键的状态登记；
# scope_type/target_* 由 0005 真实添加。
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("system", "0001_initial"),
        ("inform_bulletin", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="bulletinitem",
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
        migrations.AddField(
            model_name="bulletincategory",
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
        migrations.AddField(
            model_name="bulletinattachment",
            name="bulletin",
            field=models.ForeignKey(
                db_constraint=False,
                help_text="关联宣传栏",
                on_delete=django.db.models.deletion.CASCADE,
                related_name="attachments",
                to="inform_bulletin.bulletinitem",
                verbose_name="关联宣传栏",
            ),
        ),
        migrations.AddField(
            model_name="bulletinattachment",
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
