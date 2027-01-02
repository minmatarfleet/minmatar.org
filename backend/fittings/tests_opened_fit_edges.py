"""Edge cases of the opened fit's answers and the list's areas and style."""

from django.core.cache import cache
from eveuniverse.models import EveCategory, EveGroup, EveType

from capabilities.tests.helpers import fixture_sde, store_fixture_snapshot
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacterSkill
from fittings import tests_pilot_fit as base
from fittings.models import (
    EveFitting,
    EveFittingModuleSubstitution,
    FittingTag,
)
from structures.tests.test_stagings import make_location

WEB = "Stasis Webifier II"
COMPACT_WEB = "Fleeting Compact Stasis Webifier"


def set_skill(character, name, level):
    skill = EveCharacterSkill.objects.get(
        character=character, skill_id=fixture_sde().resolve(name)
    )
    skill.skill_level = level
    skill.save()


def eve_type(name):
    category, _ = EveCategory.objects.get_or_create(
        id=7, defaults={"name": "Module", "published": True}
    )
    group, _ = EveGroup.objects.get_or_create(
        id=65,
        defaults={
            "name": "Stasis Web",
            "eve_category": category,
            "published": True,
        },
    )
    return EveType.objects.create(
        id=fixture_sde().resolve(name),
        name=name,
        eve_group=group,
        published=True,
    )


class CheckEdgeTestCase(base.OpenedFitTestCase):
    def setUp(self):
        super().setUp()
        store_fixture_snapshot()

    def set_eft(self, eft):
        self.fitting.eft_format = eft
        self.fitting.save()

    def webless_pilot(self, character_id=1, name="Pilot"):
        """Every skill at V but too little to use a tech II web."""
        pilot = self.make_character(character_id, name, level=5)
        set_skill(pilot, "Propulsion Jamming", 3)
        return pilot

    def test_recorded_swap_wins_and_changes_show_at_once(self):
        self.set_eft(f"[Curse, Web]\n{WEB}")
        self.webless_pilot()
        first = self.get("check", self.user)
        self.assertEqual(first["swaps"][0]["substitute_name"], COMPACT_WEB)

        recorded = EveFittingModuleSubstitution.objects.create(
            fitting=self.fitting,
            preferred_module=eve_type(WEB),
            substitute_module=eve_type("Federation Navy Stasis Webifier"),
        )
        body = self.get("check", self.user)
        self.assertEqual(
            body["eft_with_swaps"],
            "[Curse, Web]\nFederation Navy Stasis Webifier",
        )

        recorded.delete()
        body = self.get("check", self.user)
        self.assertEqual(body["swaps"][0]["substitute_name"], COMPACT_WEB)

    def test_changed_skills_show_at_once(self):
        self.set_eft(f"[Curse, Web]\n{WEB}")
        pilot = self.webless_pilot()
        self.assertFalse(self.get("check", self.user)["fits"])
        set_skill(pilot, "Propulsion Jamming", 5)
        body = self.get("check", self.user)
        self.assertTrue(body["fits"])
        self.assertEqual(body["missing_skills"], [])
        self.assertIsNone(body["eft_with_swaps"])

    def test_an_edited_fit_shows_at_once(self):
        self.set_eft(f"[Curse, Web]\n{WEB}")
        self.webless_pilot()
        self.assertFalse(self.get("check", self.user)["fits"])
        self.set_eft(f"[Curse, Web]\n{COMPACT_WEB}")
        self.assertTrue(self.get("check", self.user)["fits"])

    def test_swapped_text_keeps_offline_drones_and_cargo(self):
        rest = f"\n\n\nWarrior II x5\n\n\n{WEB} x2"
        self.set_eft(f"[Curse, Web]\n{WEB}\n{WEB} /offline{rest}")
        self.webless_pilot()
        text = self.get("check", self.user)["eft_with_swaps"]
        self.assertIsNotNone(text)
        lines = text.split("\n")
        self.assertEqual(lines[1], COMPACT_WEB)
        self.assertTrue(lines[2].endswith(" /offline"), lines[2])
        self.assertEqual("\n".join(lines[3:]), rest[1:])

    def test_a_main_without_skills_is_passed_over(self):
        main = self.make_character(1, "Unread Main")
        set_primary_character(self.user, main)
        self.make_character(2, "Read Alt", level=5)
        for params in ({}, {"character_id": 1}):
            body = self.get("check", self.user, **params)
            self.assertEqual(body["character_id"], 2, params)
            self.assertEqual(
                [c["character_id"] for c in body["characters"]], [2]
            )

    def test_another_pilots_id_tells_nothing_without_own_skills(self):
        self.set_eft(f"[Curse, Web]\n{WEB}")
        self.webless_pilot(2, "Theirs")
        # Warm the cache as its owner, then ask as somebody else.
        self.assertFalse(self.get("check", self.user)["fits"])
        stranger = type(self.user).objects.create(username="other")
        for user in (None, stranger):
            body = self.get("check", user, character_id=2)
            self.assertIsNone(body["character_id"])
            self.assertEqual(body["characters"], [])
            self.assertTrue(body["fits"])
            self.assertEqual(body["missing_skills"], [])

    def test_over_at_level_five_is_not_trainable(self):
        self.set_eft("[Curse, Over]\n" + f"{WEB}\n" * 40)
        body = self.get("check")
        self.assertTrue(body["checked"])
        self.assertFalse(body["fits"])
        self.assertFalse(body["trainable"])
        self.assertGreater(body["cpu_used"], body["cpu_output"])

    def test_each_kind_of_module_says_what_one_copy_takes(self):
        """Once per kind, offline ones too."""
        self.set_eft(f"[Curse, Web]\n{WEB}\n{WEB}\nHeat Sink II /offline")
        body = self.get("check")
        web = fixture_sde().resolve(WEB)
        loads = {m["type_id"]: m for m in body["modules"]}
        self.assertEqual(
            set(loads), {web, fixture_sde().resolve("Heat Sink II")}
        )
        self.assertEqual(len(body["modules"]), 2)
        self.assertEqual(body["cpu_used"], round(2 * loads[web]["cpu"], 2))
        self.assertEqual(body["power_used"], round(2 * loads[web]["power"], 2))

    def test_what_a_module_takes_follows_the_pilots_skills(self):
        launcher = fixture_sde().resolve("Rapid Light Missile Launcher II")

        def cpu(user=None):
            modules = self.get("check", user)["modules"]
            return next(m["cpu"] for m in modules if m["type_id"] == launcher)

        pilot = self.make_character(1, "Pilot", level=5)
        self.assertEqual(cpu(self.user), cpu())
        set_skill(pilot, "Weapon Upgrades", 1)
        self.assertGreater(cpu(self.user), cpu())

    def test_no_more_than_three_kinds_are_swapped(self):
        self.set_eft(
            "[Curse, Many]\n400mm Steel Plates II\n"
            "Multispectrum Energized Membrane II\n"
            f"{WEB}\nWarp Disruptor II\nHeat Sink II"
        )
        pilot = self.make_character(1, "Green", level=5)
        for name in ("Hull Upgrades", "Propulsion Jamming", "Mechanics"):
            set_skill(pilot, name, 1)
        body = self.get("check", self.user)
        self.assertFalse(body["fits"])
        self.assertLessEqual(len(body["swaps"]), 3)
        if not body["swaps"]:
            self.assertIsNone(body["eft_with_swaps"])


class GoneFitTestCase(base.OpenedFitTestCase):
    def test_a_retired_fit_is_a_404_everywhere_even_after_caching(self):
        store_fixture_snapshot()
        self.make_superuser()
        base.PilotsEndpointTestCase.join_alliance(self)
        for what in ("check", "supply", "pilots"):
            self.get(what, self.user)
        self.fitting.delete()
        for what in ("check", "supply", "pilots"):
            with self.subTest(what):
                self.get(what, self.user, status=404)


class SupplyEdgeTestCase(base.OpenedFitTestCase):
    sell = base.SupplyEndpointTestCase.sell

    def setUp(self):
        super().setUp()
        self.home = make_location(
            base.HOME, "Home - Keep", "Home - Keep", staging_active=True
        )

    def test_free_contracts_other_fits_and_other_places(self):
        other = EveFitting.objects.create(
            name="Other", ship_id=621, description="", eft_format="x"
        )
        self.sell(0)
        self.sell(5, fitting=other)
        self.sell(6, location=make_location(9, "Elsewhere", "Elsewhere"))
        self.sell(7, status="expired")
        self.make_superuser()
        rows = self.get("supply", self.user)
        self.assertEqual(len(rows), 1)
        self.assertEqual(
            rows[0]["contracts"], {"for_sale": 0, "lowest_price": None}
        )

    def test_a_hidden_deployment_stays_hidden_after_an_allowed_view(self):
        place = make_location(
            base.FORWARD,
            "Forward - Base",
            "Forward",
            deployment_active=True,
            audience="alliance",
        )
        self.sell(5, location=place)
        self.make_superuser()
        self.assertEqual(len(self.get("supply", self.user)), 2)
        self.assertEqual([p["kind"] for p in self.get("supply")], ["home"])
        stranger = type(self.user).objects.create(username="other")
        self.assertEqual(
            [p["kind"] for p in self.get("supply", stranger)], ["home"]
        )

    def test_a_home_that_is_also_deployed_is_listed_once(self):
        self.home.deployment_active = True
        self.home.save()
        self.sell(5)
        rows = self.get("supply")
        self.assertEqual([p["kind"] for p in rows], ["home"])


class PilotsEdgeTestCase(base.OpenedFitTestCase):
    join_alliance = base.PilotsEndpointTestCase.join_alliance
    killmail = base.PilotsEndpointTestCase.killmail

    def setUp(self):
        super().setUp()
        ours = {"user": None, "alliance_id": MINMATAR_FLEET_ALLIANCE_ID}
        self.reader = self.make_character(1, "P1", **ours)
        for number in range(2, 8):
            self.make_character(number, f"P{number}", **ours)
        self.make_character(8, "Gone", user=None, alliance_id=5)
        self.join_alliance()

    def test_top_five_by_kills_without_leavers(self):
        number = 100
        for character_id in range(1, 9):
            # Pilot N has N kills; the leaver has the most.
            for _ in range(character_id):
                number += 1
                self.killmail(number, attackers=(character_id,))
        self.killmail(900, victim=8)
        self.killmail(901, victim=7, days=89)
        self.killmail(902, victim=7, days=91)
        self.killmail(903, victim=7, hull=587 + 1)
        rows = self.get("pilots", self.user)
        self.assertEqual(
            [(r["character_id"], r["kills"], r["losses"]) for r in rows],
            [(7, 7, 1), (6, 6, 0), (5, 5, 0), (4, 4, 0), (3, 3, 0)],
        )


class AreaStyleEdgeTestCase(base.OpenedFitTestCase):
    listed = base.AreaAndStyleTestCase.listed

    def test_every_area_and_one_style(self):
        areas = [
            "solo",
            "faction_warfare",
            "small_gang",
            "fleet_composition",
            "capitals",
            "industry",
            "exploration",
        ]
        self.fitting.set_tag_slugs(
            areas + [FittingTag.KITE.value, FittingTag.BRAWL.value]
        )
        row = self.listed()
        self.assertEqual(row["areas"], areas)
        self.assertEqual(row["style"], "brawl")

    def test_tags_that_are_neither(self):
        self.fitting.set_tag_slugs(
            ["highsec", "nullsec", "nanogang", "new_player_friendly"]
        )
        cache.clear()
        row = self.listed()
        self.assertEqual(row["areas"], [])
        self.assertIsNone(row["style"])
