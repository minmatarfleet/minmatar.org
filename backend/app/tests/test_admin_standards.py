"""Admin standards that keep the break-glass tool fast (#3014).

A foreign key or many-to-many to a large table renders every row into a
<select>; on production data that page takes seconds to load. Use
raw_id_fields or autocomplete_fields for these.
"""

from django.contrib import admin
from django.db import models
from django.test import SimpleTestCase

# Tables with thousands of rows or more in production.
LARGE = {
    "auth.user",
    "eveonline.evecharacter",
    "eveonline.eveplayer",
    "eveonline.evecorporation",
    "fittings.evefitting",
    "fleets.evefleet",
    "fleets.evefleetinstance",
    "campaigns.campaign",
    "discord.discorduser",
    "posts.evepost",
    "eveuniverse.evetype",
    "eveuniverse.evegroup",
    "eveuniverse.eveplanet",
    "eveuniverse.evemoon",
    "eveuniverse.evesolarsystem",
}


def _plain_fields(model_admin) -> set[str]:
    readonly = model_admin.readonly_fields
    return (
        set(model_admin.raw_id_fields)
        | set(model_admin.autocomplete_fields)
        | (set(readonly) if isinstance(readonly, (list, tuple)) else set())
    )


def unbounded_widgets() -> list[str]:
    found = []
    for (
        model,
        model_admin,
    ) in admin.site._registry.items():  # pylint: disable=protected-access
        handled = _plain_fields(model_admin)
        shown = (
            {f for f in model_admin.fields if isinstance(f, str)}
            if model_admin.fields
            else None
        )
        for field in model._meta.get_fields():
            if not isinstance(
                field,
                (
                    models.ForeignKey,
                    models.OneToOneField,
                    models.ManyToManyField,
                ),
            ):
                continue
            if (
                not field.concrete
                or not field.editable
                or field.name in handled
            ):
                continue
            if shown is not None and field.name not in shown:
                continue
            if field.related_model._meta.label_lower in LARGE:
                found.append(f"{model._meta.label}.{field.name}")
    return sorted(found)


class AdminStandardsTest(SimpleTestCase):
    def test_no_select_box_over_a_large_table(self):
        self.assertEqual(
            unbounded_widgets(),
            [],
            "Add these to raw_id_fields or autocomplete_fields",
        )
