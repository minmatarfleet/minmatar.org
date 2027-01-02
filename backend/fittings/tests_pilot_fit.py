"""The opened fit's answers: does it fit, can I buy it, who flies it
(GET /api/fittings/{id}/check, /supply and /pilots)."""

import json
from datetime import timedelta

from django.contrib.auth.models import Group
from django.core.cache import cache
from django.db import connection
from django.test import Client, SimpleTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from app.testing import auth_headers, make_community_member
from capabilities.engine.fit import parse_fit
from capabilities.engine.pilot_fit import check_pilot, compact_versions
from capabilities.tests.helpers import (
    all_skills_at,
    fixture_eft,
    fixture_sde,
    store_fixture_snapshot,
)
from discord.testing import without_discord_group_sync
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.helpers.characters import set_primary_character
from eveonline.models import (
    EveCharacter,
    EveCharacterKillmail,
    EveCharacterKillmailAttacker,
    EveCharacterSkill,
)
from fittings.eft import parse_eft_items
from fittings.helpers.module_substitutions import names_are_variants
from fittings.helpers.pilot_fit import eft_with_swaps
from fittings.models import EveFitting, FittingTag
from groups.models import AffiliationType, UserAffiliation
from market.models import (
    EveMarketContract,
    EveMarketItemHistory,
    EveMarketItemOrder,
)
from structures.tests.test_stagings import make_location

HOME, FORWARD = 1, 2
CPU_MANAGEMENT = 3426


class CheckPilotTestCase(SimpleTestCase):
    """The rules, on real fits and a real piece of the static data."""

    def setUp(self):
        self.sde = fixture_sde()

    def check(self, name, skills, options=None, eft=None):
        fit = parse_fit(self.sde, eft or fixture_eft(name))
        if options is None:
            options = {
                module: compact_versions(self.sde, module, names_are_variants)
                for module in set(fit.module_ids)
            }
        return check_pilot(self.sde, fit, skills, options)

    def type_id(self, name):
        return self.sde.resolve(name)

    def test_every_skill_at_five_fits_with_nothing_to_train(self):
        result = self.check("napoc", all_skills_at(self.sde, 5))
        self.assertTrue(result.fits)
        self.assertEqual(result.missing, [])
        self.assertEqual(result.swaps, [])

    def test_a_pilot_over_on_cpu_is_told_what_to_train(self):
        skills = all_skills_at(self.sde, 5)
        skills[CPU_MANAGEMENT] = 3
        result = self.check("links_brutix_navy", skills, options={})
        self.assertFalse(result.fits)
        self.assertTrue(result.can_use)
        self.assertGreater(result.cpu_used, result.cpu_output)
        self.assertEqual(
            [(m.skill, m.have) for m in result.missing],
            [(CPU_MANAGEMENT, 3)],
        )
        self.assertGreater(result.days, 0)

    def test_training_what_is_missing_makes_it_fit(self):
        skills = all_skills_at(self.sde, 3)
        result = self.check("napoc", skills)
        self.assertFalse(result.fits)
        for missing in result.missing:
            skills[missing.skill] = missing.need
        self.assertTrue(self.check("napoc", skills).fits)

    def test_modules_the_pilot_cannot_use_do_not_fit(self):
        """CPU and power grid to spare, but the launchers need a skill."""
        result = self.check("rlml_caracal", all_skills_at(self.sde, 4))
        self.assertFalse(result.can_use)
        self.assertFalse(result.fits)
        self.assertLess(result.cpu_used, result.cpu_output)

    def test_drones_a_pilot_cannot_launch_do_not_stop_the_fit(self):
        skills = all_skills_at(self.sde, 5)
        for name in ("Drones", "Light Drone Operation"):
            skills[self.type_id(name)] = 0
        self.assertTrue(self.check("napoc", skills).fits)

    def test_a_swap_closes_the_gap_and_is_the_fewest(self):
        webifier = self.type_id("Stasis Webifier II")
        compact = self.type_id("Fleeting Compact Stasis Webifier")
        skills = all_skills_at(self.sde, 5)
        skills[self.type_id("Propulsion Jamming")] = 3
        eft = "[Curse, Web]\n" + "Stasis Webifier II\n" * 2
        result = self.check("", skills, eft=eft)
        self.assertFalse(result.fits)
        self.assertEqual(
            [(s.module, s.substitute, s.count) for s in result.swaps],
            [(webifier, compact, 2)],
        )

    def test_an_overloaded_fit_changes_as_little_as_it_can(self):
        """13 CPU over: the membrane (12) and the disruptor (8) would do it
        together, the microwarpdrive (25) does it alone."""
        names = {
            "Multispectrum Energized Membrane II": (
                "Compact Multispectrum Energized Membrane"
            ),
            "Warp Disruptor II": "Warp Scrambler II",
            "50MN Quad LiF Restrained Microwarpdrive": "10MN Afterburner II",
        }
        options = {
            self.type_id(a): [self.type_id(b)] for a, b in names.items()
        }
        skills = all_skills_at(self.sde, 5)
        skills[CPU_MANAGEMENT] = 4
        swaps = self.check("links_brutix_navy", skills, options).swaps
        self.assertEqual(
            [(self.sde.name(s.module), s.cpu) for s in swaps],
            [("50MN Quad LiF Restrained Microwarpdrive", 25.0)],
        )
        # Without that one it takes the other two.
        del options[self.type_id("50MN Quad LiF Restrained Microwarpdrive")]
        swaps = self.check("links_brutix_navy", skills, options).swaps
        self.assertEqual(len(swaps), 2)

    def test_no_swaps_for_a_hull_the_pilot_cannot_sit_in(self):
        skills = all_skills_at(self.sde, 5)
        skills[self.type_id("Amarr Cruiser")] = 0
        eft = "[Curse, Web]\nStasis Webifier II"
        result = self.check("", skills, eft=eft)
        self.assertFalse(result.fits)
        self.assertEqual(result.swaps, [])

    def test_compact_versions_keep_size_and_job(self):
        def compact(name):
            return [
                self.sde.name(t)
                for t in compact_versions(
                    self.sde, self.type_id(name), names_are_variants
                )
            ]

        self.assertEqual(
            compact("Stasis Webifier II"),
            ["Fleeting Compact Stasis Webifier"],
        )
        # 400mm plates are the only compact ones in the fixture.
        self.assertEqual(
            compact("400mm Steel Plates II"),
            ["400mm Rolled Tungsten Compact Plates"],
        )
        self.assertEqual(compact("Imperial Navy 1600mm Steel Plates"), [])


class SwapTextTestCase(SimpleTestCase):
    def test_only_fitted_modules_change(self):
        eft = (
            "[Curse, Web]\r\n"
            "Stasis Webifier II /offline\r\n"
            "Medium Pulse Laser II, Scorch M\r\n"
            "[Empty Med slot]\r\n\r\n"
            "Stasis Webifier II x1\r\n"
        )
        changed = eft_with_swaps(
            eft,
            {
                "Stasis Webifier II": "Fleeting Compact Stasis Webifier",
                "Medium Pulse Laser II": "Medium Compact Pulse Laser",
            },
        )
        self.assertEqual(
            changed.split("\n"),
            [
                "[Curse, Web]",
                "Fleeting Compact Stasis Webifier /offline",
                "Medium Compact Pulse Laser, Scorch M",
                "[Empty Med slot]",
                "",
                "Stasis Webifier II x1",
                "",
            ],
        )
        self.assertEqual(len(parse_eft_items(changed)), 3)


class OpenedFitTestCase(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.client = Client()
        eft = fixture_eft("rlml_caracal")
        self.fitting = EveFitting.objects.create(
            name="Rapid Light Missiles",
            ship_id=621,
            description="",
            eft_format=eft,
        )

    def get(self, what, user=None, status=200, fitting_id=None, **params):
        response = self.client.get(
            f"/api/fittings/{fitting_id or self.fitting.pk}/{what}",
            params,
            **(auth_headers(user) if user else {}),
        )
        self.assertEqual(response.status_code, status, response.content)
        return json.loads(response.content)

    def make_character(self, character_id, name, level=None, **fields):
        character = EveCharacter.objects.create(
            character_id=character_id,
            character_name=name,
            **{"user": self.user, **fields},
        )
        if level is not None:
            EveCharacterSkill.objects.bulk_create(
                EveCharacterSkill(
                    character=character,
                    skill_id=skill_id,
                    skill_name=str(skill_id),
                    skill_level=at,
                    skill_points=0,
                )
                for skill_id, at in all_skills_at(fixture_sde(), level).items()
            )
        return character


class CheckEndpointTestCase(OpenedFitTestCase):
    def setUp(self):
        super().setUp()
        store_fixture_snapshot()

    def test_signed_out_every_skill_is_at_five(self):
        body = self.get("check")
        self.assertTrue(body["checked"])
        self.assertTrue(body["fits"])
        self.assertIsNone(body["character_id"])
        self.assertEqual(body["characters"], [])

    def test_the_main_is_checked_first_and_an_alt_when_asked(self):
        self.make_character(1, "Able Alt", level=5)
        main = self.make_character(2, "Zed Main", level=3)
        set_primary_character(self.user, main)
        body = self.get("check", self.user)
        self.assertEqual(body["character_id"], 2)
        self.assertFalse(body["fits"])
        self.assertTrue(body["missing_skills"])
        self.assertEqual(
            [c["name"] for c in body["characters"]], ["Zed Main", "Able Alt"]
        )
        self.assertTrue(self.get("check", self.user, character_id=1)["fits"])

    def test_someone_elses_character_is_never_used(self):
        self.make_character(1, "Mine", level=5)
        self.make_character(2, "Theirs", level=1, user=None)
        body = self.get("check", self.user, character_id=2)
        self.assertEqual(body["character_id"], 1)
        self.assertEqual(len(body["characters"]), 1)

    def test_a_pilot_without_skills_on_the_site_gets_every_skill_at_five(self):
        self.make_character(1, "Unread")
        body = self.get("check", self.user)
        self.assertIsNone(body["character_id"])
        self.assertEqual(body["characters"], [])
        self.assertTrue(body["fits"])

    def test_swaps_come_with_the_fit_to_copy(self):
        self.fitting.eft_format = "[Curse, Web]\nStasis Webifier II"
        self.fitting.save()
        pilot = self.make_character(1, "Pilot", level=5)
        EveCharacterSkill.objects.filter(
            character=pilot,
            skill_id=fixture_sde().resolve("Propulsion Jamming"),
        ).update(skill_level=3)
        body = self.get("check", self.user)
        self.assertEqual(
            body["swaps"][0]["substitute_name"],
            "Fleeting Compact Stasis Webifier",
        )
        self.assertEqual(
            body["eft_with_swaps"],
            "[Curse, Web]\nFleeting Compact Stasis Webifier",
        )

    def test_a_fit_the_engine_does_not_know_is_not_checked(self):
        self.fitting.eft_format = "[Fortizar, Home]\nStandup Launcher I"
        self.fitting.save()
        self.assertFalse(self.get("check")["checked"])

    def test_a_missing_fit_is_a_404(self):
        for what in ("check", "supply"):
            self.get(what, status=404, fitting_id=999999)


class SupplyEndpointTestCase(OpenedFitTestCase):
    """The Purchase tab: what is for sale, and who is told."""

    def setUp(self):
        super().setUp()
        self.home = make_location(
            HOME,
            "Amamake - Keep",
            "Amamake - Keep",
            staging_active=True,
            market_active=True,
        )
        self.fitting.eft_format = (
            "[Test Hull, Fit]\nTest Gun, Test Ammo\nTest Gun\n\n"
            "Test Drone x5\n\nTest Ammo x100\nTest Gun x1"
        )
        self.fitting.save()
        self.types = {}
        for index, (name, category) in enumerate(
            (
                ("Test Hull", 6),
                ("Test Gun", 7),
                ("Test Ammo", 8),
                ("Test Drone", 18),
            )
        ):
            group = EveGroup.objects.create(
                id=99901 + index,
                name=name,
                published=True,
                eve_category=EveCategory.objects.get_or_create(
                    id=category, defaults={"name": name, "published": True}
                )[0],
            )
            self.types[name] = EveType.objects.create(
                id=99901 + index, name=name, published=True, eve_group=group
            )

    def sell(self, price, location=None, **fields):
        EveMarketContract.objects.create(
            **{
                "id": 700 + EveMarketContract.objects.count(),
                "title": "x",
                "price": price,
                "status": "outstanding",
                "issuer_external_id": 1,
                "location": location or self.home,
                "fitting": self.fitting,
                **fields,
            }
        )

    def list(self, name, quantity, price, location=None, **fields):
        EveMarketItemOrder.objects.create(
            item=self.types[name],
            location=location or self.home,
            quantity=quantity,
            price=price,
            **fields,
        )

    def jita(self, **prices):
        for name, price in prices.items():
            EveMarketItemHistory.objects.create(
                region_id=10000002,
                item=self.types[f"Test {name}"],
                date=timezone.now().date() - timedelta(days=1),
                average=price,
                highest=price,
                lowest=price,
                order_count=1,
                volume=10,
            )

    def deploy(self, **fields):
        return make_location(
            FORWARD,
            "Forward - Base",
            "Forward",
            deployment_active=True,
            audience="alliance",
            **fields,
        )

    def member(self):
        make_community_member(self.user)
        cache.clear()
        return self.user

    def contracts(self, user=None):
        return self.get("supply", user or self.member())[0]["contracts"]

    def market(self, user=None):
        return self.get("supply", user)[0]["market"]

    def test_counts_contracts_and_their_lowest_price(self):
        self.sell(40)
        self.sell(33)
        self.sell(1, status="finished")
        # Named after the fit, so it counts however little of it is inside.
        self.sell(50, items_fetched=True, match_score=0.1)
        self.assertEqual(
            self.contracts(), {"for_sale": 3, "lowest_price": 33.0}
        )

    def test_a_contract_priced_at_0_or_run_out_is_not_for_sale(self):
        self.sell(0)
        self.sell(20, expires_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(
            self.contracts(), {"for_sale": 0, "lowest_price": None}
        )

    def test_a_far_too_expensive_contract_is_not_for_sale(self):
        # Ammo costs too little to have a whole price; that changes nothing.
        self.jita(Hull=1000, Gun=100, Drone=10, Ammo=0)
        # 1,350 in Jita: the hull, three guns and five drones.
        self.sell(4050)
        self.sell(4051)
        self.assertEqual(
            self.contracts(), {"for_sale": 1, "lowest_price": 4050.0}
        )

    def test_without_a_jita_price_for_a_module_every_contract_counts(self):
        self.jita(Hull=1000, Drone=10)
        self.sell(10**9)
        self.assertEqual(self.contracts()["for_sale"], 1)

    def test_contracts_are_left_out_for_who_may_not_see_them(self):
        self.sell(40)
        self.assertIsNone(self.get("supply")[0]["contracts"])
        self.assertIsNone(self.get("supply", self.user)[0]["contracts"])
        self.assertEqual(self.contracts()["for_sale"], 1)

    def test_a_deployment_shows_only_to_those_who_may_know(self):
        self.sell(5, location=self.deploy())
        self.assertEqual([p["kind"] for p in self.get("supply")], ["home"])
        rows = self.get("supply", self.member())
        self.assertEqual(
            [(p["kind"], p["contracts"]["for_sale"]) for p in rows],
            [("home", 0), ("deployed", 1)],
        )

    def test_counts_complete_ships_without_their_cargo(self):
        self.list("Test Hull", 9, 1000)
        # Two fitted guns for each ship: five guns are two ships. The spare
        # gun and the ammo are cargo.
        self.list("Test Gun", 4, 30)
        self.list("Test Gun", 1, 20)
        self.list("Test Drone", 14, 2)
        self.assertEqual(
            self.market(), {"for_sale": 2, "lowest_price": 1060.0}
        )

    def test_a_missing_part_leaves_no_ship_and_no_price(self):
        self.list("Test Hull", 1, 1000)
        self.list("Test Gun", 2, 1)
        self.list("Test Drone", 4, 1)
        self.list("Test Drone", 50, 1, is_buy_order=True)
        self.list("Test Drone", 50, 1, location=make_location(9, "Far", "F"))
        self.assertEqual(self.market(), {"for_sale": 0, "lowest_price": None})

    def test_a_part_the_site_does_not_know_counts_as_missing(self):
        self.list("Test Hull", 1, 1000)
        self.list("Test Drone", 5, 1)
        self.types["Test Gun"].delete()
        self.assertEqual(self.market()["for_sale"], 0)

    def test_another_place_asks_no_more_of_the_database(self):
        self.sell(40)
        user = self.member()
        self.get("supply", user)
        with CaptureQueriesContext(connection) as queries:
            self.get("supply", user)
        for_one_place = len(queries)
        self.sell(50, location=self.deploy(market_active=True))
        cache.clear()  # Where we stage is kept for a while.
        self.get("supply", user)
        with self.assertNumQueries(for_one_place):
            self.assertEqual(len(self.get("supply", user)), 2)

    def test_an_untracked_deployment_is_unknown_not_empty(self):
        self.deploy()
        home, deployed = self.get("supply", self.member())
        self.assertEqual(home["market"]["for_sale"], 0)
        self.assertIsNone(deployed["market"])


class PilotsEndpointTestCase(OpenedFitTestCase):
    def join_alliance(self):
        with without_discord_group_sync():
            UserAffiliation.objects.create(
                user=self.user,
                affiliation=AffiliationType.objects.create(
                    name="Alliance",
                    priority=1,
                    group=Group.objects.create(name="Alliance"),
                ),
            )

    def killmail(self, number, *, hull=621, attackers=(), victim=None, days=1):
        mail = EveCharacterKillmail.objects.create(
            id=number,
            killmail_id=number,
            killmail_hash="x",
            killmail_time=timezone.now() - timedelta(days=days),
            solar_system_id=1,
            ship_type_id=hull if victim else 587,
            victim_character_id=victim,
            victim_alliance_id=MINMATAR_FLEET_ALLIANCE_ID if victim else 5,
            attackers="[]",
            items="[]",
            character=self.reader,
        )
        for character_id in attackers:
            EveCharacterKillmailAttacker.objects.create(
                killmail=mail,
                character_id=character_id,
                alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
                ship_type_id=hull,
            )

    def setUp(self):
        super().setUp()
        ours = {"user": None, "alliance_id": MINMATAR_FLEET_ALLIANCE_ID}
        self.reader = self.make_character(1, "Ace", **ours)
        self.make_character(2, "Bee", **ours)
        self.make_character(3, "Gone", user=None, alliance_id=5)

    def test_kills_and_losses_in_the_hull(self):
        self.killmail(10, attackers=(1, 2, 3))
        self.killmail(11, attackers=(1,))
        self.killmail(12, victim=2)
        self.killmail(13, attackers=(1,), hull=587)
        self.killmail(14, attackers=(1,), days=91)
        self.join_alliance()
        self.assertEqual(
            self.get("pilots", self.user),
            [
                {"character_id": 1, "name": "Ace", "kills": 2, "losses": 0},
                {"character_id": 2, "name": "Bee", "kills": 1, "losses": 1},
            ],
        )

    def test_only_alliance_pilots_see_them(self):
        self.get("pilots", status=401)
        self.get("pilots", self.user, status=403)

    def test_a_hull_nobody_flew_is_an_empty_list(self):
        self.join_alliance()
        self.assertEqual(self.get("pilots", self.user), [])


class AreaAndStyleTestCase(OpenedFitTestCase):
    def listed(self):
        rows = json.loads(self.client.get("/api/fittings/").content)
        return next(row for row in rows if row["id"] == self.fitting.pk)

    def test_the_tags_place_the_fit(self):
        self.fitting.set_tag_slugs(
            [
                FittingTag.FACTION_WARFARE,
                FittingTag.SOLO,
                FittingTag.NULLSEC,
                FittingTag.SCRAM_KITE,
            ]
        )
        row = self.listed()
        self.assertEqual(row["areas"], ["solo", "faction_warfare"])
        self.assertEqual(row["style"], "scram_kite")

    def test_a_fit_nobody_has_sorted_has_neither(self):
        row = self.listed()
        self.assertEqual(row["areas"], [])
        self.assertIsNone(row["style"])
