"""The History tab: GET /api/fittings/{id}/changes (#3993)."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.test import Client
from eveuniverse.models import (
    EveCategory,
    EveDogmaEffect,
    EveGroup,
    EveType,
    EveTypeDogmaEffect,
)

from app.test import TestCase
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter
from fittings.eft import (
    EFFECT_HI_POWER,
    EFFECT_LO_POWER,
    EFFECT_MED_POWER,
)
from fittings.helpers.fitting_changes import (
    approve_fitting_change_request,
    submit_fitting_change_request,
)
from fittings.models import (
    ChangeRevision,
    EveFitting,
    EveFittingHistory,
    EveFittingRefit,
)
from fittings.revisions import FITTING, catch_up, changing

DAY = datetime(2026, 10, 3, 12, tzinfo=timezone.utc)

# name: (group, category, slot effect)
TYPES = {
    "Damage Control II": ("Damage Control", 7, EFFECT_LO_POWER),
    "Explosive Armor Hardener II": ("Armor Hardener", 7, EFFECT_LO_POWER),
    "Corpum Membrane": ("Energized Armor Membrane", 7, EFFECT_LO_POWER),
    "Tracking Disruptor II": ("Weapon Disruptor", 7, EFFECT_MED_POWER),
    "DDO Tracking Disruptor": ("Weapon Disruptor", 7, EFFECT_MED_POWER),
    "Warp Disruptor II": ("Warp Scrambler", 7, EFFECT_MED_POWER),
    "Warp Scrambler II": ("Warp Scrambler", 7, EFFECT_MED_POWER),
    "Sensor Booster II": ("Sensor Booster", 7, EFFECT_MED_POWER),
    "200mm AutoCannon II": ("Projectile Weapon", 7, EFFECT_HI_POWER),
    "Hobgoblin II": ("Combat Drone", 18, None),
    "Warrior II": ("Combat Drone", 18, None),
    "EMP S": ("Projectile Ammo", 8, None),
    "Fusion S": ("Projectile Ammo", 8, None),
    "Nanite Repair Paste": ("Nanite Repair Paste", 8, None),
}


def seed_modules():
    groups = {}
    for number, (name, (group, category, effect)) in enumerate(TYPES.items()):
        if group not in groups:
            groups[group] = EveGroup.objects.create(
                id=990000 + number,
                name=group,
                published=True,
                eve_category=EveCategory.objects.get_or_create(
                    id=category,
                    defaults={"name": f"c{category}", "published": True},
                )[0],
            )
        eve_type = EveType.objects.create(
            id=9900000 + number,
            name=name,
            published=True,
            eve_group=groups[group],
        )
        if effect:
            dogma, _ = EveDogmaEffect.objects.get_or_create(
                id=effect, defaults={"name": f"effect{effect}"}
            )
            EveTypeDogmaEffect.objects.create(
                eve_type=eve_type, eve_dogma_effect=dogma, is_default=False
            )


def eft(*lines, name="Brawler"):
    return "\n".join([f"[Rifter, {name}]", *lines])


def swap(item):
    """(old, new) as text, "-" for nothing."""
    return tuple(
        f"{side['name']} x{side['count']}" if side else "-"
        for side in (item["old"], item["new"])
    )


@contextmanager
def at(moment):
    with patch("fittings.revisions.timezone.now", return_value=moment):
        yield


class FittingChangesTestCase(TestCase):
    def setUp(self):
        seed_modules()
        self.tamsin = self.pilot("tamsin_discord", 9001, "Tamsin Oduya")
        self.rhea = self.pilot("rhea_discord", 9002, "Rhea Voss")
        with at(DAY - timedelta(days=30)):
            self.fit = EveFitting.objects.create(
                name="Brawler",
                ship_id=587,
                description="Close range.",
                eft_format=eft("Damage Control II", "Tracking Disruptor II"),
            )

    def pilot(self, username, character_id, name):
        user = User.objects.create(username=username)
        character = EveCharacter.objects.create(
            character_id=character_id, character_name=name, user=user
        )
        set_primary_character(user, character)
        return user

    def edit(self, user, when=DAY, note="", **fields):
        with at(when), changing(user, "direct", note=note):
            for field, value in fields.items():
                setattr(self.fit, field, value)
            self.fit.save()

    def get(self, fitting_id=None):
        response = Client().get(
            f"/api/fittings/{fitting_id or self.fit.pk}/changes"
        )
        self.assertEqual(200, response.status_code, response.content)
        return response.json()

    def rows(self):
        return self.get()["changes"]

    def test_signed_out_visitors_read_who_changed_what(self):
        self.edit(
            self.tamsin,
            note="Matches what's for sale.",
            eft_format=eft("Damage Control II", "Warp Disruptor II"),
        )
        [row] = self.rows()
        self.assertEqual("2026-10-03", row["date"])
        self.assertEqual(
            {"character_id": 9001, "name": "Tamsin Oduya"}, row["pilot"]
        )
        self.assertEqual(["Matches what's for sale."], row["notes"])
        self.assertEqual(["Warp Scrambler"], row["groups"])
        [module] = row["modules"]
        self.assertTrue(module["in_slot"])
        self.assertEqual(
            ("Tracking Disruptor II x1", "Warp Disruptor II x1"), swap(module)
        )
        self.assertEqual(
            EveType.objects.get(name="Warp Disruptor II").id,
            module["new"]["type_id"],
        )

    def test_a_fit_that_never_changed_has_no_rows(self):
        self.assertEqual([], self.rows())

    def test_a_missing_or_retired_fit_is_not_found(self):
        self.edit(self.tamsin, name="Other", eft_format=eft(name="Other"))
        self.fit.delete()
        for fitting_id in (self.fit.pk, 987654):
            response = Client().get(f"/api/fittings/{fitting_id}/changes")
            self.assertEqual(404, response.status_code)

    def test_no_username_or_approver_is_told(self):
        """An approved request names who proposed it; somebody without a main
        character isn't named."""
        nobody = User.objects.create(username="secret_discord_name")
        User.objects.update(is_superuser=True)
        for proposer in User.objects.filter(
            pk__in=(self.rhea.pk, nobody.pk)
        ).order_by("pk"):
            request = submit_fitting_change_request(
                self.fit,
                change_kind="fitting_versioned",
                payload={"description": f"By {proposer.pk}"},
                user=proposer,
                note="",
            )
            approve_fitting_change_request(
                request, User.objects.get(pk=self.tamsin.pk)
            )
            self.fit.refresh_from_db()
        newest, oldest = self.rows()
        self.assertIsNone(newest["pilot"])
        self.assertEqual("Rhea Voss", oldest["pilot"]["name"])
        text = Client().get(f"/api/fittings/{self.fit.pk}/changes").content
        for private in (b"discord", b"Tamsin"):
            self.assertNotIn(private, text)

    def test_one_persons_day_is_one_row_from_start_to_end(self):
        self.edit(
            self.tamsin,
            note="First try.",
            eft_format=eft("Damage Control II", "Sensor Booster II"),
        )
        # A tag in between doesn't split the day.
        with at(DAY + timedelta(minutes=1)):
            self.fit.set_tag_slugs(["small_gang"])
        self.edit(
            self.tamsin,
            DAY + timedelta(hours=1),
            note="Better.",
            eft_format=eft("Damage Control II", "Warp Disruptor II"),
        )
        [row] = self.rows()
        self.assertEqual(["First try.", "Better."], row["notes"])
        self.assertEqual(
            [("Tracking Disruptor II x1", "Warp Disruptor II x1")],
            [swap(item) for item in row["modules"]],
        )

    def test_a_note_is_given_once_and_only_when_somebody_wrote_it(self):
        for minute, note in enumerate(
            ("With an AI assistant", "For Amamake.", "For Amamake.")
        ):
            self.edit(
                self.tamsin,
                DAY + timedelta(minutes=minute),
                note=note,
                description=f"Step {minute}",
            )
        [row] = self.rows()
        self.assertEqual(["For Amamake."], row["notes"])

    def test_another_person_or_eve_day_is_another_row(self):
        midnight = datetime(2026, 10, 4, tzinfo=timezone.utc)
        second = timedelta(seconds=1)
        self.edit(self.tamsin, midnight - second, description="One")
        self.edit(self.rhea, midnight - second, description="Two")
        self.edit(self.rhea, midnight, description="Three")
        self.assertEqual(
            [
                ("2026-10-04", "Rhea Voss"),
                ("2026-10-03", "Rhea Voss"),
                ("2026-10-03", "Tamsin Oduya"),
            ],
            [(row["date"], row["pilot"]["name"]) for row in self.rows()],
        )

    def test_a_day_that_ends_as_it_began_has_no_row(self):
        before = self.fit.eft_format
        self.edit(self.tamsin, eft_format=eft("Damage Control II"))
        self.edit(self.tamsin, DAY + timedelta(minutes=5), eft_format=before)
        self.assertEqual([], self.rows())

    def test_what_a_pilot_would_not_notice_is_left_out(self):
        self.edit(self.tamsin, aliases="Old name", minimum_pod="Snake")
        with changing(self.tamsin, "direct"):
            self.fit.set_tag_slugs(["small_gang"])
        # The same modules in another order, with other line endings.
        self.edit(
            self.tamsin,
            eft_format=eft(
                "Tracking Disruptor II", "", "Damage Control II"
            ).replace("\n", "\r\n"),
        )
        self.assertEqual([], self.rows())

    def test_swaps_pair_in_the_slot_and_by_group_first(self):
        self.edit(
            self.tamsin,
            eft_format=eft(
                "200mm AutoCannon II",
                "Tracking Disruptor II",
                "Tracking Disruptor II",
                "Warp Disruptor II",
                "Explosive Armor Hardener II",
            ),
        )
        self.edit(
            self.rhea,
            DAY + timedelta(days=1),
            eft_format=eft(
                "200mm AutoCannon II",
                "Warp Scrambler II",
                "DDO Tracking Disruptor",
                "DDO Tracking Disruptor",
                "Corpum Membrane",
            ),
        )
        newest, oldest = self.rows()
        self.assertEqual(
            {
                ("Tracking Disruptor II x2", "DDO Tracking Disruptor x2"),
                ("Warp Disruptor II x1", "Warp Scrambler II x1"),
                ("Explosive Armor Hardener II x1", "Corpum Membrane x1"),
            },
            {swap(item) for item in newest["modules"]},
        )
        self.assertEqual("Energized Armor Membrane", newest["groups"][-1])
        self.assertEqual(3, len(newest["groups"]))
        # High, then mid, then low.
        self.assertEqual(
            [
                ("-", "200mm AutoCannon II x1"),
                ("-", "Tracking Disruptor II x1"),
                ("-", "Warp Disruptor II x1"),
                ("Damage Control II x1", "Explosive Armor Hardener II x1"),
            ],
            [swap(item) for item in oldest["modules"]],
        )

    def test_an_empty_slot_is_not_filled_from_another_slot(self):
        self.edit(
            self.tamsin,
            eft_format=eft("Tracking Disruptor II", "Sensor Booster II"),
        )
        [row] = self.rows()
        self.assertEqual(
            [("-", "Sensor Booster II x1"), ("Damage Control II x1", "-")],
            [swap(item) for item in row["modules"]],
        )
        self.assertEqual(["Sensor Booster", "Damage Control"], row["groups"])

    def test_a_module_the_universe_does_not_know_keeps_its_name(self):
        self.edit(
            self.tamsin,
            eft_format=self.fit.eft_format + "\nBrand New Module",
        )
        [row] = self.rows()
        self.assertEqual(["Brand New Module"], row["groups"])
        self.assertIsNone(row["modules"][0]["new"]["type_id"])

    def test_drones_count_as_modules_and_cargo_does_not(self):
        fitted = ("200mm AutoCannon II, EMP S", "Damage Control II")
        self.edit(
            self.tamsin,
            eft_format=eft(
                *fitted, "Hobgoblin II x5", "EMP S x2000", "Fusion S x100"
            ),
        )
        self.edit(
            self.rhea,
            DAY + timedelta(days=1),
            eft_format=eft(
                "200mm AutoCannon II, Fusion S",
                "Damage Control II",
                "Warrior II x5",
                "EMP S x1500",
                "Nanite Repair Paste x20",
            ),
        )
        row = self.rows()[0]
        self.assertEqual(["Combat Drone"], row["groups"])
        self.assertEqual(
            [("Hobgoblin II x5", "Warrior II x5")],
            [swap(item) for item in row["modules"]],
        )
        self.assertFalse(row["modules"][0]["in_slot"])
        self.assertEqual(
            [
                ("EMP S x1", "Fusion S x1"),
                ("EMP S x2000", "EMP S x1500"),
                ("-", "Nanite Repair Paste x20"),
                ("Fusion S x100", "-"),
            ],
            [swap(item) for item in row["cargo"]],
        )

    def test_name_description_and_refits(self):
        with changing(None, "system"):
            for name in ("Long point", "Old one"):
                EveFittingRefit.objects.create(
                    base_fitting=self.fit,
                    name=name,
                    eft_format=eft(name=name),
                )
        with at(DAY), changing(self.rhea, "direct"):
            refit = self.fit.refits.get(name="Long point")
            refit.description = "Now longer"
            refit.save()
            self.fit.refits.get(name="Old one").delete()
            EveFittingRefit.objects.create(
                base_fitting=self.fit,
                name="Omni",
                eft_format=eft(name="Omni"),
            )
            self.fit.description = ""
            self.fit.eft_format = self.fit.eft_format.replace(
                "Brawler", "Kiter"
            )
            self.fit.name = "Kiter"
            self.fit.save()
        row = self.rows()[0]
        self.assertEqual("Kiter", row["new_name"])
        self.assertEqual("removed", row["description"])
        self.assertEqual(
            [
                ("Omni", "added"),
                ("Long point", "changed"),
                ("Old one", "removed"),
            ],
            [(refit["name"], refit["change"]) for refit in row["refits"]],
        )
        self.assertEqual([], row["modules"])

    def forget_versions(self):
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM fittings_changerevision")
            cursor.execute("DELETE FROM fittings_changehead")

    def test_an_older_change_is_named_from_the_admin_log(self):
        """The older history stored no person. The admin's log did."""
        EveFittingHistory.objects.all().delete()
        self.forget_versions()
        times = [DAY, DAY + timedelta(days=1)]
        for moment, text in zip(times, ("First", "Second")):
            old = EveFittingHistory.objects.create(
                fitting=self.fit,
                name="Brawler",
                ship_id=587,
                eft_format=self.fit.eft_format,
                description=text,
            )
            EveFittingHistory.objects.filter(pk=old.pk).update(
                created_at=moment
            )
        for moment, user in (
            (DAY + timedelta(seconds=2), self.rhea),
            (DAY + timedelta(seconds=9), self.tamsin),
            (DAY + timedelta(days=1, seconds=30), self.tamsin),
        ):
            entry = LogEntry.objects.create(
                user=user,
                content_type=ContentType.objects.get_for_model(EveFitting),
                object_id=str(self.fit.pk),
                object_repr="Brawler",
                action_flag=CHANGE,
            )
            LogEntry.objects.filter(pk=entry.pk).update(action_time=moment)
        catch_up(FITTING, self.fit.pk)
        newest, oldest = self.rows()
        self.assertIsNone(newest["pilot"])
        self.assertEqual("Rhea Voss", oldest["pilot"]["name"])

    def test_only_a_fit_older_than_the_history_says_so(self):
        self.assertIsNone(self.get()["kept_since"])
        for created, expected in (
            (datetime(2026, 4, 5, tzinfo=timezone.utc), None),
            (datetime(2026, 4, 4, 23, tzinfo=timezone.utc), "2026-04-05"),
        ):
            EveFitting.objects.filter(pk=self.fit.pk).update(
                created_at=created
            )
            self.assertEqual(expected, self.get()["kept_since"])

    def test_reading_writes_nothing(self):
        """A visitor's page view never adds a version."""
        EveFitting.objects.filter(pk=self.fit.pk).update(description="Raw")
        count = ChangeRevision.objects.count()
        self.assertEqual([], self.rows())
        self.assertEqual(count, ChangeRevision.objects.count())

    def test_queries_do_not_grow_with_the_history(self):
        self.edit(self.tamsin, eft_format=eft("Damage Control II"))
        with self.assertNumQueries(6):
            self.rows()
        for day in range(1, 6):
            self.edit(
                self.rhea,
                DAY + timedelta(days=day),
                eft_format=eft(*["Damage Control II"] * (day + 1)),
            )
        with self.assertNumQueries(6):
            self.assertEqual(6, len(self.rows()))
