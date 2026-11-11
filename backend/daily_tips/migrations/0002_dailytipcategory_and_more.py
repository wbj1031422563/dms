# 本地重建（与 DB 记录同名）：原 0002 内容是分类模型等，本地 0001 已含全部模型。
# 本文件承担 creator/外键/索引的状态登记；scope 相关与值班表由 0005 真实添加。
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("system", "0001_initial"),
        ("daily_tips", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="dailytipcategory",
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
            model_name="dailytipattachment",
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
            model_name="dailytipattachment",
            name="tip",
            field=models.ForeignKey(
                db_constraint=False,
                help_text="所属贴士",
                on_delete=django.db.models.deletion.CASCADE,
                related_name="attachments",
                to="daily_tips.dailytip",
                verbose_name="所属贴士",
            ),
        ),
        migrations.AddField(
            model_name="dailytip",
            name="category",
            field=models.ForeignKey(
                db_constraint=False,
                help_text="贴士分类",
                on_delete=django.db.models.deletion.PROTECT,
                related_name="tips",
                to="daily_tips.dailytipcategory",
                verbose_name="分类",
            ),
        ),
        migrations.AddField(
            model_name="dailytip",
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
        migrations.AddIndex(
            model_name="dailytip",
            index=models.Index(
                fields=["status", "show_on_home"], name="dvadmin_dai_status_b52107_idx"
            ),
        ),
        migrations.AddIndex(
            model_name="dailytip",
            index=models.Index(
                fields=["category", "status"], name="dvadmin_dai_categor_b53361_idx"
            ),
        ),
        migrations.AddIndex(
            model_name="dailytip",
            index=models.Index(
                fields=["publish_start", "publish_end"],
                name="dvadmin_dai_publish_7ab002_idx",
            ),
        ),
    ]
