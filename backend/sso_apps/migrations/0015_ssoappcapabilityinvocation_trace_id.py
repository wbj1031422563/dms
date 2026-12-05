from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("sso_apps", "0014_ssoappcapability_access_scope"),
    ]

    operations = [
        migrations.AddField(
            model_name="ssoappcapabilityinvocation",
            name="trace_id",
            field=models.CharField(blank=True, db_index=True, default="", max_length=96, verbose_name="链路追踪标识"),
        ),
    ]
