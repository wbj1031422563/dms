from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("agent_registry", "0004_seed_readonly_mcp")]

    operations = [
        migrations.AddField(
            model_name="mcptool",
            name="allow_agent",
            field=models.BooleanField(default=True, verbose_name="允许 Agent 调用"),
        ),
    ]
