from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("agent_registry", "0010_alter_mcpserver_auth_mode"),
    ]

    operations = [
        migrations.AddField(
            model_name="mcpinvocation",
            name="trace_id",
            field=models.CharField(blank=True, db_index=True, default="", max_length=96, verbose_name="链路追踪标识"),
        ),
    ]
