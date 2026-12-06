"""Freight checkout: competitor prices, alliance logistics on standard
routes, standard route suggestions and the settings page's tools."""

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

from app.testing import auth_headers
from freight.helpers.freeform import (
    bank_systems,
    blackfrog_estimate,
    full_load_cost,
    quote,
    resolve_options,
)
from freight.models import (
    EveFreightRoute,
    FreightBlockedStationType,
    FreightServiceCorporation,
    FreightSystem,
)
from freight.tests_freeform import (
    AMAMAKE,
    ASSAH,
    B,
    FULL,
    HUOLA,
    JITA,
    JITA_44,
    M,
    RATTINI,
    FreeformBase,
    _corp_pilot,
    _location,
)


class BlackFrogTests(FreeformBase):
    def systems(self, a, b):
        bank = bank_systems()
        return bank[a], bank[b]

    def test_one_and_two_jumps_by_collateral_tier(self):
        one = self.systems(HUOLA, ASSAH)  # 8.1 LY
        two = self.systems(JITA, AMAMAKE)  # 14.4 LY straight
        for systems, collateral, expected in (
            (one, 0, 250),
            (one, 1 * B, 250),
            (one, 3 * B, 325),
            (one, 10 * B, 450),
            (two, 3 * B, 450),
            (two, 8 * B, 575),
        ):
            with self.subTest(collateral=collateral):
                self.assertEqual(
                    blackfrog_estimate(*systems, 1, collateral, self.settings),
                    expected * M,
                )

    def test_no_quote_outside_their_service(self):
        one = self.systems(HUOLA, ASSAH)
        self.assertIsNone(blackfrog_estimate(*one, 1, 11 * B, self.settings))
        self.assertIsNone(blackfrog_estimate(*one, 340_001, 0, self.settings))

    def test_quote_carries_comparisons(self):
        result = quote(
            self.huola.location_id, self.assah.location_id, FULL, 0, None
        )
        self.assertEqual(result.blackfrog_estimate, None)  # over 340k m³
        small = quote(
            self.huola.location_id, self.assah.location_id, 1_000, 0, None
        )
        self.assertEqual(small.blackfrog_estimate, 250 * M)
        self.assertTrue(small.show_savings)
        self.assertGreater(small.isotope_price, 0)
        self.assertGreater(small.return_ly, 0)

    def test_pushx_prices_are_settings(self):
        base = quote(
            self.huola.location_id, self.assah.location_id, 1, 0, None
        )
        self.settings.pushx_base_millions = 300
        self.settings.save()
        raised = quote(
            self.huola.location_id, self.assah.location_id, 1, 0, None
        )
        self.assertEqual(raised.pushx_estimate, base.pushx_estimate + 100 * M)


class AllianceLogisticsRouteTests(FreeformBase):
    def setUp(self):
        super().setUp()
        FreightServiceCorporation.objects.create(
            corporation_id=RATTINI, name="Rattini Tribe", ticker="RAT"
        )
        self.ceo = _corp_pilot("ceo", RATTINI)
        self.route = EveFreightRoute.objects.create(
            origin_location=self.jita,
            destination_location=self.amamake,
            isk_per_m3=150,
            alliance_isk_per_m3=50,
            collateral_modifier=0.01,
        )

    def test_alliance_price_on_a_standard_route(self):
        result = quote(
            JITA_44,
            self.amamake.location_id,
            10_000,
            2 * B,
            self.ceo,
            resolve_options(self.ceo, corporation_id=RATTINI),
        )
        self.assertEqual(result.kind, "core")
        self.assertEqual(result.service, "corporation")
        # 10,000 m³ × 50, and no collateral fee under 5B.
        self.assertEqual(result.reward, 500_000)

    def test_standard_pilots_pay_the_standard_price(self):
        result = quote(JITA_44, self.amamake.location_id, 10_000, 0, None)
        self.assertEqual(result.reward, 1_500_000)


class StandardRoutesApiTests(FreeformBase):
    def setUp(self):
        super().setUp()
        for origin, destination, price in (
            (self.jita, self.amamake, 400),
            (self.jita, self.huola, 450),
            (self.amamake, self.huola, 150),
            (self.amamake, self.assah, 160),
        ):
            EveFreightRoute.objects.create(
                origin_location=origin,
                destination_location=destination,
                isk_per_m3=price,
            )

    def test_routes_from_the_origin_then_into_the_destination(self):
        rows = (
            Client()
            .get(
                "/api/freight/standard-routes",
                {"origin_system_id": JITA, "destination_system_id": HUOLA},
            )
            .json()
        )
        self.assertEqual(
            [(r["group"], r["isk_per_m3"]) for r in rows],
            [("from", 400), ("from", 450), ("into", 150)],
        )
        self.assertEqual(rows[0]["origin"]["solar_system_name"], "Jita")


class PresetsApiTests(FreeformBase):
    """The calculator's preset stations: the standard routes' ends."""

    def setUp(self):
        super().setUp()
        for origin, destination in (
            (self.jita, self.amamake),
            (self.amamake, self.jita),
            (self.amamake, self.huola),
        ):
            EveFreightRoute.objects.create(
                origin_location=origin, destination_location=destination
            )

    def presets(self, user=None):
        headers = auth_headers(user) if user else {}
        return Client().get("/api/freight/presets", **headers).json()

    def test_route_ends_busiest_first_with_bank_system_names(self):
        rows = self.presets()
        self.assertEqual(
            [row["location_id"] for row in rows],
            [
                self.amamake.location_id,
                JITA_44,
                self.huola.location_id,
            ],
        )
        self.assertEqual(rows[1]["solar_system_name"], "Jita")
        self.assertEqual(rows[1]["short_name"], "Jita IV - Moon 4")

    def test_only_stops_the_calculator_can_quote(self):
        self.huola.freight_active = False
        self.huola.save()
        FreightSystem.objects.filter(solar_system_id=JITA).update(active=False)
        self.assertEqual(
            [row["location_id"] for row in self.presets()],
            [self.amamake.location_id],
        )

    def test_blocked_station_types_are_not_presets(self):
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
        station = EveStation.objects.create(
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
        treasury = _location(
            station.id, AMAMAKE, station.name, structure=False
        )
        EveFreightRoute.objects.create(
            origin_location=self.jita, destination_location=treasury
        )
        self.assertNotIn(
            station.id, [row["location_id"] for row in self.presets()]
        )

    def test_shadow_route_ends_only_for_pilots_who_see_shadow_routes(self):
        EveFreightRoute.objects.create(
            origin_location=self.huola,
            destination_location=self.assah,
            shadow_contracts=True,
        )
        self.assertNotIn(
            self.assah.location_id,
            [row["location_id"] for row in self.presets()],
        )
        admin = User.objects.create(
            username="presets_admin", is_superuser=True
        )
        self.assertIn(
            self.assah.location_id,
            [row["location_id"] for row in self.presets(admin)],
        )

    def test_queries_do_not_grow_with_the_routes(self):
        EveFreightRoute.objects.create(
            origin_location=self.basgerin, destination_location=self.assah
        )
        with self.assertNumQueries(5):
            rows = self.presets()
        self.assertEqual(len(rows), 5)

    def test_retired_routes_offer_nothing(self):
        EveFreightRoute.objects.update(active=False)
        self.assertEqual(self.presets(), [])


class ManageCheckoutApiTests(FreeformBase):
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

    def call(self, method, path, data=None, params=None):
        url = f"/api/freight/manage{path}"
        if params:
            return self.client.get(url, params, **auth_headers(self.chief))
        return getattr(self.client, method)(
            url,
            data=data,
            content_type="application/json",
            **auth_headers(self.chief),
        )

    def test_add_route_with_its_return(self):
        response = self.call(
            "post",
            "/routes",
            {
                "origin_location_id": self.amamake.location_id,
                "destination_location_id": self.assah.location_id,
                "isk_per_m3": 160,
                "alliance_isk_per_m3": 120,
                "add_return": True,
            },
        )
        self.assertEqual(response.status_code, 200)
        back = EveFreightRoute.objects.get(
            origin_location=self.assah, destination_location=self.amamake
        )
        self.assertEqual(
            (back.isk_per_m3, back.alliance_isk_per_m3), (160, 120)
        )
        # Adding it again does not duplicate the return.
        self.call(
            "post",
            "/routes",
            {
                "origin_location_id": self.amamake.location_id,
                "destination_location_id": self.assah.location_id,
                "add_return": True,
            },
        )
        self.assertEqual(
            EveFreightRoute.objects.filter(
                origin_location=self.assah, destination_location=self.amamake
            ).count(),
            1,
        )

    def test_route_list_has_freeform_full_load_and_systems(self):
        EveFreightRoute.objects.create(
            origin_location=self.huola,
            destination_location=self.assah,
            isk_per_m3=160,
        )
        row = self.call("get", "/routes").json()["routes"][0]
        self.assertEqual(
            row["freeform_full_load"], full_load_cost(HUOLA, ASSAH)
        )
        self.assertEqual(row["origin"]["solar_system_id"], HUOLA)
        self.assertIsNotNone(row["origin"]["security"])

    def test_pricing_preview_and_savings_settings(self):
        preview = self.call(
            "get",
            "/pricing/preview",
            params={
                "origin_system_id": HUOLA,
                "destination_system_id": ASSAH,
                "collateral": 0,
            },
        ).json()
        self.assertEqual(preview["cynos"], 1)
        self.assertEqual(
            preview["reward"],
            preview["fuel"]
            + preview["midpoints"]
            + preview["cargo"]
            + preview["collateral_fee"],
        )
        patched = self.call(
            "patch",
            "/pricing",
            {"show_savings": False, "blackfrog_2jump_4b_millions": 500},
        ).json()
        self.assertFalse(patched["show_savings"])
        self.assertEqual(patched["blackfrog_2jump_4b_millions"], 500)

    def test_blocked_station_counts(self):
        rows = self.call("get", "/blocked-station-types").json()
        self.assertIn("station_count", rows[0])
