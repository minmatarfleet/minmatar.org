# Readiness owns skill plans. Grant the skillsets.manage feature to the
# Readiness tribe group. Thinkspeak's existing grant is left alone, so
# nobody loses access on deploy; a superuser can remove it later.

from django.db import migrations

FEATURE_CODE = "skillsets.manage"
GROUP_CODE = "pulse.readiness"


def grant_to_readiness(apps, schema_editor):
    pilot_feature = apps.get_model("groups", "PilotFeature")
    tribe_group = apps.get_model("tribes", "TribeGroup")
    feature = pilot_feature.objects.filter(code=FEATURE_CODE).first()
    group = tribe_group.objects.filter(code=GROUP_CODE).first()
    if feature is None or group is None:
        # A fresh database: sync_pilot_features seeds the registry default.
        return
    feature.tribe_groups.add(group)


class Migration(migrations.Migration):

    dependencies = [
        ("learning", "0008_skill_plan_links"),
        ("groups", "0029_corporation_affiliation_change"),
        ("tribes", "0064_config_locks_audit"),
    ]

    operations = [
        # Not reversible without risking access: leaving the grant is safe.
        migrations.RunPython(grant_to_readiness, migrations.RunPython.noop),
    ]
