from django.db import migrations, models


class Migration(migrations.Migration):
    """A page is recorded under its own address, which is longer than its short name."""

    dependencies = [
        ("referrals", "0004_alter_referralclick_page"),
    ]

    operations = [
        migrations.AlterField(
            model_name="referralclick",
            name="page",
            field=models.CharField(max_length=255),
        ),
    ]
