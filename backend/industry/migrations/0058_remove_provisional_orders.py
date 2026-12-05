# Remove provisional industry orders (claiming window, unfulfilled remainders).

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("industry", "0057_repost_missing_lp_buyback_awaiting_lp"),
    ]

    operations = [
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
    ]
