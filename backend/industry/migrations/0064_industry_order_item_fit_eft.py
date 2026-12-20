from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("industry", "0063_industry_manage_audit"),
    ]

    operations = [
        migrations.AddField(
            model_name="industryorderitem",
            name="fit_eft",
            field=models.TextField(
                blank=True,
                default="",
                help_text="EFT block of the fitting the builder delivers with each hull.",
            ),
        ),
    ]
