from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("fittings", "0056_deployed_ship")]

    operations = [
        migrations.AddField(
            model_name="deployedship",
            name="slots",
            field=models.JSONField(default=None, null=True),
        ),
    ]
