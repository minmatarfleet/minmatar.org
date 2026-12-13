from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("freight", "0026_freight_discount_codes"),
    ]

    operations = [
        migrations.AddField(
            model_name="freightcontractcheck",
            name="express",
            field=models.BooleanField(db_default=False, default=False),
        ),
    ]
