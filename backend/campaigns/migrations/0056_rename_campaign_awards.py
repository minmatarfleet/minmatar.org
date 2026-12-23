from django.db import migrations

RENAMED = [
    ("warlord", "top_scorer", "Top Scorer"),
    ("closer", "plexer", "Plexer"),
]


def rename(apps, schema_editor):
    awards = apps.get_model("campaigns", "CampaignAward").objects
    for old, new, label in RENAMED:
        awards.filter(code=old).update(code=new, label=label)


def undo(apps, schema_editor):
    awards = apps.get_model("campaigns", "CampaignAward").objects
    for old, new, _ in RENAMED:
        awards.filter(code=new).update(code=old, label=old.capitalize())


class Migration(migrations.Migration):
    dependencies = [("campaigns", "0055_campaigntimertoken")]

    operations = [migrations.RunPython(rename, undo)]
