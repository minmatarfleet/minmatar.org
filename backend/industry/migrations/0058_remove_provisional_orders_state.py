# Provisional orders were removed. Drop their fields and model from Django's
# state only, so this release never selects the columns; the columns and table
# stay in the database until the next release drops them
# (docs/architecture/deploys.md: drop after the code that reads them is gone).

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("industry", "0057_repost_missing_lp_buyback_awaiting_lp"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.DeleteModel(
                    name="IndustryOrderUnfulfilledItem",
                ),
                migrations.RemoveIndex(
                    model_name="industryorder",
                    name="industry_order_starts_at_idx",
                ),
                migrations.RemoveField(
                    model_name="industryorder",
                    name="selection_notified_at",
                ),
                migrations.RemoveField(
                    model_name="industryorder",
                    name="started_at",
                ),
                migrations.RemoveField(
                    model_name="industryorder",
                    name="starts_at",
                ),
            ],
            database_operations=[],
        ),
    ]
