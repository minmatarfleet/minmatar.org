# Support tribe: Recon (the old Intel Scouts group), Readiness, Diplomacy
# and Structures. Production was moved by hand on 17 Dec 2026
# (docs/tribes/moving-groups.md); this makes fresh databases match and
# fills in descriptions that are still blank. It never overwrites text a
# chief wrote, never renames a group a chief renamed, and makes no auth
# groups or Discord roles (the site makes those when a group is created).

from django.db import migrations

SUPPORT = {
    "slug": "support",
    "name": "Support",
    "description": (
        "The work behind every undock. Support scouts the field, keeps our "
        "allies close, our structures standing and our pilots ready."
    ),
}

# code: (name, description). Existing codes never change.
GROUPS = {
    "intel.scouts": (
        "Recon",
        "Eyes before guns. Recon scouts ahead of the fleet, answers FC "
        "intel tasks and tracks enemy capitals, so FL33T never warps in "
        "blind.",
    ),
    "support.diplomacy": (
        "Diplomacy",
        "Friends close, enemies counted. Diplomacy manages our relations "
        "with other alliances: standings, agreements and the alliance's "
        "voice at the table.",
    ),
    "support.structures": (
        "Structures",
        "Anchored and fuelled. Structures keeps the alliance's citadels, "
        "refineries and engineering complexes fuelled, defended and on "
        "time for every timer.",
    ),
}

# Groups that live in Support even though their code says otherwise.
MOVED_IN = ("intel.scouts", "pulse.readiness")


def create_support_tribe(apps, schema_editor):
    Tribe = apps.get_model("tribes", "Tribe")
    TribeGroup = apps.get_model("tribes", "TribeGroup")

    support = Tribe.objects.filter(slug=SUPPORT["slug"]).first()
    if support is None:
        support = Tribe.objects.create(
            slug=SUPPORT["slug"],
            name=SUPPORT["name"],
            description=SUPPORT["description"],
        )
    elif not support.description:
        support.description = SUPPORT["description"]
        support.save(update_fields=["description", "updated_at"])

    left_behind = set()
    for code in MOVED_IN:
        group = TribeGroup.objects.filter(code=code).first()
        if group is not None and group.tribe_id != support.pk:
            left_behind.add(group.tribe_id)
            group.tribe = support
            group.save(update_fields=["tribe"])

    for code, (name, description) in GROUPS.items():
        group = TribeGroup.objects.filter(code=code).first()
        if group is None:
            TribeGroup.objects.create(
                tribe=support, name=name, code=code, description=description
            )
            continue
        fields = []
        # Only the seeded name is replaced; a chief's own name stays.
        if code == "intel.scouts" and group.name == "Scouts":
            group.name = name
            fields.append("name")
        if not group.description:
            group.description = description
            fields.append("description")
        if fields:
            group.save(update_fields=fields)

    # A tribe the move emptied (Intel) is archived, as the move command does.
    for tribe in Tribe.objects.filter(pk__in=left_behind, is_active=True):
        if not TribeGroup.objects.filter(tribe=tribe).exists():
            tribe.is_active = False
            tribe.save(update_fields=["is_active"])


class Migration(migrations.Migration):

    dependencies = [
        ("tribes", "0062_remove_au_chief_seat"),
    ]

    operations = [
        # A rollback must not delete a group or its memberships.
        migrations.RunPython(create_support_tribe, migrations.RunPython.noop),
    ]
