from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("agent_runtime", "0002_agentactionexecution"),
    ]

    operations = [
        migrations.AddField(
            model_name="agentrun",
            name="trace_id",
            field=models.CharField(blank=True, db_index=True, default="", max_length=96, verbose_name="链路追踪 ID"),
        ),
        migrations.AddField(
            model_name="agentactionexecution",
            name="trace_id",
            field=models.CharField(blank=True, db_index=True, default="", max_length=96, verbose_name="链路追踪 ID"),
        ),
    ]
