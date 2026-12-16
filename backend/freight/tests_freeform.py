"""Freight pricing v2: freeform quotes, core routes, the banks and their API.

The seed migration loads the bank with real coordinates (Jita, Olettiers,
Amamake, Huola, ...), so these tests price the issue's worked example.
No isotope price is stored, so quotes use FALLBACK_ISOTOPE_PRICE (730).
"""

import math
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.core.cache import cache
from django.test import Client
from django.utils import timezone
from eveuniverse.models import (
    EveCategory,
    EveConstellation,
    EveGroup,
    EveRegion,
    EveSolarSystem,
    EveStation,
    EveType,
)

from app.test import TestCase
from app.testing import auth_headers
from eveonline.constants import (
    MINMATAR_FLEET_ALLIANCE_ID,
)
from eveonline.models import (
    EveCharacter,
    EveCorporation,
    EveCorporationContract,
    EveLocation,
    EvePlayer,
)
from freight.helpers.freeform import (
    system_contract_counts,
    FALLBACK_ISOTOPE_PRICE,
    FreightQuoteError,
    bank_systems,
    fuel_per_ly,
    isotope_price,
    resolve_options,
    jump_path,
    jump_range_ly,
    pushx_collateral_fee,
    pushx_estimate,
    quote,
)
from freight.helpers.pricing import route_cost_isk
from freight.helpers.system_bank import sync_freight_systems
from freight.helpers.contract_kind import (
    KindContext,
    contract_kind,
    kind_context,
)
from freight.models import (
    FREIGHT_CONTRACT_TYPE,
    FREIGHT_CORPORATION_ID,
    EveFreightRoute,
    FreightContract,
    FreightServiceCorporation,
    FreightBlockedStationType,
    FreightPricingSettings,
    FreightSystem,
)
from industry.helpers.freight_costs import estimate_freight_cost
from market.models.location_price import EveMarketItemLocationPrice
from structures.models import EveStructure
from tribes.models import Tribe, TribeGroup, TribeGroupMembership

JITA, AMAMAKE, HUOLA, ASSAH = 30000142, 30002537, 30003067, 30000075
OLETTIERS, BASGERIN, RESBROKO = 30002686, 30002666, 30002056
JITA_44 = 60003760
FULL = 350_000
B = 1_000_000_000
M = 1_000_000


def _location(location_id, system_id, name, *, structure=True):
    return EveLocation.objects.create(
        location_id=location_id,
        location_name=name,
        short_name=name[:32],
        solar_system_id=system_id,
        solar_system_name=name.split(" ")[0],
        is_structure=structure,
        freight_active=True,
    )


def _alliance_user(username, alliance_id):
    user = User.objects.create(username=username)
    character = EveCharacter.objects.create(
        character_id=abs(hash(username)) % 10**8 + 10**9,
        character_name=username,
        alliance_id=alliance_id,
        user=user,
    )
    EvePlayer.objects.create(
        user=user, primary_character=character, nickname=username
    )
    return user


class FreeformBase(TestCase):
    def setUp(self):
        super().setUp()
        self.settings = FreightPricingSettings.load()
        self.jita = _location(
            JITA_44, JITA, "Jita IV - Moon 4", structure=False
        )
        self.amamake = _location(1022167642188, AMAMAKE, "Amamake Keepstar")
        self.huola = _location(1043447911311, HUOLA, "Huola Sotiyo")
        self.basgerin = _location(1053977845857, BASGERIN, "Basgerin Forge")
        self.assah = _location(1099, ASSAH, "Assah Fortizar")

    def only_bank(self, *system_ids):
        """Shrink the bank to these systems (the worked example's lanes)."""
        FreightSystem.objects.exclude(solar_system_id__in=system_ids).update(
            active=False
        )


class FormulaTests(FreeformBase):
    def test_fuel_per_ly_at_each_skill_level(self):
        for jfc, jf, expected in (
            (0, 0, 10_000),
            (4, 4, 3_600),
            (5, 5, 2_500),
        ):
            self.settings.jfc_level, self.settings.jf_level = jfc, jf
            with self.subTest(jfc=jfc, jf=jf):
                self.assertAlmostEqual(fuel_per_ly(self.settings), expected)

    def test_jump_range(self):
        for jdc, expected in ((0, 5.0), (4, 9.0), (5, 10.0)):
            self.settings.jdc_level = jdc
            with self.subTest(jdc=jdc):
                self.assertAlmostEqual(jump_range_ly(self.settings), expected)

    def test_isotope_price_fallback_and_stale_price_are_logged(self):
        cache.clear()
        logger = "freight.helpers.freeform"
        with self.assertLogs(logger, level="WARNING") as logs:
            self.assertEqual(isotope_price(), FALLBACK_ISOTOPE_PRICE)
        self.assertIn("fallback", logs.output[0])

        self.jita.price_baseline = True
        self.jita.save()
        category = EveCategory.objects.create(
            id=4, name="Material", published=True
        )
        group = EveGroup.objects.create(
            id=423, name="Ice Product", eve_category=category, published=True
        )
        isotope = EveType.objects.create(
            id=17888, name="Nitrogen Isotopes", eve_group=group, published=True
        )
        row = EveMarketItemLocationPrice.objects.create(
            location=self.jita, item=isotope, sell_price=812
        )
        cache.clear()
        with self.assertNoLogs(logger, level="WARNING"):
            self.assertEqual(isotope_price(), 812)

        row.updated_at = timezone.now() - timedelta(days=10)
        row.save()
        with self.assertLogs(logger, level="WARNING") as logs:
            # The price is still used, only reported.
            self.assertEqual(isotope_price(), 812)
        self.assertIn("Jita book", logs.output[0])
        with self.assertNoLogs(logger, level="WARNING"):
            isotope_price()  # once an hour, not on every quote

    def test_jita_to_amamake_matches_worked_numbers(self):
        self.only_bank(JITA, OLETTIERS, AMAMAKE)
        result = quote(JITA_44, self.amamake.location_id, FULL, 0, None)
        self.assertEqual(result.kind, "freeform")
        self.assertEqual(
            [leg.destination.name for leg in result.path.legs],
            ["Olettiers", "Amamake"],
        )
        self.assertAlmostEqual(result.path.total_ly, 14.4, places=1)
        b = result.breakdown
        self.assertAlmostEqual(b["fuel_out"] / M, 37.9, places=1)
        self.assertAlmostEqual(b["fuel_back"] / M, 18.5, places=1)
        self.assertEqual(b["cynos"], 20 * M)
        self.assertEqual(b["hauler_pay"], 100 * M)
        self.assertAlmostEqual(result.isk_per_m3, 504, delta=1)

    def test_jita_to_huola_matches_worked_numbers(self):
        self.only_bank(JITA, OLETTIERS, AMAMAKE, HUOLA)
        result = quote(JITA_44, self.huola.location_id, FULL, 0, None)
        self.assertEqual(
            [leg.destination.name for leg in result.path.legs],
            ["Olettiers", "Amamake", "Huola"],
        )
        self.assertAlmostEqual(result.path.total_ly, 19.1, places=1)
        self.assertAlmostEqual(result.breakdown["fuel_back"] / M, 31.0, 1)
        self.assertEqual(result.breakdown["cynos"], 30 * M)
        self.assertAlmostEqual(result.isk_per_m3, 604, delta=1)

    def test_huola_to_assah_is_one_jump(self):
        result = quote(
            self.huola.location_id, self.assah.location_id, FULL, 0, None
        )
        self.assertEqual(result.path.cynos, 1)
        self.assertAlmostEqual(result.path.total_ly, 8.1, places=1)
        self.assertAlmostEqual(result.isk_per_m3, 436, delta=1)

    def test_full_bank_finds_a_cheaper_path_than_olettiers(self):
        result = quote(JITA_44, self.amamake.location_id, FULL, 0, None)
        self.assertLess(result.path.total_ly, 14.4)
        self.assertLessEqual(result.isk_per_m3, 504)

    def test_path_never_lands_in_highsec_and_respects_range(self):
        settings = FreightPricingSettings.load()
        systems = bank_systems()
        path = jump_path(systems[JITA], systems[HUOLA], settings, price=730)
        for leg in path.legs:
            self.assertFalse(leg.destination.is_highsec)
            self.assertLessEqual(leg.ly, jump_range_ly(settings))

    def test_no_path_when_nothing_is_in_range(self):
        self.only_bank(JITA, HUOLA)
        with self.assertRaises(FreightQuoteError) as raised:
            quote(JITA_44, self.huola.location_id, 1_000, 0, None)
        self.assertEqual(raised.exception.code, "no_path")

    def test_freeform_prices_a_full_load_whatever_the_volume(self):
        small = quote(
            self.amamake.location_id, self.huola.location_id, 10, 0, None
        )
        full = quote(
            self.amamake.location_id, self.huola.location_id, FULL, 0, None
        )
        self.assertEqual(small.reward, full.reward)
        b = full.breakdown
        self.assertEqual(
            full.reward,
            b["fuel_out"] + b["fuel_back"] + b["cynos"] + b["hauler_pay"],
        )

    def test_return_leg_switch(self):
        self.settings.charge_return_leg = False
        self.settings.save()
        result = quote(
            self.amamake.location_id, self.huola.location_id, FULL, 0, None
        )
        self.assertEqual(result.breakdown["fuel_back"], 0)

    def test_highsec_destination_pays_gates_and_highsec_collateral(self):
        self.settings.highsec_collateral_modifier = 0.02
        self.settings.save()
        result = quote(self.amamake.location_id, JITA_44, 1_000, 1 * B, None)
        self.assertEqual(result.path.highsec_gates, 3)
        self.assertEqual(result.path.legs[-1].destination.name, "Ignoitton")
        self.assertEqual(result.breakdown["highsec"], 30 * M)
        self.assertEqual(result.breakdown["collateral"], 20 * M)
        # A highsec start is free of the gate fee and highsec collateral.
        out = quote(JITA_44, self.amamake.location_id, 1_000, 1 * B, None)
        self.assertEqual(out.breakdown["highsec"], 0)
        self.assertEqual(out.breakdown["collateral"], 10 * M)

    def test_same_system_and_unknown_location(self):
        other = _location(1022167642189, AMAMAKE, "Amamake Fortizar")
        for origin, destination, code in (
            (self.amamake.location_id, other.location_id, "same_system"),
            (self.amamake.location_id, 42, "unknown_location"),
        ):
            with self.subTest(code=code):
                with self.assertRaises(FreightQuoteError) as raised:
                    quote(origin, destination, 1, 0, None)
                self.assertEqual(raised.exception.code, code)

    def test_too_large_and_not_served(self):
        with self.assertRaises(FreightQuoteError) as raised:
            quote(JITA_44, self.amamake.location_id, FULL + 1, 0, None)
        self.assertEqual(raised.exception.code, "too_large")
        nowhere = _location(1077, 30004000, "Nowhere Citadel")
        with self.assertRaises(FreightQuoteError) as raised:
            quote(JITA_44, nowhere.location_id, 1, 0, None)
        self.assertEqual(raised.exception.code, "system_not_served")
        self.assertEqual(raised.exception.message, "We don't deliver there.")


class StandardServiceTests(FreeformBase):
    def setUp(self):
        super().setUp()
        self.route = EveFreightRoute.objects.create(
            origin_location=self.jita,
            destination_location=self.amamake,
            isk_per_m3=150,
            collateral_modifier=0.01,
            min_fee_millions=25,
        )

    def test_core_rate_and_minimum_fee(self):
        self.assertEqual(
            route_cost_isk(self.route, 300_000, 3 * B), 45 * M + 30 * M
        )
        self.assertEqual(route_cost_isk(self.route, 10, 0), 25 * M)

    def test_quote_reports_the_minimum_fee_behind_a_flat_price(self):
        # 150 ISK/m³ is under the 25M minimum until 166,667 m³, so a bigger
        # haul costs the same: the quote says why.
        small = quote(JITA_44, self.amamake.location_id, 40_000, 0, None)
        bigger = quote(JITA_44, self.amamake.location_id, 88_000, 0, None)
        self.assertEqual(small.kind, "core")
        self.assertEqual(small.reward, bigger.reward)
        self.assertEqual(small.breakdown["min_fee"], 25 * M)
        self.assertEqual(bigger.breakdown["min_fee"], 25 * M)

    def test_existing_routes_price_as_before(self):
        legacy = EveFreightRoute(isk_per_m3=600, collateral_modifier=0.015)
        self.assertEqual(route_cost_isk(legacy, 10, 100_000), 7_500)

    def test_members_and_outsiders_pay_the_same(self):
        self.route.delete()
        member = _alliance_user("ally", MINMATAR_FLEET_ALLIANCE_ID)
        a = quote(JITA_44, self.amamake.location_id, 1, 2 * B, member)
        b = quote(JITA_44, self.amamake.location_id, 1, 2 * B, None)
        self.assertEqual((a.service, a.reward), ("standard", b.reward))
        self.assertEqual(a.breakdown["collateral"], 20 * M)
        self.assertEqual(a.max_collateral, 10 * B)

    def test_freeform_lane_keeps_the_standard_cap(self):
        self.route.delete()
        with self.assertRaises(FreightQuoteError) as raised:
            quote(JITA_44, self.amamake.location_id, 1, 11 * B, None)
        self.assertEqual(raised.exception.code, "collateral_over_cap")

    def test_standard_route_without_a_maximum_is_uncapped(self):
        # The global standard limit is for freeform lanes, not this route.
        result = quote(JITA_44, self.amamake.location_id, 1, 40 * B, None)
        self.assertEqual(result.kind, "core")
        self.assertIsNone(result.max_collateral)
        self.assertEqual(result.reward, 25 * M + 400 * M)

    def test_standard_route_uses_its_own_maximum(self):
        self.route.max_collateral = 20 * B
        self.route.save()
        result = quote(JITA_44, self.amamake.location_id, 1, 15 * B, None)
        self.assertEqual(
            (result.kind, result.max_collateral), ("core", 20 * B)
        )
        with self.assertRaises(FreightQuoteError) as raised:
            quote(JITA_44, self.amamake.location_id, 1, 21 * B, None)
        self.assertEqual(raised.exception.code, "collateral_over_cap")
        # Over a lower route maximum the route can't quote: freeform does.
        self.route.max_collateral = 2 * B
        self.route.save()
        result = quote(JITA_44, self.amamake.location_id, 1, 3 * B, None)
        self.assertEqual(result.kind, "freeform")

    def test_migration_clears_hidden_rate_route_caps(self):
        # pylint: disable=import-outside-toplevel
        import importlib

        from django.apps import apps

        migration = importlib.import_module(
            "freight.migrations.0022_freight_review_fixes"
        )
        self.route.max_collateral = 3 * B
        self.route.save()
        fixed = EveFreightRoute.objects.create(
            origin_location=self.amamake,
            destination_location=self.jita,
            route_type=EveFreightRoute.RouteType.FIXED,
            max_collateral=5 * B,
        )
        migration.clear_rate_route_caps(apps, None)
        self.route.refresh_from_db()
        fixed.refresh_from_db()
        self.assertIsNone(self.route.max_collateral)
        self.assertEqual(fixed.max_collateral, 5 * B)

    def test_cheaper_core_route_wins_over_freeform(self):
        self.route.isk_per_m3 = 100
        self.route.save()
        result = quote(JITA_44, self.amamake.location_id, 300_000, 3 * B, None)
        self.assertEqual(result.kind, "core")
        self.assertEqual(result.route_id, self.route.id)
        self.assertEqual(result.reward, 30 * M + 30 * M)
        self.assertIsNotNone(result.pushx_estimate)

    def test_freeform_wins_when_cheaper_than_the_core_route(self):
        self.route.isk_per_m3 = 600
        self.route.save()
        result = quote(JITA_44, self.amamake.location_id, FULL, 0, None)
        self.assertEqual(result.kind, "freeform")
        self.assertLess(result.isk_per_m3, 600)

    def test_small_haul_on_a_core_lane_pays_per_m3(self):
        result = quote(JITA_44, self.amamake.location_id, 10_000, 0, None)
        self.assertEqual(result.kind, "core")
        self.assertEqual(result.reward, 25 * M)

    def test_core_route_used_when_freeform_cannot_quote(self):
        FreightSystem.objects.filter(solar_system_id=AMAMAKE).delete()
        result = quote(JITA_44, self.amamake.location_id, FULL, 0, None)
        self.assertEqual(result.kind, "core")
        self.assertEqual(result.reward, 150 * FULL)

    def test_non_core_route_does_not_override(self):
        self.route.is_core = False
        self.route.save()
        result = quote(JITA_44, self.amamake.location_id, 1, 0, None)
        self.assertEqual(result.kind, "freeform")


def _corp_pilot(username, corporation_id, *, ceo=True):
    """A user with a character in the corporation, its CEO by default."""
    user = User.objects.create(username=username)
    character = EveCharacter.objects.create(
        character_id=abs(hash(username)) % 10**8 + 10**9,
        character_name=username,
        corporation_id=corporation_id,
        user=user,
    )
    if ceo:
        EveCorporation.objects.update_or_create(
            corporation_id=corporation_id,
            defaults={"name": f"Corp {corporation_id}", "ceo": character},
        )
    return user


def _fleet_commander(user):
    tribe, _ = Tribe.objects.get_or_create(
        slug="pulse", defaults={"name": "Pulse"}
    )
    group, _ = TribeGroup.objects.get_or_create(
        code="pulse.fleet-commanders",
        defaults={"tribe": tribe, "name": "Fleet Commanders"},
    )
    TribeGroupMembership.objects.create(
        user=user, tribe_group=group, status=TribeGroupMembership.STATUS_ACTIVE
    )


RATTINI = 98000001


class CorporationServiceTests(FreeformBase):
    def setUp(self):
        super().setUp()
        self.rattini = FreightServiceCorporation.objects.create(
            corporation_id=RATTINI, name="Rattini Tribe", ticker="RAT"
        )
        self.pilot = _corp_pilot("rat", RATTINI)

    def corp_quote(self, m3=FULL, collateral=0, user=None, **options):
        user = user or self.pilot
        return quote(
            self.huola.location_id,
            self.assah.location_id,
            m3,
            collateral,
            user,
            resolve_options(user, corporation_id=RATTINI, **options),
        )

    def test_at_cost_drops_hauler_pay(self):
        corp = self.corp_quote()
        standard = quote(
            self.huola.location_id, self.assah.location_id, FULL, 0, None
        )
        self.assertEqual(corp.service, "corporation")
        self.assertEqual(corp.breakdown["hauler_pay"], 0)
        self.assertLess(corp.reward, standard.reward)
        self.assertEqual(self.corp_quote(m3=1).reward, corp.reward)
        b = corp.breakdown
        self.assertEqual(
            corp.reward, b["fuel_out"] + b["fuel_back"] + b["cynos"]
        )

    def test_corporation_collateral_free_up_to_5b(self):
        self.assertEqual(
            self.corp_quote(m3=1, collateral=5 * B).breakdown["collateral"], 0
        )
        self.assertEqual(
            self.corp_quote(m3=1, collateral=8 * B).breakdown["collateral"],
            math.ceil(0.005 * 3 * B),
        )
        self.assertIsNone(
            self.corp_quote(m3=1, collateral=40 * B).max_collateral
        )

    def test_alliance_logistics_ignores_a_route_maximum(self):
        route = EveFreightRoute.objects.create(
            origin_location=self.jita,
            destination_location=self.amamake,
            isk_per_m3=150,
            max_collateral=1 * B,
        )
        result = quote(
            JITA_44,
            self.amamake.location_id,
            1,
            40 * B,
            self.pilot,
            resolve_options(self.pilot, corporation_id=RATTINI),
        )
        self.assertEqual((result.kind, result.route_id), ("core", route.id))
        self.assertIsNone(result.max_collateral)

    def test_only_ceos_of_a_listed_corporation(self):
        outsider = _corp_pilot("outsider", 98000002)
        with self.assertRaises(FreightQuoteError) as raised:
            resolve_options(outsider, corporation_id=RATTINI)
        self.assertEqual(raised.exception.code, "not_service_corporation")
        member = _corp_pilot("member", RATTINI, ceo=False)
        with self.assertRaises(FreightQuoteError):
            resolve_options(member, corporation_id=RATTINI)
        with self.assertRaises(FreightQuoteError):
            resolve_options(None, corporation_id=RATTINI)

    def test_express_adds_the_fee_and_short_windows(self):
        self.settings.express_fee_millions = 150
        self.settings.save()
        plain = quote(JITA_44, self.amamake.location_id, 1, 0, None)
        fast = quote(
            JITA_44,
            self.amamake.location_id,
            1,
            0,
            None,
            resolve_options(None, express=True),
        )
        self.assertEqual(fast.reward, plain.reward + 150 * M)
        self.assertEqual((fast.expiration_days, fast.days_to_complete), (1, 1))
        self.assertEqual(fast.contract_title, "EXPRESS")

    def test_urgent_is_for_fleet_commanders(self):
        with self.assertRaises(FreightQuoteError) as raised:
            self.corp_quote(urgent=True)
        self.assertEqual(raised.exception.code, "urgent_not_allowed")
        _fleet_commander(self.pilot)
        result = self.corp_quote(urgent=True)
        self.assertTrue(result.urgent)
        # Any haul, not just alliance logistics.
        plain = quote(
            JITA_44,
            self.amamake.location_id,
            1,
            0,
            self.pilot,
            resolve_options(self.pilot, urgent=True),
        )
        self.assertTrue(plain.urgent)
        self.assertEqual(plain.service, "standard")
        self.assertEqual(result.contract_title, "URGENT")
        self.assertEqual(result.reward, self.corp_quote().reward)

    def test_contract_kinds(self):
        fc_character = 91_000_001
        context = KindContext(
            service_ids={RATTINI},
            urgent_issuer_ids={fc_character},
            express_fee=150 * M,
        )

        def contract(
            title="",
            for_corporation=False,
            corp=None,
            issuer=fc_character,
            reward=200 * M,
        ):
            return FreightContract(
                title=title,
                for_corporation=for_corporation,
                issuer_corporation_id=corp,
                issuer_id=issuer,
                reward=reward,
            )

        for row, kind in (
            (contract(), "standard"),
            (contract("Express please"), "express"),
            (contract(for_corporation=True, corp=RATTINI), "corporation"),
            (contract("URGENT", True, RATTINI), "urgent"),
            (contract("urgent", False, RATTINI), "urgent"),
            (contract("URGENT", True, 98000002), "urgent"),
            # URGENT from anyone but a Fleet Commander is ignored.
            (contract("URGENT", issuer=1), "standard"),
            (contract("not urgent", True, RATTINI, issuer=1), "corporation"),
            (contract("URGENT EXPRESS", issuer=1), "express"),
            # EXPRESS needs a reward that covers the Express fee.
            (contract("EXPRESS", reward=149 * M), "standard"),
            (contract("EXPRESS", True, RATTINI, reward=1), "corporation"),
            (contract("EXPRESS", reward=150 * M), "express"),
        ):
            with self.subTest(
                title=row.title,
                corp=row.issuer_corporation_id,
                issuer=row.issuer_id,
                reward=row.reward,
            ):
                self.assertEqual(contract_kind(row, context), kind)

    def test_kind_context_finds_fleet_commander_issuers(self):
        commander = User.objects.create(username="commander")
        _fleet_commander(commander)
        EveCharacter.objects.create(
            character_id=91_000_001, character_name="FC", user=commander
        )
        pilot = User.objects.create(username="pilot")
        EveCharacter.objects.create(
            character_id=91_000_002, character_name="Pilot", user=pilot
        )
        rows = [
            FreightContract(title="URGENT", issuer_id=91_000_001, reward=0),
            FreightContract(title="URGENT", issuer_id=91_000_002, reward=0),
        ]
        context = kind_context(rows)
        self.assertEqual(context.urgent_issuer_ids, {91_000_001})
        self.assertEqual(context.express_fee, 150 * M)
        self.assertEqual(
            [contract_kind(row, context) for row in rows],
            ["urgent", "standard"],
        )


class BlockedStationTests(FreeformBase):
    def setUp(self):
        super().setUp()
        region = EveRegion.objects.create(id=10000030, name="Heimatar")
        constellation = EveConstellation.objects.create(
            id=20000334,
            name="Anher",
            eve_region=region,
            position_x=0,
            position_y=0,
            position_z=0,
        )
        system = EveSolarSystem.objects.create(
            id=AMAMAKE,
            name="Amamake",
            eve_constellation=constellation,
            security_status=0.4,
            position_x=0,
            position_y=0,
            position_z=0,
            enabled_sections=0,
        )
        category = EveCategory.objects.create(
            id=3, name="Station", published=True
        )
        group = EveGroup.objects.create(
            id=15, name="Station", eve_category=category, published=True
        )
        station_type = EveType.objects.create(
            id=1932, name="Minmatar Station", eve_group=group, published=True
        )
        FreightBlockedStationType.objects.filter(
            name="Minmatar Station"
        ).update(type_id=station_type.id)
        self.station = EveStation.objects.create(
            id=60005686,
            name="Amamake VI - Brutor Tribe Treasury",
            eve_solar_system=system,
            eve_type=station_type,
            max_dockable_ship_volume=1,
            office_rental_cost=0,
            reprocessing_efficiency=0.5,
            reprocessing_stations_take=0.05,
            position_x=0,
            position_y=0,
            position_z=0,
        )

    def test_blocked_station_is_rejected(self):
        with self.assertRaises(FreightQuoteError) as raised:
            quote(JITA_44, self.station.id, 1, 0, None)
        self.assertEqual(raised.exception.code, "station_blocked")
        self.assertIn("Kickout", raised.exception.message)

    def test_structure_in_the_same_system_is_accepted(self):
        result = quote(JITA_44, self.amamake.location_id, 1, 0, None)
        self.assertEqual(result.kind, "freeform")

    def test_unblocked_model_is_accepted(self):
        FreightBlockedStationType.objects.update(active=False)
        result = quote(JITA_44, self.station.id, 1, 0, None)
        self.assertEqual(result.destination.name, self.station.name)

    def test_destinations_flag_blocked_stations(self):
        response = Client().get(
            f"/api/freight/destinations?system_id={AMAMAKE}"
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["served"])
        rows = {row["location_id"]: row for row in body["destinations"]}
        self.assertTrue(rows[self.station.id]["blocked"])
        self.assertIn(
            "Minmatar Station", rows[self.station.id]["blocked_reason"]
        )
        self.assertFalse(rows[self.amamake.location_id]["blocked"])
        # Structures first.
        self.assertTrue(body["destinations"][0]["is_structure"])

    def test_destinations_give_structures_their_type(self):
        EveStructure.objects.create(
            id=self.amamake.location_id,
            system_id=AMAMAKE,
            system_name="Amamake",
            type_id=35834,
            type_name="Keepstar",
            name="Amamake Keepstar",
        )
        response = Client().get(
            f"/api/freight/destinations?system_id={AMAMAKE}"
        )
        rows = {
            row["location_id"]: row for row in response.json()["destinations"]
        }
        self.assertEqual(
            rows[self.amamake.location_id]["station_type_id"], 35834
        )
        self.assertEqual(
            rows[self.amamake.location_id]["station_type_name"], "Keepstar"
        )

    def test_destinations_put_the_busiest_station_first(self):
        cache.clear()
        FreightBlockedStationType.objects.update(active=False)
        busy = EveStation.objects.create(
            id=60005687,
            name="Amamake X - Busy Station",
            eve_solar_system=self.station.eve_solar_system,
            eve_type=self.station.eve_type,
            max_dockable_ship_volume=1,
            office_rental_cost=0,
            reprocessing_efficiency=0.5,
            reprocessing_stations_take=0.05,
            position_x=0,
            position_y=0,
            position_z=0,
        )
        corporation = EveCorporation.objects.create(
            corporation_id=FREIGHT_CORPORATION_ID, name="Freight", ticker="FRT"
        )
        for contract_id, (start, end) in enumerate(
            ((busy.id, JITA_44), (JITA_44, busy.id)), start=1
        ):
            EveCorporationContract.objects.create(
                contract_id=contract_id,
                corporation=corporation,
                type=FREIGHT_CONTRACT_TYPE,
                status="finished",
                issuer_id=1,
                assignee_id=FREIGHT_CORPORATION_ID,
                start_location_id=start,
                end_location_id=end,
                volume=1,
                collateral=0,
                reward=1,
                date_issued=timezone.now(),
            )
        names = [
            row["name"]
            for row in Client()
            .get(f"/api/freight/destinations?system_id={AMAMAKE}")
            .json()["destinations"]
        ]
        # Our known location, then the station with contract history, even
        # though "Amamake X" sorts after "Amamake VI" by name.
        self.assertEqual(
            names[:3],
            [
                "Amamake Keepstar",
                "Amamake X - Busy Station",
                "Amamake VI - Brutor Tribe Treasury",
            ],
        )
        self.assertEqual(system_contract_counts(AMAMAKE)[busy.id], 2)

    def test_contract_counts_leave_out_shadow_routes(self):
        cache.clear()
        EveFreightRoute.objects.create(
            origin_location=self.amamake,
            destination_location=self.jita,
            shadow_contracts=True,
        )
        corporation = EveCorporation.objects.create(
            corporation_id=FREIGHT_CORPORATION_ID, name="Freight", ticker="FRT"
        )
        EveCorporationContract.objects.create(
            contract_id=1,
            corporation=corporation,
            type=FREIGHT_CONTRACT_TYPE,
            status="finished",
            issuer_id=1,
            assignee_id=FREIGHT_CORPORATION_ID,
            start_location_id=self.amamake.location_id,
            end_location_id=JITA_44,
            volume=1,
            collateral=0,
            reward=1,
            date_issued=timezone.now(),
        )
        self.assertNotIn(
            self.amamake.location_id, system_contract_counts(AMAMAKE)
        )


# How far under PushX a freeform hub lane should stay (a guard, not a
# setting).
PUSHX_TARGET_DISCOUNT = 0.30


class PushxGuardTests(FreeformBase):
    """Every core route and hub lane stays the target discount under PushX."""

    def test_pushx_collateral_steps(self):
        for collateral, fee in (
            (5 * B, 0),
            (6 * B, 50 * M),
            (15 * B, 150 * M),
            (16 * B, 250 * M),
            (50 * B, 850 * M),
            (90 * B, 850 * M),
        ):
            with self.subTest(collateral=collateral):
                self.assertEqual(pushx_collateral_fee(collateral), fee)

    def test_pushx_counts_every_lowsec_system(self):
        self.only_bank(JITA, OLETTIERS, AMAMAKE, HUOLA)
        systems = bank_systems()
        path = jump_path(
            systems[JITA], systems[HUOLA], self.settings, price=730
        )
        self.assertEqual(pushx_estimate(path, 10 * B), 550 * M)

    def test_hub_lanes_beat_pushx(self):
        target = 1 - PUSHX_TARGET_DISCOUNT
        for hub_location, place in (
            (JITA_44, self.amamake),
            (JITA_44, self.huola),
            (JITA_44, self.basgerin),
        ):
            for origin, destination in (
                (hub_location, place.location_id),
                (place.location_id, hub_location),
            ):
                for collateral in (1 * B, 5 * B, 10 * B):
                    with self.subTest(
                        freeform=(origin, destination), collateral=collateral
                    ):
                        result = quote(
                            origin, destination, FULL, collateral, None
                        )
                        self.assertLessEqual(
                            result.reward, target * result.pushx_estimate
                        )


class IndustryNoRouteTests(FreeformBase):
    def test_huola_facility_without_a_route_has_no_freight_cost(self):
        # Huola is in the delivery bank, but the planner prices freight only
        # on a route: no freeform fallback.
        self.jita.price_baseline = True
        self.jita.save()
        estimate = estimate_freight_cost(
            facility_key="huola", volume_m3=100_000, collateral_isk=1 * B
        )
        self.assertEqual(estimate.freight_isk, 0)
        self.assertIsNone(estimate.route_label)
        self.assertFalse(estimate.has_route)


class QuoteApiTests(FreeformBase):
    def test_quote_endpoint(self):
        response = Client().get(
            "/api/freight/quote",
            {
                "origin_location_id": JITA_44,
                "destination_location_id": self.amamake.location_id,
                "m3": 100_000,
                "collateral": 3 * B,
            },
        )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["kind"], "freeform")
        self.assertEqual(body["service"], "standard")
        self.assertEqual(body["origin"]["solar_system_name"], "Jita")
        self.assertEqual(body["max_collateral"], 10 * B)
        self.assertEqual(body["cynos"], len(body["path"]))
        self.assertGreater(body["savings_pct"], 30)
        self.assertEqual(
            body["reward"],
            body["breakdown"]["volume_cost"] + body["breakdown"]["collateral"],
        )

    def test_quote_errors_carry_a_code(self):
        response = Client().get(
            "/api/freight/quote",
            {
                "origin_location_id": JITA_44,
                "destination_location_id": self.amamake.location_id,
                "m3": 1,
                "collateral": 20 * B,
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "collateral_over_cap")

    def test_quote_options_and_corporation_quote(self):
        FreightServiceCorporation.objects.create(
            corporation_id=RATTINI, name="Rattini Tribe", ticker="RAT"
        )
        user = _corp_pilot("rat", RATTINI)
        options = (
            Client()
            .get("/api/freight/quote-options", **auth_headers(user))
            .json()
        )
        self.assertEqual(
            [row["ticker"] for row in options["corporations"]], ["RAT"]
        )
        self.assertFalse(options["can_mark_urgent"])
        self.assertEqual(options["express_fee"], 150 * M)
        response = Client().get(
            "/api/freight/quote",
            {
                "origin_location_id": JITA_44,
                "destination_location_id": self.amamake.location_id,
                "m3": 1,
                "corporation_id": RATTINI,
                "express": "true",
            },
            **auth_headers(user),
        )
        body = response.json()
        self.assertEqual(body["service"], "corporation")
        self.assertEqual(body["corporation"]["ticker"], "RAT")
        self.assertTrue(body["express"])
        self.assertEqual(body["contract_title"], "EXPRESS")
        refused = Client().get(
            "/api/freight/quote",
            {
                "origin_location_id": JITA_44,
                "destination_location_id": self.amamake.location_id,
                "m3": 1,
                "corporation_id": RATTINI,
                "urgent": "true",
            },
            **auth_headers(user),
        )
        self.assertEqual(refused.json()["code"], "urgent_not_allowed")

    def test_systems_endpoint(self):
        response = Client().get("/api/freight/systems")
        names = {row["name"]: row for row in response.json()}
        self.assertTrue(names["Jita"]["is_hub"])
        self.assertTrue(names["Jita"]["is_highsec"])
        self.assertFalse(names["Amamake"]["is_highsec"])

    def test_destinations_for_a_system_outside_the_bank(self):
        response = Client().get("/api/freight/destinations?system_id=30004000")
        self.assertFalse(response.json()["served"])

    def test_existing_route_endpoints_are_unchanged(self):
        route = EveFreightRoute.objects.create(
            origin_location=self.jita,
            destination_location=self.amamake,
            isk_per_m3=400,
            collateral_modifier=0.01,
        )
        listed = Client().get("/api/freight/routes").json()
        self.assertEqual(
            set(listed[0]),
            {
                "route_id",
                "orgin",
                "destination",
                "expiration_days",
                "days_to_complete",
                "collateral_modifier",
                "route_type",
                "max_m3",
                "max_collateral",
            },
        )
        cost = Client().get(
            f"/api/freight/routes/{route.id}/cost?m3=10&collateral=100"
        )
        self.assertEqual(cost.json(), {"route_id": route.id, "cost": 4_001})


class ManageApiTests(FreeformBase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.chief = User.objects.create(username="freight_chief")
        self.chief.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="freight",
                codename="change_evefreightroute",
            )
        )

    def call(self, method, path, user=None, data=None):
        headers = auth_headers(user) if user else {}
        return getattr(self.client, method)(
            f"/api/freight/manage{path}",
            data=data,
            content_type="application/json",
            **headers,
        )

    def test_pilots_and_anonymous_are_refused(self):
        blocked_id = FreightBlockedStationType.objects.first().id
        for method, path, body in (
            ("get", "/pricing", None),
            ("get", "/pricing/preview", None),
            ("patch", "/pricing", {"cyno_fee_millions": 1}),
            ("get", "/systems", None),
            ("post", "/systems", {"names": ["Amamake"]}),
            ("delete", f"/systems/{AMAMAKE}", None),
            ("get", "/blocked-station-types", None),
            ("post", "/blocked-station-types", {"name": "Minmatar Hub"}),
            ("delete", f"/blocked-station-types/{blocked_id}", None),
        ):
            with self.subTest(method=method, path=path):
                self.assertEqual(
                    self.call(method, path, self.user, body).status_code, 403
                )
                self.assertEqual(
                    self.call(method, path, None, body).status_code, 401
                )
        self.assertTrue(
            FreightSystem.objects.filter(solar_system_id=AMAMAKE).exists()
        )

    def test_chief_edits_pricing(self):
        response = self.call("get", "/pricing", self.chief)
        self.assertEqual(response.json()["fuel_per_ly"], 3_600)
        self.assertEqual(response.json()["jump_range_ly"], 10)
        self.assertEqual(
            response.json()["isotope_price"], FALLBACK_ISOTOPE_PRICE
        )
        response = self.call(
            "patch",
            "/pricing",
            self.chief,
            {
                "cyno_fee_millions": 10,
                "standard_max_collateral": None,
                "express_fee_millions": 100,
            },
        )
        self.assertEqual(response.status_code, 200)
        settings = FreightPricingSettings.load()
        self.assertEqual(settings.cyno_fee_millions, 10)
        self.assertIsNone(settings.standard_max_collateral)
        self.assertEqual(settings.express_fee_millions, 100)
        self.assertEqual(settings.updated_by, self.chief)

    def test_chief_adds_and_removes_systems(self):
        FreightSystem.objects.filter(solar_system_id=AMAMAKE).delete()
        region = EveRegion.objects.create(id=10000030, name="Heimatar")
        constellation = EveConstellation.objects.create(
            id=20000334,
            name="Anher",
            eve_region=region,
            position_x=0,
            position_y=0,
            position_z=0,
        )
        EveSolarSystem.objects.create(
            id=AMAMAKE,
            name="Amamake",
            eve_constellation=constellation,
            security_status=0.4388,
            position_x=1.0,
            position_y=2.0,
            position_z=3.0,
            enabled_sections=0,
        )
        response = self.call(
            "post",
            "/systems",
            self.chief,
            {"names": ["Amamake\nHuola, Nowhereville"]},
        )
        body = response.json()
        self.assertEqual([row["name"] for row in body["added"]], ["Amamake"])
        self.assertEqual(body["added"][0]["region_name"], "Heimatar")
        self.assertEqual([row["name"] for row in body["already"]], ["Huola"])
        self.assertEqual(body["unknown"], ["Nowhereville"])
        removed = self.call("delete", f"/systems/{HUOLA}", self.chief)
        self.assertEqual(removed.status_code, 204)
        self.assertFalse(
            FreightSystem.objects.filter(solar_system_id=HUOLA).exists()
        )
        self.assertEqual(
            self.call("delete", f"/systems/{HUOLA}", self.chief).status_code,
            404,
        )

    def test_chief_blocks_and_unblocks_models(self):
        listed = self.call("get", "/blocked-station-types", self.chief).json()
        self.assertEqual(len(listed), 7)
        row = listed[0]
        response = self.call(
            "delete", f"/blocked-station-types/{row['id']}", self.chief
        )
        self.assertFalse(response.json()["active"])
        response = self.call(
            "post",
            "/blocked-station-types",
            self.chief,
            {"name": row["name"], "note": "Kickout"},
        )
        self.assertTrue(response.json()["active"])
        missing = self.call(
            "post", "/blocked-station-types", self.chief, {"name": "Nope"}
        )
        self.assertEqual(missing.status_code, 404)

    def test_route_editor_takes_the_new_fields(self):
        response = self.call(
            "post",
            "/routes",
            self.chief,
            {
                "origin_location_id": JITA_44,
                "destination_location_id": self.amamake.location_id,
                "isk_per_m3": 400,
                "min_fee_millions": 25,
            },
        )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["min_fee_millions"], 25)
        self.assertTrue(body["is_core"])
        patched = self.call(
            "patch",
            f"/routes/{body['route_id']}",
            self.chief,
            {"is_core": False},
        )
        self.assertFalse(patched.json()["is_core"])

    def test_chief_manages_service_corporations(self):
        EveCorporation.objects.create(
            corporation_id=RATTINI, name="Rattini Tribe", ticker="RAT"
        )
        added = self.call(
            "post", "/service-corporations", self.chief, {"name": "rat"}
        )
        self.assertEqual(added.json()["name"], "Rattini Tribe")
        listed = self.call("get", "/service-corporations", self.chief).json()
        self.assertIn(RATTINI, [row["corporation_id"] for row in listed])
        missing = self.call(
            "post", "/service-corporations", self.chief, {"name": "Nope"}
        )
        self.assertEqual(missing.status_code, 404)
        removed = self.call(
            "delete", f"/service-corporations/{RATTINI}", self.chief
        )
        self.assertEqual(removed.status_code, 204)
        for method, path, body in (
            ("get", "/service-corporations", None),
            ("post", "/service-corporations", {"name": "RAT"}),
            ("delete", f"/service-corporations/{RATTINI}", None),
        ):
            with self.subTest(method=method):
                self.assertEqual(
                    self.call(method, path, self.user, body).status_code, 403
                )

    def test_an_untracked_corporation_can_not_get_service(self):
        """A corporation kept only for its name (an outside or NPC one in a
        pilot's history) is not offered, as before such rows existed."""
        EveCorporation.objects.create(
            corporation_id=1000044,
            name="School of Applied Knowledge",
            tracked=False,
            recruitment_active=False,
        )
        response = self.call(
            "post",
            "/service-corporations",
            self.chief,
            {"name": "School of Applied Knowledge"},
        )
        self.assertEqual(response.status_code, 404)

    def test_pasting_too_many_systems_is_refused(self):
        names = ", ".join(f"System {n}" for n in range(101))
        response = self.call(
            "post", "/systems", self.chief, {"names": [names]}
        )
        self.assertEqual(response.status_code, 400)


SYSTEM_BANK = "freight.helpers.system_bank"


class SystemSyncTests(FreeformBase):
    """The daily sync asks ESI only for what is missing, and stops early."""

    def setUp(self):
        super().setUp()
        self.only_bank(JITA, AMAMAKE)
        FreightSystem.objects.filter(solar_system_id=JITA).update(
            source=FreightSystem.Source.HUB, gate_exit_system_id=OLETTIERS
        )
        patcher = patch(f"{SYSTEM_BANK}.live_esi_allowed", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_sync(self, **esi_options):
        with patch(
            f"{SYSTEM_BANK}.EveSolarSystem.objects.update_or_create_esi",
            **esi_options,
        ) as esi, patch(f"{SYSTEM_BANK}.nearest_gate_exit") as gate_exit:
            gate_exit.return_value = None
            counts = sync_freight_systems()
        return counts, esi, gate_exit

    def test_settled_bank_makes_no_esi_calls(self):
        counts, esi, gate_exit = self.run_sync()
        # First run: the hub already has its gate exit; each active system's
        # stations load once, even when it has none.
        gate_exit.assert_not_called()
        self.assertEqual(esi.call_count, 2)
        self.assertEqual(counts["stations"], 2)
        _, esi, gate_exit = self.run_sync()
        esi.assert_not_called()
        gate_exit.assert_not_called()

    def test_hub_without_a_gate_exit_is_searched(self):
        FreightSystem.objects.filter(solar_system_id=JITA).update(
            gate_exit_system_id=None
        )
        _, _, gate_exit = self.run_sync()
        gate_exit.assert_called_once_with(JITA, set())

    def test_stops_at_the_first_failure(self):
        with self.assertLogs(SYSTEM_BANK, level="WARNING"):
            _, esi, _ = self.run_sync(side_effect=RuntimeError("ESI 502"))
        self.assertEqual(esi.call_count, 1)

    def test_stops_when_the_error_budget_is_low(self):
        with patch(f"{SYSTEM_BANK}.error_budget", return_value=5):
            counts, esi, _ = self.run_sync()
        esi.assert_not_called()
        self.assertEqual(counts["stations"], 0)
