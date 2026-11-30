"""Freight pricing v2: freeform quotes, core routes, the banks and their API.

The seed migration loads the bank with real coordinates (Jita, Olettiers,
Amamake, Huola, ...), so these tests price the issue's worked example.
No isotope price is stored, so quotes use FALLBACK_ISOTOPE_PRICE (730).
"""

import math

from django.contrib.auth.models import Permission, User
from django.test import Client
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
    MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
)
from eveonline.models import EveCharacter, EveLocation, EvePlayer
from freight.helpers.freeform import (
    FALLBACK_ISOTOPE_PRICE,
    FreightQuoteError,
    bank_systems,
    fuel_per_ly,
    is_alliance_customer,
    jump_path,
    jump_range_ly,
    pushx_collateral_fee,
    pushx_estimate,
    quote,
)
from freight.helpers.pricing import route_cost_isk
from freight.models import (
    EveFreightRoute,
    FreightBlockedStationType,
    FreightPricingSettings,
    FreightSystem,
)
from industry.helpers.freight_costs import estimate_freight_cost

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

    def public_user(self):
        return _alliance_user("outsider", 99000001)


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
        self.assertEqual(b["cynos"], 15 * M)
        self.assertEqual(b["hauler_pay"], 25 * M)
        self.assertAlmostEqual(result.isk_per_m3, 275, delta=1)

    def test_jita_to_huola_matches_worked_numbers(self):
        self.only_bank(JITA, OLETTIERS, AMAMAKE, HUOLA)
        result = quote(JITA_44, self.huola.location_id, FULL, 0, None)
        self.assertEqual(
            [leg.destination.name for leg in result.path.legs],
            ["Olettiers", "Amamake", "Huola"],
        )
        self.assertAlmostEqual(result.path.total_ly, 19.1, places=1)
        self.assertAlmostEqual(result.breakdown["fuel_back"] / M, 31.0, 1)
        self.assertEqual(result.breakdown["cynos"], 22_500_000)
        self.assertAlmostEqual(result.isk_per_m3, 368, delta=1)

    def test_huola_to_assah_is_one_jump(self):
        result = quote(
            self.huola.location_id, self.assah.location_id, FULL, 0, None
        )
        self.assertEqual(result.path.cynos, 1)
        self.assertAlmostEqual(result.path.total_ly, 8.1, places=1)
        self.assertAlmostEqual(result.isk_per_m3, 214, delta=1)

    def test_full_bank_finds_a_cheaper_path_than_olettiers(self):
        result = quote(JITA_44, self.amamake.location_id, FULL, 0, None)
        self.assertLess(result.path.total_ly, 14.4)
        self.assertLessEqual(result.isk_per_m3, 275)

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

    def test_min_fee_floor(self):
        result = quote(
            self.amamake.location_id, self.huola.location_id, 10, 0, None
        )
        self.assertEqual(result.reward, 15 * M)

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
        alliance = _alliance_user("ally", MINMATAR_FLEET_ALLIANCE_ID)
        result = quote(
            self.amamake.location_id, JITA_44, 1_000, 1 * B, alliance
        )
        self.assertEqual(result.path.highsec_gates, 3)
        self.assertEqual(result.path.legs[-1].destination.name, "Ignoitton")
        self.assertEqual(result.breakdown["highsec"], 30 * M)
        self.assertEqual(result.breakdown["collateral"], 20 * M)
        # A highsec start is free of the gate fee and highsec collateral.
        out = quote(JITA_44, self.amamake.location_id, 1_000, 1 * B, alliance)
        self.assertEqual(out.breakdown["highsec"], 0)
        self.assertEqual(out.breakdown["collateral"], 5 * M)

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


class CollateralTests(FreeformBase):
    def setUp(self):
        super().setUp()
        self.route = EveFreightRoute.objects.create(
            origin_location=self.jita,
            destination_location=self.amamake,
            isk_per_m3=400,
            alliance_isk_per_m3=250,
            collateral_modifier=0.01,
            min_fee_millions=25,
        )
        self.ally = _alliance_user("ally", MINMATAR_FLEET_ALLIANCE_ID)

    def test_alliance_core_collateral_tiers(self):
        at_3b = route_cost_isk(self.route, 100_000, 3 * B, alliance=True)
        self.assertEqual(at_3b, 250 * 100_000)
        at_8b = route_cost_isk(self.route, 100_000, 8 * B, alliance=True)
        self.assertEqual(at_8b, 250 * 100_000 + math.ceil(0.005 * 3 * B))

    def test_route_overrides_beat_settings(self):
        self.route.alliance_free_collateral = 1 * B
        self.route.alliance_collateral_modifier = 0.002
        self.route.save()
        cost = route_cost_isk(self.route, 100_000, 3 * B, alliance=True)
        self.assertEqual(cost, 25 * M + 4 * M)

    def test_public_core_rate_and_minimum_fee(self):
        self.assertEqual(
            route_cost_isk(self.route, 100_000, 3 * B), 40 * M + 30 * M
        )
        self.assertEqual(route_cost_isk(self.route, 10, 0), 25 * M)

    def test_existing_routes_price_as_before(self):
        legacy = EveFreightRoute(isk_per_m3=600, collateral_modifier=0.015)
        self.assertEqual(route_cost_isk(legacy, 10, 100_000), 7_500)

    def test_freeform_alliance_and_public_rates(self):
        self.route.delete()
        ally = quote(JITA_44, self.amamake.location_id, 1, 2 * B, self.ally)
        self.assertEqual(ally.rate, "alliance")
        self.assertEqual(ally.breakdown["collateral"], 10 * M)
        public = quote(
            JITA_44, self.amamake.location_id, 1, 2 * B, self.public_user()
        )
        self.assertEqual(public.rate, "public")
        self.assertEqual(public.breakdown["collateral"], 20 * M)

    def test_public_cap_and_no_alliance_cap(self):
        with self.assertRaises(FreightQuoteError) as raised:
            quote(JITA_44, self.amamake.location_id, 1, 11 * B, None)
        self.assertEqual(raised.exception.code, "collateral_over_cap")
        result = quote(JITA_44, self.amamake.location_id, 1, 40 * B, self.ally)
        self.assertIsNone(result.max_collateral)

    def test_cheaper_core_route_wins_over_freeform(self):
        result = quote(
            JITA_44, self.amamake.location_id, 100_000, 3 * B, self.ally
        )
        self.assertEqual(result.kind, "core")
        self.assertEqual(result.route_id, self.route.id)
        self.assertEqual(result.reward, 25 * M)
        self.assertEqual(result.isk_per_m3, 250)
        self.assertIsNotNone(result.pushx_estimate)

    def test_freeform_wins_when_cheaper_than_the_core_route(self):
        # Public full load: freeform is ~250 ISK/m³, the core route 400.
        result = quote(JITA_44, self.amamake.location_id, FULL, 0, None)
        self.assertEqual(result.kind, "freeform")
        self.assertLess(result.isk_per_m3, 400)

    def test_over_cap_is_refused_on_a_core_lane(self):
        # Over the public freeform cap, but the core route (no cap of its own)
        # still can't go over the customer's 10B: refused either way.
        with self.assertRaises(FreightQuoteError) as raised:
            quote(JITA_44, self.amamake.location_id, 1, 11 * B, None)
        self.assertEqual(raised.exception.code, "collateral_over_cap")

    def test_core_route_used_when_freeform_cannot_quote(self):
        FreightSystem.objects.filter(solar_system_id=AMAMAKE).delete()
        result = quote(JITA_44, self.amamake.location_id, FULL, 0, None)
        self.assertEqual(result.kind, "core")
        self.assertEqual(result.reward, 400 * FULL)

    def test_non_core_route_does_not_override(self):
        self.route.is_core = False
        self.route.save()
        result = quote(JITA_44, self.amamake.location_id, 1, 0, None)
        self.assertEqual(result.kind, "freeform")


class CustomerTests(FreeformBase):
    def test_fl33t_and_build_are_alliance(self):
        for name, alliance_id, expected in (
            ("fl33t", MINMATAR_FLEET_ALLIANCE_ID, True),
            ("build", MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID, True),
            ("other", 99000001, False),
        ):
            with self.subTest(name=name):
                user = _alliance_user(name, alliance_id)
                self.assertEqual(is_alliance_customer(user), expected)
        self.assertFalse(is_alliance_customer(None))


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

    def test_issue_check_jita_amamake_core_at_10b(self):
        # The issue's figure: 240M against PushX's 350M is 31% cheaper.
        route = EveFreightRoute(
            isk_per_m3=400, collateral_modifier=0.01, min_fee_millions=25
        )
        self.assertLessEqual(
            route_cost_isk(route, FULL, 10 * B), 0.7 * 350 * M
        )

    def test_core_routes_and_hub_lanes_beat_pushx(self):
        # Seeded core-route rates (migration 0021), public, full loads.
        core = (
            (JITA, AMAMAKE, 400),
            (JITA, RESBROKO, 400),
            (JITA, BASGERIN, 400),
            (JITA, HUOLA, 450),
            (AMAMAKE, HUOLA, 150),
            (AMAMAKE, BASGERIN, 150),
            (AMAMAKE, RESBROKO, 150),
        )
        systems = bank_systems()
        target = 1 - self.settings.pushx_target_discount
        for a, b, rate in core:
            route = EveFreightRoute(
                isk_per_m3=rate, collateral_modifier=0.01, min_fee_millions=25
            )
            for origin, destination in ((a, b), (b, a)):
                path = jump_path(
                    systems[origin],
                    systems[destination],
                    self.settings,
                    price=730,
                )
                for collateral in (1 * B, 5 * B, 10 * B):
                    with self.subTest(
                        lane=(origin, destination), collateral=collateral
                    ):
                        cost = route_cost_isk(route, FULL, collateral)
                        self.assertLessEqual(
                            cost, target * pushx_estimate(path, collateral)
                        )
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


class IndustryFallbackTests(FreeformBase):
    def test_huola_facility_gets_a_freeform_freight_cost(self):
        self.jita.price_baseline = True
        self.jita.save()
        estimate = estimate_freight_cost(
            facility_key="huola", volume_m3=100_000, collateral_isk=1 * B
        )
        self.assertEqual(estimate.route_label, "Freeform")
        self.assertGreater(estimate.freight_isk, 0)
        self.assertTrue(estimate.has_route)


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
        self.assertEqual(body["rate"], "public")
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

    def test_alliance_pilot_gets_alliance_rate(self):
        user = _alliance_user("build", MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID)
        response = Client().get(
            "/api/freight/quote",
            {
                "origin_location_id": JITA_44,
                "destination_location_id": self.amamake.location_id,
                "m3": 1,
            },
            **auth_headers(user),
        )
        self.assertEqual(response.json()["rate"], "alliance")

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
            alliance_isk_per_m3=250,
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
            {"cyno_fee_millions": 10, "public_max_collateral": None},
        )
        self.assertEqual(response.status_code, 200)
        settings = FreightPricingSettings.load()
        self.assertEqual(settings.cyno_fee_millions, 10)
        self.assertIsNone(settings.public_max_collateral)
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
                "alliance_isk_per_m3": 250,
                "min_fee_millions": 25,
                "alliance_free_collateral": 5 * B,
            },
        )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["alliance_isk_per_m3"], 250)
        self.assertTrue(body["is_core"])
        patched = self.call(
            "patch",
            f"/routes/{body['route_id']}",
            self.chief,
            {"alliance_isk_per_m3": None, "is_core": False},
        )
        self.assertIsNone(patched.json()["alliance_isk_per_m3"])
        self.assertFalse(patched.json()["is_core"])
