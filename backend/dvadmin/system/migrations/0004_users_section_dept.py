# 本地重建：users.section_dept（服务器同名迁移的等价实现；本地库缺该列，真实执行）
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("system", "0003_alter_downloadcenter_file_url"),
    ]

    operations = [
        migrations.AddField(
            model_name="users",
            name="section_dept",
            field=models.ForeignKey(
                blank=True,
                db_constraint=False,
                help_text="关联科室（IAM sectionBm）",
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="section_users",
                to="system.dept",
                verbose_name="所属科室",
            ),
        ),
    ]
