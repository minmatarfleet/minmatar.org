from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("eveonline", "0132_alliance_executor_corporation"),
    ]

    operations = [
        migrations.AddField(
            model_name="eveskillset",
            name="is_active",
            field=models.BooleanField(default=True),
        ),
    ]
