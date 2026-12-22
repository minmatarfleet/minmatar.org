from django.db import migrations, models

# The lines drawn on the approved Our corporations screens (#3760), so those
# slides look as approved from the first deploy. Each CEO can change theirs
# under Settings, Corporation page.
APPROVED_TAGLINES = {
    98726134: "Casual PvP",  # Rattini Tribe
    98741376: "New pilots",  # Minmatar Fleet Academy
    1413715023: "Skirmish PvP",  # The Dark Tribe
    98530454: "Weekend PvP",  # Redux.
}


def set_approved_taglines(apps, schema_editor):
    corporations = apps.get_model("eveonline", "EveCorporation").objects
    for corporation_id, tagline in APPROVED_TAGLINES.items():
        corporations.filter(corporation_id=corporation_id, tagline="").update(
            tagline=tagline
        )


class Migration(migrations.Migration):

    dependencies = [
        ("eveonline", "0135_character_contract_items"),
    ]

    operations = [
        migrations.AddField(
            model_name="evecorporation",
            name="tagline",
            field=models.CharField(
                blank=True, db_default="", default="", max_length=40
            ),
        ),
        migrations.RunPython(set_approved_taglines, migrations.RunPython.noop),
    ]
