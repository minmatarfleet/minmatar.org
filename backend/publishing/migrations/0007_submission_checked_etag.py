from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("publishing", "0006_tiktok_direct_post"),
    ]

    operations = [
        migrations.AddField(
            model_name="submission",
            name="checked_etag",
            field=models.CharField(
                blank=True,
                help_text="The file's ETag when it passed the check: "
                "publishing refuses a file that changed since.",
                max_length=128,
            ),
        ),
    ]
