from django.db import migrations

TLF = 1000182
SELL_ISK_PER_LP = 750
DISCOUNTS = ((5_000_000, 740), (10_000_000, 725))


def set_tlf_prices(apps, schema_editor):
    """The prices BearThatCares approved with the design (#3831). LP without
    a selling price isn't for sale."""
    currency = (
        apps.get_model("industry", "IndustryLoyaltyPoint")
        .objects.filter(corporation_id=TLF)
        .first()
    )
    if currency is None:
        return
    currency.sell_isk_per_lp = SELL_ISK_PER_LP
    currency.save(update_fields=["sell_isk_per_lp"])
    discount = apps.get_model("industry", "IndustryLoyaltyPointVolumeDiscount")
    for from_lp, isk_per_lp in DISCOUNTS:
        discount.objects.update_or_create(
            loyalty_point=currency,
            from_lp=from_lp,
            defaults={"isk_per_lp": isk_per_lp},
        )


class Migration(migrations.Migration):

    dependencies = [("industry", "0069_lp_selling_price")]

    operations = [
        migrations.RunPython(set_tlf_prices, migrations.RunPython.noop)
    ]
