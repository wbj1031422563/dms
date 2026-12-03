from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("page_guide", "0005_alter_pageguidestep_route"),
    ]

    operations = [
        migrations.AddField(
            model_name="pageguidestep",
            name="follow_target",
            field=models.BooleanField(default=False, verbose_name="点击目标后跟随站内跳转"),
        ),
    ]
